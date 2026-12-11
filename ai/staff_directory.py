"""Exact university role lookup over approved indexed directory records.

Role lookups are read-only and return just the public name/office. They do not
pass raw contact pages to the language model or infer roles from seniority.
"""
import re
from pathlib import PurePath
from chat_policy import blocked, normalized, public_profile

TPO = re.compile(r"\b(?:training\s*(?:and|&)\s*placement\s*(?:officer|cell|office)?|placement\s+(?:officer|cell|office|head)|a?tpo)\b", re.I)
ADMISSIONS = re.compile(r"\b(?:admissions?\s+(?:cell|office|department|officer|teacher|faculty|in[ -]?charge|coordinator|head)|(?:head|officer)\s+of\s+(?:the\s+)?admissions?)\b", re.I)
HOD = re.compile(r"\b(?:h\.?\s*o\.?\s*d\.?|head\s+of\s+(?:the\s+)?(?:\w+\s+){0,5}department|department\s+head|head\s+of\s+department)\b", re.I)
IDENTITY = re.compile(r"\b(?:contact|reach|meet|talk\s+to|speak\s+(?:to|with)|who|name|find|connect|office|looking\s+for|looking\s+to|book|appointment|where|details|email|phone)\b", re.I)
POLICY = re.compile(r"\b(?:responsibilities|duties|role of|functions|what does|what is the role|meaning|full form|eligibility|policy|guidelines|procedure|how to become)\b", re.I)

# Aliases are exact words, not similarity-based matches.
DEPARTMENTS = {
    "Computer Science and Engineering": ("computer science and engineering", "computer science", "cse"),
    "Information Technology": ("information technology", "it department"),
    "Electronics and Communication Engineering": ("electronics and communication engineering", "electronics and communication", "ece"),
    "Electrical Engineering": ("electrical engineering", "electrical department", "electrical", "ee department"),
    "Mechanical Engineering": ("mechanical engineering", "mechanical", "me department"),
    "Civil Engineering": ("civil engineering", "civil", "ce department"),
    "Management Studies": ("management studies", "management", "business administration", "mba", "bba"),
    "Mathematics and Applied Sciences": ("mathematics and applied sciences", "mathematics", "maths", "math department", "mas"),
    "Physics": ("physics", "phy department"),
    "Chemistry": ("chemistry", "chm department"),
    "Chemical Engineering": ("chemical engineering", "chemical engg", "chemical eng"),
}

def department_in(text):
    text = normalized(text)
    found = {name for name, aliases in DEPARTMENTS.items()
             if any(re.search(r"(?<!\w)" + re.escape(alias) + r"(?!\w)", text) for alias in aliases)}
    # Electrical/Electronics and chemistry/chemical engineering must never be conflated.
    if len(found) == 1:
        return next(iter(found))
    if not found and re.search(r"\bchemical\s+(?:department|dept)\b|\b(?:hod|head)\s+of\s+chemical\b", text):
        return "Chemical (ambiguous)"
    return None

def role_request(question, history=()):
    """Recognize direct role/contact requests, including terse topic changes."""
    q = normalized(question).strip(" ?!.>\t\n")
    if POLICY.search(q) and not re.search(r"\b(?:contact|reach|who is|name of|meet)\b", q):
        return None
    role = "admissions" if ADMISSIONS.search(q) else "tpo" if TPO.search(q) else "hod" if HOD.search(q) or (department_in(q) and re.search(r"\bhead of\b", q)) else None
    if role:
        if IDENTITY.search(q) or len(q.split()) <= 8:
            if role == "tpo" and re.search(r"\b(?:assistant|deputy|atpo)\b",q):
                role = "assistant_tpo"
            return role, department_in(q) if role == "hod" else None
        return None
    # A short department-only answer may complete an immediately preceding HOD request.
    if len(q.split()) <= 7:
        previous = next((m["content"] for m in reversed(history) if m["role"] == "user"), "")
        previous_role = role_request(previous) if previous else None
        dept = department_in(q)
        if previous_role and previous_role[0] == "hod" and dept and (
            re.fullmatch(r"(?:the )?(?:chemical (?:department|dept))", q) or
            any(re.fullmatch(r"(?:the )?" + re.escape(alias) + r"(?: department| dept)?", q)
                for alias in DEPARTMENTS.get(dept, ()))):
            return "hod", dept
        if previous_role and re.fullmatch(r"(?:and )?(?:his |her |their |the )?(?:office|office location|contact|contact details|how (?:do|can) i (?:contact|meet|reach) (?:him|her|them))[?. ]*", q):
            return previous_role
    return None

def safe_field(value, has_secret, limit=140):
    value = " ".join(value.split()).strip()
    if not value or len(value) > limit or blocked(value) or has_secret(value):
        return ""
    return value

def safe_name(value, has_secret):
    name = safe_field(value, has_secret, 90)
    if name and re.fullmatch(r"(?:Dr\.|Prof\.|Mr\.|Mrs\.|Ms\.)\s+[\w .'-]+", name, re.UNICODE) and not any(c.isdigit() for c in name):
        return name
    return ""

def documents(store):
    # FAISS's existing docstore exposes IDs; use its public search method
    # rather than lexical rank, which can omit precisely the needed heading.
    for doc_id in getattr(store, "index_to_docstore_id", {}).values():
        doc = store.docstore.search(doc_id)
        if hasattr(doc, "page_content") and isinstance(doc.page_content, str):
            yield doc

def directory_lookup(store, role, department, has_secret):
    if role == "hod" and not department:
        return "Which department's Head would you like to contact?", None
    matches = set()
    heads = {}
    offices = {}
    for doc in documents(store):
        meta = doc.metadata or {}
        source = PurePath(str(meta.get("source", "")).replace("\\","/")).name.lower()
        raw = doc.page_content
        if has_secret(raw):
            continue
        # Contact pages contain deliberately excluded email/phone data; extract
        # only exact structured name/office lines from the approved source.
        if meta.get("document_type") == "pdf" and source == "placement_guidelines.pdf":
            title = {"tpo": "Training and Placement Officer", "assistant_tpo": "Assistant Training and Placement Officer"}.get(role)
            if title and "Important Placement Cell Contact Information" in raw:
                for m in re.finditer(r"^" + re.escape(title) + r"\s*\nName:\s*([^|\n]+)\s*\|\s*Office:\s*([^\n|]+)", raw, re.M | re.I):
                    name, office = safe_name(m[1],has_secret), safe_field(m[2],has_secret)
                    if name:
                        matches.add((name, office))
        elif meta.get("document_type") == "pdf" and source == "faculty_directory.pdf" and role == "hod":
            for m in re.finditer(r"^\s*\d+\s*\|\s*([^\n]+)\n[^\n]*\bDepartment head:\s*([^\n(]+)\s*\(", raw, re.M | re.I):
                dept, name = department_in(m[1]), safe_name(m[2], has_secret)
                if dept and name:
                    heads.setdefault(dept,set()).add(name)
        elif meta.get("document_type") == "json" and source == "faculty_profiles.json" and role in ("hod","admissions","tpo","assistant_tpo"):
            profile = public_profile(raw)
            name = safe_name(profile.get("name",""), has_secret)
            if not name:
                continue
            dept = department_in(profile.get("department",""))
            office_match = re.search(r"^Office Location:\s*([^\n|]+)",raw,re.M)
            office = safe_field(office_match[1],has_secret) if office_match else ""
            if office:
                offices.setdefault(name,set()).add(office)
            designation = profile.get("designation","")
            if role == "hod" and dept and HOD.search(designation):
                heads.setdefault(dept,set()).add(name)
            if role == "admissions" and ADMISSIONS.search(designation):
                matches.add((name,office))
            if role in ("tpo","assistant_tpo") and TPO.search(designation):
                assistant = bool(re.search(r"\b(?:assistant|deputy)\b",designation,re.I))
                if assistant == (role == "assistant_tpo"):
                    matches.add((name,office))
    if role == "hod":
        ambiguous = department == "Chemical (ambiguous)"
        target = "Chemistry" if ambiguous else department
        people = heads.get(target,set())
        if len(people) == 1:
            name = next(iter(people))
            locations = offices.get(name,set())
            office = f" Their listed office is {next(iter(locations))}." if len(locations) == 1 else ""
            prefix = "If you mean the Chemistry department, " if ambiguous else ""
            answer = f"{prefix}{name} is listed as the Head of {target}.{office}"
            if ambiguous:
                answer += " I couldn't verify a separate Chemical Engineering department in the directory."
            person = {"name": name, "role": role, "department": target, "office": next(iter(locations)) if len(locations) == 1 else None, "ambiguous": ambiguous}
            return answer, person
        return f"I couldn't verify the Head of {target} in our university directory. If you have their name, I can help you find their faculty profile.", None
    label = {"tpo": "Training and Placement Officer", "assistant_tpo": "Assistant Training and Placement Officer", "admissions": "Admissions Cell officer"}[role]
    names = {name for name,_ in matches}
    if len(names) == 1:
        name = next(iter(names))
        locations = {office for _,office in matches if office}
        office = f" Their listed office is {next(iter(locations))}." if len(locations) == 1 else ""
        return f"{name} is listed as the {label}.{office}", {"name": name, "role": role, "office": next(iter(locations)) if len(locations) == 1 else None, "ambiguous": False}
    if role == "admissions":
        return "I can help with admissions, but I couldn't verify the name of an Admissions Cell officer in the university directory. Are you asking about eligibility, application documents, fees, or an admission-related issue?", None
    return f"I couldn't verify the current {label} in the university directory. The Training and Placement Cell is the appropriate office for placement enquiries.", None


def directory_answer(store, role, department, has_secret):
    return directory_lookup(store, role, department, has_secret)[0]
