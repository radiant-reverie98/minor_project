"""WhatsApp protocol primitives and injected HTTP transport. No DB or model access."""
import hashlib
import hmac
import os
import re
import httpx
from dataclasses import dataclass, field
from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")

def utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)

def localnow():
    return datetime.now(IST)

def slot_start_utc(slot):
    return datetime.combine(slot.slot_date, slot.start_time, IST).astimezone(timezone.utc).replace(tzinfo=None)

def reminder_due(slot):
    return slot_start_utc(slot) - timedelta(minutes=10)

def phone(value):
    value = str(value or "").strip().removeprefix("+")
    return value if re.fullmatch(r"[1-9][0-9]{7,14}", value) else ""

@dataclass(frozen=True)
class Config:
    recipient: str
    phone_id: str
    access_token: str = field(repr=False)
    secret: str = field(repr=False)
    verify_token: str = field(repr=False)
    version: str
    request_template: str
    reminder_template: str
    language: str
    business_id: str = ""

def enabled():
    # Shared-number impersonation is deliberately development-only.
    return os.getenv("WHATSAPP_DEVELOPMENT_MODE", "").strip().lower() == "true"

def config():
    if not enabled():
        return None
    def value(key, default=""):
        return os.getenv(key, "").strip() or default

    c = Config(phone(value("WHATSAPP_TEST_RECIPIENT")),
               value("WHATSAPP_PHONE_NUMBER_ID"), value("WHATSAPP_ACCESS_TOKEN"),
               value("WHATSAPP_APP_SECRET"), value("WHATSAPP_VERIFY_TOKEN"),
               value("WHATSAPP_API_VERSION", "v23.0"),
               value("WHATSAPP_REQUEST_TEMPLATE"), value("WHATSAPP_REMINDER_TEMPLATE"),
               value("WHATSAPP_TEMPLATE_LANGUAGE", "en_US"), value("WHATSAPP_BUSINESS_ACCOUNT_ID"))
    errors = []
    if not c.recipient:
        errors.append("WHATSAPP_TEST_RECIPIENT (personal number with country code, digits only apart from optional +)")
    if not re.fullmatch(r"[0-9]+", c.phone_id):
        errors.append("WHATSAPP_PHONE_NUMBER_ID (Meta numeric ID, not the phone number)")
    for key, val in (("WHATSAPP_ACCESS_TOKEN", c.access_token),
                     ("WHATSAPP_APP_SECRET", c.secret),
                     ("WHATSAPP_VERIFY_TOKEN", c.verify_token)):
        if not val:
            errors.append(key + " (missing or empty)")
    if not re.fullmatch(r"v[0-9]+\.[0-9]+", c.version):
        errors.append("WHATSAPP_API_VERSION (e.g. v23.0)")
    if c.business_id and not re.fullmatch(r"[0-9]+", c.business_id):
        errors.append("WHATSAPP_BUSINESS_ACCOUNT_ID (numeric Messaging Account ID)")
    if errors:
        raise ValueError("WhatsApp configuration issues:\n- " + "\n- ".join(errors))
    return c

def signature_ok(raw, signature, secret):
    expected = "sha256=" + hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()
    return bool(secret and hmac.compare_digest(expected.encode(), (signature or "").encode()))

def messages(payload, cfg):
    """Only accept authenticated events for our configured sender/recipient."""
    if not isinstance(payload, dict) or payload.get("object") != "whatsapp_business_account":
        return
    for entry in payload.get("entry", []):
        if cfg.business_id and str(entry.get("id")) != cfg.business_id:
            continue
        for change in entry.get("changes", []):
            value = change.get("value", {})
            if change.get("field") != "messages" or str(value.get("metadata", {}).get("phone_number_id")) != cfg.phone_id:
                continue
            for msg in value.get("messages", []):
                if phone(msg.get("from")) != cfg.recipient:
                    continue
                mid = msg.get("id")
                if not isinstance(mid, str) or not 1 <= len(mid) <= 255:
                    continue
                try:
                    timestamp = datetime.fromtimestamp(int(msg["timestamp"]), timezone.utc).replace(tzinfo=None)
                except (KeyError, ValueError, OverflowError, TypeError, OSError):
                    continue
                if timestamp > utcnow() + timedelta(minutes=5) or timestamp < utcnow() - timedelta(hours=24):
                    continue
                typ = msg.get("type")
                content = ""
                if typ == "text":
                    content = msg.get("text", {}).get("body", "")
                elif typ == "interactive":
                    content = msg.get("interactive", {}).get("button_reply", {}).get("id", "")
                elif typ == "button":
                    content = msg.get("button", {}).get("payload", "")
                if isinstance(content, str) and 0 < len(content) <= 2000:
                    context = msg.get("context", {}).get("id", "")
                    yield mid, {"text": content, "type": typ, "context": str(context)[:255], "timestamp": timestamp.isoformat()}

def parse_command(text, context_id=None):
    """Text commands require explicit appointment reference or reply context."""
    text = text.strip()
    if text.lower() in ("requests", "help", "hello", "hi", "start"):
        return None, "list", None
    match = re.fullmatch(r"fc-(\d+)\s+(.*)", text, re.I | re.S)
    if match:
        appt, text = int(match[1]), match[2].strip()
    else:
        appt = context_id
    if not appt or appt > 2147483647:
        return None, "clarify", None
    if text.lower() in ("accept", "reject", "propose"):
        return appt, text.lower(), None
    chosen = re.fullmatch(r"choose\s+(\d+)", text, re.I)
    if chosen:
        return appt, "choose", int(chosen[1])
    return appt, "search", text

def button_id(appt, action, revision, slot=0):
    return f"fc:{appt}:{action}:{revision}:{slot}"

def parse_button(value):
    match = re.fullmatch(r"fc:(\d+):(accept|reject|propose|choose|discuss|select):(\d+):(\d+)", value)
    if not match:
        return None
    appt, action, revision, slot = match.groups()
    if any(int(n) > 2147483647 for n in (appt, revision, slot)):
        return None
    return int(appt), action, int(revision), int(slot)

def text_payload(text):
    return {"type": "text", "text": {"body": text[:4096], "preview_url": False}}

def buttons_payload(text, buttons):
    return {"type": "interactive", "interactive": {"type": "button",
        "body": {"text": text[:1024]}, "action": {"buttons": [
            {"type": "reply", "reply": {"id": key, "title": title[:20]}}
            for key, title in buttons[:3]]}}}

def template_payload(name, language, params=(), buttons=()):
    template = {"name": name, "language": {"code": language}}
    components = []
    if params:
        components.append({"type": "body", "parameters": [{"type": "text", "text": str(p)} for p in params]})
    for index, key in enumerate(buttons):
        components.append({"type": "button", "sub_type": "quick_reply", "index": str(index),
                           "parameters": [{"type": "payload", "payload": key}]})
    if components:
        template["components"] = components
    return {"type": "template", "template": template}

def inside_window(last_inbound, now):
    return bool(last_inbound and last_inbound <= now and now - last_inbound < timedelta(hours=23, minutes=58))


def selection_time(text):
    """Natural selection is a hint; caller still asks for explicit confirmation."""
    match = re.fullmatch(r"(?:(?:let['’]?s (?:go with|do|take)|choose|select|propose|how about|i(?:'d|’d| would) (?:like|prefer)|the)\s+)?(\d{1,2})(?::(\d{2}))?\s*(am|pm)?(?:\s+(?:works(?: for me)?|is fine|please))?[.!?]?", text.strip(), re.I)
    if not match:
        return None
    hour, minute, meridiem = int(match[1]), int(match[2] or 0), (match[3] or "").lower()
    if meridiem:
        if not 1 <= hour <= 12:
            return None
        hour = hour % 12 + (12 if meridiem == "pm" else 0)
    elif 1 <= hour <= 5:
        hour += 12
    try:
        return time(hour, minute)
    except ValueError:
        return None


def send_message(cfg, message, client):
    """Never expose tokens or provider response bodies to logs."""
    body = {"messaging_product": "whatsapp", "recipient_type": "individual", "to": cfg.recipient, **message}
    try:
        response = client.post(f"https://graph.facebook.com/{cfg.version}/{cfg.phone_id}/messages",
            headers={"Authorization": f"Bearer {cfg.access_token}"}, json=body)
    except httpx.HTTPError:
        # Provider may have accepted a timed-out POST. Don't blindly duplicate it.
        return "uncertain", None, "network_outcome_unknown"
    if response.status_code == 429:
        return "retry", None, "rate_limited"
    if response.status_code >= 500:
        return "uncertain", None, f"provider_http_{response.status_code}"
    if not response.is_success:
        return "failed", None, f"provider_http_{response.status_code}"
    try:
        mid = response.json()["messages"][0]["id"]
        if not isinstance(mid, str) or not mid or len(mid) > 255:
            raise ValueError()
    except (ValueError, KeyError, TypeError, IndexError):
        return "uncertain", None, "missing_provider_message_id"
    return "sent", mid, None


if __name__ == "__main__":
    # Standalone config check: no database connection, network or secret output.
    from pathlib import Path
    from dotenv import load_dotenv
    path = Path(__file__).resolve().parent / ".env"
    load_dotenv(path)
    if not enabled():
        raise SystemExit("Set WHATSAPP_DEVELOPMENT_MODE=true in backend/.env.")
    try:
        config()
    except ValueError as exc:
        raise SystemExit(str(exc)) from None
    print("WhatsApp configuration format is valid. Credentials have not been verified with Meta.")
