"""Validate AI responses and map recommendation names to active DB accounts."""
import re

INTENTS = {"conversation", "university", "faculty_info", "faculty_recommendation", "booking", "roadmap", "research", "opportunities", "appointments", "blocked"}
NO_MATCH = "I couldn't find a suitable active faculty member. Could you tell me a little more about the subject or guidance you need?"

def normalize_name(value):
    value = re.sub(r"^(?:dr|professor|prof)\.?\s+", "", value.strip().casefold())
    return re.sub(r"[^\w]", "", value, flags=re.UNICODE)

def validate_payload(payload):
    if not isinstance(payload, dict):
        raise ValueError("Invalid AI response")
    intent = payload.get("intent")
    answer = payload.get("answer")
    if not isinstance(intent, str) or intent not in INTENTS or not isinstance(answer, str) or not answer.strip() or len(answer) > 12000:
        raise ValueError("Invalid AI response")
    matches = payload.get("faculty_matches", [])
    if intent != "faculty_recommendation":
        matches = []
    if not isinstance(matches, list):
        matches = []
    return intent, answer.strip(), matches[:3]

def match_active_faculty(matches, faculty_rows):
    by_name = {}
    for person in faculty_rows:
        if person.is_active:
            by_name.setdefault(normalize_name(person.name), []).append(person)
    output, seen = [], set()
    for match in matches[:3]:
        if not isinstance(match, dict) or not isinstance(match.get("name"), str):
            continue
        candidates = by_name.get(normalize_name(match["name"]), [])
        if len(candidates) != 1:
            continue  # never guess between duplicate directory names
        person = candidates[0]
        if person.id in seen:
            continue
        seen.add(person.id)
        output.append({
            "id": person.id, "name": person.name,
            "department": person.department, "designation": person.designation,
            "expertise": person.expertise,
        })
    return output

