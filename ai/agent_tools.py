"""Bounded, read-only specialist tools. No database or appointment write access."""
import base64
import io
import re
from chat_policy import blocked

MAX_DOCUMENT_BYTES = 2 * 1024 * 1024
MAX_DOCUMENT_CHARS = 16000
DOI = re.compile(r"10\.\d{4,9}/[A-Za-z0-9._;()/:+-]{1,220}")

def clean_text(text, limit=300):
    value = " ".join(str(text or "").split())
    return value[:limit] if value and not blocked(value) else ""

def document_text(attachment, has_secret):
    """Extract a bounded, ephemeral PDF or UTF-8 document; never execute content."""
    if not attachment:
        return ""
    kind = attachment.get("kind")
    if kind not in {"pdf", "text"}:
        raise ValueError("Unsupported document")
    raw = base64.b64decode(attachment["data"], validate=True)
    if not raw or len(raw) > MAX_DOCUMENT_BYTES:
        raise ValueError("Invalid document size")
    if kind == "text":
        text = raw.decode("utf-8")
    else:
        if not raw.startswith(b"%PDF-"):
            raise ValueError("Invalid PDF")
        from pypdf import PdfReader
        reader = PdfReader(io.BytesIO(raw))
        if reader.is_encrypted or len(reader.pages) > 30:
            raise ValueError("Use an unencrypted PDF with at most 30 pages")
        parts, length = [], 0
        for page in reader.pages:
            part = (page.extract_text() or "")[:MAX_DOCUMENT_CHARS - length]
            parts.append(part)
            length += len(part)
            if length >= MAX_DOCUMENT_CHARS:
                break
        text = "\n".join(parts)
    safe = []
    for line in text[:MAX_DOCUMENT_CHARS].splitlines():
        if not blocked(line) and not has_secret(line):
            safe.append(line)
    return "\n".join(safe).strip()

def research_requested(question):
    return bool(re.search(r"\b(?:research papers?|academic papers?|literature review|scholarly articles?|find papers?|research articles?|research gaps?)\b", question, re.I))

def appointment_management_requested(question):
    return bool(re.search(r"\b(?:appointments?|consultations?|meetings?|reschedule|cancel)\b", question, re.I)
                and re.search(r"\b(?:my|upcoming|reschedule|cancel)\b", question, re.I))

def roadmap_requested(question):
    return bool(re.search(r"\b(?:roadmap|study plan|learning plan|learning path|study schedule)\b", question, re.I))

def opportunities_requested(question):
    return bool(re.search(r"\b(?:scholarships?|workshops?|placement opportunities|internship opportunities|academic events|upcoming deadlines)\b", question, re.I))

def fetch_papers(query):
    """Explicit public bibliographic queries only; no user history or identifiers."""
    import httpx
    query = clean_text(query, 200)
    if not query:
        return []
    with httpx.Client(timeout=8, follow_redirects=False) as client:
        response = client.get("https://api.crossref.org/works", params={
            "query.bibliographic": query, "rows": 5,
            "select": "DOI,title,author,published,container-title",
        }, headers={"User-Agent": "FacultyConnect-AcademicResearch/1.0"})
        response.raise_for_status()
        items = response.json().get("message", {}).get("items", [])
    papers = []
    for item in items[:5]:
        doi = item.get("DOI", "")
        title = clean_text((item.get("title") or [""])[0], 350)
        if not isinstance(doi, str) or not DOI.fullmatch(doi) or not title:
            continue
        date_parts = item.get("published", {}).get("date-parts", [[]])
        year = date_parts[0][0] if date_parts and date_parts[0] else None
        authors = [clean_text(" ".join([a.get("given", ""), a.get("family", "")]), 100)
                   for a in (item.get("author") or [])[:4] if isinstance(a, dict)]
        papers.append({"title": title, "doi": doi, "year": year if isinstance(year, int) else None,
                       "authors": [a for a in authors if a], "venue": clean_text((item.get("container-title") or [""])[0], 150)})
    return papers
