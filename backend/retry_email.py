"""Explicitly requeue selected definite pre-send SMTP failures; no email is sent."""
import argparse
from pathlib import Path
from dotenv import load_dotenv
from email_protocol import config, utcnow, can_retry_failed_smtp

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ids",nargs="+",type=int,help="Email notification IDs from the worker log")
    parser.add_argument("--apply",action="store_true",help="Requeue eligible IDs (default: dry run)")
    args = parser.parse_args()
    if any(n <= 0 for n in args.ids) or len(args.ids) > 100:
        parser.error("Provide 1–100 positive notification IDs.")
    load_dotenv(Path(__file__).resolve().parent / ".env")
    try:
        cfg = config()
    except ValueError as exc:
        raise SystemExit(str(exc)) from None
    if not cfg:
        raise SystemExit("Email is disabled.")
    from database import SessionLocal
    from models import Appointment, EmailOutbox
    with SessionLocal() as db:
        query = db.query(EmailOutbox).filter(EmailOutbox.id.in_(set(args.ids))).order_by(EmailOutbox.id)
        rows = (query.with_for_update() if args.apply else query).all()
        now = utcnow()
        eligible = 0
        for row in rows:
            if not can_retry_failed_smtp(row,cfg,now,db.get(Appointment,row.appointment_id)):
                print(f"Notification {row.id}: not eligible (state, appointment or delivery mode changed)")
                continue
            eligible += 1
            if args.apply:
                row.state = "queued"
                row.attempts = 0
                row.error_code = None
                row.claimed_at = None
                row.due_at = max(row.due_at,now)
            print(f"Notification {row.id}: {'requeued' if args.apply else 'eligible'}")
        missing = len(set(args.ids))-len(rows)
        if args.apply:
            db.commit()
        else:
            db.rollback()
        print(f"{eligible} {'requeued' if args.apply else 'eligible'}; {missing} not found. No email sent by this script.")

if __name__ == "__main__":
    main()
