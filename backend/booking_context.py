"""Resolve read-only appointment targets from the latest trusted chat turn."""
import re
import unicodedata

ROLES = {"tpo", "assistant_tpo", "hod", "admissions"}
TITLE = re.compile(r"^(?:dr|professor|prof|mr|mrs|ms)\.?\s+", re.I)
REFERENCE = re.compile(r"\b(?:him|her|them|his|their|that (?:person|officer|teacher|professor|faculty member)|the recommended)\b", re.I)
CONTINUATION = re.compile(r"\b(?:(?:first|second|third|1st|2nd|3rd)\s+slot|availability|available slots|free slots)\b", re.I)

def name_words(value):
    return re.findall(r"[^\W_]+", TITLE.sub("", unicodedata.normalize("NFKC", value).casefold()), re.UNICODE)

def exact_name(value):
    return tuple(name_words(value))

def find_exact(name, rows):
    key = exact_name(name)
    matches = [p for p in rows if p.is_active and key and exact_name(p.name) == key]
    return matches[0] if len(matches) == 1 else None

def validated_directory_person(value):
    if not isinstance(value, dict) or not isinstance(value.get("role"), str) or value["role"] not in ROLES:
        return None
    name = value.get("name")
    if not isinstance(name, str) or not (1 <= len(name) <= 90) or not all(c.isalpha() or c in " .'-" for c in name) or len(name_words(name)) < 2:
        return None
    result = {"name": name, "role": value["role"], "ambiguous": value.get("ambiguous") is True}
    # No raw documents, contact details, account credentials, or guessed IDs.
    for key, length in (("department", 100), ("office", 140)):
        field = value.get(key)
        if isinstance(field, str) and 0 < len(field) <= length and re.fullmatch(r"[\w .,()/&-]+", field) and not re.search(r"\d{8,}",field):
            result[key] = field
    return result

def latest_assistant(messages):
    return messages[-1] if messages and messages[-1].role == "assistant" else None

def latest_directory_person(messages):
    message = latest_assistant(messages)
    if not message:
        return None
    meta = message.message_metadata or {}
    person = validated_directory_person(meta.get("directory_person"))
    if person and meta.get("intent") in ("faculty_info", "booking"):
        return person
    # Compatibility with the prior deterministic directory response format.
    # Only the immediately preceding assistant turn, never a student message.
    if meta.get("intent") != "faculty_info":
        return None
    match = re.match(r"^((?:Dr|Prof|Mr|Mrs|Ms)\. [\w .'-]+?) is listed as the (Training and Placement Officer|Assistant Training and Placement Officer|Admissions Cell officer|Head of [\w &-]+)\.", message.content or "")
    if not match:
        return None
    label = match[2]
    role = {"Training and Placement Officer":"tpo","Assistant Training and Placement Officer":"assistant_tpo","Admissions Cell officer":"admissions"}.get(label,"hod")
    office = re.search(r"Their listed office is ([\w ,/-]+)\.",message.content or "")
    return validated_directory_person({"name":match[1],"role":role,"office":office[1] if office else None})

def mentions_name(text, name):
    tokens = re.findall(r"[^\W_]+", unicodedata.normalize("NFKC", text).casefold())
    words = name_words(name)
    return bool(words and any(tokens[i:i+len(words)] == words for i in range(len(tokens)-len(words)+1)))

def named_in_text(text, rows):
    output = []
    for p in rows:
        if not p.is_active:
            continue
        if mentions_name(text,p.name):
            output.append(p)
    return output

def normalized_department(value):
    parts = exact_name(value)
    aliases = {
        ("cse",): ("computer","science","engineering"),
        ("it",): ("information","technology"),
        ("ece",): ("electronics","communication","engineering"),
        ("ee",): ("electrical","engineering"),
        ("me",): ("mechanical","engineering"),
        ("ce",): ("civil","engineering"),
        ("chm",): ("chemistry",),
        ("phy",): ("physics",),
        ("mas",): ("mathematics","applied","sciences"),
    }
    parts = tuple(p for p in parts if p not in ("and","department","of"))
    return aliases.get(parts,parts)

def directory_account(person, rows):
    if person["ambiguous"]:
        return None
    candidate = find_exact(person["name"], rows)
    if candidate and person.get("department") and getattr(candidate,"department",None):
        # Compare only exact normalized department names when both are present;
        # do not silently select a same-name account in another department.
        if normalized_department(person["department"]) != normalized_department(candidate.department):
            return None
    return candidate

def resolve_booking_target(content, rows, messages=(), direct_person=None):
    """Return (active faculty or None, directory identity or None).

    Directory identity survives when there is no matching active account, so
    the reply can explain that limitation rather than invent another person.
    """
    rows = [p for p in rows if p.is_active]
    direct = validated_directory_person(direct_person)
    if direct:
        return directory_account(direct,rows), direct
    names = named_in_text(content, rows)
    if names:
        return (names[0] if len(names) == 1 else None), None
    message = latest_assistant(messages)
    if not message:
        return None, None
    meta = message.message_metadata or {}
    person = latest_directory_person(messages)
    referenced = bool(REFERENCE.search(content))
    continued = bool(CONTINUATION.search(content))
    # An explicit name that did not match the active directory must not fall
    # through to a different person from the previous turn.
    explicit_title = re.search(r"\b(?:dr|professor|prof|mr|mrs|ms)\.?\s+\w+", content, re.I)
    if explicit_title:
        if person and mentions_name(content,person["name"]):
            return directory_account(person,rows), person
        return None, None
    if (referenced or continued) and person:
        return directory_account(person,rows), person
    if referenced or continued:
        booking = meta.get("faculty_booking") if meta.get("intent") == "booking" else None
        if isinstance(booking,dict):
            return next((p for p in rows if p.id == booking.get("id")),None), None
    if referenced:
        recommendations = meta.get("faculty_recommendations") if meta.get("intent") in ("faculty_recommendation","booking") else []
        ids = {item.get("id") for item in recommendations or [] if isinstance(item,dict) and item.get("id")}
        if len(ids) == 1:
            return next((p for p in rows if p.id in ids),None), None
        if len(ids) > 1:
            return None, None
        # Legacy factual replies might mention a person without a structured
        # identity. Consider the whole immediately preceding answer, not its
        # last sentence (which may only describe an office or expertise).
        if meta.get("intent") == "faculty_info":
            matches = named_in_text(message.content or "",rows)
            return (matches[0] if len(matches)==1 else None), None
    return None, None

def unavailable_directory_answer(person):
    if person["ambiguous"]:
        return "Do you mean the Chemistry department or Chemical Engineering? Please confirm which department you want before I look for a slot."
    result = f"I found {person['name']} in the university directory, but I couldn't verify a unique active FacultyConnect account for them. I can't offer an appointment slot until their booking account is available."
    if person.get("office"):
        result += f" Their listed office is {person['office']}."
    return result
