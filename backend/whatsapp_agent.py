"""Faculty-only negotiation. AI may suggest a search window, never an action."""
from datetime import date, datetime, timedelta
import os
import re
import httpx
from fastapi import HTTPException
from models import Appointment, AvailabilitySlot, WhatsAppWorkflow, WhatsAppOutbox
from appointment_workflow import ACTIVE, get_locked, workflow, faculty_decision, propose, enqueue
from agent_planning import scheduling_window, filter_slots
from whatsapp_protocol import (button_id, parse_button, parse_command, buttons_payload,
                               text_payload, localnow, slot_start_utc, utcnow, selection_time)

def short(value, limit=100):
    return re.sub(r"\s+", " ", str(value or "")).strip()[:limit]

def slot_label(slot):
    return f"{slot.slot_date:%d %b %Y} {slot.start_time:%H:%M}–{slot.end_time:%H:%M} IST"

def summary(appt):
    return f"FC-{appt.id} | {short(appt.faculty.name)}\nStudent: {short(appt.student.name)}\nTopic: {short(appt.topic, 140)}\n{slot_label(appt.slot)}"

def request_payload(appt, wf):
    return buttons_payload("New appointment request\n" + summary(appt) + "\nOnly your explicit decision can approve this request.",
        [(button_id(appt.id, a, wf.revision), title) for a, title in
         (("accept", "Accept"), ("propose", "Propose new time"), ("reject", "Decline"))])

def resolve_window(question, today):
    # Fast deterministic path for existing scheduling vocabulary. The model
    # can only return a date and time window, not a slot or decision.
    q = re.sub(r"\bday after tomorrow\b", (today + timedelta(days=2)).isoformat(), question, flags=re.I)
    day, start, end, err = scheduling_window(q, today)
    if day and not err:
        # Use the AI for natural time expressions; if unavailable use the
        # known date/time vocabulary (or ask for a clearer time).
        if start or end or not re.search(r"\b(?:around|about|at|after|before|between|later|earlier)\b|\d{1,2}\s*(?:am|pm)|\d{1,2}:\d{2}", q, re.I):
            return q
    try:
        base = os.getenv("AI_SERVICE_URL", "http://127.0.0.1:8001/chat").rstrip("/")
        url = base.removesuffix("/chat") + "/appointment-window"
        token = os.getenv("AI_SERVICE_TOKEN", "")
        with httpx.Client(timeout=12) as client:
            r = client.post(url, json={"question": question[:500], "today": today.isoformat()},
                            headers={"X-AI-Service-Token": token} if token else {})
            r.raise_for_status()
        result = r.json()
        if not isinstance(result, dict) or not result.get("date"):
            return None
        chosen = date.fromisoformat(result["date"])
        if not today <= chosen <= today + timedelta(days=30):
            return None
        parts = [chosen.isoformat()]
        for key, word in (("earliest", "after"), ("latest", "before")):
            value = result.get(key)
            if value is not None:
                if not isinstance(value, str) or not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", value):
                    return None
                parts.append(f"{word} {value}")
        return " ".join(parts)
    except (httpx.HTTPError, ValueError, TypeError, KeyError):
        return None

def candidates(db, appt, question):
    now = localnow()
    q = resolve_window(question, now.date())
    if not q:
        return [], "Please give a date and time, e.g. tomorrow after 2 PM."
    slots = db.query(AvailabilitySlot).filter(
        AvailabilitySlot.faculty_id == appt.faculty_id,
        AvailabilitySlot.id != appt.slot_id,
        AvailabilitySlot.is_available.is_(True),
        AvailabilitySlot.slot_date.between(now.date(), now.date() + timedelta(days=30)),
        ~AvailabilitySlot.appointments.any(Appointment.status.in_(ACTIVE)),
    ).order_by(AvailabilitySlot.slot_date, AvailabilitySlot.start_time).all()
    matches, err = filter_slots(slots, q, now.date(), now.time().replace(tzinfo=None))
    return [s for s in matches if slot_start_utc(s) > utcnow()][:3], err

def list_requests(db, recipient):
    rows = db.query(Appointment).join(WhatsAppWorkflow, WhatsAppWorkflow.appointment_id == Appointment.id).filter(
        WhatsAppWorkflow.recipient == recipient, Appointment.status == "pending"
    ).order_by(Appointment.id.desc()).limit(10).all()
    if not rows:
        return text_payload("No pending appointment requests. I'll notify you when a student sends one.")
    items = "\n\n".join(summary(a) for a in rows)
    return text_payload("Pending requests (latest 10):\n\n" + items +
                        "\n\nReply FC-123 show using the correct request ID, or FC-123 tomorrow after 2 PM to find alternatives.")

def handle_message(db, inbox):
    """Called inside transaction by worker. No outbound network writes."""
    data = inbox.payload
    recipient = inbox.recipient
    revision = None
    if data["type"] in ("interactive", "button"):
        parsed = parse_button(data["text"])
        if not parsed:
            return None, text_payload("Please reply 'requests' to see your pending requests.")
        appt_id, action, revision, slot_id = parsed
    else:
        context_id = None
        if data.get("context"):
            previous = db.query(WhatsAppOutbox).filter_by(provider_id=data["context"], recipient=recipient, state="sent").first()
            if previous and previous.payload.get("context_bound"):
                context_id = previous.appointment_id
        appt_id, action, slot_id = parse_command(data["text"], context_id)
        if context_id and not re.match(r"^fc-\d+\s", data["text"].strip(), re.I):
            revision = previous.payload.get("context_revision")
            # Never authorize a context-only decision without its revision.
            if action in ("accept", "reject", "choose") and not isinstance(revision, int):
                return None, text_payload("Please include the request ID or use the current buttons.")
    if action == "list":
        return None, list_requests(db, recipient)
    if not appt_id:
        return None, text_payload("Which appointment do you mean? Reply 'requests', or include its ID, e.g. FC-123 tomorrow after 2 PM.")
    # The shared development number is authorized only for workflows created
    # for that recipient. Never derive faculty identity from model output.
    owned = db.query(WhatsAppWorkflow).filter_by(appointment_id=appt_id, recipient=recipient).first()
    if not owned:
        return None, text_payload("That request is not available to this WhatsApp account.")
    appt = get_locked(db, appt_id)
    wf = workflow(db, appt.id, lock=True)
    if not wf or wf.recipient != recipient:
        return None, text_payload("That request is not available to this WhatsApp account.")
    if appt.status != "pending":
        return appt.id, text_payload(f"FC-{appt.id} is already {appt.status}. No changes were made.")
    if revision is not None and wf.revision != revision:
        return appt.id, text_payload(f"That option has expired. Reply FC-{appt.id} show for current details.")
    if action in ("accept", "reject"):
        faculty_decision(db, appt, "confirmed" if action == "accept" else "rejected")
        return appt.id, text_payload(f"FC-{appt.id} {appt.status}. The student dashboard has been updated.")
    if action == "choose":
        slot = propose(db, appt, wf, slot_id)
        return appt.id, text_payload(f"Proposed {slot_label(slot)} for FC-{appt.id}. The student can accept or decline on their dashboard. The meeting is not yet confirmed.")
    if action == "search" and str(slot_id).lower() == "show":
        if wf.proposed_slot_id:
            slot = db.get(AvailabilitySlot, wf.proposed_slot_id)
            return appt.id, text_payload(f"FC-{appt.id}: awaiting student's decision for {slot_label(slot)}. Wait for the student or decline the request.")
        return appt.id, request_payload(appt, wf)
    if action == "propose":
        if wf.proposed_slot_id:
            return appt.id, text_payload(f"FC-{appt.id} already has a proposed time awaiting the student.")
        return appt.id, text_payload(f"Of course. What date and time suits you? Reply FC-{appt.id} tomorrow after 2 PM, for example.")
    # Persist offered IDs, version every set. Keep any existing student
    # proposal intact until a new option is explicitly chosen. Do not
    # invalidate a student's visible proposal merely because faculty searched.
    if wf.proposed_slot_id:
        return appt.id, text_payload(f"FC-{appt.id} already has a proposed time awaiting the student's decision. Wait for the response or decline this request.")
    picked_time = selection_time(str(slot_id))
    if picked_time is not None and wf.options:
        offered = db.query(AvailabilitySlot).filter(AvailabilitySlot.id.in_(wf.options),
                    AvailabilitySlot.faculty_id == appt.faculty_id).all()
        picked = [s for s in offered if s.start_time == picked_time]
        if len(picked) == 1:
            slot = picked[0]
            return appt.id, buttons_payload(f"Please confirm: propose {slot_label(slot)} for FC-{appt.id}?",
                [(button_id(appt.id, "choose", wf.revision, slot.id), "Propose this time")])
        return appt.id, text_payload(f"Please choose a current slot using the buttons for FC-{appt.id}, or specify a date and time.")
    matches, err = candidates(db, appt, str(slot_id))
    if not matches:
        return appt.id, text_payload(err or f"No available slots match that time for FC-{appt.id}. Try another date or time.")
    wf.revision += 1
    wf.options = [s.id for s in matches]
    body = f"Available alternatives for FC-{appt.id} ({short(appt.faculty.name)}):\n" + "\n".join(slot_label(s) for s in matches) + "\nChoose one to propose it to the student."
    return appt.id, buttons_payload(body, [(button_id(appt.id, "choose", wf.revision, s.id), f"{s.slot_date:%d %b} {s.start_time:%H:%M}") for s in matches])
