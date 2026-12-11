import re

KEYS = ("interests", "goals", "projects", "learning_level")
SENSITIVE = re.compile(r"[@]|\b(?:password|secret|api.?key|token|credential|roll.?no|student.?id|private key)\b|(?:https?://)|\b\d{9,}\b", re.I)

def clean_preferences(data):
    result = {}
    for key in KEYS:
        value = data.get(key, "")
        if not isinstance(value, str) or len(value) > 300 or SENSITIVE.search(value):
            raise ValueError("Use academic preferences only, without credentials or personal identifiers.")
        if value.strip():
            result[key] = value.strip()
    return result

def load_profile(db, student_id):
    from sqlalchemy.exc import DBAPIError
    from models import StudentAgentProfile
    try:
        return db.get(StudentAgentProfile, student_id), True
    except DBAPIError as exc:
        # MySQL/TiDB table-not-found; older installations keep ordinary chat.
        args = getattr(exc.orig, "args", ())
        if args and args[0] == 1146:
            db.rollback()
            return None, False
        raise

def profile_view(profile, ready):
    return {"ready": ready, "enabled": bool(profile and profile.enabled),
            "opportunities_enabled": bool(profile and profile.opportunities_enabled),
            "preferences": dict(profile.preferences or {}) if profile else {}}
