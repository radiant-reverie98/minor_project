"""Offline seeding regression tests; never imports the live database module."""
import contextlib
import io
import sqlite3
import sys
import unittest
from collections import defaultdict
from datetime import date, time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from seed_slots import BATCH_SIZE, bulk_insert_slots, main, plan_slots

try:
    from sqlalchemy import Boolean, Column, Date, Integer, MetaData, Table, Time, create_engine, func, select
    from sqlalchemy.orm import Session
    from sqlalchemy.exc import IntegrityError
except ImportError:
    create_engine = None

START = date(2026, 12, 12)
INSERT = """INSERT INTO slots (faculty_id, slot_date, start_time, end_time, is_available)
VALUES (:faculty_id, :slot_date, :start_time, :end_time, :is_available)"""


def demo_slots():
    return list(plan_slots(range(1, 62), {}, START))


class PlannerTests(unittest.TestCase):
    def test_61_faculty_workdays_and_randomized_times(self):
        slots = demo_slots()
        self.assertEqual(len(slots), 4880)
        grouped = defaultdict(list)
        for slot in slots:
            self.assertLess(slot["slot_date"].weekday(), 5)
            self.assertGreaterEqual(slot["start_time"], time(10))
            self.assertLessEqual(slot["end_time"], time(17))
            self.assertIn(slot["start_time"].minute, (0, 30))
            start, end = slot["start_time"], slot["end_time"]
            self.assertEqual(end.hour * 60 + end.minute - start.hour * 60 - start.minute, 30)
            self.assertTrue(slot["is_available"])
            grouped[(slot["faculty_id"], slot["slot_date"])].append((start, end))
        for intervals in grouped.values():
            self.assertEqual(len(intervals), 4)
            ordered = sorted(intervals)
            self.assertTrue(all(a[1] <= b[0] for a, b in zip(ordered, ordered[1:])))
        first_day = min(slot["slot_date"] for slot in slots)
        self.assertGreater(len({tuple(sorted(grouped[(i, first_day)])) for i in range(1, 62)}), 1)
        self.assertEqual(slots, demo_slots())
        self.assertNotEqual(slots, list(plan_slots(range(1, 62), {}, START, seed=7)))

    def test_partial_overlap_and_rerun(self):
        monday = date(2026, 12, 14)
        existing = {(1, monday): [(time(10, 15), time(11, 15))]}
        slots = list(plan_slots([1], existing, monday, days=1))
        self.assertEqual(len(slots), 3)
        self.assertEqual(existing[(1, monday)], [(time(10, 15), time(11, 15))])
        for slot in slots:
            self.assertFalse(slot["start_time"] < time(11, 15) and slot["end_time"] > time(10, 15))
            existing[(1, monday)].append((slot["start_time"], slot["end_time"]))
        self.assertEqual(list(plan_slots([1], existing, monday, days=1)), [])


class BatchTests(unittest.TestCase):
    def test_batch_sizes_and_commit_once(self):
        db, statement = Mock(), object()
        slots = demo_slots()
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            bulk_insert_slots(db, statement, slots)
        batches = [call.args[1] for call in db.execute.call_args_list]
        self.assertEqual([len(b) for b in batches], [BATCH_SIZE] * 9 + [380])
        self.assertEqual([row for batch in batches for row in batch], slots)
        self.assertTrue(all(call.args[0] is statement for call in db.execute.call_args_list))
        db.commit.assert_called_once_with()
        db.rollback.assert_not_called()
        self.assertIn("[500/4880] 10.2% staged (not committed)", output.getvalue())
        self.assertIn("[4880/4880] 100.0% staged (not committed)", output.getvalue())
        self.assertLess(output.getvalue().index("Committing transaction"), output.getvalue().index("Slots inserted successfully"))

    def test_rollback_on_execute_failure_or_keyboard_interrupt(self):
        for error in (RuntimeError("insert failed"), KeyboardInterrupt()):
            with self.subTest(error=type(error).__name__):
                db = Mock()
                db.execute.side_effect = [None, error]
                output = io.StringIO()
                with contextlib.redirect_stdout(output), self.assertRaises(type(error)):
                    bulk_insert_slots(db, object(), demo_slots())
                db.rollback.assert_called_once_with()
                db.commit.assert_not_called()
                self.assertEqual(db.execute.call_count, 2)
                self.assertNotIn("Slots inserted successfully", output.getvalue())

    def test_rollback_on_commit_failure(self):
        db = Mock()
        db.commit.side_effect = RuntimeError("commit failed")
        with contextlib.redirect_stdout(io.StringIO()), self.assertRaises(RuntimeError):
            bulk_insert_slots(db, object(), demo_slots()[:5])
        db.rollback.assert_called_once_with()

    def test_zero_slots(self):
        db = Mock()
        with contextlib.redirect_stdout(io.StringIO()):
            bulk_insert_slots(db, object(), [])
        db.execute.assert_not_called()
        db.commit.assert_called_once_with()


class MainTests(unittest.TestCase):
    def run_main(self, apply):
        db = MagicMock()
        faculty_query, slot_query = Mock(), Mock()
        faculty_query.filter.return_value = faculty_query
        faculty_query.order_by.return_value = faculty_query
        faculty_query.with_for_update.return_value = faculty_query
        faculty_query.all.return_value = [SimpleNamespace(id=1)]
        slot_query.filter.return_value = slot_query
        slot_query.with_for_update.return_value = slot_query
        slot_query.all.return_value = []
        db.query.side_effect = [faculty_query, slot_query]
        session = MagicMock()
        session.__enter__.return_value = db
        faculty, availability = MagicMock(), MagicMock()
        availability.__table__ = MagicMock()
        statement = availability.__table__.insert.return_value
        modules = {
            "database": SimpleNamespace(SessionLocal=lambda: session),
            "models": SimpleNamespace(Faculty=faculty, AvailabilitySlot=availability),
        }
        argv = ["seed_slots.py", "--days", "7"] + (["--apply"] if apply else [])
        with patch.dict(sys.modules, modules), patch.object(sys, "argv", argv), contextlib.redirect_stdout(io.StringIO()):
            main()
        return db, faculty_query, slot_query, statement

    def test_preview_never_inserts(self):
        db, faculty_query, slot_query, _ = self.run_main(False)
        db.execute.assert_not_called()
        db.commit.assert_not_called()
        faculty_query.with_for_update.assert_not_called()
        slot_query.with_for_update.assert_not_called()

    def test_apply_uses_core_insert_and_locks(self):
        db, faculty_query, slot_query, statement = self.run_main(True)
        faculty_query.with_for_update.assert_called_once_with()
        slot_query.with_for_update.assert_called_once_with()
        db.execute.assert_called_once()
        self.assertIs(db.execute.call_args.args[0], statement)
        self.assertEqual(len(db.execute.call_args.args[1]), 20)
        db.commit.assert_called_once_with()


class SQLiteTransactionTests(unittest.TestCase):
    """Exercise real commit/rollback with stdlib SQLite, not TiDB."""
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.addCleanup(self.conn.close)
        self.conn.execute("""CREATE TABLE slots (
            faculty_id INTEGER, slot_date TEXT, start_time TEXT, end_time TEXT,
            is_available INTEGER, UNIQUE (faculty_id, slot_date, start_time))""")

        def execute(statement, rows):
            self.conn.executemany(statement, [
                {**row, "slot_date": row["slot_date"].isoformat(),
                 "start_time": row["start_time"].isoformat(), "end_time": row["end_time"].isoformat()}
                for row in rows
            ])
        self.db = Mock()
        self.db.execute.side_effect = execute
        self.db.commit.side_effect = self.conn.commit
        self.db.rollback.side_effect = self.conn.rollback

    def test_inserts_all_4880_rows(self):
        with contextlib.redirect_stdout(io.StringIO()):
            bulk_insert_slots(self.db, INSERT, demo_slots())
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM slots").fetchone()[0], 4880)

    def test_later_batch_failure_rolls_back_prior_batches_and_preserves_existing(self):
        slots = demo_slots()
        self.db.execute(INSERT, [slots[-1]])
        self.conn.commit()
        with contextlib.redirect_stdout(io.StringIO()), self.assertRaises(sqlite3.IntegrityError):
            bulk_insert_slots(self.db, INSERT, slots)
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM slots").fetchone()[0], 1)


@unittest.skipUnless(create_engine is not None, "SQLAlchemy not installed; run with backend dependencies for integration tests")
class SQLAlchemyIntegrationTests(unittest.TestCase):
    """Use actual SQLAlchemy Session.execute with an isolated SQLite database."""
    def setUp(self):
        self.engine = create_engine("sqlite:///:memory:")
        self.addCleanup(self.engine.dispose)
        metadata = MetaData()
        self.table = Table("slots", metadata,
                           Column("faculty_id", Integer, primary_key=True),
                           Column("slot_date", Date, primary_key=True),
                           Column("start_time", Time, primary_key=True),
                           Column("end_time", Time, nullable=False),
                           Column("is_available", Boolean, nullable=False))
        metadata.create_all(self.engine)

    def count(self):
        with self.engine.connect() as conn:
            return conn.scalar(select(func.count()).select_from(self.table))

    def test_bulk_success_and_atomic_rollback(self):
        slots = demo_slots()
        with Session(self.engine) as db, contextlib.redirect_stdout(io.StringIO()):
            bulk_insert_slots(db, self.table.insert(), slots[:1000])
            self.assertEqual(self.count(), 1000)
            # New first batch succeeds; later duplicate causes rollback.
            with self.assertRaises(IntegrityError):
                bulk_insert_slots(db, self.table.insert(), slots[1000:1500] + [slots[0]])
            self.assertEqual(self.count(), 1000)


if __name__ == "__main__":
    unittest.main()
