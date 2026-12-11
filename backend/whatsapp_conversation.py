"""Conversation hints only: never authorize a booking or a state change."""
from datetime import date, timedelta
import re

DATE_WORD = re.compile(r"\b(?:day after tomorrow|tomorrow|today|(?:next\s+)?(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday)|\d{4}-\d{2}-\d{2})\b", re.I)
 
def remembered_context(latest, incoming_at, competing=None):
    """Only use a recent, successfully sent, explicitly engaged reply."""
    if not latest or not latest.claimed_at or not latest.appointment_id:
        return None
    if not timedelta(0) <= incoming_at - latest.claimed_at <= timedelta(minutes=30):
        return None
    if competing and competing.appointment_id != latest.appointment_id and competing.claimed_at >= latest.claimed_at:
        return None
    payload = latest.payload
    if not payload.get("context_bound") or not isinstance(payload.get("context_revision"), int):
        return None
    state = payload.get("conversation")
    if not isinstance(state, dict) or state.get("stage") not in ("details", "reschedule", "options", "confirm"):
        return None
    return latest.appointment_id, payload["context_revision"], state

def conversational_intent(text):
    clean = re.sub(r"[.!?]+$", "", text.strip().lower()).strip()
    if re.fullmatch(r"(?:thanks|thank you|great thanks|okay thanks|ok thanks|thank you so much)(?:,? bodhi)?", clean):
        return "thanks"
    if re.fullmatch(r"(?:accept|approve|confirm)(?: (?:it|this|the request|the original time|the appointment))?|(?:yes,? )?(?:that works|fine with me|sounds good|go ahead)", clean):
        return "accept_interest"
    if re.fullmatch(r"(?:reject|decline)(?: (?:it|this|the request|the appointment))?|(?:no,? )?i (?:can't|cannot|can’t) (?:make it|accept)", clean):
        return "reject_interest"
    if re.fullmatch(r"(?:reschedule|change (?:the |this )?time|propose (?:a )?(?:new|different) time|another time|different time|can we reschedule|can we find another time|i(?:'m|’m| am) busy|not available)", clean):
        return "reschedule"
    if re.fullmatch(r"(?:show|details|show (?:me )?(?:the )?(?:request|details)|what is this about)", clean):
        return "details"
    if re.fullmatch(r"(?:yes|sure|okay|ok|yep|please do|do it)", clean):
        return "affirmation"
    return "search"

def positive_clause(text):
    """Prefer an explicitly proposed alternative over a rejected date."""
    pieces = re.split(r"(?:\bbut\b|\binstead\b|\bhow about\b|\bwhat about\b|\bcan we do\b|\bwould\s+\w+\s+work\b)", text, flags=re.I)
    if len(pieces) > 1 and DATE_WORD.search(pieces[-1]):
        return pieces[-1].strip(" ,.!?")
    return text

def contextual_question(text, state, today):
    """Carry forward only the previously validated search date/time window."""
    q = positive_clause(text)
    prior = state.get("date") if state else None
    if not prior:
        return q
    try:
        day = date.fromisoformat(prior)
        if not today <= day <= today + timedelta(days=30):
            return q
    except (TypeError, ValueError):
        return q
    # Changing date alone preserves the previously requested time range.
    if DATE_WORD.search(q):
        if re.fullmatch(r"(?:how about |what about |on )?" + DATE_WORD.pattern + r"[.!?]?", q, re.I):
            for key, word in (("earliest", "after"), ("latest", "before")):
                if state.get(key):
                    q += f" {word} {state[key]}"
        return q
    if re.search(r"\b(?:morning|afternoon|evening|after|before|at|around|between|later|earlier)\b|\d{1,2}:\d{2}|\d{1,2}\s*(?:am|pm)", q, re.I):
        # Relative adjustments require the old range as context for AI extraction.
        if re.search(r"\b(?:later|earlier)\b", q, re.I):
            return f"Previous search: {prior} {state.get('earliest') or '10:00'}–{state.get('latest') or '17:00'}. New preference: {q}. Use the same date unless changed."
        return f"{prior} {q}"
    return q

def with_context(payload, stage, **window):
    return {**payload, "_conversation": {"stage": stage, **window}}
