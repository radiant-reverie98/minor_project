import hmac
import ipaddress
import logging
import os
from typing import Literal

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from rag_chat import respond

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

class ChatRequest(BaseModel):
    session_id: str = Field(min_length=1, max_length=100)
    question: str = Field(min_length=1, max_length=10000)
    chat_history: list[HistoryMessage] = Field(default_factory=list, max_length=10)

class FacultyMatch(BaseModel):
    name: str = Field(min_length=1, max_length=800)

class ChatResult(BaseModel):
    session_id: str
    intent: Literal["conversation", "university", "faculty_info", "faculty_recommendation", "booking", "blocked"]
    answer: str
    faculty_matches: list[FacultyMatch] = Field(default_factory=list, max_length=3)

@app.post("/chat", response_model=ChatResult, dependencies=[Depends(require_service_access)])
def chat(request: ChatRequest):
    try:
        result = respond(request.question, [
            {"role": item.role, "content": item.content} for item in request.chat_history
        ])
        return ChatResult(session_id=request.session_id, **result)
    except Exception:
        # Do not log raw student messages, prompts, provider errors or credentials.
        logger.warning("Bodhi request failed")
        raise HTTPException(status_code=503, detail="Bodhi couldn't respond right now. Please try again.") from None

@app.get("/")
def home():
    return {"message": "Bodhi AI API is running"}
