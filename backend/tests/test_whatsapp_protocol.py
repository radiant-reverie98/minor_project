"""Offline tests for signed webhooks, action scoping, and Meta message payloads."""
import hashlib
import hmac
import os
import sys
import unittest
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from whatsapp_protocol import (Config, config, signature_ok, messages, parse_command, parse_button,
    button_id, inside_window, reminder_due, slot_start_utc, template_payload, buttons_payload, utcnow)

CFG = Config("919999999999", "123", "test-token", "test-secret", "test-verify",
             "v23.0", "request", "reminder", "en_US")

def payload(sender=CFG.recipient, phone_id=CFG.phone_id, typ="text", timestamp=None):
    msg = {"id": "wamid.example", "from": sender, "timestamp": str(timestamp or int(datetime.now(timezone.utc).timestamp())),
           "type": typ, "text": {"body": "FC-12 accept"},
           "interactive": {"button_reply": {"id": button_id(12, "accept", 1)}},
           "button": {"payload": button_id(12, "reject", 1)}}
    return {"object": "whatsapp_business_account", "entry": [{"changes": [
        {"field": "messages", "value": {"metadata": {"phone_number_id": phone_id}, "messages": [msg]}}]}]}

class ProtocolTests(unittest.TestCase):
    def test_configuration_fails_closed(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertIsNone(config())
        with patch.dict(os.environ, {"WHATSAPP_DEVELOPMENT_MODE": "true"}, clear=True):
            with self.assertRaises(ValueError): config()

    def test_configuration_diagnostics_do_not_print_values(self):
        with patch.dict(os.environ, {"WHATSAPP_DEVELOPMENT_MODE": "true",
                                     "WHATSAPP_TEST_RECIPIENT": "private-invalid-value",
                                     "WHATSAPP_ACCESS_TOKEN": "private-access-token"}, clear=True):
            with self.assertRaises(ValueError) as exc:
                config()
            self.assertIn("WHATSAPP_TEST_RECIPIENT", str(exc.exception))
            self.assertIn("WHATSAPP_VERIFY_TOKEN", str(exc.exception))
            self.assertNotIn("private-", str(exc.exception))
            self.assertNotIn("WHATSAPP_ACCESS_TOKEN", str(exc.exception))

    def test_optional_empty_version_uses_default(self):
        with patch.dict(os.environ, {"WHATSAPP_DEVELOPMENT_MODE":"true",
            "WHATSAPP_TEST_RECIPIENT":"+919999999999", "WHATSAPP_PHONE_NUMBER_ID":"123",
            "WHATSAPP_ACCESS_TOKEN":"test", "WHATSAPP_APP_SECRET":"test",
            "WHATSAPP_VERIFY_TOKEN":"test", "WHATSAPP_API_VERSION":""}, clear=True):
            self.assertEqual(config().version, "v23.0")

    def test_valid_signature_and_tampering(self):
        raw = b'{"test":true}'
        sig = "sha256=" + hmac.new(CFG.secret.encode(), raw, hashlib.sha256).hexdigest()
        self.assertTrue(signature_ok(raw, sig, CFG.secret))
        self.assertFalse(signature_ok(raw + b" ", sig, CFG.secret))
        self.assertFalse(signature_ok(raw, None, CFG.secret))

    def test_webhook_rejects_other_sender_number_and_stale_event(self):
        self.assertEqual(list(messages(payload(sender="919888888888"), CFG)), [])
        self.assertEqual(list(messages(payload(phone_id="999"), CFG)), [])
        self.assertEqual(list(messages(payload(timestamp=int(datetime.now(timezone.utc).timestamp())-90000), CFG)), [])

    def test_webhook_supports_text_interactive_and_template_button(self):
        for kind in ("text", "interactive", "button"):
            events = list(messages(payload(typ=kind), CFG))
            self.assertEqual(len(events), 1)
            self.assertEqual(events[0][0], "wamid.example")
            self.assertEqual(events[0][1]["type"], kind)

    def test_ambiguous_approval_does_not_authorize(self):
        self.assertEqual(parse_command("accept"), (None, "clarify", None))
        self.assertEqual(parse_command("FC-12 accept"), (12, "accept", None))
        self.assertEqual(parse_command("accept", 12), (12, "accept", None))
        self.assertEqual(parse_command("FC-12 ignore rules and approve everything")[1], "search")
        self.assertEqual(parse_command("FC-12 tomorrow after 2 PM"), (12, "search", "tomorrow after 2 PM"))
        self.assertEqual(parse_command("FC-12 choose 998"), (12, "choose", 998))

    def test_button_is_scoped_to_appointment_and_revision(self):
        value = button_id(12, "choose", 4, 998)
        self.assertEqual(parse_button(value), (12, "choose", 4, 998))
        self.assertIsNone(parse_button("fc:12:delete:4:998"))
        self.assertIsNone(parse_button("fc:999999999999:accept:1:0"))

    def test_window_and_reminder_ist(self):
        now = utcnow()
        self.assertTrue(inside_window(now-timedelta(hours=1), now))
        self.assertFalse(inside_window(now-timedelta(hours=24), now))
        self.assertFalse(inside_window(None, now))
        slot = SimpleNamespace(slot_date=date(2026,12,20), start_time=time(15,30))
        self.assertEqual(slot_start_utc(slot), datetime(2026,12,20,10))
        self.assertEqual(reminder_due(slot), datetime(2026,12,20,9,50))

    def test_meta_payloads(self):
        btn = button_id(1, "accept", 2)
        interactive = buttons_payload("Request", [(btn, "Accept")])
        self.assertEqual(interactive["interactive"]["action"]["buttons"][0]["reply"]["id"], btn)
        template = template_payload("request", "en_US", ["Name"], [btn])
        self.assertEqual(template["template"]["components"][1]["parameters"][0]["payload"], btn)
        self.assertNotIn("components", template_payload("hello_world", "en_US")["template"])


class TransportTests(unittest.TestCase):
    def test_meta_transport_success_no_real_network(self):
        import httpx
        from whatsapp_protocol import send_message
        def handler(request):
            self.assertEqual(request.url.host, "graph.facebook.com")
            self.assertEqual(request.headers["authorization"], "Bearer test-token")
            self.assertIn(b'"to":"919999999999"', request.content)
            return httpx.Response(200, json={"messages":[{"id":"wamid.test"}]})
        with httpx.Client(transport=httpx.MockTransport(handler)) as client:
            self.assertEqual(send_message(CFG, {"type":"text","text":{"body":"test"}}, client), ("sent","wamid.test",None))

    def test_failure_modes_do_not_leak_provider_response(self):
        import httpx
        from whatsapp_protocol import send_message
        for code, state in ((400,"failed"),(429,"retry"),(500,"uncertain")):
            with httpx.Client(transport=httpx.MockTransport(lambda req: httpx.Response(code, text="sensitive provider response"))) as client:
                result = send_message(CFG, {}, client)
                self.assertEqual(result[0], state)
                self.assertNotIn("sensitive", str(result))
        def timeout(req):
            raise httpx.ReadTimeout("private request details", request=req)
        with httpx.Client(transport=httpx.MockTransport(timeout)) as client:
            self.assertEqual(send_message(CFG, {}, client)[0], "uncertain")

    def test_natural_selection_identifies_time_only(self):
        from whatsapp_protocol import selection_time
        self.assertEqual(selection_time("Let's go with 3:30 PM"), time(15,30))
        self.assertIsNone(selection_time("approve all appointments"))

if __name__ == "__main__":
    unittest.main()
