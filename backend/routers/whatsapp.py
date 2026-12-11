"""Signed Meta webhook. Persist before acknowledgment; worker handles actions."""
import hmac
import json
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import PlainTextResponse
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from database import get_db
from models import WhatsAppInbox
from whatsapp_protocol import config, signature_ok, messages, utcnow

router = APIRouter(prefix="/api/whatsapp", tags=["WhatsApp"])

def settings():
    try:
        c = config()
    except ValueError:
        raise HTTPException(503, "WhatsApp is not configured.") from None
    if not c:
        raise HTTPException(404, "WhatsApp is disabled.")
    return c

@router.get("/webhook", response_class=PlainTextResponse)
def verify(request: Request):
    c = settings()
    p = request.query_params
    challenge = p.get("hub.challenge", "")
    if p.get("hub.mode") != "subscribe" or not challenge or not hmac.compare_digest(
        p.get("hub.verify_token", "").encode(), c.verify_token.encode()):
        raise HTTPException(403, "Verification failed.")
    return challenge

@router.post("/webhook")
async def receive(request: Request, db: Session = Depends(get_db)):
    c = settings()
    data = bytearray()
    async for chunk in request.stream():
        data.extend(chunk)
        if len(data) > 1024 * 1024:
            raise HTTPException(413, "Payload too large.")
    raw = bytes(data)
    if not signature_ok(raw, request.headers.get("X-Hub-Signature-256"), c.secret):
        raise HTTPException(403, "Invalid signature.")
    try:
        events = list(messages(json.loads(raw), c))
    except (ValueError, TypeError, AttributeError, KeyError):
        raise HTTPException(400, "Invalid event.") from None
    # The unique provider message ID makes webhook retries harmless.
    for mid, payload in events:
        try:
            with db.begin_nested():
                if not db.get(WhatsAppInbox, mid):
                    db.add(WhatsAppInbox(message_id=mid, recipient=c.recipient,
                        payload=payload, received_at=utcnow()))
                    db.flush()
        except IntegrityError:
            # Only treat actual duplicate IDs as a successful retry.
            if not db.get(WhatsAppInbox, mid):
                raise
    db.commit()
    return {"status": "ok"}
