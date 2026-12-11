"""Integration tests use an in-memory SQLite database, NEVER database.py."""
import importlib.util
import os
import sys
import types
import unittest
from datetime import time, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
HAS_SQL = importlib.util.find_spec("sqlalchemy") is not None

@unittest.skipUnless(HAS_SQL, "SQLAlchemy unavailable; run in backend venv")
class WorkflowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from sqlalchemy import create_engine
        from sqlalchemy.orm import declarative_base, Session
        from sqlalchemy.ext.compiler import compiles
        from sqlalchemy.dialects.mysql import TINYINT
        @compiles(TINYINT, "sqlite")
        def compile_tinyint(_type, _compiler, **kwargs):
            return "INTEGER"
        # Inject an isolated database module before importing ORM models.
        cls.db_patch = patch.dict(sys.modules, {"database": types.ModuleType("database")})
        cls.db_patch.start()
        sys.modules["database"].Base = declarative_base()
        import models
        import appointment_workflow
        import whatsapp_agent
        import whatsapp_worker
        cls.m, cls.w, cls.agent, cls.worker = models, appointment_workflow, whatsapp_agent, whatsapp_worker
        cls.base = sys.modules["database"].Base
        cls.Session = Session
        cls.engine = create_engine("sqlite:///:memory:")
        cls.addClassCleanup(cls.engine.dispose)
        cls.addClassCleanup(cls.db_patch.stop)

    def setUp(self):
        from whatsapp_protocol import localnow, config
        self.env = patch.dict(os.environ, {
            "WHATSAPP_DEVELOPMENT_MODE":"true", "WHATSAPP_TEST_RECIPIENT":"+919999999999",
            "WHATSAPP_PHONE_NUMBER_ID":"123", "WHATSAPP_ACCESS_TOKEN":"fake",
            "WHATSAPP_APP_SECRET":"fake", "WHATSAPP_VERIFY_TOKEN":"fake",
        }, clear=True)
        self.env.start()
        self.addCleanup(self.env.stop)
        self.cfg = config()
        self.base.metadata.create_all(self.engine)
        self.db = self.Session(self.engine, autoflush=False)
        self.addCleanup(self.base.metadata.drop_all, self.engine)
        self.addCleanup(self.db.close)
        m = self.m
        self.db.add_all([m.Student(id=1,name="Test Student",email="student@example.test",roll_no="T1",password_hash="fake"),
                         m.Student(id=2,name="Other",email="other@example.test",roll_no="T2",password_hash="fake"),
                         m.Faculty(id=1,name="Test Faculty",email="faculty@example.test",password_hash="fake"),
                         m.Faculty(id=2,name="Other Faculty",email="faculty2@example.test",password_hash="fake")])
        day = localnow().date() + timedelta(days=1)
        self.db.add_all([m.AvailabilitySlot(id=1,faculty_id=1,slot_date=day,start_time=time(10),end_time=time(10,30)),
                         m.AvailabilitySlot(id=2,faculty_id=1,slot_date=day,start_time=time(15),end_time=time(15,30)),
                         m.AvailabilitySlot(id=3,faculty_id=2,slot_date=day,start_time=time(15),end_time=time(15,30))])
        self.db.commit()
        self.appt = m.Appointment(student_id=1,faculty_id=1,slot_id=1,topic="Test",status="pending")
        self.w.lock_faculty(self.db,1)
        self.w.check_slot(self.db,self.appt,1)
        self.db.add(self.appt); self.db.flush()
        self.w.register_request(self.db,self.appt); self.db.commit()
        self.id = self.appt.id

    def message(self, text, typ="text", recipient=None):
        return self.agent.handle_message(self.db, SimpleNamespace(recipient=recipient or self.cfg.recipient,
                    payload={"type":typ,"text":text,"context":""}))

    def test_request_atomic_and_confirmation_creates_one_reminder(self):
        from whatsapp_protocol import button_id
        m = self.m
        self.assertEqual(self.db.query(m.WhatsAppOutbox).filter_by(kind="request").count(),1)
        self.message(button_id(self.id,"accept",1),"interactive")
        self.db.commit()
        self.assertEqual(self.db.get(m.Appointment,self.id).status,"confirmed")
        self.message(button_id(self.id,"accept",1),"interactive")
        self.db.commit()
        self.assertEqual(self.db.query(m.WhatsAppOutbox).filter_by(kind="reminder").count(),1)

    def test_proposal_requires_human_choice_and_student_consent(self):
        from whatsapp_protocol import button_id
        from fastapi import HTTPException
        m = self.m
        self.message(f"FC-{self.id} tomorrow after 2 PM"); self.db.commit()
        wf = self.db.get(m.WhatsAppWorkflow,self.id)
        self.assertEqual(wf.options,[2])
        self.message(button_id(self.id,"choose",wf.revision,2),"interactive"); self.db.commit()
        self.assertEqual(self.appt.status,"pending")
        self.assertEqual(self.appt.slot_id,1)
        self.assertEqual(wf.proposed_slot_id,2)
        with self.assertRaises(HTTPException):
            self.w.get_locked(self.db,self.id,student_id=2)
        self.w.student_decision(self.db,self.w.get_locked(self.db,self.id,student_id=1),wf.revision,True)
        self.db.commit()
        self.assertEqual(self.appt.status,"confirmed")
        self.assertEqual(self.appt.slot_id,2)

    def test_stale_buttons_and_wrong_recipient_do_not_mutate(self):
        from whatsapp_protocol import button_id
        m = self.m
        self.message(button_id(self.id,"accept",1),"interactive","919888888888"); self.db.commit()
        self.message(f"FC-{self.id} tomorrow after 2 PM"); self.db.commit()
        self.message(button_id(self.id,"accept",1),"interactive"); self.db.commit()
        self.assertEqual(self.appt.status,"pending")
        self.assertEqual(self.db.query(m.WhatsAppOutbox).filter_by(kind="reminder").count(),0)

    def test_generic_template_not_approval_context_and_cancelled_reminder_skipped(self):
        from whatsapp_protocol import utcnow
        m = self.m
        row = self.db.query(m.WhatsAppOutbox).filter_by(kind="request").one()
        payload, state, reason, bound = self.worker.prepare(self.db,row,self.cfg,utcnow())
        self.assertEqual(payload["template"]["name"],"hello_world")
        self.assertFalse(bound)
        self.w.faculty_decision(self.db,self.w.get_locked(self.db,self.id),"confirmed"); self.db.commit()
        reminder = self.db.query(m.WhatsAppOutbox).filter_by(kind="reminder").one()
        self.w.cancel(self.db,self.w.get_locked(self.db,self.id)); self.db.commit()
        self.assertEqual(self.worker.prepare(self.db,reminder,self.cfg,utcnow())[1],"skipped")
