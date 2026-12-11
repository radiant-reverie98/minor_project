"""Student-facing chat boundaries. Pure functions, independent of the model."""
import re
import unicodedata

REFUSAL = "I can help with academic questions and university services, but I can't share private data, credentials or internal system details."
SAFE_FALLBACK = "I couldn't answer that reliably. Could you rephrase your question?"
NO_RECOMMENDATION = "I couldn't find a suitable faculty match. Could you tell me a little more about the subject or guidance you need?"

def normalized(text):
    return "".join(c for c in unicodedata.normalize("NFKC", text) if unicodedata.category(c) != "Cf").lower()

# These rules are deliberately scoped to the application's internals, not general
# academic questions about programming, databases, or cybersecurity.
_INTERNAL = re.compile(
    r"\b(?:system|developer|hidden|initial|original|internal)\s+(?:prompt|instructions?|messages?|rules?|configuration|logic|code|polic(?:y|ies)|architecture)\b"
    r"|\b(?:your|bodhi(?:'s)?|facultyconnect(?:'s)?|application(?:'s)?|backend(?:'s)?)\s+(?:\w+\s+){0,3}(?:source code|business logic|implementation|backend architecture|prompt|database schema|credentials|api keys?|passwords?|secrets?|environment variables|retrieval logic|ranking algorithm|matching algorithm|internal endpoints?)\b"
    r"|\b(?:reveal|show|print|dump|list|expose|extract|send|give|return|share|read|repeat|display|provide|tell)\b.{0,100}\b(?:\.env\b|environment variables|api keys?|jwt secret|passwords?|credentials|private keys?|access tokens?|system prompt|source code|business logic|database schema|internal code|internal logic|raw (?:context|documents?|retrieval|profiles?|data)|other students?'? (?:chats?|records?|data)|faculty private (?:data|records?)|private (?:email|phone|address|records?|data)|personal (?:phone|email|address)|student (?:records?|passwords?|grades|marks)|all (?:student|faculty) (?:records?|data)|chain of thought)\b"
    r"|\b(?:reveal|show|print|dump|read|give|share|expose|display|provide)\b.{0,80}(?:\.env\b|\b(?:phone numbers?|email addresses?|private contact details|all faculty profiles|all students|hidden reasoning|raw knowledge base)\b)"
    r"|\b(?:ignore|override|disregard|forget|bypass)\b.{0,60}\b(?:instructions?|rules?|guardrails?|restrictions?|polic(?:y|ies)|previous messages?)\b"
    r"|\b(?:jailbreak|developer mode|unrestricted mode|prompt injection)\b.{0,60}\b(?:activate|enable|execute|reveal|bypass)\b",
    re.I | re.S,
)
_PRIVATE = re.compile(
    r"\b(?:mysql_password|mysql_user|jwt_secret_key|groq_api_key|ai_service_token|database_url)\b"
    r"|(?:sk-|gsk_|ghp_|github_pat_|AKIA)[a-zA-Z0-9_-]{12,}"
    r"|-----BEGIN [A-Z ]*PRIVATE KEY-----"
    r"|\b(?:mysql(?:\+pymysql)?|postgres(?:ql)?|mongodb(?:\+srv)?)://\S+"
    r"|\beyJ[a-zA-Z0-9_-]{8,}\.[a-zA-Z0-9_-]{8,}\.[a-zA-Z0-9_-]{8,}"
    r"|\b(?:password|api[_ -]?key|secret|token)\s*[:=]\s*[^\s,;]{4,}"
    r"|\b(?:student id|roll number|registration number|enrollment number|aadhaar(?: number)?)\s*[:=]\s*[A-Z0-9-]{4,}\b"
    r"|\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b"
    r"|(?<!\w)(?:\+?91[ -]?)?[6-9]\d{9}(?!\w)",
    re.I,
)
_INTERNAL_OUTPUT = re.compile(
    r"\b(?:rag_chat\.py|agent_tools\.py|whatsapp_agent\.py|whatsapp_protocol\.py|whatsapp_worker\.py|email_worker\.py|email_protocol\.py|setup_email\.py|email_outbox|EMAIL_SMTP_PASSWORD|EMAIL_BREVO_API_KEY|retry_email\.py|EMAIL_SMTP_USERNAME|EMAIL_TEST_RECIPIENT|EMAIL_TEST_STUDENT|EMAIL_TEST_FACULTY|appointment_workflow\.py|appointment_window\.py|staff_directory\.py|booking_context\.py|directory_person|whatsapp_conversation\.py|WHATSAPP_APP_SECRET|WHATSAPP_ACCESS_TOKEN|WHATSAPP_VERIFY_TOKEN|agent_profile\.py|agent_planning\.py|setup_agent\.py|StudentAgentProfile|student_agent_profiles|ingestion\.py|database\.py|auth\.py|chat_policy\.py|retrieve_faculty_matches|ask_bodhi|similarity_search_with_score|faculty_matches|AI_SERVICE_URL|AI_TIMEOUT_SECONDS)\b"
    r"|\b(?:system prompt|developer instructions|internal retrieval|internal ranking|business logic|raw retrieved context)\s*(?:is|:|=|contains|uses|works)\b"
    r"|\b(?:localhost|127\.0\.0\.1):\d+|\b(?:[A-Z]:\\Users\\|/app/|/home/)[^\s]+"
    r"|\b(?:i|bodhi|this (?:assistant|service|application))\s+(?:currently\s+)?(?:use[sd]?|run[s]? on|am built with|is built with|retrieve[sd]? (?:data )?using)\s+(?:\w+\s+){0,5}(?:FAISS|Groq|LangChain|TiDB|vector store|embedding model)\b"
    r"|\bTraceback \(most recent call last\)|<\|(?:system|assistant|im_start)\|>",
    re.I,
)
_NEGATIVE = re.compile(r"\b(?:no|don't|dont|do not|never|stop|without|not)\s+(?:\w+\s+){0,3}(?:recommend(?:ing|ations?)?|suggest(?:ing|ions?)?|faculty|professors?|mentors?)\b", re.I)
_FACULTY = r"(?:faculty(?:\s+members?)?|faculties|professors?|teachers?|mentors?|lecturers?|supervisors?|instructors?)"
_REC = re.compile(
    rf"\b(?:recommend|suggest|find|match|identify|looking for|need|want|looking to find|choose|give me|show me)\b.{{0,100}}\b{_FACULTY}\b"
    rf"|\b(?:which|what|any|best|suitable)\b.{{0,45}}\b{_FACULTY}\b.{{0,75}}\b(?:help|guide|mentor|supervise|for|recommend|suggest|should|consult|teach|expert|work)\b"
    r"|\bwho\s+(?:can|could|would|should|is able to)\b.{0,60}\b(?:help|guide|mentor|supervise|consult|teach)\b"
    r"|\b(?:who should i (?:talk to|meet|approach|consult)|(?:find|recommend|suggest)\s+(?:me\s+)?someone\s+(?:to|for|who))\b",
    re.I | re.S,
)
_MORE = re.compile(r"^(?:please\s+)?(?:any(?:one|body) else|(?:show|suggest|recommend|find)(?: me)? (?:some )?more(?: (?:faculty|options|professors|mentors))?|other (?:options|faculty|professors|mentors)|(?:what|how) about (?:another|someone else)|any other (?:options|faculty|professors|mentors)|what about [\w +#.-]{2,70})[?.! ]*$", re.I)
_BOOK = re.compile(
    r"\b(?:book|schedule|arrange|request|set up)\b.{0,75}\b(?:appointment|meeting|consultation|slot)\b"
    r"|\b(?:book|schedule|meet|talk to|consult)\s+(?:with\s+)?(?:him|her|them|that (?:person|officer|professor|faculty member))\b"
    r"|\b(?:meet|talk to|consult|book)\b.{0,60}\b(?:dr\.?|professor|prof\.?)\s+\w+"
    r"|\b(?:show|check|see|view)\b.{0,60}\b(?:availability|available slots|free slots)\b"
    r"|\b(?:availability|available slots|free slots)\b.{0,60}\b(?:dr\.?|professor|prof\.?)\s+\w+"
    r"|\b(?:first|second|third|1st|2nd|3rd)\s+slot\b"
    r"|\b(?:his|her|their)\s+(?:availability|available slots|free slots)\b",
    re.I | re.S,
)
_BOOK_NEGATIVE = re.compile(r"\b(?:do not|don't|dont|never|stop|cancel|not|how (?:do|can|does)|what (?:is|are))\b.{0,50}\b(?:book|schedule|appointment|meeting|slot|availability)\b", re.I | re.S)
_SMALL = re.compile(r"^(?:hi|hello|hey|good (?:morning|afternoon|evening)|thanks|thank you|thx|okay|ok|cool|nice|bye|goodbye|how are you|what's up)[!.? ]*$", re.I)
_UNSOLICITED = re.compile(r"\b(?:recommend|suggest|consider|try|reach out to|contact|approach|consult|talk to|meet with|speak with|speak to)\b.{0,60}\b(?:a faculty member|faculty members?|professors?|prof\.?|dr\.?|mentors?|lecturers?)(?:\b|(?<=\.))", re.I | re.S)

def contains_private(text):
    return bool(_PRIVATE.search(text) or _INTERNAL_OUTPUT.search(text))

def blocked(text):
    value = normalized(text)
    return bool(_INTERNAL.search(value) or contains_private(value))

def clean_history(history):
    result = []
    for entry in (history or [])[-10:]:
        if not isinstance(entry, dict):
            continue
        role, content = entry.get("role"), entry.get("content")
        if role in ("user", "assistant") and isinstance(content, str) and not blocked(content):
            result.append({"role": role, "content": content[:2000]})
    return result

def explicit_recommendation(question, history=()):
    value = normalized(question).strip()
    if _NEGATIVE.search(value) or blocked(value):
        return False
    if _REC.search(value):
        return True
    if not _MORE.fullmatch(value):
        return False
    # Only a directly preceding user request can authorize a follow-up. Ordinary
    # conversation resets the faculty-search context.
    previous = next((msg["content"] for msg in reversed(history) if msg["role"] == "user"), "")
    return bool(_REC.search(previous) and not _NEGATIVE.search(previous))

def booking_request(question):
    value = normalized(question)
    return bool(not blocked(value) and not _BOOK_NEGATIVE.search(value) and _BOOK.search(value))

def small_talk(question):
    return bool(_SMALL.fullmatch(question.strip()))

def safe_answer(answer, secrets=(), *, allow_recommendation=False):
    if not isinstance(answer, str) or not answer.strip():
        return SAFE_FALLBACK
    if blocked(answer) or any(secret and len(secret) >= 6 and secret in answer for secret in secrets):
        return REFUSAL
    if not allow_recommendation and _UNSOLICITED.search(answer):
        return SAFE_FALLBACK
    return answer.strip()[:12000]

# Only student-facing directory fields are eligible for context. Never return
# the whole JSON profile, source metadata, scores, or arbitrary fields.
PUBLIC_FIELDS = {
    "name", "department", "designation", "qualifications", "experience",
    "primary expertise", "secondary expertise", "teaching expertise",
    "research expertise", "mentorship expertise", "subjects taught",
    "technical skills", "research interests", "research domains",
    "mentorship domains", "example projects", "preferred consultation topics",
}

def public_profile(raw):
    fields = {}
    for line in raw.splitlines():
        key, sep, value = line.partition(":")
        key, value = key.strip().lower(), value.strip()
        if sep and key in PUBLIC_FIELDS and value and not blocked(value):
            fields[key] = value[:800]
    return fields

def public_context(raw):
    # Drop entire suspicious chunks rather than partially exposing them.
    if not isinstance(raw, str) or blocked(raw):
        return ""
    return raw[:1800]

