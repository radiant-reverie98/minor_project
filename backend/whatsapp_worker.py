"""Run a single separate process: python whatsapp_worker.py.
Database-backed inbox/outbox; no messages are sent by HTTP request handlers.
"""
import logging
import hashlib
import time
from datetime import datetime, timedelta
import httpx
from sqlalchemy import update
from sqlalchemy.exc import IntegrityError
from fastapi import HTTPException
from models import Appointment, WhatsAppContact, WhatsAppInbox, WhatsAppOutbox, WhatsAppWorkflow
from whatsapp_protocol import (config, utcnow, slot_start_utc, inside_window, template_payload,
                               text_payload, button_id, send_message)
from whatsapp_agent import handle_message, request_payload, summary, short, slot_label
from appointment_workflow import enqueue

logger = logging.getLogger("whatsapp_worker")

def process_inbox(db, cfg):
    row = db.query(WhatsAppInbox).filter_by(processed_at=None).order_by(
        WhatsAppInbox.received_at, WhatsAppInbox.message_id).with_for_update().first()
    if not row:
        db.rollback()
        return False
    if row.recipient != cfg.recipient:
        row.processed_at = utcnow()
        row.payload = {"type": row.payload["type"], "timestamp": row.payload["timestamp"]}
        db.commit()
        return True
    timestamp = datetime.fromisoformat(row.payload["timestamp"])
    contact = db.query(WhatsAppContact).filter_by(recipient=row.recipient).with_for_update().first()
    if not contact:
        contact = WhatsAppContact(recipient=row.recipient)
        db.add(contact)
        db.flush()
    if not contact.last_inbound or timestamp > contact.last_inbound:
        contact.last_inbound = timestamp
    if timestamp < utcnow() - timedelta(hours=24):
        row.processed_at = utcnow()
        row.payload = {"type": row.payload["type"], "timestamp": row.payload["timestamp"]}
        db.commit()
        return True
    try:
        with db.begin_nested():
            appt_id, reply = handle_message(db, row)
            db.flush()
    except HTTPException as exc:
        appt_id, reply = None, text_payload(str(exc.detail) + " Reply 'requests' to refresh.")
    except IntegrityError:
        appt_id, reply = None, text_payload("That time changed while we were processing your request. Please try another slot.")
    conversation = reply.pop("_conversation", None)
    current = db.get(WhatsAppWorkflow, appt_id) if appt_id else None
    enqueue(db, "reply:" + hashlib.sha256(row.message_id.encode()).hexdigest(), row.recipient, "reply", appt_id,
            {"message": reply, "context_bound": bool(appt_id), "context_revision": current.revision if current else None, "conversation": conversation})
    row.processed_at = utcnow()
    row.payload = {"type": row.payload["type"], "timestamp": row.payload["timestamp"]}
    db.commit()
    return True

def prepare(db, row, cfg, now):
    """Return payload, state/reason, context validity. No sending here."""
    if row.recipient != cfg.recipient:
        return None, "skipped", "recipient_changed", False
    contact = db.get(WhatsAppContact, row.recipient)
    window = inside_window(contact.last_inbound if contact else None, now)
    appt = db.get(Appointment, row.appointment_id) if row.appointment_id else None
    wf = db.get(WhatsAppWorkflow, row.appointment_id) if row.appointment_id else None
    if row.kind == "reply":
        return (row.payload["message"], "ready", None, bool(row.payload.get("context_bound"))) if window else (None, "skipped", "window_closed", False)
    if not appt or not wf or wf.recipient != cfg.recipient:
        return None, "skipped", "appointment_missing", False
    start = slot_start_utc(appt.slot)
    if row.kind == "request":
        if appt.status != "pending" or wf.proposed_slot_id or start <= now:
            return None, "skipped", "request_not_pending", False
        if window:
            return request_payload(appt, wf), "ready", None, True
        if cfg.request_template:
            keys = [button_id(appt.id, a, wf.revision) for a in ("accept", "propose", "reject")]
            params = [short(appt.faculty.name), short(appt.student.name), short(appt.topic, 140),
                      slot_label(appt.slot), f"FC-{appt.id}"]
            return template_payload(cfg.request_template, cfg.language, params, keys), "ready", None, True
        # Meta's pre-approved hello_world is only a generic test prompt.
        # It does not convey appointment information or authorize a reply.
        return template_payload("hello_world", "en_US"), "ready", "generic_test_template", False
    if row.kind == "decision":
        if wf.revision != row.payload.get("revision") or not window:
            return None, "skipped", "decision_stale_or_window_closed", False
        result = row.payload.get("result")
        if result == "accepted" and appt.status == "confirmed":
            msg = f"FC-{appt.id}: the student accepted your proposed time. Confirmed for {slot_label(appt.slot)}."
        elif result == "declined" and appt.status == "pending":
            msg = f"FC-{appt.id}: the student declined your proposed time. The original request is still pending. Reply FC-{appt.id} show to review it."
        else:
            return None, "skipped", "decision_stale", False
        return text_payload(msg), "ready", None, True
    if row.kind == "reminder":
        if (appt.status != "confirmed" or appt.slot_id != row.payload.get("slot_id")
                or wf.revision != row.payload.get("revision") or start <= now):
            return None, "skipped", "appointment_changed_or_started", False
        if window:
            remaining = max(1, int((start - now).total_seconds() / 60 + 0.999))
            return text_payload(f"Appointment reminder ({remaining} min to go)\n" + summary(appt)), "ready", None, False
        if cfg.reminder_template:
            return template_payload(cfg.reminder_template, cfg.language,
                [short(appt.faculty.name), short(appt.student.name), slot_label(appt.slot), f"FC-{appt.id}"]), "ready", None, False
        return None, "waiting", "reminder_template_or_open_window_needed", False
    return None, "skipped", "unknown_kind", False


def process_outbox(db, cfg, client):
    now = utcnow()
    # Stale claims indicate a possible send before process failure. Surface
    # ambiguity instead of blindly sending twice after restart.
    db.execute(update(WhatsAppOutbox).where(WhatsAppOutbox.state == "sending",
        WhatsAppOutbox.claimed_at < now - timedelta(minutes=2)).values(
        state="uncertain", error_code="worker_interrupted"))
    db.commit()
    row = db.query(WhatsAppOutbox).filter(WhatsAppOutbox.state == "queued",
        WhatsAppOutbox.due_at <= now).order_by(WhatsAppOutbox.due_at, WhatsAppOutbox.id).with_for_update().first()
    if not row:
        db.rollback()
        return False
    message, state, reason, bound = prepare(db, row, cfg, now)
    if state == "waiting":
        row.due_at = now + timedelta(seconds=30)
        row.error_code = reason
        db.commit()
        return True
    if message is None:
        row.state, row.error_code = state, reason
        db.commit()
        return True
    row.state = "sending"
    row.claimed_at = now
    row.attempts += 1
    if row.kind == "request" and bound:
        current = db.get(WhatsAppWorkflow, row.appointment_id)
        row.payload = {**row.payload, "context_revision": current.revision}
    row.payload = {**row.payload, "context_bound": bound}
    row_id, attempts = row.id, row.attempts
    db.commit()
    state, mid, error = send_message(cfg, message, client)
    row = db.query(WhatsAppOutbox).filter_by(id=row_id, state="sending").with_for_update().first()
    if not row:
        db.rollback()
        return True
    if state == "retry" and attempts < 5:
        row.state = "queued"
        row.due_at = utcnow() + timedelta(seconds=min(60, 2 ** attempts))
    else:
        row.state = "failed" if state == "retry" else state
    row.provider_id = mid
    row.error_code = error or reason
    db.commit()
    if row.state in ("failed", "uncertain"):
        logger.warning("Notification %s: %s (%s)", row_id, row.state, row.error_code)
    elif reason == "generic_test_template":
        logger.info("Notification %s: generic test template; recipient must reply requests", row_id)
    elif row.state == "sent":
        logger.info("Notification %s accepted by Meta (%s)", row_id, row.kind)
    return True

def main():
    from pathlib import Path
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).resolve().parent / ".env")
    try:
        cfg = config()
    except ValueError as exc:
        raise SystemExit(str(exc)) from None
    if not cfg:
        raise SystemExit("Set WHATSAPP_DEVELOPMENT_MODE=true for the shared test recipient.")
    from database import SessionLocal
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logger.info("WhatsApp development worker started. Keep one worker running.")
    with httpx.Client(timeout=20) as client:
        while True:
            worked = False
            with SessionLocal() as db:
                try:
                    worked = process_inbox(db, cfg)
                    worked = process_outbox(db, cfg, client) or worked
                except Exception as exc:
                    db.rollback()
                    logger.warning("Worker operation failed (%s); will retry.", type(exc).__name__)
                    time.sleep(3)
            if not worked:
                time.sleep(2)

if __name__ == "__main__":
    main()
