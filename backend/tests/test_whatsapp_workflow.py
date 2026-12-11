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

    def test_conversational_flow_and_explicit_final_confirmation(self):
        from whatsapp_protocol import button_id, utcnow
        m = self.m
        def sent_reply(text, typ="text"):
            now = utcnow()
            appt_id, reply = self.agent.handle_message(self.db, SimpleNamespace(recipient=self.cfg.recipient,
                payload={"type":typ,"text":text,"context":"","timestamp":now.isoformat()}))
            self.db.flush()
            revision = self.db.get(m.WhatsAppWorkflow, appt_id).revision if appt_id else None
            self.db.add(m.WhatsAppOutbox(dedupe_key=f"test:{now.isoformat()}", recipient=self.cfg.recipient,
                appointment_id=appt_id, kind="reply", state="sent", due_at=now, claimed_at=now,
                payload={"context_bound":bool(appt_id),"context_revision":revision,"conversation":reply.pop("_conversation",None)}))
            self.db.commit()
            return reply
        sent_reply(button_id(self.id,"propose",1),"interactive")
        options = sent_reply("Tomorrow afternoon")
        wf = self.db.get(m.WhatsAppWorkflow,self.id)
        self.assertEqual(wf.options,[2])
        select = options["interactive"]["action"]["buttons"][0]["reply"]["id"]
        self.assertIn(":select:",select)
        sent_reply("Let's go with 3.")
        self.assertIsNone(wf.proposed_slot_id)
        answer = sent_reply("yes")
        choice = answer["interactive"]["action"]["buttons"][0]["reply"]["id"]
        self.assertIn(":choose:",choice)
        self.assertIsNone(wf.proposed_slot_id)
        sent_reply(choice,"interactive")
        self.assertEqual(wf.proposed_slot_id,2)
        self.assertEqual(self.appt.status,"pending")

    def test_unscoped_accept_needs_confirmation(self):
        from whatsapp_protocol import button_id, utcnow
        m = self.m
        now = utcnow()-timedelta(seconds=2)
        self.db.add(m.WhatsAppOutbox(dedupe_key="test:details",recipient=self.cfg.recipient,
            appointment_id=self.id,kind="reply",state="sent",due_at=now,claimed_at=now,
            payload={"context_bound":True,"context_revision":1,"conversation":{"stage":"details"}}))
        self.db.commit()
        _, reply = self.agent.handle_message(self.db, SimpleNamespace(recipient=self.cfg.recipient,
            payload={"type":"text","text":"accept","context":"","timestamp":utcnow().isoformat()}))
        self.assertEqual(self.appt.status,"pending")
        self.assertIn(":accept:",reply["interactive"]["action"]["buttons"][0]["reply"]["id"])

    def test_email_approval_is_atomic_and_worker_uses_test_recipient(self):
        from email_protocol import config as email_config, utcnow
        import email_worker
        m = self.m
        with patch.dict(os.environ, {
            "EMAIL_DELIVERY_MODE":"test", "EMAIL_SMTP_HOST":"smtp.gmail.com",
            "EMAIL_SMTP_USERNAME":"sender@gmail.com", "EMAIL_SMTP_PASSWORD":"fake",
            "EMAIL_TEST_RECIPIENT":"test@gmail.com"
        }):
            self.w.faculty_decision(self.db,self.w.get_locked(self.db,self.id),"confirmed")
            self.db.flush()
            self.assertEqual(self.db.query(m.EmailOutbox).count(),4)
            self.db.rollback()
            self.assertEqual(self.db.query(m.EmailOutbox).count(),0)
            self.assertEqual(self.db.get(m.Appointment,self.id).status,"pending")
            # WhatsApp approval uses the very same transaction boundary.
            from whatsapp_protocol import button_id
            self.message(button_id(self.id,"accept",1),"interactive")
            self.db.commit()
            self.assertEqual(self.db.get(m.Appointment,self.id).status,"confirmed")
            self.assertEqual(self.db.query(m.EmailOutbox).count(),4)
            self.assertEqual(self.db.query(m.WhatsAppOutbox).filter_by(kind="reminder").count(),1)
            self.message(button_id(self.id,"accept",1),"interactive")
            self.db.commit()
            self.assertEqual(self.db.query(m.EmailOutbox).count(),4)
            sent = []
            def transport(cfg,msg,recipient):
                sent.append((str(msg["Subject"]),recipient))
                return "sent",None
            for _ in range(2):
                self.assertTrue(email_worker.process_outbox(self.db,email_config(),transport))
            self.assertEqual(len(sent),2)
            self.assertEqual({recipient for _,recipient in sent},{"test@gmail.com"})
            self.assertEqual(self.db.query(m.EmailOutbox).filter_by(state="sent").count(),2)
            self.w.cancel(self.db,self.w.get_locked(self.db,self.id))
            self.db.commit()
            for row in self.db.query(m.EmailOutbox).filter_by(kind="reminder").all():
                self.assertEqual(email_worker.prepare(self.db,row,email_config(),utcnow())[2],"appointment_changed")

    def test_email_only_after_student_accepts_faculty_proposal(self):
        from whatsapp_protocol import button_id
        m = self.m
        with patch.dict(os.environ,{"EMAIL_DELIVERY_MODE":"test"}):
            self.message(f"FC-{self.id} tomorrow after 2 PM")
            self.db.commit()
            wf = self.db.get(m.WhatsAppWorkflow,self.id)
            self.message(button_id(self.id,"choose",wf.revision,2),"interactive")
            self.db.commit()
            self.assertEqual(self.db.query(m.EmailOutbox).count(),0)
            self.w.student_decision(self.db,self.w.get_locked(self.db,self.id,student_id=1),wf.revision,True)
            self.db.commit()
            rows=self.db.query(m.EmailOutbox).all()
            self.assertEqual(len(rows),4)
            self.assertEqual({row.slot_id for row in rows},{2})

    def test_email_works_independently_of_whatsapp(self):
        m=self.m
        with patch.dict(os.environ,{"EMAIL_DELIVERY_MODE":"test","WHATSAPP_DEVELOPMENT_MODE":"false"}):
            self.w.faculty_decision(self.db,self.w.get_locked(self.db,self.id),"confirmed")
            self.db.commit()
            self.assertEqual(self.db.query(m.EmailOutbox).count(),4)
