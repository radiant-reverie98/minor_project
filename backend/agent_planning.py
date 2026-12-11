"""Deterministic student-facing scheduling constraints; no write operations."""
import re
from datetime import date, datetime, time, timedelta

def scheduling_window(question, today):
    q = question.lower()
    day = None
    if "tomorrow" in q:
        day = today + timedelta(days=1)
    elif re.search(r"\btoday\b", q):
        day = today
    else:
        iso = re.search(r"\b\d{4}-\d{2}-\d{2}\b", q)
        if iso:
            try:
                day = date.fromisoformat(iso.group())
            except ValueError:
                return None, None, None, "Please provide a valid date."
        else:
            weekday = re.search(r"\b(?:next\s+)?(monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b", q)
            if weekday:
                target = ["monday","tuesday","wednesday","thursday","friday","saturday","sunday"].index(weekday.group(1))
                delta = (target - today.weekday()) % 7
                day = today + timedelta(days=delta or 7)
    start, end = None, None
    if "afternoon" in q: start, end = time(12), time(17)
    elif "morning" in q: start, end = time(10), time(12)
    elif "evening" in q: start = time(17)
    if re.search(r"\b(?:next week|next month|weekend)\b", q):
        return day, start, end, "Please specify a particular date or weekday."
    for m in re.finditer(r"\b(after|before|at|from|between|and|to)\s+(\d{1,2})(?::(\d{2}))?\s*(am|pm)?\b", q):
        word, hh, mm, meridiem = m.groups()
        if word in {"and", "to"} and not re.search(r"\b(?:between|from)\b", q[:m.start()]):
            continue
        hour, minute = int(hh), int(mm or 0)
        if meridiem:
            if not 1 <= hour <= 12: return day, None, None, "Please clarify the time."
            hour = hour % 12 + (12 if meridiem == "pm" else 0)
        elif 1 <= hour <= 5:
            hour += 12  # university consultation window is 10–17
        if not 0 <= hour < 24 or minute > 59:
            return day, None, None, "Please clarify the time."
        t = time(hour, minute)
        if word in {"after", "from", "between"}: start = t
        elif word in {"before", "and", "to"}: end = t
        elif word == "at":
            start = t
            end = (datetime.combine(today, t) + timedelta(minutes=30)).time()
    if day and not today <= day <= today + timedelta(days=30):
        return day, start, end, "Please choose a date in the next 30 days."
    if start and end and start >= end:
        return day, start, end, "Please clarify the time range."
    return day, start, end, ""

def filter_slots(slots, question, today, now=None):
    day, start, end, error = scheduling_window(question, today)
    if error:
        return [], error
    return [s for s in slots if (day is None or s.slot_date == day)
            and (start is None or s.start_time >= start)
            and (end is None or s.end_time <= end)
            and (now is None or s.slot_date > today or s.start_time >= now)], ""

def appointment_query_requested(question):
    return bool(re.search(r"\b(?:my|upcoming)\s+(?:pending\s+|confirmed\s+|upcoming\s+)?(?:appointments?|consultations?|meetings?)\b", question, re.I)
                and re.search(r"\b(?:show|list|check|what|when|view|status|which)\b", question, re.I))
