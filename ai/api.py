import hmac
import ipaddress
import logging
import os
from datetime import date
from typing import Literal

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from rag_chat import respond
from appointment_window import extract

load_dotenv()
logger = logging.getLogger(__name__)
app = FastAPI(title="Bodhi AI API")

def require_service_access(request: Request):
    """Backend-only access; local development works without a new secret."""
    token = os.getenv("AI_SERVICE_TOKEN", "")
    supplied = request.headers.get("X-AI-Service-Token", "")
    if token:
        allowed = hmac.compare_digest(token.encode(), supplied.encode())
    else:
        try:
            allowed = bool(request.client and ipaddress.ip_address(request.client.host).is_loopback)
        except ValueError:
            allowed = False
    if not allowed:
        raise HTTPException(status_code=403, detail="Access denied.")

@app.exception_handler(RequestValidationError)
async def validation_error(_request: Request, _exc: RequestValidationError):
    # FastAPI's default validation error can echo submitted sensitive text.
    return JSONResponse(status_code=422, content={"detail": "Invalid chat request."})

class HistoryMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(max_length=12000)

class Attachment(BaseModel):
    kind: Literal["pdf", "text"]
    data: str = Field(min_length=1, max_length=2796204)

class ChatRequest(BaseModel):
    session_id: str = Field(min_length=1, max_length=100)
    question: str = Field(min_length=1, max_length=10000)
    chat_history: list[HistoryMessage] = Field(default_factory=list, max_length=10)
    preferences: dict[str, str] | None = Field(default=None, max_length=4)
    attachment: Attachment | None = None

class FacultyMatch(BaseModel):
    name: str = Field(min_length=1, max_length=800)

class DirectoryPerson(BaseModel):
    name: str = Field(min_length=1, max_length=90)
    role: Literal["tpo", "assistant_tpo", "hod", "admissions"]
    department: str | None = Field(default=None, max_length=100)
    office: str | None = Field(default=None, max_length=140)
    ambiguous: bool = False

class ChatResult(BaseModel):
    session_id: str
    intent: Literal["conversation", "university", "faculty_info", "faculty_recommendation", "booking", "roadmap", "research", "opportunities", "appointments", "blocked"]
    answer: str
    faculty_matches: list[FacultyMatch] = Field(default_factory=list, max_length=3)
    directory_person: DirectoryPerson | None = None
    activity: list[str] | None = None
    papers: list[dict] | None = None

@app.post("/chat", response_model=ChatResult, response_model_exclude_none=True, dependencies=[Depends(require_service_access)])
def chat(request: ChatRequest):
    try:
        options = {}
        if request.preferences:
            options["preferences"] = request.preferences
        if request.attachment:
            options["attachment"] = request.attachment.model_dump()
        result = respond(request.question, [
            {"role": item.role, "content": item.content} for item in request.chat_history
        ], **options)
        return ChatResult(session_id=request.session_id, **result)
    except Exception:
        # Do not log raw student messages, prompts, provider errors or credentials.
        logger.warning("Bodhi request failed")
        raise HTTPException(status_code=503, detail="Bodhi couldn't respond right now. Please try again.") from None

@app.get("/")
def home():
    return {"message": "Bodhi AI API is running"}



class AppointmentWindowRequest(BaseModel):
    question: str = Field(min_length=1, max_length=500)
    today: date

@app.post("/appointment-window", dependencies=[Depends(require_service_access)])
def appointment_window(request: AppointmentWindowRequest):
    try:
        return extract(request.question, request.today)
    except Exception:
        logger.warning("Appointment window extraction failed")
        raise HTTPException(503, "Could not interpret the requested time.") from None
