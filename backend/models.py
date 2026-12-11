from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Column,
    Computed,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    Time,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.mysql import TINYINT
from sqlalchemy.orm import relationship

# Keep this import if database.py is in the same backend package/directory.
from database import Base


# =====================================================
# TABLE 1: STUDENTS
# =====================================================

class Student(Base):
    __tablename__ = "students"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(100), nullable=False)
    email = Column(String(255), nullable=False, unique=True)
    password_hash = Column(String(255), nullable=False)
    roll_no = Column(String(50), nullable=False, unique=True)
    department = Column(String(100), nullable=True)
    degree = Column(String(100), nullable=True)
    semester = Column(TINYINT(unsigned=True), nullable=True)

    is_active = Column(Boolean, nullable=False, server_default=text("1"))
    created_at = Column(
        DateTime, nullable=False, server_default=text("CURRENT_TIMESTAMP")
    )

    chats = relationship("ChatHistory", back_populates="student")
    appointments = relationship("Appointment", back_populates="student")


# =====================================================
# TABLE 2: FACULTY
# =====================================================

class Faculty(Base):
    __tablename__ = "faculty"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(100), nullable=False)
    email = Column(String(255), nullable=False, unique=True)
    password_hash = Column(String(255), nullable=False)
    department = Column(String(100), nullable=True)
    designation = Column(String(100), nullable=True)

    is_active = Column(Boolean, nullable=False, server_default=text("1"))
    created_at = Column(
        DateTime, nullable=False, server_default=text("CURRENT_TIMESTAMP")
    )

    # Added for faculty profiles and faculty discovery.
    bio = Column(Text, nullable=True)
    expertise = Column(Text, nullable=True)
    profile_image = Column(String(500), nullable=True)
    office_location = Column(String(100), nullable=True)

    availability_slots = relationship(
        "AvailabilitySlot", back_populates="faculty"
    )
    appointments = relationship("Appointment", back_populates="faculty")
    resources = relationship("Resource", back_populates="faculty")
    solved_chats = relationship(
        "ChatHistory",
        back_populates="solver",
        foreign_keys="ChatHistory.solved_by",
    )


# =====================================================
# TABLE 3: AVAILABILITY SLOTS
# =====================================================

class AvailabilitySlot(Base):
    __tablename__ = "availability_slots"

    __table_args__ = (
        CheckConstraint("end_time > start_time", name="chk_slot_time"),
        Index("idx_slot_faculty_date", "faculty_id", "slot_date"),
        Index("idx_slot_availability", "slot_date", "is_available"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    faculty_id = Column(
        Integer,
        ForeignKey("faculty.id", ondelete="RESTRICT"),
        nullable=False,
    )
    slot_date = Column(Date, nullable=False)
    start_time = Column(Time, nullable=False)
    end_time = Column(Time, nullable=False)
    is_available = Column(Boolean, nullable=False, server_default=text("1"))
    created_at = Column(
        DateTime, nullable=False, server_default=text("CURRENT_TIMESTAMP")
    )

    faculty = relationship("Faculty", back_populates="availability_slots")
    appointments = relationship("Appointment", back_populates="slot")


# =====================================================
# TABLE 4: CHAT HISTORY
# =====================================================

class ChatHistory(Base):
    __tablename__ = "chat_history"

    __table_args__ = (
        Index("idx_chat_student", "student_id"),
        Index("idx_chat_status", "status"),
        Index("idx_chat_deleted", "student_id", "is_deleted"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    student_id = Column(
        Integer,
        ForeignKey("students.id", ondelete="RESTRICT"),
        nullable=False,
    )
    title = Column(
        String(255),
        nullable=False,
        server_default=text("'New Conversation'"),
    )
    summary = Column(Text, nullable=True)
    status = Column(
        Enum("open", "solved"),
        nullable=False,
        server_default=text("'open'"),
    )
    is_deleted = Column(Boolean, nullable=False, server_default=text("0"))
    created_at = Column(
        DateTime, nullable=False, server_default=text("CURRENT_TIMESTAMP")
    )
    updated_at = Column(
        DateTime,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
        onupdate=text("CURRENT_TIMESTAMP"),
    )
    closed_at = Column(DateTime, nullable=True)
    solved_by = Column(
        Integer,
        ForeignKey("faculty.id", ondelete="RESTRICT"),
        nullable=True,
    )

    student = relationship("Student", back_populates="chats")
    solver = relationship(
        "Faculty",
        back_populates="solved_chats",
        foreign_keys=[solved_by],
    )
    messages = relationship(
        "ChatMessage",
        back_populates="chat",
        order_by="(ChatMessage.created_at, ChatMessage.id)",
    )
    appointments = relationship("Appointment", back_populates="chat")


# =====================================================
# TABLE 5: CHAT MESSAGES
# =====================================================

class ChatMessage(Base):
    __tablename__ = "chat_messages"

    __table_args__ = (
        Index("idx_chat_messages_order", "chat_id", "created_at", "id"),
    )

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    chat_id = Column(
        Integer,
        ForeignKey("chat_history.id", ondelete="RESTRICT"),
        nullable=False,
    )
    # Keep the enum values aligned with the existing MySQL ENUM definition.
    role = Column(Enum("user", "assistant"), nullable=False)
    content = Column(Text, nullable=False)
    created_at = Column(
        DateTime, nullable=False, server_default=text("CURRENT_TIMESTAMP")
    )

    # Added in the updated schema for optional structured AI/UI data.
    message_metadata = Column(JSON, nullable=True)

    chat = relationship("ChatHistory", back_populates="messages")


# =====================================================
# TABLE 6: APPOINTMENTS
# =====================================================

class Appointment(Base):
    __tablename__ = "appointments"

    __table_args__ = (
        UniqueConstraint("active_slot_id", name="uq_appointment_active_slot"),
        Index("idx_appointment_slot", "slot_id"),
        Index("idx_appointment_student", "student_id"),
        Index("idx_appointment_faculty", "faculty_id"),
        Index("idx_appointment_status", "status"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    student_id = Column(
        Integer,
        ForeignKey("students.id", ondelete="RESTRICT"),
        nullable=False,
    )
    faculty_id = Column(
        Integer,
        ForeignKey("faculty.id", ondelete="RESTRICT"),
        nullable=False,
    )
    slot_id = Column(
        Integer,
        ForeignKey("availability_slots.id", ondelete="RESTRICT"),
        nullable=False,
    )
    chat_id = Column(
        Integer,
        ForeignKey("chat_history.id", ondelete="RESTRICT"),
        nullable=True,
    )

    topic = Column(String(200), nullable=False)
    description = Column(Text, nullable=True)
    status = Column(
        Enum("pending", "confirmed", "completed", "cancelled", "rejected"),
        nullable=False,
        server_default=text("'pending'"),
    )

    # This is a MySQL generated column already present in the updated DB.
    # It reserves a slot for pending, confirmed and completed appointments,
    # while cancelled/rejected appointments produce NULL and release the slot.
    active_slot_id = Column(
        Integer,
        Computed(
            """
            CASE
                WHEN status IN ('pending', 'confirmed', 'completed')
                THEN slot_id
                ELSE NULL
            END
            """,
            persisted=True,
        ),
        nullable=True,
    )

    created_at = Column(
        DateTime, nullable=False, server_default=text("CURRENT_TIMESTAMP")
    )
    updated_at = Column(
        DateTime,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
        onupdate=text("CURRENT_TIMESTAMP"),
    )

    # Added in the updated schema.
    meeting_link = Column(String(500), nullable=True)

    student = relationship("Student", back_populates="appointments")
    faculty = relationship("Faculty", back_populates="appointments")
    slot = relationship("AvailabilitySlot", back_populates="appointments")
    chat = relationship("ChatHistory", back_populates="appointments")


# =====================================================
# TABLE 7: RESOURCES
# Faculty-uploaded documents used by the RAG pipeline.
# The actual files and embeddings are stored outside MySQL.
# =====================================================

class Resource(Base):
    __tablename__ = "resources"

    __table_args__ = (
        Index("idx_resource_faculty", "faculty_id"),
        Index("idx_resource_published", "is_published"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    faculty_id = Column(
        Integer,
        ForeignKey("faculty.id", ondelete="RESTRICT"),
        nullable=False,
    )
    title = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    file_url = Column(String(500), nullable=False)
    file_type = Column(String(50), nullable=True)
    is_published = Column(Boolean, nullable=False, server_default=text("1"))
    created_at = Column(
        DateTime, nullable=False, server_default=text("CURRENT_TIMESTAMP")
    )
    updated_at = Column(
        DateTime,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
        onupdate=text("CURRENT_TIMESTAMP"),
    )

    faculty = relationship("Faculty", back_populates="resources")



class StudentAgentProfile(Base):
    """Optional, student-controlled preferences; never inferred from chat logs."""
    __tablename__ = "student_agent_profiles"

    student_id = Column(Integer, ForeignKey("students.id", ondelete="CASCADE"), primary_key=True)
    enabled = Column(Boolean, nullable=False, server_default=text("0"))
    opportunities_enabled = Column(Boolean, nullable=False, server_default=text("0"))
    preferences = Column(JSON, nullable=False, default=dict)


class WhatsAppWorkflow(Base):
    """Separate additive table: old appointment ENUM stays unchanged."""
    __tablename__ = "whatsapp_workflows"
    appointment_id = Column(Integer, ForeignKey("appointments.id", ondelete="CASCADE"), primary_key=True)
    recipient = Column(String(20), nullable=False, index=True)
    revision = Column(Integer, nullable=False, default=1)
    proposed_slot_id = Column(Integer, ForeignKey("availability_slots.id", ondelete="RESTRICT"), nullable=True)
    options = Column(JSON, nullable=False, default=list)


class WhatsAppContact(Base):
    __tablename__ = "whatsapp_contacts"
    recipient = Column(String(20), primary_key=True)
    last_inbound = Column(DateTime, nullable=True)


class WhatsAppInbox(Base):
    __tablename__ = "whatsapp_inbox"
    message_id = Column(String(255), primary_key=True)
    recipient = Column(String(20), nullable=False)
    payload = Column(JSON, nullable=False)
    received_at = Column(DateTime, nullable=False)
    processed_at = Column(DateTime, nullable=True)


class WhatsAppOutbox(Base):
    __tablename__ = "whatsapp_outbox"
    id = Column(Integer, primary_key=True, autoincrement=True)
    dedupe_key = Column(String(255), nullable=False, unique=True)
    recipient = Column(String(20), nullable=False)
    appointment_id = Column(Integer, ForeignKey("appointments.id", ondelete="CASCADE"), nullable=True)
    kind = Column(String(20), nullable=False)
    payload = Column(JSON, nullable=False, default=dict)
    due_at = Column(DateTime, nullable=False)
    state = Column(String(20), nullable=False, default="queued")
    attempts = Column(Integer, nullable=False, default=0)
    claimed_at = Column(DateTime, nullable=True)
    provider_id = Column(String(255), nullable=True, index=True)
    error_code = Column(String(80), nullable=True)
    __table_args__ = (Index("idx_wa_outbox_due", "state", "due_at"),)


class EmailOutbox(Base):
    """One durable, deduplicated SMTP job per appointment/slot/event/role."""
    __tablename__ = "email_outbox"
    id = Column(Integer, primary_key=True, autoincrement=True)
    dedupe_key = Column(String(255), nullable=False, unique=True)
    appointment_id = Column(Integer, ForeignKey("appointments.id", ondelete="CASCADE"), nullable=False)
    slot_id = Column(Integer, nullable=False)
    recipient_role = Column(String(12), nullable=False)
    recipient_id = Column(Integer, nullable=False)
    delivery_mode = Column(String(12), nullable=False)
    kind = Column(String(20), nullable=False)
    due_at = Column(DateTime, nullable=False)
    state = Column(String(20), nullable=False, default="queued")
    attempts = Column(Integer, nullable=False, default=0)
    claimed_at = Column(DateTime, nullable=True)
    error_code = Column(String(80), nullable=True)
    __table_args__ = (Index("idx_email_outbox_due", "state", "due_at"),)
