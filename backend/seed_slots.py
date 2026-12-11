"""Seed demo faculty availability. Run from backend: python seed_slots.py --apply."""
import argparse
import random
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

BATCH_SIZE = 500

def plan_slots(faculty_ids, existing, start, days=30, per_day=4, seed=42):
    rng = random.Random(seed)
    for day_offset in range(days):
        day = start + timedelta(days=day_offset)
        if day.weekday() >= 5:
            continue
        for faculty_id in sorted(faculty_ids):
            occupied = list(existing.get((faculty_id, day), []))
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

def bulk_insert_slots(db, statement, slots):
    """Stage batches in one transaction and commit only after all succeed."""
    total = len(slots)
    try:
        for offset in range(0, total, BATCH_SIZE):
            batch = slots[offset:offset + BATCH_SIZE]
            print(f"Inserting batch {offset // BATCH_SIZE + 1} "
                  f"({len(batch)} slots)...", flush=True)
            db.execute(statement, batch)
            completed = offset + len(batch)
            print(f"[{completed}/{total}] {100 * completed / total:.1f}% staged "
                  "(not committed)", flush=True)
        print("Committing transaction...", flush=True)
        db.commit()
    except BaseException:
        # Also roll back on Ctrl+C rather than committing partial batches.
        db.rollback()
        print("Insertion interrupted or failed; rollback requested. "
              "If commit was interrupted, verify the database before rerunning.",
              flush=True)
        raise
    print(f"Slots inserted successfully. ({total} new slots committed)", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="Insert slots; otherwise preview only")
    parser.add_argument("--days", type=int, default=30)
    parser.add_argument("--per-day", type=int, default=4)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    if not 1 <= args.days <= 365 or not 1 <= args.per_day <= 14:
        parser.error("days must be 1–365 and per-day must be 1–14")
    print("Connecting to database...", flush=True)
    from database import SessionLocal
    from models import Faculty, AvailabilitySlot
    start = datetime.now(ZoneInfo("Asia/Kolkata")).date() + timedelta(days=1)
    end = start + timedelta(days=args.days - 1)
    with SessionLocal() as db:
        # Serialize concurrent runs of this script by locking active faculty rows.
        query = db.query(Faculty.id).filter(Faculty.is_active.is_(True)).order_by(Faculty.id)
        if args.apply:
            query = query.with_for_update()
        print("Loading active faculty (waiting for locks if necessary)...", flush=True)
        faculty_ids = [row.id for row in query.all()]
        existing = {}
        print("Checking existing availability and overlaps...", flush=True)
        slot_query = db.query(
            AvailabilitySlot.faculty_id, AvailabilitySlot.slot_date,
            AvailabilitySlot.start_time, AvailabilitySlot.end_time
        ).filter(
            AvailabilitySlot.faculty_id.in_(faculty_ids),
            AvailabilitySlot.slot_date.between(start, end)
        )
        if args.apply:
            # Use a locking read after the faculty locks to see existing rows
            # even when another seeder committed while this run was waiting.
            slot_query = slot_query.with_for_update()
        for slot in slot_query.all():
            existing.setdefault((slot.faculty_id, slot.slot_date), []).append((slot.start_time, slot.end_time))
        slots = list(plan_slots(faculty_ids, existing, start, args.days, args.per_day, args.seed))
        print(f"{len(faculty_ids)} active faculty; {len(slots)} new slots; {start} through {end}.", flush=True)
        if args.apply:
            # Core INSERT with a list of mappings uses executemany and avoids
            # creating thousands of ORM objects or fetching generated IDs.
            bulk_insert_slots(db, AvailabilitySlot.__table__.insert(), slots)
        else:
            print("Preview only. Run with --apply to insert slots.")

if __name__ == "__main__":
    main()
