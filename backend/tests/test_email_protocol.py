import os
import sys
import smtplib
import unittest
from datetime import date, time, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from email_protocol import (config, Config, notification_specs, recipient_for, build_message,
                            send_message, prepare_email, slot_start_utc, valid_address, queue_delivery_mode)

NOW=datetime(2026,12,11,8,0)
SLOT=NS(id=9,slot_date=date(2026,12,11),start_time=time(15),end_time=time(15,30))
STUDENT=NS(id=1,name="Sample <Student>",email="student@university.example",is_active=True)
FACULTY=NS(id=2,name="Dr. Faculty",email="faculty@university.example",is_active=True)
APPT=NS(id=7,slot_id=9,student_id=1,faculty_id=2,status="confirmed",student=STUDENT,faculty=FACULTY,slot=SLOT)
ENV={"EMAIL_DELIVERY_MODE":"test","EMAIL_SMTP_HOST":"smtp.gmail.com","EMAIL_SMTP_USERNAME":"sender@gmail.com",
     "EMAIL_SMTP_PASSWORD":"test-password","EMAIL_TEST_RECIPIENT":"tester@gmail.com"}

class EmailTests(unittest.TestCase):
    def setUp(self):
        self.env=patch.dict(os.environ,ENV,clear=True)
        self.env.start()
        self.addCleanup(self.env.stop)
        self.cfg=config()

    def jobs(self):
        return notification_specs(APPT,SLOT,"test",NOW)

    def test_config_disabled_or_missing_credentials(self):
        with patch.dict(os.environ,{"EMAIL_DELIVERY_MODE":"disabled"}):
            self.assertIsNone(config())
        with patch.dict(os.environ,{"EMAIL_SMTP_PASSWORD":""}):
            with self.assertRaisesRegex(ValueError,"EMAIL_SMTP_PASSWORD"):
                config()
        with patch.dict(os.environ,{"EMAIL_SMTP_SECURITY":"plain"}):
            with self.assertRaisesRegex(ValueError,"ssl or starttls"):
                config()
        self.assertNotIn("test-password",repr(self.cfg))
        self.assertFalse(valid_address("test@gmail.com\nBcc: other@gmail.com"))

    def test_live_delivery_blocked_with_shared_whatsapp(self):
        with patch.dict(os.environ,{"EMAIL_DELIVERY_MODE":"live","WHATSAPP_DEVELOPMENT_MODE":"true"}):
            self.assertEqual(queue_delivery_mode(),"disabled")
            with self.assertRaisesRegex(ValueError,"shared WhatsApp"):
                config()

    def test_four_jobs_and_ist_utc(self):
        jobs=self.jobs()
        self.assertEqual(len(jobs),4)
        self.assertEqual(len({j["dedupe_key"] for j in jobs}),4)
        self.assertEqual({(j["recipient_role"],j["recipient_id"]) for j in jobs},{("student",1),("faculty",2)})
        self.assertEqual(slot_start_utc(SLOT),datetime(2026,12,11,9,30))
        self.assertEqual({j["due_at"] for j in jobs if j["kind"]=="reminder"},{datetime(2026,12,11,9,20)})
        self.assertEqual({j["due_at"] for j in jobs if j["kind"]=="confirmation"},{NOW})
        self.assertEqual(notification_specs(APPT,SLOT,"disabled",NOW),[])
        self.assertEqual(notification_specs(NS(**{**vars(APPT),"status":"pending"}),SLOT,"test",NOW),[])
        self.assertEqual(notification_specs(APPT,SLOT,"test",slot_start_utc(SLOT)),[])
        close=slot_start_utc(SLOT)-timedelta(minutes=3)
        self.assertEqual({j["due_at"] for j in notification_specs(APPT,SLOT,"test",close)},{close})

    def test_recipient_isolation_and_html(self):
        for spec in self.jobs():
            row=NS(**spec)
            msg,recipient,reason=prepare_email(row,self.cfg,NOW,APPT)
            self.assertIsNone(reason)
            self.assertEqual(recipient,"tester@gmail.com")
            self.assertEqual(str(msg["To"]),recipient)
            self.assertIsNone(msg["Cc"])
            self.assertIsNone(msg["Bcc"])
            plain=msg.get_body(preferencelist=("plain",)).get_content()
            html=msg.get_body(preferencelist=("html",)).get_content()
            self.assertIn("3:00 PM",plain)
            self.assertIn("IST",plain)
            self.assertIn("FC-7",plain)
            self.assertIn("intended role: "+row.recipient_role,plain)
            self.assertIn("&lt;Student&gt;",html)
            self.assertNotIn("student@university.example",str(msg))
            self.assertTrue(str(msg["Subject"]).startswith("[TEST]"))
        with patch.dict(os.environ,{"EMAIL_DELIVERY_MODE":"live"}):
            self.assertIsNone(recipient_for(config(),"student",STUDENT))
            real=NS(id=1,is_active=True,email="realstudent@gmail.com")
            self.assertEqual(recipient_for(config(),"student",real),"realstudent@gmail.com")

    def test_stale_cancelled_or_past_job_is_skipped(self):
        row=NS(**self.jobs()[0])
        for changes in ({"status":"cancelled"},{"status":"pending"},{"slot_id":10},{"student":NS(id=5,is_active=True,email="other@gmail.com")}):
            appt=NS(**{**vars(APPT),**changes})
            self.assertIsNone(prepare_email(row,self.cfg,NOW,appt)[0])
        self.assertIsNone(prepare_email(row,self.cfg,slot_start_utc(SLOT),APPT)[0])
        with patch.dict(os.environ,{"EMAIL_DELIVERY_MODE":"live"}):
            self.assertEqual(prepare_email(row,config(),NOW,APPT)[2],"delivery_mode_changed")

    def test_smtp_tls_and_exactly_one_envelope(self):
        row=NS(**self.jobs()[0])
        msg,recipient,_=prepare_email(row,self.cfg,NOW,APPT)
        smtp=Mock()
        smtp.send_message.return_value={}
        factory=Mock(return_value=smtp)
        self.assertEqual(send_message(self.cfg,msg,recipient,factory),("sent",None))
        smtp.starttls.assert_called_once()
        smtp.login.assert_called_once_with("sender@gmail.com","test-password")
        smtp.send_message.assert_called_once_with(msg,from_addr="sender@gmail.com",to_addrs=[recipient])
        with patch.dict(os.environ,{"EMAIL_SMTP_SECURITY":"ssl"}):
            smtp.reset_mock()
            self.assertEqual(send_message(config(),msg,recipient,factory),("sent",None))
            smtp.starttls.assert_not_called()
            self.assertEqual(factory.call_args.args[1],465)

    def test_delivery_failures_never_disclose_provider_body(self):
        row=NS(**self.jobs()[0])
        msg,recipient,_=prepare_email(row,self.cfg,NOW,APPT)
        smtp=Mock()
        factory=Mock(return_value=smtp)
        for exc,expected in ((smtplib.SMTPDataError(451,b"secret body"),("retry","smtp_451")),
            (smtplib.SMTPDataError(550,b"secret body"),("failed","smtp_550")),
            (TimeoutError("secret body"),("uncertain","smtp_outcome_unknown"))):
            smtp.send_message.side_effect=exc
            self.assertEqual(send_message(self.cfg,msg,recipient,factory),expected)
        smtp.login.side_effect=smtplib.SMTPAuthenticationError(535,b"secret password")
        self.assertEqual(send_message(self.cfg,msg,recipient,factory),("failed","smtp_authentication_failed"))
        factory.side_effect=TimeoutError("secret")
        self.assertEqual(send_message(self.cfg,msg,recipient,factory),("retry","smtp_connection_failed"))

    def test_brevo_config_without_smtp_credentials(self):
        with patch.dict(os.environ,{
            "EMAIL_DELIVERY_MODE":"test","EMAIL_TRANSPORT":"brevo",
            "EMAIL_BREVO_API_KEY":"fake-api-key","EMAIL_FROM_ADDRESS":"sender@gmail.com",
            "EMAIL_TEST_RECIPIENT":"tester@gmail.com","EMAIL_SMTP_PORT":"invalid"
        },clear=True):
            cfg=config()
            self.assertEqual(cfg.transport,"brevo")
            self.assertEqual(cfg.username,"")
            self.assertEqual(cfg.password,"")
            self.assertNotIn("fake-api-key",repr(cfg))
            with patch.dict(os.environ,{"EMAIL_BREVO_API_KEY":""}):
                with self.assertRaisesRegex(ValueError,"EMAIL_BREVO_API_KEY"):
                    config()

    def test_brevo_https_payload_and_outcomes(self):
        import httpx,json
        with patch.dict(os.environ,{"EMAIL_TRANSPORT":"brevo","EMAIL_BREVO_API_KEY":"fake-secret-key",
                                   "EMAIL_FROM_ADDRESS":"sender@gmail.com"}):
            cfg=config()
        row=NS(**self.jobs()[0])
        msg,recipient,_=prepare_email(row,cfg,NOW,APPT)
        calls=[]
        def handle(request):
            calls.append(request)
            self.assertEqual(str(request.url),"https://api.brevo.com/v3/smtp/email")
            self.assertEqual(request.headers["api-key"],"fake-secret-key")
            body=json.loads(request.content)
            self.assertEqual(body["sender"]["email"],"sender@gmail.com")
            self.assertEqual(body["to"],[{"email":"tester@gmail.com"}])
            self.assertTrue(body["subject"].startswith("[TEST]"))
            self.assertIn("3:00 PM",body["textContent"])
            self.assertIn("&lt;Student&gt;",body["htmlContent"])
            self.assertNotIn("fake-secret-key",str(body))
            return httpx.Response(201,json={"messageId":"fake-message-id"})
        smtp=Mock()
        with httpx.Client(transport=httpx.MockTransport(handle)) as client:
            self.assertEqual(send_message(cfg,msg,recipient,smtp,http_client=client),("sent",None))
            self.assertEqual(send_message(cfg,msg,"other@gmail.com",smtp,http_client=client),("failed","recipient_mismatch"))
        self.assertEqual(len(calls),1)
        smtp.assert_not_called()
        for code,data,expected in [
            (401,{"message":"secret"},("failed","brevo_authentication_or_permission_failed")),
            (403,{"message":"secret"},("failed","brevo_authentication_or_permission_failed")),
            (400,{"message":"secret"},("failed","brevo_http_400")),
            (429,{"message":"secret"},("retry","brevo_rate_limited")),
            (503,{"message":"secret"},("uncertain","brevo_http_503")),
            (201,{},("uncertain","brevo_missing_message_id")),
        ]:
            with httpx.Client(transport=httpx.MockTransport(lambda _:httpx.Response(code,json=data))) as client:
                self.assertEqual(send_message(cfg,msg,recipient,http_client=client),expected)
        for error,expected in [(httpx.ConnectTimeout("private"),("retry","brevo_connection_failed")),
                               (httpx.ReadTimeout("private"),("uncertain","brevo_outcome_unknown"))]:
            client=Mock()
            client.post.side_effect=error
            self.assertEqual(send_message(cfg,msg,recipient,http_client=client),expected)

    def test_selective_requeue_only_definite_pre_send_errors(self):
        from email_protocol import can_retry_failed_smtp
        for kind in ("smtp_connection_failed","smtp_authentication_failed","smtp_tls_failed"):
            row=NS(**self.jobs()[0],state="failed",error_code=kind)
            self.assertTrue(can_retry_failed_smtp(row,self.cfg,NOW,APPT))
            for state in ("sent","uncertain","queued"):
                row.state=state
                self.assertFalse(can_retry_failed_smtp(row,self.cfg,NOW,APPT))
        row=NS(**self.jobs()[0],state="failed",error_code="smtp_outcome_unknown")
        self.assertFalse(can_retry_failed_smtp(row,self.cfg,NOW,APPT))
        row.error_code="smtp_connection_failed"
        self.assertFalse(can_retry_failed_smtp(row,self.cfg,NOW,NS(**{**vars(APPT),"status":"cancelled"})))
