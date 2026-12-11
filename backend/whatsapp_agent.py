"""Faculty-only negotiation. AI may suggest a search window, never an action."""
from datetime import date, datetime, timedelta
import os
import re
import httpx
from fastapi import HTTPException
from models import Appointment, AvailabilitySlot, WhatsAppWorkflow, WhatsAppOutbox
from appointment_workflow import ACTIVE, get_locked, workflow, faculty_decision, propose
from agent_planning import scheduling_window, filter_slots
from whatsapp_protocol import (button_id, parse_button, parse_command, buttons_payload,
                               text_payload, localnow, slot_start_utc, utcnow, selection_time)

from whatsapp_conversation import (remembered_context, conversational_intent, contextual_question, positive_clause, with_context, DATE_WORD)

def short(value, limit=100):
    return re.sub(r"\s+", " ", str(value or "")).strip()[:limit]

def slot_label(slot):
    return f"{slot.slot_date:%d %b %Y} {slot.start_time:%H:%M}–{slot.end_time:%H:%M} IST"

def summary(appt):
    return f"*{short(appt.faculty.name)}* · FC-{appt.id}\n👤 {short(appt.student.name)}\n📝 {short(appt.topic, 140)}\n📅 {slot_label(appt.slot)}"

def request_payload(appt, wf):
    return buttons_payload("👋 *New consultation request*\n\n" + summary(appt) + "\n\nDoes this time work for you? I can help find another if needed.",
        [(button_id(appt.id, a, wf.revision), title) for a, title in
         (("accept", "Accept"), ("propose", "Propose new time"), ("reject", "Decline"))])

def resolve_window(question, today):
    # Fast deterministic path for existing scheduling vocabulary. The model
    # can only return a date and time window, not a slot or decision.
    q = re.sub(r"\bday after tomorrow\b", (today + timedelta(days=2)).isoformat(), positive_clause(question), flags=re.I)
    day, start, end, err = scheduling_window(q, today)
    if day and not err and len(DATE_WORD.findall(q)) == 1 and not q.startswith("Previous search:") and not re.search(r"\b(?:busy|unavailable|can.t|cannot|not free|instead|or)\b", q, re.I):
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
        return [], "I’m not quite sure which time you prefer. What day and time would work for you?", {}
    day, start, end, error = scheduling_window(q, now.date())
    if not day or error:
        return [], error or "Which day would suit you?", {}
    window = {"date": day.isoformat(), "earliest": start.strftime("%H:%M") if start else None, "latest": end.strftime("%H:%M") if end else None}
    slots = db.query(AvailabilitySlot).filter(
        AvailabilitySlot.faculty_id == appt.faculty_id,
        AvailabilitySlot.id != appt.slot_id,
        AvailabilitySlot.is_available.is_(True),
        AvailabilitySlot.slot_date.between(now.date(), now.date() + timedelta(days=30)),
        ~AvailabilitySlot.appointments.any(Appointment.status.in_(ACTIVE)),
    ).order_by(AvailabilitySlot.slot_date, AvailabilitySlot.start_time).all()
    matches, err = filter_slots(slots, q, now.date(), now.time().replace(tzinfo=None))
    return [s for s in matches if slot_start_utc(s) > utcnow()][:3], err, window

def list_requests(db, recipient):
    rows = db.query(Appointment).join(WhatsAppWorkflow, WhatsAppWorkflow.appointment_id == Appointment.id).filter(
        WhatsAppWorkflow.recipient == recipient, Appointment.status == "pending"
    ).order_by(Appointment.id.desc()).limit(10).all()
    if not rows:
        return text_payload("You're all caught up! No consultation requests are waiting for your decision.")
    items = "\n\n".join(summary(a) for a in rows)
    if len(rows) <= 3:
        buttons = [(button_id(a.id, "discuss", db.get(WhatsAppWorkflow, a.id).revision), f"View FC-{a.id}") for a in rows]
        return buttons_payload(f"📬 *Your pending requests ({len(rows)})*\n\n" + items +
                               "\n\nWhich one shall we look at?", buttons)
    return text_payload("📬 *Your pending requests (latest 10)*\n\n" + items +
                        "\n\nWhich request would you like to discuss? Reply with its ID.")

def active_context(db, recipient, data):
    if not data.get("timestamp"):
        return None
    incoming = min(datetime.fromisoformat(data["timestamp"]).replace(microsecond=999999), utcnow())
    latest = db.query(WhatsAppOutbox).filter(
        WhatsAppOutbox.recipient == recipient, WhatsAppOutbox.kind == "reply",
        WhatsAppOutbox.state == "sent", WhatsAppOutbox.claimed_at <= incoming
    ).order_by(WhatsAppOutbox.claimed_at.desc(), WhatsAppOutbox.id.desc()).first()
    competing = db.query(WhatsAppOutbox).filter(
        WhatsAppOutbox.recipient == recipient, WhatsAppOutbox.kind == "request",
        WhatsAppOutbox.state == "sent", WhatsAppOutbox.claimed_at <= incoming,
        WhatsAppOutbox.appointment_id != latest.appointment_id
    ).order_by(WhatsAppOutbox.claimed_at.desc(), WhatsAppOutbox.id.desc()).first() if latest else None
    return remembered_context(latest, incoming, competing)

def confirmation(appt, wf, slot, window):
    return with_context(buttons_payload(
        f"That works as an alternative. Shall I send this proposal?\n\n*{short(appt.faculty.name)}* · FC-{appt.id}\n📅 {slot_label(slot)}\n\nThe student will need to agree before the meeting is confirmed.",
        [(button_id(appt.id, "choose", wf.revision, slot.id), "Send proposal")]), "confirm",
        **{**window, "slot_id": slot.id})

def handle_message(db, inbox):
    """Read-only conversational inference; explicit actions alone authorize writes."""
    data, recipient = inbox.payload, inbox.recipient
    revision, state, inferred = None, {}, False
    if data["type"] in ("interactive", "button"):
        parsed = parse_button(data["text"])
        if not parsed:
            return None, text_payload("I couldn't find that option. Let's review your requests.")
        appt_id, action, revision, slot_id = parsed
        if action == "select":
            memory = active_context(db, recipient, data)
            if memory and memory[:2] == (appt_id, revision):
                state = memory[2]
    else:
        content = data["text"].strip()
        context_id, previous = None, None
        if data.get("context"):
            previous = db.query(WhatsAppOutbox).filter_by(provider_id=data["context"], recipient=recipient, state="sent").first()
            if previous and previous.payload.get("context_bound"):
                context_id = previous.appointment_id
                state = previous.payload.get("conversation") or {}
        if re.fullmatch(r"fc-\d+", content, re.I):
            content += " show"
        explicit = bool(re.match(r"^fc-\d+\s", content, re.I))
        if not explicit and not data.get("context"):
            memory = active_context(db, recipient, data)
            if memory:
                context_id, revision, state = memory
                inferred = True
        appt_id, action, slot_id = parse_command(content, context_id)
        if context_id and not explicit and not inferred:
            revision = previous.payload.get("context_revision")
            if action in ("accept", "reject", "choose") and not isinstance(revision, int):
                return None, text_payload("Please use the current request buttons to confirm your decision.")
        if inferred and action in ("accept", "reject", "choose"):
            action, slot_id = "search", content
        if action == "list" or re.fullmatch(r"(?:show|list|check)(?: my)? (?:pending )?(?:requests|appointments)[.!?]?", content, re.I):
            return None, list_requests(db, recipient)
        if conversational_intent(content) == "thanks":
            # Keep context on a simple courtesy if it is still valid.
            if not appt_id:
                return None, text_payload("You're welcome! Let me know if you need anything else.")
    if not appt_id:
        return None, list_requests(db, recipient)
    owned = db.query(WhatsAppWorkflow).filter_by(appointment_id=appt_id, recipient=recipient).first()
    if not owned:
        return None, text_payload("I couldn't find that request for this WhatsApp account.")
    appt = get_locked(db, appt_id)
    wf = workflow(db, appt.id, lock=True)
    if not wf or wf.recipient != recipient:
        return None, text_payload("I couldn't find that request for this WhatsApp account.")
    label = f"*{short(appt.faculty.name)}* · FC-{appt.id}"
    if appt.status != "pending":
        return appt.id, text_payload(f"{label} is already {appt.status}. Nothing has changed.")
    if revision is not None and wf.revision != revision:
        return appt.id, text_payload(f"The details for FC-{appt.id} have changed. Reply FC-{appt.id} to see the latest request.")
    if action in ("accept", "reject"):
        faculty_decision(db, appt, "confirmed" if action == "accept" else "rejected")
        message = f"✅ All set! The meeting with {short(appt.student.name)} is confirmed for {slot_label(appt.slot)}." if action == "accept" else "Understood. I've declined this request."
        return appt.id, text_payload(f"{message}\n\n{label}\nThe student dashboard has been updated.")
    if action == "choose":
        slot = propose(db, appt, wf, slot_id)
        return appt.id, text_payload(f"📨 Proposal sent!\n\n{label}\n📅 {slot_label(slot)}\n\nI'll let the student review the new time on their dashboard. The meeting is not confirmed yet.")
    intent = conversational_intent(str(slot_id)) if action == "search" else action
    if intent == "thanks":
        return appt.id, with_context(text_payload("You're welcome! Happy to help."), state.get("stage", "details"), **{k:v for k,v in state.items() if k != "stage"})
    if wf.proposed_slot_id:
        slot = db.get(AvailabilitySlot, wf.proposed_slot_id)
        return appt.id, text_payload(f"Just a heads-up: {label} already has a proposal for {slot_label(slot)}. We're waiting for the student to respond.")
    if intent in ("details", "discuss"):
        return appt.id, with_context(request_payload(appt, wf), "details")
    if intent in ("propose", "reschedule"):
        return appt.id, with_context(text_payload(f"No problem, {short(appt.faculty.name)}. Let's find a time that works better for you.\n\nWhat day and time would suit you?"), "reschedule")
    window = {k: v for k, v in state.items() if k in ("date", "earliest", "latest")}
    if action == "select":
        slot = db.get(AvailabilitySlot, slot_id) if slot_id in (wf.options or []) else None
        if slot and slot.faculty_id == appt.faculty_id:
            return appt.id, confirmation(appt, wf, slot, {**window, "date": slot.slot_date.isoformat()})
        return appt.id, text_payload("That time is no longer on the current list. Please search again.")
    if intent in ("accept_interest", "reject_interest", "affirmation"):
        if state.get("stage") == "confirm" and intent != "reject_interest":
            slot = db.get(AvailabilitySlot, state.get("slot_id")) if state.get("slot_id") in (wf.options or []) else None
            if slot:
                return appt.id, confirmation(appt, wf, slot, window)
        if state.get("stage") in ("reschedule", "options", "confirm") and intent != "reject_interest":
            return appt.id, with_context(text_payload("Which time would you prefer? You can tap an option or tell me the time."), state["stage"], **{k:v for k,v in state.items() if k != "stage"})
        if intent == "affirmation":
            return appt.id, with_context(request_payload(appt, wf), "details")
        act = "accept" if intent == "accept_interest" else "reject"
        return appt.id, with_context(buttons_payload(f"Just to double-check: would you like to { 'accept' if act == 'accept' else 'decline' } this original request?\n\n" + summary(appt),
            [(button_id(appt.id, act, wf.revision), "Confirm approval" if act == "accept" else "Confirm decline"),
             (button_id(appt.id, "propose", wf.revision), "Find another time")]), "details")
    picked_time = selection_time(str(slot_id))
    if picked_time is not None and wf.options and (not inferred or state.get("stage") in ("options", "confirm")):
        offered = db.query(AvailabilitySlot).filter(AvailabilitySlot.id.in_(wf.options),
                    AvailabilitySlot.faculty_id == appt.faculty_id).all()
        picked = [s for s in offered if s.start_time == picked_time]
        if len(picked) == 1:
            return appt.id, confirmation(appt, wf, picked[0], window)
        return appt.id, with_context(text_payload("I couldn't match that to one of the current options. Which date and time did you mean?"), "options", **window)
    question = contextual_question(str(slot_id), state, localnow().date())
    matches, err, new_window = candidates(db, appt, question)
    if not matches:
        if new_window:
            wf.revision += 1
            wf.options = []
        return appt.id, with_context(text_payload(err or f"I couldn't find an available slot for that time, {short(appt.faculty.name)}. Would another day or time work?"), "reschedule", **(new_window or window))
    wf.revision += 1
    wf.options = [s.id for s in matches]
    body = f"I found {'an option' if len(matches) == 1 else 'a few options'} for you.\n\n{label}\n" + "\n".join("• " + slot_label(s) for s in matches) + "\n\nWhich one works best? Tap it or tell me the time."
    return appt.id, with_context(buttons_payload(body, [(button_id(appt.id, "select", wf.revision, s.id), f"{s.slot_date:%d %b} {s.start_time:%H:%M}") for s in matches]), "options", **new_window)
