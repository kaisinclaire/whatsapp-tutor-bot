from sqlalchemy import Column, Integer, String, Float, Boolean, DateTime, ForeignKey, Text, Enum as SQLEnum, Index
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from app.database import Base
import enum
from datetime import datetime


class UserRole(str, enum.Enum):
    PARENT = "parent"
    TEACHER = "teacher"
    ADMIN = "admin"


class ConversationState(str, enum.Enum):
    NEW = "new"
    AWAITING_INTENT = "awaiting_intent"
    AWAITING_SUBJECT = "awaiting_subject"
    AWAITING_GRADE = "awaiting_grade"
    AWAITING_BUDGET = "awaiting_budget"
    AWAITING_TEACHER_SELECTION = "awaiting_teacher_selection"
    AWAITING_SLOT_SELECTION = "awaiting_slot_selection"
    AWAITING_CONFIRMATION = "awaiting_confirmation"
    AWAITING_TEACHER_ONBOARDING = "awaiting_teacher_onboarding"
    AWAITING_TEACHER_SUBJECTS = "awaiting_teacher_subjects"
    AWAITING_TEACHER_PRICE = "awaiting_teacher_price"
    AWAITING_TEACHER_AVAILABILITY = "awaiting_teacher_availability"
    # New states for enhanced teacher onboarding
    AWAITING_TEACHER_VOICE_NOTE = "awaiting_teacher_voice_note"
    AWAITING_TEACHER_RESUME = "awaiting_teacher_resume"
    # New states for no-show reporting
    AWAITING_NOSHOW_STUDENT_NAME = "awaiting_noshow_student_name"
    AWAITING_NOSHOW_SLATE_NAME = "awaiting_noshow_slate_name"
    AWAITING_NOSHOW_SCHEDULED_TIME = "awaiting_noshow_scheduled_time"
    ACTIVE = "active"
    COMPLETED = "completed"
    HANDOFF = "handoff"


class BookingStatus(str, enum.Enum):
    PENDING = "pending"
    CONFIRMED = "confirmed"
    CANCELLED = "cancelled"
    COMPLETED = "completed"
    NO_SHOW = "no_show"


class MessageDirection(str, enum.Enum):
    INBOUND = "inbound"
    OUTBOUND = "outbound"


class Teacher(Base):
    __tablename__ = "teachers"

    id = Column(Integer, primary_key=True, index=True)
    whatsapp_id = Column(String(50), unique=True, index=True, nullable=False)  # WhatsApp phone number
    name = Column(String(100), nullable=False)
    email = Column(String(100), unique=True, index=True)
    phone = Column(String(20))
    bio = Column(Text)
    hourly_rate = Column(Float, nullable=False)  # USD per hour
    currency = Column(String(3), default="USD")
    is_active = Column(Boolean, default=True)
    is_verified = Column(Boolean, default=False)
    rating = Column(Float, default=0.0)
    total_sessions = Column(Integer, default=0)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    # Relationships
    subjects = relationship("TeacherSubject", back_populates="teacher", cascade="all, delete-orphan")
    availability = relationship("TeacherAvailability", back_populates="teacher", cascade="all, delete-orphan")
    appointments = relationship("Appointment", back_populates="teacher")


class TeacherSubject(Base):
    __tablename__ = "teacher_subjects"

    id = Column(Integer, primary_key=True, index=True)
    teacher_id = Column(Integer, ForeignKey("teachers.id"), nullable=False)
    subject = Column(String(50), nullable=False)  # Math, Physics, English, etc.
    grade_min = Column(Integer, default=1)  # Grade 1
    grade_max = Column(Integer, default=12)  # Grade 12
    is_primary = Column(Boolean, default=False)

    teacher = relationship("Teacher", back_populates="subjects")

    __table_args__ = (Index("ix_teacher_subject_lookup", "subject", "grade_min", "grade_max"),)


class TeacherAvailability(Base):
    __tablename__ = "teacher_availability"

    id = Column(Integer, primary_key=True, index=True)
    teacher_id = Column(Integer, ForeignKey("teachers.id"), nullable=False)
    day_of_week = Column(Integer, nullable=False)  # 0=Monday, 6=Sunday
    start_time = Column(String(5), nullable=False)  # HH:MM 24h format
    end_time = Column(String(5), nullable=False)    # HH:MM 24h format
    timezone = Column(String(50), default="UTC")
    is_active = Column(Boolean, default=True)

    teacher = relationship("Teacher", back_populates="availability")


class Parent(Base):
    __tablename__ = "parents"

    id = Column(Integer, primary_key=True, index=True)
    whatsapp_id = Column(String(50), unique=True, index=True, nullable=False)
    name = Column(String(100))
    email = Column(String(100), unique=True, index=True)
    phone = Column(String(20))
    preferred_language = Column(String(10), default="en")
    timezone = Column(String(50), default="UTC")
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    # Relationships
    students = relationship("Student", back_populates="parent", cascade="all, delete-orphan")
    conversations = relationship("Conversation", back_populates="parent")
    appointments = relationship("Appointment", back_populates="parent")


class Student(Base):
    __tablename__ = "students"

    id = Column(Integer, primary_key=True, index=True)
    parent_id = Column(Integer, ForeignKey("parents.id"), nullable=False)
    name = Column(String(100), nullable=False)
    grade = Column(Integer, nullable=False)  # 1-12
    date_of_birth = Column(DateTime(timezone=True), nullable=True)
    subjects_needed = Column(Text)  # Comma-separated subjects
    learning_goals = Column(Text)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    parent = relationship("Parent", back_populates="students")
    appointments = relationship("Appointment", back_populates="student")


class Conversation(Base):
    __tablename__ = "conversations"

    id = Column(Integer, primary_key=True, index=True)
    parent_id = Column(Integer, ForeignKey("parents.id"), nullable=False)
    state = Column(SQLEnum(ConversationState), default=ConversationState.NEW, nullable=False)
    current_intent = Column(String(50))
    context_data = Column(Text)  # JSON for flexible state data
    last_message_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    parent = relationship("Parent", back_populates="conversations")
    messages = relationship("Message", back_populates="conversation", cascade="all, delete-orphan")


class Appointment(Base):
    __tablename__ = "appointments"

    id = Column(Integer, primary_key=True, index=True)
    parent_id = Column(Integer, ForeignKey("parents.id"), nullable=False)
    student_id = Column(Integer, ForeignKey("students.id"), nullable=False)
    teacher_id = Column(Integer, ForeignKey("teachers.id"), nullable=False)
    subject = Column(String(50), nullable=False)
    grade = Column(Integer, nullable=False)
    scheduled_at = Column(DateTime(timezone=True), nullable=False)
    duration_minutes = Column(Integer, default=60)
    hourly_rate = Column(Float, nullable=False)  # Snapshot of teacher's rate at booking
    total_price = Column(Float, nullable=False)
    status = Column(SQLEnum(BookingStatus), default=BookingStatus.PENDING, nullable=False)
    notes = Column(Text)
    meeting_link = Column(String(500))  # Zoom/Meet/Teams link
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    confirmed_at = Column(DateTime(timezone=True), nullable=True)

    parent = relationship("Parent", back_populates="appointments")
    student = relationship("Student", back_populates="appointments")
    teacher = relationship("Teacher", back_populates="appointments")


class Message(Base):
    __tablename__ = "messages"

    id = Column(Integer, primary_key=True, index=True)
    conversation_id = Column(Integer, ForeignKey("conversations.id"), nullable=False)
    direction = Column(SQLEnum(MessageDirection), nullable=False)
    content = Column(Text, nullable=False)
    message_type = Column(String(20), default="text")  # text, image, template, interactive
    whatsapp_message_id = Column(String(100), index=True)
    raw_payload = Column(Text)  # Full webhook payload for debugging
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    conversation = relationship("Conversation", back_populates="messages")


class FAQ(Base):
    __tablename__ = "faqs"

    id = Column(Integer, primary_key=True, index=True)
    question = Column(Text, nullable=False)
    answer = Column(Text, nullable=False)
    keywords = Column(Text)  # Comma-separated keywords for matching
    category = Column(String(50))  # pricing, scheduling, subjects, etc.
    language = Column(String(10), default="en")
    priority = Column(Integer, default=0)  # Higher = checked first
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())


# ===== NEW MODELS FOR ENHANCED FLOWS =====

class TeacherDocument(Base):
    """Store teacher onboarding documents (voice notes, resume PDFs)"""
    __tablename__ = "teacher_documents"

    id = Column(Integer, primary_key=True, index=True)
    teacher_id = Column(Integer, ForeignKey("teachers.id"), nullable=False, index=True)
    document_type = Column(String(50), nullable=False)  # "voice_note", "resume_pdf"
    file_path = Column(String(500), nullable=False)  # Path or URL to stored file
    file_name = Column(String(255))
    mime_type = Column(String(100))
    file_size = Column(Integer)
    status = Column(String(20), default="pending")  # pending, reviewed, approved, rejected
    uploaded_at = Column(DateTime(timezone=True), server_default=func.now())
    reviewed_at = Column(DateTime(timezone=True), nullable=True)
    reviewer_notes = Column(Text, nullable=True)

    teacher = relationship("Teacher")


class NoShowReport(Base):
    """Teacher reports of student no-shows"""
    __tablename__ = "no_show_reports"

    id = Column(Integer, primary_key=True, index=True)
    teacher_id = Column(Integer, ForeignKey("teachers.id"), nullable=False, index=True)
    student_name = Column(String(100), nullable=False)
    slate_name = Column(String(100), nullable=False, unique=True)  # Unique slate name from platform
    appointment_id = Column(Integer, ForeignKey("appointments.id"), nullable=True, index=True)
    scheduled_at = Column(DateTime(timezone=True), nullable=False)  # When the session was supposed to happen
    reported_at = Column(DateTime(timezone=True), server_default=func.now())
    status = Column(String(20), default="reported")  # reported, verified, resolved, disputed
    notes = Column(Text, nullable=True)
    resolution_notes = Column(Text, nullable=True)
    resolved_at = Column(DateTime(timezone=True), nullable=True)

    teacher = relationship("Teacher")
    appointment = relationship("Appointment")


class SlateMapping(Base):
    """Map Slatemates platform slate names to internal student records"""
    __tablename__ = "slate_mappings"

    id = Column(Integer, primary_key=True, index=True)
    slate_name = Column(String(100), unique=True, nullable=False, index=True)
    student_id = Column(Integer, ForeignKey("students.id"), nullable=True, index=True)
    parent_id = Column(Integer, ForeignKey("parents.id"), nullable=True, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    verified = Column(Boolean, default=False)

    student = relationship("Student")
    parent = relationship("Parent")