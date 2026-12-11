import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from booking_context import resolve_booking_target, validated_directory_person, unavailable_directory_answer

def faculty(id=1, name="Dr. Kavita Rao", active=True, department="Placement"):
    return SimpleNamespace(id=id,name=name,is_active=active,department=department)

PERSON = {"name":"Dr. Kavita Rao","role":"tpo","office":"Administrative Block, Room 112","ambiguous":False}
TEXT = "Dr. Kavita Rao is listed as the Training and Placement Officer. Their listed office is Administrative Block, Room 112."
def turn(intent="faculty_info", content=TEXT, **metadata):
    return SimpleNamespace(role="assistant",content=content,message_metadata={"intent":intent,**metadata})

class BookingContextTests(unittest.TestCase):
    def test_exact_reported_followup_and_legacy_chat(self):
        row=faculty(name="Kavita Rao")
        for last in (turn(directory_person=PERSON),turn()):
            target, person = resolve_booking_target("I want to book a slot with her",[row],[last])
            self.assertIs(target,row)
            self.assertEqual(person["name"],PERSON["name"])

    def test_no_active_account_no_substitution(self):
        other = faculty(2,"Dr. Kavita Shah")
        for rows in ([other], [faculty(active=False),other], [faculty(),faculty(3,"Kavita Rao")]):
            target, person = resolve_booking_target("I want to book a slot with her",rows,[turn(directory_person=PERSON)])
            self.assertIsNone(target)
            self.assertIn("Dr. Kavita Rao",unavailable_directory_answer(person))
            self.assertIn("Room 112",unavailable_directory_answer(person))

    def test_direct_role_and_explicit_name_override(self):
        row,other=faculty(),faculty(2,"Dr. Other Rao")
        self.assertIs(resolve_booking_target("Book a slot with the TPO",[row,other],[],PERSON)[0],row)
        self.assertIs(resolve_booking_target("Book Dr. Other Rao",[row,other],[turn(directory_person=PERSON)])[0],other)
        self.assertIsNone(resolve_booking_target("Book Dr. Unknown instead of her",[row,other],[turn(directory_person=PERSON)])[0])

    def test_no_stale_context_or_ambiguous_candidate(self):
        row=faculty()
        self.assertEqual(resolve_booking_target("Book with her",[row],[turn(directory_person=PERSON),turn("conversation","Hello")]),(None,None))
        ambiguous={**PERSON,"ambiguous":True}
        self.assertIsNone(resolve_booking_target("Book with her",[row],[turn(directory_person=ambiguous)])[0])
        self.assertEqual(resolve_booking_target("Book a slot with her",[row],[turn(directory_person=PERSON),SimpleNamespace(role="user")]),(None,None))

    def test_prior_booking_and_multiple_recommendations(self):
        row=faculty()
        prior=turn("booking","Times",faculty_booking={"id":1})
        self.assertIs(resolve_booking_target("first slot",[row],[prior])[0],row)
        prior=turn("faculty_recommendation","Two people",faculty_recommendations=[{"id":1},{"id":2}])
        self.assertIsNone(resolve_booking_target("book with her",[row,faculty(2,"Dr. Other Rao")],[prior])[0])

    def test_malformed_identity_and_private_fields(self):
        self.assertIsNone(validated_directory_person({"name":"Dr. Rao","role":[]}))
        self.assertIsNone(validated_directory_person({"name":"person@example.com","role":"tpo"}))
        self.assertNotIn("office",validated_directory_person({**PERSON,"office":"private@example.com"}))
        self.assertNotIn("email",validated_directory_person({**PERSON,"email":"private@example.com"}))
