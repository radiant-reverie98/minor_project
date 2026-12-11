"""Authenticated student controls and read-only in-app notices."""
import os
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import httpx
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from agent_profile import clean_preferences, load_profile, profile_view
from bodhi_contract import validate_payload
from database import get_db
from dependencies import require_student
from models import Appointment, AvailabilitySlot, Faculty, StudentAgentProfile

router = APIRouter(prefix="/api/student/agent", tags=["Bodhi Agent"])

class Preferences(BaseModel):
    enabled: bool = False
    opportunities_enabled: bool = False
    preferences: dict[str, str] = Field(default_factory=dict, max_length=4)

def appointment_notices(db, student_id):
    now = datetime.now(ZoneInfo("Asia/Kolkata"))
    today = now.date()
    rows = db.query(Appointment, AvailabilitySlot, Faculty.name).join(
        AvailabilitySlot, AvailabilitySlot.id == Appointment.slot_id
    ).join(Faculty, Faculty.id == Appointment.faculty_id).filter(
        Appointment.student_id == student_id,
        Appointment.status.in_(["pending", "confirmed"]),
        AvailabilitySlot.slot_date.between(today, today + timedelta(days=7)),
    ).order_by(AvailabilitySlot.slot_date, AvailabilitySlot.start_time).limit(20).all()
    return [{"faculty": name, "date": slot.slot_date.isoformat(),
             "time": slot.start_time.strftime("%H:%M"), "status": appt.status}
            for appt, slot, name in rows
            if slot.slot_date > today or slot.start_time >= now.time()]

@router.get("/overview")
def overview(user=Depends(require_student), db: Session = Depends(get_db)):
    profile, ready = load_profile(db, user["user_id"])
    return {**profile_view(profile, ready), "notices": appointment_notices(db, user["user_id"])}

@router.put("/preferences")
def save_preferences(data: Preferences, user=Depends(require_student), db: Session = Depends(get_db)):
    profile, ready = load_profile(db, user["user_id"])
    if not ready:
        raise HTTPException(503, "Preference storage is not set up yet.")
    try:
        values = clean_preferences(data.preferences)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None
    if profile is None:
        profile = StudentAgentProfile(student_id=user["user_id"])
        db.add(profile)
    profile.enabled = data.enabled
    profile.opportunities_enabled = data.opportunities_enabled and data.enabled
    profile.preferences = values if data.enabled else {}
    db.commit()
    db.refresh(profile)
    return profile_view(profile, True)

@router.delete("/preferences")
def delete_preferences(user=Depends(require_student), db: Session = Depends(get_db)):
    profile, ready = load_profile(db, user["user_id"])
    if profile:
        db.delete(profile)
        db.commit()
    return profile_view(None, ready)

@router.get("/opportunities")
def opportunities(user=Depends(require_student), db: Session = Depends(get_db)):
    profile, ready = load_profile(db, user["user_id"])
    if not ready or not profile or not profile.enabled or not profile.opportunities_enabled:
        return {"answer": ""}
    try:
        token = os.getenv("AI_SERVICE_TOKEN", "")
        with httpx.Client(timeout=float(os.getenv("AI_TIMEOUT_SECONDS", "90"))) as client:
            response = client.post(os.getenv("AI_SERVICE_URL", "http://127.0.0.1:8001/chat"),
                headers={"X-AI-Service-Token": token} if token else {},
                json={"session_id": "opportunity-digest", "question":
                    "What university scholarships, workshops, placement opportunities or upcoming deadlines are supported by the university references? Do not invent current events.",
                    "preferences": profile.preferences or {}, "chat_history": []})
            response.raise_for_status()
            intent, answer, _ = validate_payload(response.json())
        return {"answer": answer if intent == "opportunities" else "No verified opportunity digest is available right now."}
    except (httpx.HTTPError, ValueError):
        raise HTTPException(503, "Opportunity digest is temporarily unavailable.") from None
