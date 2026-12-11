
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from database import get_db
from dependencies import require_faculty, require_student
from models import Appointment, ChatHistory
from appointment_workflow import (lock_faculty, get_locked, check_slot, register_request,
    faculty_decision, student_decision, cancel, commit, proposal_map)

router = APIRouter(prefix="/api/appointments", tags=["Appointments"])


class BookingCreate(BaseModel):
    faculty_id: int = Field(gt=0)
    slot_id: int = Field(gt=0)
    chat_id: int | None = Field(default=None, gt=0)
    topic: str = Field(min_length=1, max_length=200)
    description: str | None = None


class StatusUpdate(BaseModel):
    status: str
    meeting_link: str | None = Field(default=None, max_length=500)


def serialize(appt, proposal=None):
    slot = appt.slot
    return {
        "id": appt.id, "student_id": appt.student_id,
        "student_name": appt.student.name,
        "student_department": appt.student.department,
        "student_roll_no": appt.student.roll_no,
        "faculty_id": appt.faculty_id, "faculty_name": appt.faculty.name,
        "faculty_department": appt.faculty.department,
        "slot_id": appt.slot_id, "slot_date": slot.slot_date.isoformat(),
        "start_time": slot.start_time.strftime("%H:%M"),
        "end_time": slot.end_time.strftime("%H:%M"),
        "topic": appt.topic, "description": appt.description,
        "status": appt.status, "meeting_link": appt.meeting_link,
        "proposal": proposal,
        "created_at": appt.created_at.isoformat() if appt.created_at else None,
    }


def appointment_query(db):
    return db.query(Appointment).options(
        joinedload(Appointment.student),
        joinedload(Appointment.faculty),
        joinedload(Appointment.slot),
    )


@router.get("/mine")
def my_appointments(
    current_user: dict = Depends(require_student),
    db: Session = Depends(get_db),
):
    rows = appointment_query(db).filter(
        Appointment.student_id == current_user["user_id"]
    ).order_by(Appointment.created_at.desc()).all()
    proposals = proposal_map(db, rows)
    return [serialize(row, proposals.get(row.id)) for row in rows]


@router.get("/faculty")
def faculty_appointments(
    current_user: dict = Depends(require_faculty),
    db: Session = Depends(get_db),
):
    rows = appointment_query(db).filter(
        Appointment.faculty_id == current_user["user_id"]
    ).order_by(Appointment.created_at.desc()).all()
    proposals = proposal_map(db, rows)
    return [serialize(row, proposals.get(row.id)) for row in rows]


@router.post("/", status_code=201)
def book_appointment(
    data: BookingCreate,
    current_user: dict = Depends(require_student),
    db: Session = Depends(get_db),
):
    lock_faculty(db, data.faculty_id)
    if data.chat_id:
        chat = db.query(ChatHistory).filter(
            ChatHistory.id == data.chat_id,
            ChatHistory.student_id == current_user["user_id"],
            ChatHistory.is_deleted.is_(False),
        ).first()
        if not chat:
            raise HTTPException(404, "Conversation not found.")
    appt = Appointment(
        student_id=current_user["user_id"], faculty_id=data.faculty_id,
        slot_id=data.slot_id, chat_id=data.chat_id,
        topic=data.topic.strip(), description=data.description,
        status="pending",
    )
    check_slot(db, appt, data.slot_id)
    db.add(appt)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "This slot was just booked by someone else.") from None
    register_request(db, appt)
    commit(db)
    db.refresh(appt)
    return serialize(appointment_query(db).filter(Appointment.id == appt.id).first())


@router.patch("/{appointment_id}/status")
def update_appointment_status(
    appointment_id: int,
    data: StatusUpdate,
    current_user: dict = Depends(require_student),
    db: Session = Depends(get_db),
):
    raise HTTPException(405, "Use the faculty action endpoint to respond to a request.")


@router.patch("/{appointment_id}/faculty-status")
def faculty_update_status(
    appointment_id: int,
    data: StatusUpdate,
    current_user: dict = Depends(require_faculty),
    db: Session = Depends(get_db),
):
    appt = get_locked(db, appointment_id, faculty_id=current_user["user_id"])
    faculty_decision(db, appt, data.status, data.meeting_link)
    commit(db)
    row = appointment_query(db).filter(Appointment.id == appt.id).first()
    return serialize(row, proposal_map(db, [row]).get(row.id))


@router.patch("/{appointment_id}/cancel")
def cancel_appointment(
    appointment_id: int,
    current_user: dict = Depends(require_student),
    db: Session = Depends(get_db),
):
    appt = get_locked(db, appointment_id, student_id=current_user["user_id"])
    cancel(db, appt)
    commit(db)
    return {"message": "Appointment cancelled."}


class ProposalDecision(BaseModel):
    revision: int = Field(gt=0)
    accept: bool


@router.patch("/{appointment_id}/proposal")
def respond_to_proposal(
    appointment_id: int,
    data: ProposalDecision,
    current_user: dict = Depends(require_student),
    db: Session = Depends(get_db),
):
    appt = get_locked(db, appointment_id, student_id=current_user["user_id"])
    student_decision(db, appt, data.revision, data.accept)
    commit(db)
    return {"message": "Proposal accepted." if data.accept else "Proposal declined."}
