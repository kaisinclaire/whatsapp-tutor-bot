import json
import httpx
from typing import Dict, Any, Optional, List
from datetime import datetime, timedelta
from app.config import settings
from app.models import Teacher, TeacherSubject, TeacherAvailability, Appointment, BookingStatus
from app.schemas import BookingSlot
from sqlalchemy.orm import Session
from sqlalchemy import and_, or_


WHATSAPP_API_URL = f"https://graph.facebook.com/{settings.whatsapp_api_version}"


async def send_whatsapp_message(
    to: str,
    message: str,
    message_type: str = "text",
    interactive: Dict = None,
    template: Dict = None
) -> Dict[str, Any]:
    """Send a message via WhatsApp Business API."""
    if not settings.whatsapp_access_token or not settings.whatsapp_phone_number_id:
        # Mock mode for local development
        print(f"[MOCK WHATSAPP] To: {to}")
        print(f"[MOCK WHATSAPP] Message: {message}")
        if interactive:
            print(f"[MOCK WHATSAPP] Interactive: {json.dumps(interactive, indent=2)}")
        return {"messages": [{"id": "mock_msg_id"}]}

    url = f"{WHATSAPP_API_URL}/{settings.whatsapp_phone_number_id}/messages"
    headers = {
        "Authorization": f"Bearer {settings.whatsapp_access_token}",
        "Content-Type": "application/json",
    }

    payload = {
        "messaging_product": "whatsapp",
        "to": to,
        "type": message_type,
    }

    if message_type == "text":
        payload["text"] = {"body": message, "preview_url": False}
    elif message_type == "interactive":
        payload["interactive"] = interactive
    elif message_type == "template":
        payload["template"] = template

    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.post(url, headers=headers, json=payload)
        response.raise_for_status()
        return response.json()


async def send_template_message(to: str, template_name: str, language_code: str = "en", components: List = None) -> Dict:
    """Send a template message."""
    return await send_whatsapp_message(
        to=to,
        message="",
        message_type="template",
        template={
            "name": template_name,
            "language": {"code": language_code},
            "components": components or []
        }
    )


def create_list_message(body: str, button_text: str, sections: List[Dict], header: str = None, footer: str = None) -> Dict:
    """Create an interactive list message for WhatsApp."""
    interactive = {
        "type": "list",
        "body": {"text": body},
        "action": {
            "button": button_text,
            "sections": sections
        }
    }
    if header:
        interactive["header"] = {"type": "text", "text": header}
    if footer:
        interactive["footer"] = {"text": footer}
    return interactive


def create_button_message(body: str, buttons: List[Dict], header: str = None, footer: str = None) -> Dict:
    """Create an interactive button message (max 3 buttons)."""
    interactive = {
        "type": "button",
        "body": {"text": body},
        "action": {"buttons": buttons}
    }
    if header:
        interactive["header"] = {"type": "text", "text": header}
    if footer:
        interactive["footer"] = {"text": footer}
    return interactive


async def send_typing_indicator(to: str) -> Dict:
    """Send typing indicator (read receipt)."""
    if not settings.whatsapp_access_token:
        return {}
    url = f"{WHATSAPP_API_URL}/{settings.whatsapp_phone_number_id}/messages"
    headers = {
        "Authorization": f"Bearer {settings.whatsapp_access_token}",
        "Content-Type": "application/json",
    }
    payload = {
        "messaging_product": "whatsapp",
        "to": to,
        "type": "reaction",
        "reaction": {"message_id": "", "emoji": "⌛"}
    }
    async with httpx.AsyncClient() as client:
        return await client.post(url, headers=headers, json=payload)


# ===== TEACHER MANAGEMENT =====

def get_teacher_by_whatsapp(db: Session, whatsapp_id: str) -> Optional[Teacher]:
    return db.query(Teacher).filter(Teacher.whatsapp_id == whatsapp_id).first()


def get_teacher_by_id(db: Session, teacher_id: int) -> Optional[Teacher]:
    return db.query(Teacher).filter(Teacher.id == teacher_id).first()


def create_teacher(db: Session, teacher_data: dict) -> Teacher:
    """Create teacher with subjects and availability."""
    subjects_data = teacher_data.pop("subjects", [])
    availability_data = teacher_data.pop("availability", [])

    teacher = Teacher(**teacher_data)
    db.add(teacher)
    db.flush()

    for subj in subjects_data:
        db.add(TeacherSubject(teacher_id=teacher.id, **subj))

    for avail in availability_data:
        db.add(TeacherAvailability(teacher_id=teacher.id, **avail))

    db.commit()
    db.refresh(teacher)
    return teacher


def update_teacher(db: Session, teacher_id: int, updates: dict) -> Optional[Teacher]:
    teacher = get_teacher_by_id(db, teacher_id)
    if not teacher:
        return None

    subjects_data = updates.pop("subjects", None)
    availability_data = updates.pop("availability", None)

    for field, value in updates.items():
        if hasattr(teacher, field) and value is not None:
            setattr(teacher, field, value)

    if subjects_data is not None:
        # Delete existing subjects and add new ones
        db.query(TeacherSubject).filter(TeacherSubject.teacher_id == teacher_id).delete()
        for subj in subjects_data:
            db.add(TeacherSubject(teacher_id=teacher_id, **subj))

    if availability_data is not None:
        db.query(TeacherAvailability).filter(TeacherAvailability.teacher_id == teacher_id).delete()
        for avail in availability_data:
            db.add(TeacherAvailability(teacher_id=teacher_id, **avail))

    db.commit()
    db.refresh(teacher)
    return teacher


def search_teachers(
    db: Session,
    subject: str = None,
    grade: int = None,
    max_rate: float = None,
    min_rating: float = None,
    is_active: bool = True,
    is_verified: bool = True
) -> List[Teacher]:
    """Search teachers by criteria."""
    query = db.query(Teacher).filter(Teacher.is_active == is_active)

    if is_verified:
        query = query.filter(Teacher.is_verified == True)

    if max_rate:
        query = query.filter(Teacher.hourly_rate <= max_rate)

    if min_rating:
        query = query.filter(Teacher.rating >= min_rating)

    if subject or grade:
        # Join with subjects
        query = query.join(TeacherSubject)
        if subject:
            query = query.filter(TeacherSubject.subject.ilike(f"%{subject}%"))
        if grade:
            query = query.filter(
                and_(
                    TeacherSubject.grade_min <= grade,
                    TeacherSubject.grade_max >= grade
                )
        )

    return query.order_by(Teacher.rating.desc(), Teacher.hourly_rate.asc()).all()


def get_teacher_with_details(db: Session, teacher_id: int) -> Optional[dict]:
    """Get teacher with subjects and availability."""
    teacher = get_teacher_by_id(db, teacher_id)
    if not teacher:
        return None

    return {
        "id": teacher.id,
        "name": teacher.name,
        "bio": teacher.bio,
        "hourly_rate": teacher.hourly_rate,
        "currency": teacher.currency,
        "rating": teacher.rating,
        "total_sessions": teacher.total_sessions,
        "is_verified": teacher.is_verified,
        "subjects": [
            {
                "subject": s.subject,
                "grade_min": s.grade_min,
                "grade_max": s.grade_max,
                "is_primary": s.is_primary
            }
            for s in teacher.subjects
        ],
        "availability": [
            {
                "day_of_week": a.day_of_week,
                "start_time": a.start_time,
                "end_time": a.end_time,
                "timezone": a.timezone
            }
            for a in teacher.availability if a.is_active
        ]
    }


# ===== BOOKING SLOTS =====

def get_available_slots(
    db: Session,
    teacher_id: int,
    subject: str,
    grade: int,
    days_ahead: int = 14
) -> List[BookingSlot]:
    """Get available booking slots for a teacher."""
    teacher = get_teacher_by_id(db, teacher_id)
    if not teacher or not teacher.is_active or not teacher.is_verified:
        return []

    # Verify teacher teaches this subject/grade
    teaches = db.query(TeacherSubject).filter(
        TeacherSubject.teacher_id == teacher_id,
        TeacherSubject.subject.ilike(f"%{subject}%"),
        TeacherSubject.grade_min <= grade,
        TeacherSubject.grade_max >= grade
    ).first()

    if not teaches:
        return []

    slots = []
    now = datetime.utcnow()
    end_date = now + timedelta(days=days_ahead)

    # Get teacher availability
    availabilities = db.query(TeacherAvailability).filter(
        TeacherAvailability.teacher_id == teacher_id,
        TeacherAvailability.is_active == True
    ).all()

    for avail in availabilities:
        # Generate slots for each day matching this availability
        current_date = now.date()
        while current_date <= end_date.date():
            if current_date.weekday() == avail.day_of_week:
                slot_start = datetime.combine(
                    current_date,
                    datetime.strptime(avail.start_time, "%H:%M").time()
                )
                slot_end = datetime.combine(
                    current_date,
                    datetime.strptime(avail.end_time, "%H:%M").time()
                )

                # Only future slots
                if slot_start > now:
                    # Check if slot is already booked
                    existing = db.query(Appointment).filter(
                        Appointment.teacher_id == teacher_id,
                        Appointment.scheduled_at == slot_start,
                        Appointment.status.in_([BookingStatus.PENDING, BookingStatus.CONFIRMED])
                    ).first()

                    if not existing:
                        slots.append(BookingSlot(
                            teacher_id=teacher.id,
                            teacher_name=teacher.name,
                            subject=subject,
                            grade=grade,
                            hourly_rate=teacher.hourly_rate,
                            start_time=slot_start,
                            end_time=slot_end,
                            duration_minutes=int((slot_end - slot_start).total_seconds() / 60)
                        ))

            current_date += timedelta(days=1)

    return slots[:20]  # Limit to 20 slots


# ===== APPOINTMENT MANAGEMENT =====

def create_appointment(
    db: Session,
    parent_id: int,
    student_id: int,
    teacher_id: int,
    subject: str,
    grade: int,
    scheduled_at: datetime,
    duration_minutes: int = 60,
    notes: str = None
) -> Optional[Appointment]:
    """Create a new appointment."""
    teacher = get_teacher_by_id(db, teacher_id)
    if not teacher:
        return None

    # Verify slot is available
    existing = db.query(Appointment).filter(
        Appointment.teacher_id == teacher_id,
        Appointment.scheduled_at == scheduled_at,
        Appointment.status.in_([BookingStatus.PENDING, BookingStatus.CONFIRMED])
    ).first()

    if existing:
        return None

    hourly_rate = teacher.hourly_rate
    total_price = hourly_rate * (duration_minutes / 60)

    appointment = Appointment(
        parent_id=parent_id,
        student_id=student_id,
        teacher_id=teacher_id,
        subject=subject,
        grade=grade,
        scheduled_at=scheduled_at,
        duration_minutes=duration_minutes,
        hourly_rate=hourly_rate,
        total_price=total_price,
        notes=notes,
        status=BookingStatus.PENDING
    )

    db.add(appointment)
    db.commit()
    db.refresh(appointment)
    return appointment


def confirm_appointment(db: Session, appointment_id: int, meeting_link: str = None) -> Optional[Appointment]:
    appointment = db.query(Appointment).filter(Appointment.id == appointment_id).first()
    if not appointment or appointment.status != BookingStatus.PENDING:
        return None

    appointment.status = BookingStatus.CONFIRMED
    appointment.confirmed_at = datetime.utcnow()
    if meeting_link:
        appointment.meeting_link = meeting_link

    # Update teacher stats
    teacher = get_teacher_by_id(db, appointment.teacher_id)
    if teacher:
        teacher.total_sessions += 1

    db.commit()
    db.refresh(appointment)
    return appointment


def cancel_appointment(db: Session, appointment_id: int, cancelled_by: str = "parent") -> Optional[Appointment]:
    appointment = db.query(Appointment).filter(Appointment.id == appointment_id).first()
    if not appointment:
        return None

    appointment.status = BookingStatus.CANCELLED
    if cancelled_by == "parent":
        appointment.notes = f"Cancelled by parent: {appointment.notes or ''}"
    db.commit()
    db.refresh(appointment)
    return appointment


def get_user_appointments(db: Session, parent_id: int = None, teacher_id: int = None, status: BookingStatus = None) -> List[Appointment]:
    query = db.query(Appointment)
    if parent_id:
        query = query.filter(Appointment.parent_id == parent_id)
    if teacher_id:
        query = query.filter(Appointment.teacher_id == teacher_id)
    if status:
        query = query.filter(Appointment.status == status)
    return query.order_by(Appointment.scheduled_at).all()