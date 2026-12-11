"""Seed demo faculty availability. Run from backend: python seed_slots.py --apply."""
import argparse
import random
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

def plan_slots(faculty_ids, existing, start, days=30, per_day=4, seed=42):
    rng = random.Random(seed)
    for day_offset in range(days):
        day = start + timedelta(days=day_offset)
        if day.weekday() >= 5:
            continue
        for faculty_id in sorted(faculty_ids):
            occupied = existing.get((faculty_id, day), [])
            candidates = [(time(h, m), (datetime.combine(day, time(h, m)) + timedelta(minutes=30)).time())
                          for h in range(10, 17) for m in (0, 30)]
            rng.shuffle(candidates)
            remaining = max(0, per_day - len(occupied))
            for begin, end in candidates:
                if remaining == 0:
                    break
                if any(begin < old_end and end > old_begin for old_begin, old_end in occupied):
                    continue
                occupied.append((begin, end))
                remaining -= 1
                yield {"faculty_id": faculty_id, "slot_date": day,
                       "start_time": begin, "end_time": end, "is_available": True}

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="Insert slots; otherwise preview only")
    parser.add_argument("--days", type=int, default=30)
    parser.add_argument("--per-day", type=int, default=4)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    if not 1 <= args.days <= 365 or not 1 <= args.per_day <= 14:
        parser.error("days must be 1–365 and per-day must be 1–14")
    from database import SessionLocal
    from models import Faculty, AvailabilitySlot
    start = datetime.now(ZoneInfo("Asia/Kolkata")).date() + timedelta(days=1)
    end = start + timedelta(days=args.days - 1)
    with SessionLocal() as db:
        # Serialize concurrent runs of this script by locking active faculty rows.
        query = db.query(Faculty.id).filter(Faculty.is_active.is_(True)).order_by(Faculty.id)
        if args.apply:
            query = query.with_for_update()
        faculty_ids = [row.id for row in query.all()]
        existing = {}
        for slot in db.query(AvailabilitySlot).filter(
            AvailabilitySlot.faculty_id.in_(faculty_ids),
            AvailabilitySlot.slot_date.between(start, end)
        ).all():
            existing.setdefault((slot.faculty_id, slot.slot_date), []).append((slot.start_time, slot.end_time))
        slots = list(plan_slots(faculty_ids, existing, start, args.days, args.per_day, args.seed))
        print(f"{len(faculty_ids)} active faculty; {len(slots)} new slots; {start} through {end}.")
        if args.apply:
            try:
                db.add_all([AvailabilitySlot(**slot) for slot in slots])
                db.commit()
            except Exception:
                db.rollback()
                raise
            print("Slots inserted successfully.")
        else:
            print("Preview only. Run with --apply to insert slots.")

if __name__ == "__main__":
    main()
