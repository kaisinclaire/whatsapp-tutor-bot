from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any
from datetime import datetime
from enum import Enum


class IntentType(str, Enum):
    TUTORING_INQUIRY = "tutoring_inquiry"
    TEACHER_APPLICATION = "teacher_application"
    FAQ = "faq"
    BOOKING = "booking"
    CANCELLATION = "cancellation"
    RESCHEDULE = "reschedule"
    PRICING = "pricing"
    SUBJECTS = "subjects"
    AVAILABILITY = "availability"
    HANDOFF = "handoff"
    GREETING = "greeting"
    # New intents for enhanced flows
    TEACHER_NO_SHOW_REPORT = "teacher_no_show_report"
    TEACHER_ENHANCED_ONBOARDING = "teacher_enhanced_onboarding"
    UNKNOWN = "unknown"


class ClassificationResult(BaseModel):
    intent: IntentType
    confidence: float = Field(ge=0.0, le=1.0)
    entities: Dict[str, Any] = {}
    suggested_reply: Optional[str] = None


# WhatsApp Webhook Models
class WhatsAppContact(BaseModel):
    profile: Optional[Dict[str, str]] = None
    wa_id: str


class WhatsAppMessage(BaseModel):
    from_: str = Field(alias="from")
    id: str
    timestamp: str
    type: str
    text: Optional[Dict[str, str]] = None
    interactive: Optional[Dict[str, Any]] = None
    button: Optional[Dict[str, Any]] = None
    location: Optional[Dict[str, Any]] = None

    class Config:
        populate_by_name = True


class WhatsAppChange(BaseModel):
    value: Dict[str, Any]
    field: str


class WhatsAppEntry(BaseModel):
    id: str
    changes: List[WhatsAppChange]


class WhatsAppWebhookPayload(BaseModel):
    object: str
    entry: List[WhatsAppEntry]


# Teacher Schemas
class TeacherSubjectBase(BaseModel):
    subject: str
    grade_min: int = 1
    grade_max: int = 12
    is_primary: bool = False


class TeacherSubjectCreate(TeacherSubjectBase):
    pass


class TeacherSubjectResponse(TeacherSubjectBase):
    id: int
    teacher_id: int

    class Config:
        from_attributes = True


class TeacherAvailabilityBase(BaseModel):
    day_of_week: int = Field(ge=0, le=6)
    start_time: str  # HH:MM
    end_time: str    # HH:MM
    timezone: str = "UTC"
    is_active: bool = True


class TeacherAvailabilityCreate(TeacherAvailabilityBase):
    pass


class TeacherAvailabilityResponse(TeacherAvailabilityBase):
    id: int
    teacher_id: int

    class Config:
        from_attributes = True


class TeacherBase(BaseModel):
    name: str
    email: Optional[str] = None
    phone: Optional[str] = None
    bio: Optional[str] = None
    hourly_rate: float
    currency: str = "USD"


class TeacherCreate(TeacherBase):
    whatsapp_id: str
    subjects: List[TeacherSubjectCreate] = []
    availability: List[TeacherAvailabilityCreate] = []


class TeacherUpdate(BaseModel):
    name: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    bio: Optional[str] = None
    hourly_rate: Optional[float] = None
    currency: Optional[str] = None
    is_active: Optional[bool] = None
    is_verified: Optional[bool] = None


class TeacherResponse(TeacherBase):
    id: int
    whatsapp_id: str
    is_active: bool
    is_verified: bool
    rating: float
    total_sessions: int
    subjects: List[TeacherSubjectResponse] = []
    availability: List[TeacherAvailabilityResponse] = []
    created_at: datetime

    class Config:
        from_attributes = True


# Parent/Student Schemas
class StudentBase(BaseModel):
    name: str
    grade: int = Field(ge=1, le=12)
    subjects_needed: Optional[str] = None
    learning_goals: Optional[str] = None


class StudentCreate(StudentBase):
    pass


class StudentResponse(StudentBase):
    id: int
    parent_id: int
    created_at: datetime

    class Config:
        from_attributes = True


class ParentBase(BaseModel):
    name: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    preferred_language: str = "en"
    timezone: str = "UTC"


class ParentCreate(ParentBase):
    whatsapp_id: str
    students: List[StudentCreate] = []


class ParentResponse(ParentBase):
    id: int
    whatsapp_id: str
    students: List[StudentResponse] = []
    created_at: datetime

    class Config:
        from_attributes = True


# Appointment Schemas
class AppointmentBase(BaseModel):
    subject: str
    grade: int = Field(ge=1, le=12)
    scheduled_at: datetime
    duration_minutes: int = 60
    notes: Optional[str] = None


class AppointmentCreate(AppointmentBase):
    student_id: int
    teacher_id: int


class AppointmentResponse(AppointmentBase):
    id: int
    parent_id: int
    student_id: int
    teacher_id: int
    hourly_rate: float
    total_price: float
    status: str
    meeting_link: Optional[str] = None
    created_at: datetime
    confirmed_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class BookingSlot(BaseModel):
    teacher_id: int
    teacher_name: str
    subject: str
    grade: int
    hourly_rate: float
    start_time: datetime
    end_time: datetime
    duration_minutes: int


# FAQ Schemas
class FAQBase(BaseModel):
    question: str
    answer: str
    keywords: Optional[str] = None
    category: Optional[str] = None
    language: str = "en"
    priority: int = 0


class FAQCreate(FAQBase):
    pass


class FAQUpdate(BaseModel):
    question: Optional[str] = None
    answer: Optional[str] = None
    keywords: Optional[str] = None
    category: Optional[str] = None
    language: Optional[str] = None
    priority: Optional[int] = None
    is_active: Optional[bool] = None


class FAQResponse(FAQBase):
    id: int
    is_active: bool
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


# Conversation Schemas
class ConversationStateResponse(BaseModel):
    conversation_id: int
    state: str
    current_intent: Optional[str]
    context_data: Optional[str]
    parent_name: Optional[str] = None
    parent_whatsapp_id: str


# Test/Simulator Schemas
class SimulatorMessage(BaseModel):
    from_number: str
    message: str
    message_type: str = "text"


# ===== NEW SCHEMAS FOR ENHANCED FLOWS =====

class TeacherDocumentBase(BaseModel):
    document_type: str  # "voice_note", "resume_pdf"
    file_name: str
    mime_type: str
    file_size: int


class TeacherDocumentCreate(TeacherDocumentBase):
    teacher_id: int
    file_path: str


class TeacherDocumentResponse(TeacherDocumentBase):
    id: int
    teacher_id: int
    file_path: str
    status: str
    uploaded_at: datetime
    reviewed_at: Optional[datetime] = None
    reviewer_notes: Optional[str] = None

    class Config:
        from_attributes = True


class NoShowReportBase(BaseModel):
    student_name: str
    slate_name: str
    scheduled_at: datetime
    notes: Optional[str] = None


class NoShowReportCreate(NoShowReportBase):
    teacher_id: int
    appointment_id: Optional[int] = None


class NoShowReportResponse(NoShowReportBase):
    id: int
    teacher_id: int
    appointment_id: Optional[int] = None
    reported_at: datetime
    status: str
    resolution_notes: Optional[str] = None
    resolved_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class SlateMappingBase(BaseModel):
    slate_name: str
    student_id: Optional[int] = None
    parent_id: Optional[int] = None


class SlateMappingCreate(SlateMappingBase):
    pass


class SlateMappingResponse(SlateMappingBase):
    id: int
    verified: bool
    created_at: datetime

    class Config:
        from_attributes = True