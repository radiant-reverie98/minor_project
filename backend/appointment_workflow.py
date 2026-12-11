"""One appointment mutation boundary for dashboard and verified WhatsApp actions."""
from datetime import timedelta
from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy import inspect, or_
from models import Appointment, AvailabilitySlot, Faculty, Student, WhatsAppWorkflow, WhatsAppOutbox, EmailOutbox
from whatsapp_protocol import enabled, config, utcnow, localnow, slot_start_utc, reminder_due

from email_protocol import queue_delivery_mode, notification_specs

ACTIVE = ("pending", "confirmed", "completed")

def lock_faculty(db, faculty_id):
    faculty = db.query(Faculty).filter(Faculty.id == faculty_id).with_for_update().populate_existing().first()
    if not faculty or not faculty.is_active:
        raise HTTPException(404, "Faculty member not found.")
    return faculty

def get_locked(db, appointment_id, faculty_id=None, student_id=None):
    q = db.query(Appointment).filter(Appointment.id == appointment_id)
    if faculty_id is not None:
        q = q.filter(Appointment.faculty_id == faculty_id)
    if student_id is not None:
        q = q.filter(Appointment.student_id == student_id)
    appt = q.first()
    if not appt:
        raise HTTPException(404, "Appointment not found.")
    lock_faculty(db, appt.faculty_id)
    appt = q.with_for_update().populate_existing().first()
    if not appt:
        raise HTTPException(404, "Appointment not found.")
    return appt

def workflow(db, appt_id, lock=False):
    if not enabled() and not inspect(db.connection()).has_table(WhatsAppWorkflow.__tablename__):
        return None
    q = db.query(WhatsAppWorkflow).filter_by(appointment_id=appt_id)
    return (q.with_for_update().populate_existing() if lock else q).first()

def enqueue(db, key, recipient, kind, appointment_id=None, payload=None, due=None):
    db.add(WhatsAppOutbox(dedupe_key=key, recipient=recipient, kind=kind,
        appointment_id=appointment_id, payload=payload or {}, due_at=due or utcnow()))

def register_request(db, appt):
    if not enabled():
        return
    try:
        c = config()
    except ValueError:
        raise HTTPException(503, "WhatsApp development settings are incomplete.") from None
    db.add(WhatsAppWorkflow(appointment_id=appt.id, recipient=c.recipient, revision=1, options=[]))
    enqueue(db, f"request:{appt.id}", c.recipient, "request", appt.id)

def invalidate(wf):
    if wf:
        wf.revision += 1
        wf.options = []
        wf.proposed_slot_id = None

def check_slot(db, appt, slot_id):
    """Lock candidate and recheck current occupancy, including overlapping slots."""
    slot = db.query(AvailabilitySlot).filter(
        AvailabilitySlot.id == slot_id, AvailabilitySlot.faculty_id == appt.faculty_id,
        AvailabilitySlot.is_available.is_(True),
    ).with_for_update().populate_existing().first()
    if not slot or slot_start_utc(slot) <= utcnow():
        raise HTTPException(409, "That time is no longer available.")
    # Faculty row is locked by caller. The DB's generated unique key is
    # the final defense against an exact-slot collision.
    # Serialize the student's reservations too, so two different faculty
    # cannot simultaneously confirm overlapping meetings for one student.
    student = db.query(Student).filter(Student.id == appt.student_id).with_for_update().populate_existing().first()
    if not student or not student.is_active:
        raise HTTPException(409, "Student account is unavailable.")
    conflicts = db.query(Appointment.id).join(AvailabilitySlot, Appointment.slot_id == AvailabilitySlot.id).filter(
        Appointment.id != (appt.id or 0),
        or_(Appointment.faculty_id == appt.faculty_id, Appointment.student_id == appt.student_id),
        Appointment.status.in_(ACTIVE),
        AvailabilitySlot.slot_date == slot.slot_date,
        AvailabilitySlot.start_time < slot.end_time,
        AvailabilitySlot.end_time > slot.start_time,
    ).with_for_update().first()
    if conflicts:
        raise HTTPException(409, "That time has already been reserved.")
    return slot

def schedule_confirmation_notifications(db, appt, wf, slot):
    # Both channels enqueue within the same appointment transaction.
    # Email does not depend on WhatsApp being enabled.
    for spec in notification_specs(appt, slot, queue_delivery_mode(), utcnow()):
        db.add(EmailOutbox(**spec))
    schedule_reminder(db, appt, wf, slot)

def schedule_reminder(db, appt, wf, slot):
    if wf and slot_start_utc(slot) > utcnow():
        enqueue(db, f"reminder:{appt.id}:{wf.revision}", wf.recipient, "reminder",
            appt.id, {"slot_id": slot.id, "revision": wf.revision},
            max(utcnow(), reminder_due(slot)))

def faculty_decision(db, appt, status, meeting_link=None):
    wf = workflow(db, appt.id, lock=True)
    if status in ("confirmed", "rejected"):
        if appt.status != "pending":
            raise HTTPException(409, "Only pending requests can be answered.")
        if status == "confirmed" and wf and wf.proposed_slot_id:
            raise HTTPException(409, "A new time is awaiting the student's decision.")
    elif status == "completed":
        if appt.status != "confirmed":
            raise HTTPException(409, "Only confirmed appointments can be completed.")
    else:
        raise HTTPException(422, "Choose confirm, reject, or complete.")
    slot = check_slot(db, appt, appt.slot_id) if status == "confirmed" else None
    appt.status = status
    if meeting_link is not None:
        appt.meeting_link = meeting_link
    invalidate(wf)
    if slot:
        schedule_confirmation_notifications(db, appt, wf, slot)

def propose(db, appt, wf, slot_id):
    if appt.status != "pending" or not wf or slot_id == appt.slot_id:
        raise HTTPException(409, "Only a pending request can receive a different time.")
    if slot_id not in (wf.options or []):
        raise HTTPException(409, "Please select a current offered slot.")
    slot = check_slot(db, appt, slot_id)
    invalidate(wf)
    wf.proposed_slot_id = slot.id
    return slot

def student_decision(db, appt, revision, accept):
    wf = workflow(db, appt.id, lock=True)
    if appt.status != "pending" or not wf or not wf.proposed_slot_id or wf.revision != revision:
        raise HTTPException(409, "This proposal is no longer current. Refresh your dashboard.")
    if accept:
        slot = check_slot(db, appt, wf.proposed_slot_id)
        appt.slot_id = slot.id
        appt.status = "confirmed"  # faculty explicitly proposed this exact time
        invalidate(wf)
        schedule_confirmation_notifications(db, appt, wf, slot)
        result = "accepted"
    else:
        invalidate(wf)
        result = "declined"
    # Notify faculty about the student's decision only when its conversation
    # is still open; no unsolicited free-form message outside the window.
    enqueue(db, f"student:{appt.id}:{wf.revision}", wf.recipient, "decision", appt.id,
            {"result": result, "revision": wf.revision})
    return result

def cancel(db, appt):
    if appt.status not in ("pending", "confirmed"):
        raise HTTPException(409, "This appointment can no longer be cancelled.")
    appt.status = "cancelled"
    invalidate(workflow(db, appt.id, lock=True))

def commit(db):
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "The appointment changed or the slot was just reserved. Refresh and retry.") from None

def proposal_map(db, rows):
    if not rows or (not enabled() and not inspect(db.connection()).has_table(WhatsAppWorkflow.__tablename__)):
        return {}
    wfs = db.query(WhatsAppWorkflow).filter(WhatsAppWorkflow.appointment_id.in_([a.id for a in rows]),
                                           WhatsAppWorkflow.proposed_slot_id.is_not(None)).all()
    ids = [w.proposed_slot_id for w in wfs]
    slots = {s.id: s for s in db.query(AvailabilitySlot).filter(AvailabilitySlot.id.in_(ids)).all()} if ids else {}
    result = {}
    for wf in wfs:
        slot = slots.get(wf.proposed_slot_id)
        if slot:
            result[wf.appointment_id] = {"revision": wf.revision, "slot_id": slot.id,
                "slot_date": slot.slot_date.isoformat(), "start_time": slot.start_time.strftime("%H:%M"),
                "end_time": slot.end_time.strftime("%H:%M")}
    return result
