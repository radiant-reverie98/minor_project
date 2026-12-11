import os
import re
from datetime import date, datetime, timedelta
from typing import Optional, Literal
from zoneinfo import ZoneInfo

import httpx
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from agent_profile import load_profile
from agent_planning import scheduling_window, filter_slots, appointment_query_requested
from routers.agent import appointment_notices
from bodhi_contract import NO_MATCH, match_active_faculty, validate_payload
from database import get_db
from dependencies import require_student
from models import Appointment, AvailabilitySlot, ChatHistory, ChatMessage, Faculty

router = APIRouter(prefix="/api/student/chats", tags=["Student Chats"])

AI_SERVICE_URL = os.getenv("AI_SERVICE_URL", "http://127.0.0.1:8001/chat")
AI_TIMEOUT_SECONDS = float(os.getenv("AI_TIMEOUT_SECONDS", "90"))
AI_SERVICE_TOKEN = os.getenv("AI_SERVICE_TOKEN", "")
MAX_HISTORY_MESSAGES = 10


class CreateChatRequest(BaseModel):
    title: str = Field(default="New Conversation", min_length=1, max_length=255)


class RenameChatRequest(BaseModel):
    title: str = Field(min_length=1, max_length=255)


class Attachment(BaseModel):
    kind: Literal["pdf", "text"]
    data: str = Field(min_length=1, max_length=2796204)


class CreateMessageRequest(BaseModel):
    content: str = Field(min_length=1, max_length=10000)
    attachment: Attachment | None = None


class ChatResponse(BaseModel):
    id: int
    title: str
    summary: Optional[str] = None
    status: str
    created_at: datetime
    updated_at: datetime


class MessageResponse(BaseModel):
    id: int
    chat_id: int
    role: str
    content: str
    created_at: datetime
    message_metadata: Optional[dict] = None


class SendMessageResponse(BaseModel):
    user_message: MessageResponse
    assistant_message: MessageResponse


def get_owned_chat(db: Session, chat_id: int, student_id: int) -> ChatHistory:
    chat = (
        db.query(ChatHistory)
        .filter(
            ChatHistory.id == chat_id,
            ChatHistory.student_id == student_id,
            ChatHistory.is_deleted.is_(False),
        )
        .first()
    )
    if chat is None:
        raise HTTPException(status_code=404, detail="Conversation not found")
    if chat.status != "open":
        raise HTTPException(status_code=409, detail="This conversation is closed")
    return chat


def normalize_name(value: str) -> str:
    value = re.sub(r"^(dr|prof|professor)\.?\s*", "", value.strip().lower())
    return re.sub(r"[^a-z0-9]", "", value)


def latest_recommendations(messages):
    for message in reversed(messages):
        if message.role == "assistant":
            metadata = message.message_metadata or {}
            return (metadata.get("faculty_recommendations") or []) if metadata.get("intent") in {"faculty_recommendation", "booking"} else []
    return []


def latest_booking_faculty(messages):
    for message in reversed(messages):
        if message.role == "assistant":
            faculty = (message.message_metadata or {}).get("faculty_booking")
            return faculty.get("id") if faculty else None
    return None


def latest_assistant_text(messages):
    for message in reversed(messages):
        if message.role == "assistant":
            return message.content or ""
    return ""


def resolve_pronoun_target(assistant_text, faculty_rows):
    # If a reply lists several faculty, resolve "him" using the uniquely
    # named faculty in its final recommendation sentence.
    sentences = re.split(r"(?<=[.!?])\s+", assistant_text.strip())
    if not sentences:
        return None
    matches = [
        person for person in faculty_rows
        if normalize_name(person.name) in normalize_name(sentences[-1])
    ]
    return matches[0] if len(matches) == 1 else None


def resolve_booking_faculty(content, recommendations, faculty_rows, previous_booking_id=None, previous_assistant_text=''):
    normalized_content = normalize_name(content)
    named = [
        person for person in faculty_rows
        if normalize_name(person.name) in normalized_content
    ]
    if len(named) == 1:
        return named[0]
    if len(named) > 1:
        return None

    if previous_booking_id and (
        re.search(r"\b(him|her|them|his|their|that faculty member|that professor)\b", content.lower())
        or re.search(r"\b(first|second|third|1st|2nd|3rd)\s+slot\b", content.lower())
        or re.search(r"\b(availability|available slots|free slots)\b", content.lower())
    ):
        previous = next((p for p in faculty_rows if p.id == previous_booking_id), None)
        if previous:
            return previous


    if re.search(r"\b(him|her|them|his|their)\b", content.lower()):
        target = resolve_pronoun_target(previous_assistant_text, faculty_rows)
        if target:
            return target

    # Resolve conversational references such as "book him" from the last
    # recommendation card, using its database ID rather than guessing a name.
    if re.search(r"\b(him|her|them|that teacher|that professor|the recommended)\b", content.lower()):
        recommended_ids = [item.get("id") for item in recommendations if item.get("id")]
        if len(recommended_ids) == 1:
            return next((p for p in faculty_rows if p.id == recommended_ids[0]), None)

    return None


def faculty_card(person):
    return {
        "id": person.id,
        "name": person.name,
        "department": person.department,
        "designation": person.designation,
        "expertise": person.expertise,
    }


@router.post("/", response_model=ChatResponse, status_code=status.HTTP_201_CREATED)
def create_chat(
    chat_data: CreateChatRequest,
    current_user: dict = Depends(require_student),
    db: Session = Depends(get_db),
):
    chat = ChatHistory(
        student_id=current_user["user_id"],
        title=chat_data.title.strip() or "New Conversation",
    )
    db.add(chat)
    db.commit()
    db.refresh(chat)
    return chat


@router.get("/", response_model=list[ChatResponse])
def list_my_chats(
    current_user: dict = Depends(require_student),
    db: Session = Depends(get_db),
):
    return (
        db.query(ChatHistory)
        .filter(
            ChatHistory.student_id == current_user["user_id"],
            ChatHistory.is_deleted.is_(False),
        )
        .order_by(ChatHistory.updated_at.desc(), ChatHistory.id.desc())
        .all()
    )


@router.delete("/")
def hide_all_chats(
    current_user: dict = Depends(require_student),
    db: Session = Depends(get_db),
):
    """Hide all of the current student's conversations without deleting records or messages."""
    chats = (
        db.query(ChatHistory)
        .filter(
            ChatHistory.student_id == current_user["user_id"],
            ChatHistory.is_deleted.is_(False),
        )
        .all()
    )
    for chat in chats:
        chat.is_deleted = True
    db.commit()
    return {
        "message": "All conversations were hidden from your chat list.",
        "hidden_count": len(chats),
    }


@router.patch("/{chat_id}", response_model=ChatResponse)
def rename_chat(
    chat_id: int,
    chat_data: RenameChatRequest,
    current_user: dict = Depends(require_student),
    db: Session = Depends(get_db),
):
    """Rename one of the current student's visible conversations."""
    title = chat_data.title.strip()
    if not title:
        raise HTTPException(status_code=422, detail="Conversation name cannot be empty")

    chat = (
        db.query(ChatHistory)
        .filter(
            ChatHistory.id == chat_id,
            ChatHistory.student_id == current_user["user_id"],
            ChatHistory.is_deleted.is_(False),
        )
        .first()
    )
    if chat is None:
        raise HTTPException(status_code=404, detail="Conversation not found")

    chat.title = title
    db.commit()
    db.refresh(chat)
    return chat


@router.delete("/{chat_id}")
def hide_chat(
    chat_id: int,
    current_user: dict = Depends(require_student),
    db: Session = Depends(get_db),
):
    """Hide a conversation from the student's list without deleting its records."""
    chat = (
        db.query(ChatHistory)
        .filter(
            ChatHistory.id == chat_id,
            ChatHistory.student_id == current_user["user_id"],
            ChatHistory.is_deleted.is_(False),
        )
        .first()
    )
    if chat is None:
        raise HTTPException(status_code=404, detail="Conversation not found")

    chat.is_deleted = True
    db.commit()
    return {"message": "Conversation hidden from your chat list."}


@router.get("/{chat_id}/messages", response_model=list[MessageResponse])
def list_chat_messages(
    chat_id: int,
    current_user: dict = Depends(require_student),
    db: Session = Depends(get_db),
):
    get_owned_chat(db, chat_id, current_user["user_id"])
    return (
        db.query(ChatMessage)
        .filter(ChatMessage.chat_id == chat_id)
        .order_by(ChatMessage.created_at.asc(), ChatMessage.id.asc())
        .all()
    )


@router.post(
    "/{chat_id}/messages",
    response_model=SendMessageResponse,
    status_code=status.HTTP_201_CREATED,
)
def send_chat_message(
    chat_id: int,
    message_data: CreateMessageRequest,
    current_user: dict = Depends(require_student),
    db: Session = Depends(get_db),
):
    chat = get_owned_chat(db, chat_id, current_user["user_id"])
    content = message_data.content.strip()
    if not content:
        raise HTTPException(status_code=422, detail="Message cannot be empty")

    # Read prior turns before inserting the new user message.
    previous_messages = (
        db.query(ChatMessage)
        .filter(ChatMessage.chat_id == chat.id)
        .order_by(ChatMessage.created_at.desc(), ChatMessage.id.desc())
        .limit(MAX_HISTORY_MESSAGES)
        .all()
    )
    previous_messages.reverse()
    history = [
        {"role": msg.role, "content": msg.content}
        for msg in previous_messages
        if msg.role in ("user", "assistant")
    ]

    profile, _ = load_profile(db, current_user["user_id"])
    preferences = dict(profile.preferences or {}) if profile and profile.enabled else {}
    user_message = ChatMessage(chat_id=chat.id, role="user", content=content)
    db.add(user_message)
    chat.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(user_message)

    try:
        with httpx.Client(timeout=AI_TIMEOUT_SECONDS) as client:
            ai_response = client.post(
                AI_SERVICE_URL,
                headers={"X-AI-Service-Token": AI_SERVICE_TOKEN} if AI_SERVICE_TOKEN else {},
                json={
                    "session_id": str(chat.id),
                    "question": content,
                    "chat_history": history,
                    **({"preferences": preferences} if preferences else {}),
                    **({"attachment": message_data.attachment.model_dump()} if message_data.attachment else {}),
                },
            )
            ai_response.raise_for_status()
            payload = ai_response.json()
            intent, answer, rag_matches = validate_payload(payload)

    except httpx.TimeoutException:
        raise HTTPException(
            status_code=504,
            detail="Bodhi took too long to respond. Your message was saved; please try again.",
        )
    except httpx.HTTPStatusError:
        raise HTTPException(
            status_code=502,
            detail="Bodhi is temporarily unavailable. Your message was saved; please try again.",
        )
    except (httpx.HTTPError, ValueError, KeyError):
        raise HTTPException(
            status_code=502,
            detail="Could not get a response from Bodhi. Your message was saved; please try again.",
        )

    # Handle appointment intent in the application backend, not through RAG.
    # This keeps faculty identity and booking actions tied to real DB records.
    if intent == "booking" and not message_data.attachment:

        faculty_rows = db.query(Faculty).filter(Faculty.is_active.is_(True)).all()
        recommendations = latest_recommendations(previous_messages)
        faculty = resolve_booking_faculty(
            content, recommendations, faculty_rows,
            latest_booking_faculty(previous_messages), latest_assistant_text(previous_messages)
        )

        if faculty is None:
            if len(recommendations) > 1 and not re.search(r"\b(dr\.?|professor|prof\.)\b", content.lower()):
                answer = "Which faculty member would you like to book with? Please mention their name or choose one of the recommended faculty cards."
            else:
                answer = "I couldn't match that name to an active faculty account. Please check the faculty member's name or choose them from the recommended faculty cards."
            metadata = {"intent": "booking"}
            if recommendations:
                metadata["faculty_recommendations"] = recommendations
        else:
            now = datetime.now(ZoneInfo("Asia/Kolkata"))
            from_date = now.date()
            to_date = from_date + timedelta(days=30)
            slots = db.query(AvailabilitySlot).filter(
                AvailabilitySlot.faculty_id == faculty.id,
                AvailabilitySlot.slot_date.between(from_date, to_date),
                AvailabilitySlot.is_available.is_(True),
                ~AvailabilitySlot.appointments.any(
                    Appointment.status.in_(["pending", "confirmed", "completed"])
                ),
            ).order_by(
                AvailabilitySlot.slot_date, AvailabilitySlot.start_time
            ).all()

            slots, window_error = filter_slots(slots, content, from_date, now.time())
            metadata = {
                "intent": "booking",
                "faculty_booking": faculty_card(faculty),
            }
            slot_match = re.search(r"\b(first|second|third|1st|2nd|3rd)\s+slot\b", content.lower())
            if window_error:
                answer = window_error
            elif slots and slot_match:
                slot_index = {"first": 0, "1st": 0, "second": 1, "2nd": 1, "third": 2, "3rd": 2}[slot_match.group(1)]
                if slot_index < len(slots):
                    metadata["preferred_slot_id"] = slots[slot_index].id
                    chosen = slots[slot_index]
                    answer = (
                        f"The requested slot for {faculty.name} is {chosen.slot_date.isoformat()} "
                        f"from {chosen.start_time.strftime('%H:%M')} to {chosen.end_time.strftime('%H:%M')}. "
                        "Review the preselected slot below and submit a request yourself. Only the faculty member can confirm it."
                    )
                else:
                    answer = f"{faculty.name} has only {len(slots)} available slot(s). Please choose one from the list below."
            elif slots:
                if any(scheduling_window(content, from_date)[:3]):
                    metadata["preferred_slot_id"] = slots[0].id
                answer = (
                    f"Absolutely! I found {faculty.name}. Use the Choose a slot button "
                    "below to view their available consultation times and send an appointment request."
                )
            else:
                answer = (
                    f"I found {faculty.name}, but no available slots match your request. You can check other times or choose another faculty member."
                )

        assistant_message = ChatMessage(
            chat_id=chat.id,
            role="assistant",
            content=answer,
            message_metadata=metadata,
        )
        db.add(assistant_message)
        chat.updated_at = datetime.utcnow()
        db.commit()
        db.refresh(assistant_message)
        return {"user_message": user_message, "assistant_message": assistant_message}

    # Only the authenticated backend resolves real faculty and reads availability.
    # Agent workflows cannot insert, reserve, cancel or confirm any appointment.
    metadata = {"intent": intent}
    if intent == "faculty_recommendation" and not message_data.attachment:
        faculty_rows = db.query(Faculty).filter(Faculty.is_active.is_(True)).all() if rag_matches else []
        recommendations = match_active_faculty(rag_matches, faculty_rows)
        now = datetime.now(ZoneInfo("Asia/Kolkata"))
        day, start, end, window_error = scheduling_window(content, now.date())
        schedule_requested = bool(day or start or end or window_error or re.search(r"\b(?:available|availability|free slots?)\b", content, re.I))
        compound_answer = answer if any(x in (payload.get("activity") or []) for x in ("academic_plan", "research_search")) else ""
        if schedule_requested and recommendations:
            if window_error:
                answer = window_error
                recommendations = []
            else:
                ids = [person["id"] for person in recommendations]
                slots = db.query(AvailabilitySlot).filter(
                    AvailabilitySlot.faculty_id.in_(ids),
                    AvailabilitySlot.slot_date.between(now.date(), now.date() + timedelta(days=30)),
                    AvailabilitySlot.is_available.is_(True),
                    ~AvailabilitySlot.appointments.any(Appointment.status.in_(["pending", "confirmed", "completed"])),
                ).order_by(AvailabilitySlot.slot_date, AvailabilitySlot.start_time).all()
                eligible, _ = filter_slots(slots, content, now.date(), now.time())
                first = {}
                for slot in eligible:
                    first.setdefault(slot.faculty_id, slot)
                recommendations = [person for person in recommendations if person["id"] in first]
                for person in recommendations:
                    slot = first[person["id"]]
                    person["suggested_slot"] = {"id": slot.id, "date": slot.slot_date.isoformat(),
                        "start": slot.start_time.strftime("%H:%M"), "end": slot.end_time.strftime("%H:%M")}
                metadata["activity"] = ["faculty_search", "availability_check"]
                answer = ("I found suitable faculty with available times matching your request. Review the options and send a request yourself; only faculty can approve."
                          if recommendations else "I couldn't find a suitable faculty member with an available slot at that time. Try a different day or time.")
        if recommendations:
            metadata["faculty_recommendations"] = recommendations
        elif window_error:
            answer = window_error
        elif not recommendations and (not schedule_requested or not rag_matches or "availability_check" not in metadata.get("activity", [])):
            answer = NO_MATCH
        if compound_answer and answer != compound_answer:
            answer = compound_answer + "\n\n" + answer
    elif intent == "appointments":
        if appointment_query_requested(content):
            metadata["appointment_notices"] = appointment_notices(db, current_user["user_id"])
            metadata["activity"] = ["appointment_lookup"]
            answer = ("Here are your upcoming appointments in the next seven days. Pending requests still require faculty approval."
                      if metadata["appointment_notices"] else "You have no upcoming pending or confirmed appointments in the next seven days.")
        else:
            answer = "Only the faculty member can approve or reject a request. You can review, cancel, or request an alternative appointment yourself in Meeting Center. I won't make any changes for you."
    activity = payload.get("activity")
    allowed_steps = {"faculty_search", "knowledge_search", "academic_plan", "research_search", "document_review"}
    if intent != "blocked" and isinstance(activity, list):
        metadata["activity"] = list(dict.fromkeys(metadata.get("activity", []) + [x for x in activity if isinstance(x, str) and x in allowed_steps]))[:5]
    if intent in {"research", "faculty_recommendation"} and "research_search" in metadata.get("activity", []):
        papers = payload.get("papers")
        if isinstance(papers, list):
            metadata["papers"] = [
                {"title": item["title"][:350], "doi": item["doi"], "year": item.get("year"),
                 "authors": [a[:100] for a in item.get("authors", [])[:4] if isinstance(a, str)] if isinstance(item.get("authors"), list) else []}
                for item in papers[:5] if isinstance(item, dict) and isinstance(item.get("title"), str)
                and isinstance(item.get("doi"), str) and re.fullmatch(r"10\.\d{4,9}/[A-Za-z0-9._;()/:+-]{1,220}", item["doi"])
            ]

    assistant_message = ChatMessage(
        chat_id=chat.id,
        role="assistant",
        content=answer.strip(),
        message_metadata=metadata,
    )
    db.add(assistant_message)
    chat.updated_at = datetime.utcnow()

    # Give a new conversation a useful title based on its first question.
    if chat.title == "New Conversation":
        chat.title = content[:60] + ("..." if len(content) > 60 else "")

    db.commit()
    db.refresh(assistant_message)

    return {
        "user_message": user_message,
        "assistant_message": assistant_message,
    }


