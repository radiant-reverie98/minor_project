"""Pure email configuration, message rendering and injectable SMTP transport."""
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from email.headerregistry import Address
from hashlib import sha256
from html import escape
import os
import re
import smtplib
import ssl
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")
MODES = {"disabled", "test", "live"}

def delivery_mode():
    return os.getenv("EMAIL_DELIVERY_MODE", "disabled").strip().lower()

def shared_whatsapp_development():
    return os.getenv("WHATSAPP_DEVELOPMENT_MODE", "").strip().lower() == "true"

def queue_delivery_mode():
    mode = delivery_mode()
    # Never queue real-recipient emails from shared-number impersonation mode.
    return "disabled" if mode == "live" and shared_whatsapp_development() else mode

def valid_address(value):
    if not isinstance(value, str) or len(value) > 254 or not re.fullmatch(
        r"[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+", value
    ):
        return False
    local, domain = value.rsplit("@",1)
    return (len(local) <= 64 and not local.startswith(".") and not local.endswith(".") and ".." not in local
            and all(not part.startswith("-") and not part.endswith("-") for part in domain.split(".")))

def deliverable_address(value):
    if not valid_address(value):
        return False
    domain = value.rsplit("@",1)[1].lower()
    return (not domain.endswith((".example",".test",".invalid",".localhost"))
            and domain not in ("example.com","example.org","example.net"))

@dataclass(frozen=True)
class Config:
    mode: str
    host: str
    port: int
    security: str
    username: str = field(repr=False)
    password: str = field(repr=False)
    sender: str
    sender_name: str
    test_student: str = field(repr=False)
    test_faculty: str = field(repr=False)

def config():
    mode = delivery_mode()
    if mode == "disabled":
        return None
    if mode not in MODES:
        raise ValueError("EMAIL_DELIVERY_MODE must be disabled, test, or live.")
    if mode == "live" and shared_whatsapp_development():
        raise ValueError("Use EMAIL_DELIVERY_MODE=test while shared WhatsApp development mode is enabled.")
    def value(key, default=""):
        return os.getenv(key, default).strip()
    host = value("EMAIL_SMTP_HOST")
    security = value("EMAIL_SMTP_SECURITY","starttls").lower()
    errors = []
    try:
        port = int(value("EMAIL_SMTP_PORT", "465" if security == "ssl" else "587"))
        if not 1 <= port <= 65535:
            raise ValueError
    except ValueError:
        errors.append("EMAIL_SMTP_PORT (invalid port)")
        port = 0
    username, password = value("EMAIL_SMTP_USERNAME"), value("EMAIL_SMTP_PASSWORD")
    sender = value("EMAIL_FROM_ADDRESS",username)
    sender_name = value("EMAIL_FROM_NAME","FacultyConnect")
    fallback = value("EMAIL_TEST_RECIPIENT")
    student = value("EMAIL_TEST_STUDENT",fallback)
    faculty = value("EMAIL_TEST_FACULTY",fallback)
    if not host or not re.fullmatch(r"[A-Za-z0-9.-]+",host):
        errors.append("EMAIL_SMTP_HOST (missing or invalid hostname)")
    if security not in ("ssl","starttls"):
        errors.append("EMAIL_SMTP_SECURITY (ssl or starttls required)")
    if not username:
        errors.append("EMAIL_SMTP_USERNAME (missing)")
    if not password:
        errors.append("EMAIL_SMTP_PASSWORD (missing)")
    if not deliverable_address(sender):
        errors.append("EMAIL_FROM_ADDRESS (invalid sender address)")
    if not sender_name or len(sender_name)>100 or "\r" in sender_name or "\n" in sender_name:
        errors.append("EMAIL_FROM_NAME (invalid display name)")
    if mode == "test":
        if not deliverable_address(student):
            errors.append("EMAIL_TEST_STUDENT or EMAIL_TEST_RECIPIENT (missing or invalid test address)")
        if not deliverable_address(faculty):
            errors.append("EMAIL_TEST_FACULTY or EMAIL_TEST_RECIPIENT (missing or invalid test address)")
    if errors:
        raise ValueError("Email configuration issues:\n- " + "\n- ".join(errors))
    return Config(mode,host,port,security,username,password,sender,sender_name,student,faculty)

def utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)

def slot_start_utc(slot):
    return datetime.combine(slot.slot_date,slot.start_time,IST).astimezone(timezone.utc).replace(tzinfo=None)

def notification_specs(appointment, slot, mode, now):
    """Four unique jobs, only after the appointment is finally confirmed."""
    if mode not in ("test","live") or appointment.status != "confirmed":
        return []
    start = slot_start_utc(slot)
    if start <= now:
        return []
    common = dict(appointment_id=appointment.id,slot_id=slot.id,delivery_mode=mode)
    jobs = []
    for kind, due in (("confirmation",now),("reminder",max(now,start-timedelta(minutes=10)))):
        for role in ("student","faculty"):
            jobs.append(dict(**common,kind=kind,recipient_role=role,recipient_id=getattr(appointment,role+"_id"),
                dedupe_key=f"email:{appointment.id}:{slot.id}:{kind}:{role}",due_at=due))
    return jobs

def recipient_for(cfg, role, account):
    if role not in ("student","faculty") or not account or not account.is_active:
        return None
    value = (cfg.test_student if role == "student" else cfg.test_faculty) if cfg.mode == "test" else account.email
    return value if deliverable_address(value) else None

def clean(value, limit=100):
    return " ".join(str(value or "").split())[:limit]

def build_message(cfg, row, appointment, slot, recipient, now):
    """Student and faculty receive separate envelopes, never CC/BCC each other."""
    role = row.recipient_role
    person = getattr(appointment,role)
    other = appointment.faculty if role == "student" else appointment.student
    date_label = slot.slot_date.strftime("%A, %d %B %Y")
    start_label = slot.start_time.strftime("%I:%M %p").lstrip("0")
    end_label = slot.end_time.strftime("%I:%M %p").lstrip("0")
    when = f"{start_label} – {end_label} IST"
    reference = f"FC-{appointment.id}"
    if row.kind == "confirmation":
        title = "Your consultation is confirmed"
        prefix = "Your faculty consultation has been confirmed."
    else:
        minutes = max(1, int(((slot_start_utc(slot)-now).total_seconds()+59)//60))
        title = f"Consultation reminder — {minutes} min to go"
        prefix = "A friendly reminder that your confirmed consultation is coming up."
    other_label = "Faculty" if role == "student" else "Student"
    name, other_name = clean(person.name), clean(other.name)
    test_notice = "Development test email — intended role: " + role if cfg.mode == "test" else ""
    subject = f"{'[TEST] ' if test_notice else ''}{title} | {reference}"
    fields = [("Reference",reference),(other_label,other_name),("Date",date_label),("Time",when)]
    paragraph = "Open FacultyConnect's Meeting Center or faculty dashboard for the latest appointment details."
    message = EmailMessage()
    message["From"] = Address(display_name=cfg.sender_name,addr_spec=cfg.sender)
    message["To"] = Address(addr_spec=recipient)
    message["Subject"] = subject
    message["Date"] = now.replace(tzinfo=timezone.utc)
    message["Message-ID"] = f"<{sha256(row.dedupe_key.encode()).hexdigest()[:40]}@{cfg.sender.rsplit('@',1)[1]}>"
    body = "\n".join(([test_notice,""] if test_notice else []) +
        [f"Hello {name},","",prefix,""]+[f"{key}: {val}" for key,val in fields]+["",paragraph,"","Bodhi | FacultyConnect"])
    message.set_content(body)
    rows = "".join(f'<tr><td style="padding:8px;color:#475569">{escape(k)}</td><td style="padding:8px;font-weight:600">{escape(v)}</td></tr>' for k,v in fields)
    test_html = f'<p style="background:#fef3c7;padding:12px;border-radius:8px">{escape(test_notice)}</p>' if test_notice else ""
    html = f"""<!doctype html><html><body style="font-family:Arial,sans-serif;background:#f1f5f9;padding:24px;color:#1e293b">
<div style="max-width:560px;margin:auto;background:#ffffff;border-radius:12px;overflow:hidden">
<div style="background:#1e3a8a;color:white;padding:22px"><strong>FacultyConnect</strong><p style="margin:8px 0 0">Bodhi · Academic Assistant</p></div>
<div style="padding:24px">{test_html}<h2>{escape(title)}</h2><p>Hello {escape(name)},</p><p>{escape(prefix)}</p>
<table style="width:100%;background:#f8fafc;border-radius:8px;border-collapse:collapse">{rows}</table>
<p>{escape(paragraph)}</p><p style="color:#64748b;font-size:12px">This is an automated appointment notification.</p></div></div></body></html>"""
    message.add_alternative(html,subtype="html")
    return message

def prepare_email(row, cfg, now, appt):
    if row.delivery_mode != cfg.mode:
        return None,None,"delivery_mode_changed"
    if row.kind not in ("confirmation","reminder") or row.recipient_role not in ("student","faculty"):
        return None,None,"invalid_notification"
    if not appt or appt.status != "confirmed" or appt.slot_id != row.slot_id:
        return None,None,"appointment_changed"
    slot = appt.slot
    if not slot or slot_start_utc(slot) <= now:
        return None,None,"appointment_started"
    account = getattr(appt,row.recipient_role)
    if not account or account.id != row.recipient_id:
        return None,None,"recipient_changed"
    recipient = recipient_for(cfg,row.recipient_role,account)
    if not recipient:
        return None,None,"recipient_unavailable"
    return build_message(cfg,row,appt,slot,recipient,now),recipient,None

def smtp_result(code):
    return ("retry" if 400 <= code < 500 else "failed", f"smtp_{code}" if 100 <= code <= 599 else "smtp_error")

def send_message(cfg, message, recipient, smtp_factory=None):
    """TLS only. Retry explicit transient refusal, never ambiguous post-DATA failure."""
    server = None
    transmitting = False
    try:
        context = ssl.create_default_context()
        if cfg.security == "ssl":
            factory = smtp_factory or smtplib.SMTP_SSL
            server = factory(cfg.host,cfg.port,timeout=15,context=context)
        else:
            factory = smtp_factory or smtplib.SMTP
            server = factory(cfg.host,cfg.port,timeout=15)
            server.ehlo()
            server.starttls(context=context)
            server.ehlo()
        server.login(cfg.username,cfg.password)
        transmitting = True
        refused = server.send_message(message,from_addr=cfg.sender,to_addrs=[recipient])
        if refused:
            code = refused.get(recipient,(550,b""))[0]
            return smtp_result(code)
        return "sent", None
    except smtplib.SMTPRecipientsRefused as exc:
        code = exc.recipients.get(recipient,(550,b""))[0]
        return smtp_result(code)
    except smtplib.SMTPAuthenticationError:
        return "failed","smtp_authentication_failed"
    except smtplib.SMTPResponseException as exc:
        return smtp_result(exc.smtp_code)
    except (ssl.SSLError,smtplib.SMTPNotSupportedError):
        return "failed","smtp_tls_failed"
    except (OSError,smtplib.SMTPException):
        return ("uncertain","smtp_outcome_unknown") if transmitting else ("retry","smtp_connection_failed")
    finally:
        if server:
            # QUIT errors after acceptance do not imply the message failed.
            try:
                server.quit()
            except (OSError,smtplib.SMTPException):
                try:
                    server.close()
                except OSError:
                    pass

if __name__ == "__main__":
    from pathlib import Path
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).resolve().parent / ".env")
    try:
        cfg = config()
    except ValueError as exc:
        raise SystemExit(str(exc)) from None
    if cfg:
        print(f"Email {cfg.mode} configuration is valid (format only; SMTP was not contacted).")
    else:
        print("Email delivery is disabled.")
