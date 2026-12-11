"""Run exactly one independent email worker: python email_worker.py."""
import logging
import time
from datetime import timedelta
from sqlalchemy import update
from models import Appointment, EmailOutbox
from email_protocol import config, utcnow, prepare_email, send_message

logger = logging.getLogger("email_worker")

def prepare(db, row, cfg, now):
    return prepare_email(row,cfg,now,db.get(Appointment,row.appointment_id))

def process_outbox(db,cfg,transport=send_message):
    now = utcnow()
    # A crashed process may have transmitted an email. Do not resend blindly.
    db.execute(update(EmailOutbox).where(EmailOutbox.state == "sending",
        EmailOutbox.claimed_at < now-timedelta(minutes=5)).values(state="uncertain",error_code="worker_interrupted"))
    db.commit()
    row = db.query(EmailOutbox).filter(EmailOutbox.state=="queued",EmailOutbox.due_at<=now).order_by(
        EmailOutbox.due_at,EmailOutbox.id).with_for_update().first()
    if not row:
        db.rollback()
        return False
    msg, recipient, reason = prepare(db,row,cfg,now)
    if not msg:
        row.state, row.error_code = "skipped",reason
        db.commit()
        return True
    row.state = "sending"
    row.claimed_at = now
    row.attempts += 1
    row_id, attempts = row.id,row.attempts
    db.commit()
    state,error = transport(cfg,msg,recipient)
    row = db.query(EmailOutbox).filter_by(id=row_id,state="sending").with_for_update().first()
    if not row:
        db.rollback()
        return True
    if state == "retry" and attempts < 5:
        row.state = "queued"
        row.due_at = utcnow()+timedelta(seconds=min(120, 2**attempts))
    else:
        row.state = "failed" if state == "retry" else state
    row.error_code = error
    db.commit()
    # Never log addresses, password, appointment content or provider error bodies.
    if row.state in ("failed","uncertain"):
        logger.warning("Email notification %s: %s (%s)",row_id,row.state,row.error_code)
    elif row.state == "sent":
        logger.info("Email notification %s accepted by %s (%s)",row_id,cfg.transport.upper(),row.kind)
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
        raise SystemExit("Set EMAIL_DELIVERY_MODE=test to start the email worker.")
    from database import SessionLocal
    logging.basicConfig(level=logging.INFO,format="%(asctime)s %(levelname)s %(message)s")
    logger.info("Email worker started in %s mode using %s. Keep one worker running.",cfg.mode,cfg.transport.upper())
    while True:
        with SessionLocal() as db:
            try:
                worked = process_outbox(db,cfg)
            except Exception as exc:
                db.rollback()
                logger.warning("Email worker operation failed (%s); will retry.",type(exc).__name__)
                time.sleep(3)
                continue
        if not worked:
            time.sleep(2)

if __name__ == "__main__":
    main()
