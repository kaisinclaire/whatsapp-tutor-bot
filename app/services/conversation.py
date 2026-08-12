import json
from typing import Dict, Any, Optional, Tuple
from datetime import datetime
from sqlalchemy.orm import Session
from app.models import Parent, Student, Conversation, ConversationState, Message, MessageDirection
from app.schemas import IntentType, ClassificationResult
from app.services.classifier import classify_intent
from app.services.faq import search_faqs, get_faq_answer
from app.services.teacher_mgmt import (
    get_teacher_by_whatsapp, create_teacher, search_teachers,
    get_available_slots, create_appointment, confirm_appointment,
    get_user_appointments
)
from app.services.whatsapp import send_whatsapp_message, create_list_message, create_button_message


# Conversation flow handlers
async def handle_new_conversation(
    db: Session,
    conversation: Conversation,
    parent: Parent,
    classification: ClassificationResult,
    message_text: str
) -> str:
    """Handle first message or reset conversation."""
    intent = classification.intent

    if intent == IntentType.GREETING:
        conversation.state = ConversationState.AWAITING_INTENT
        db.commit()
        return (
            "👋 Hello! Welcome to *TutorConnect* — your K-12 tutoring marketplace on WhatsApp.\n\n"
            "I can help you with:\n"
            "📚 *Find a tutor* for your child (Math, Science, English, etc.)\n"
            "👨‍🏫 *Become a teacher* on our platform\n"
            "❓ *Answer questions* about pricing, scheduling, subjects\n\n"
            "Are you a *parent looking for tutoring* or a *teacher wanting to join*? "
            "Just reply with **\"parent\"** or **\"teacher\"** 🙂"
        )

    elif intent == IntentType.TUTORING_INQUIRY:
        conversation.state = ConversationState.AWAITING_SUBJECT
        conversation.current_intent = "tutoring_inquiry"
        db.commit()
        subjects = classification.entities.get("subjects", [])
        if subjects:
            conversation.context_data = json.dumps({"subjects": subjects})
            db.commit()
            return await handle_subject_selection(db, conversation, parent, classification, ", ".join(subjects))
        return (
            "Great! What *subject(s)* does your child need help with?\n"
            "You can list multiple (e.g., \"Math and Physics\" or \"Grade 8 Science\")."
        )

    elif intent == IntentType.TEACHER_APPLICATION:
        conversation.state = ConversationState.AWAITING_TEACHER_ONBOARDING
        conversation.current_intent = "teacher_application"
        db.commit()
        return (
            "Welcome! 🎓 We'd love to have you on board as a tutor.\n\n"
            "First, what's your *full name*?"
        )

    elif intent == IntentType.FAQ:
        return await handle_faq(db, conversation, parent, classification, message_text)

    elif intent == IntentType.PRICING:
        return (
            "Our tutors set their own hourly rates, typically ranging from *$15–$75/hour* "
            "depending on subject, grade level, and tutor experience.\n\n"
            "Once you tell me the *subject* and *grade*, I can show you available tutors with their exact rates. "
            "What subject and grade are you looking for?"
        )

    elif intent == IntentType.SUBJECTS:
        return (
            "We offer tutoring in all major K-12 subjects:\n"
            "📐 *Math* (Arithmetic, Algebra, Geometry, Calculus)\n"
            "🔬 *Science* (Physics, Chemistry, Biology)\n"
            "📖 *English* (Reading, Writing, Grammar, Literature)\n"
            "🌍 *Social Studies* (History, Geography, Economics)\n"
            "💻 *Computer Science* (Coding, Programming)\n"
            "🗣 *Languages* (Spanish, French, Hindi, etc.)\n\n"
            "What subject and *grade level* are you interested in?"
        )

    elif intent == IntentType.AVAILABILITY:
        return (
            "Our tutors have flexible schedules across time zones! "
            "Once you choose a subject and grade, I'll show you available time slots.\n\n"
            "What *subject* and *grade* are you looking for?"
        )

    elif intent == IntentType.HANDOFF:
        conversation.state = ConversationState.HANDOFF
        db.commit()
        return (
            "I'll connect you with a human agent shortly. 🤝\n"
            "In the meantime, feel free to browse our FAQ or let me know if there's anything specific I can help with."
        )

    else:
        return (
            "I'm not sure I understand. Could you clarify?\n\n"
            "You can say things like:\n"
            "• \"I'm a parent looking for a math tutor for grade 5\"\n"
            "• \"I want to teach high school physics\"\n"
            "• \"How much does tutoring cost?\"\n"
            "• \"What subjects do you offer?\""
        )


async def handle_subject_selection(
    db: Session,
    conversation: Conversation,
    parent: Parent,
    classification: ClassificationResult,
    message_text: str
) -> str:
    """Handle subject selection."""
    entities = classification.entities
    subjects = entities.get("subjects", [])
    grade = entities.get("grade")

    # Try to extract from message if not in entities
    if not subjects:
        # Simple extraction
        import re
        subject_keywords = ["math", "physics", "chemistry", "biology", "english", "science", "history", "geography", "economics", "coding", "programming", "french", "spanish", "hindi"]
        found = [s for s in subject_keywords if s in message_text.lower()]
        if found:
            subjects = found

    if not subjects:
        return "Could you tell me which *subject(s)* your child needs help with? (e.g., Math, Physics, English)"

    context = json.loads(conversation.context_data) if conversation.context_data else {}
    context["subjects"] = subjects
    if grade:
        context["grade"] = grade
    conversation.context_data = json.dumps(context)

    if not grade:
        conversation.state = ConversationState.AWAITING_GRADE
        db.commit()
        return f"Got it — *{', '.join(subjects)}*. What *grade level* is your child in? (1–12)"

    # Have both subject and grade
    conversation.state = ConversationState.AWAITING_BUDGET
    db.commit()
    return await show_teacher_options(db, conversation, parent, subjects[0], grade)


async def handle_grade_selection(
    db: Session,
    conversation: Conversation,
    parent: Parent,
    classification: ClassificationResult,
    message_text: str
) -> str:
    """Handle grade selection."""
    import re
    grade_match = re.search(r"\b(\d{1,2})\b", message_text)
    if not grade_match:
        return "Please enter a *grade number* between 1 and 12 (e.g., \"5\" or \"Grade 8\")."

    grade = int(grade_match.group(1))
    if not 1 <= grade <= 12:
        return "Grade must be between *1 and 12*. Please try again."

    context = json.loads(conversation.context_data) if conversation.context_data else {}
    context["grade"] = grade
    conversation.context_data = json.dumps(context)

    subjects = context.get("subjects", [])
    if not subjects:
        conversation.state = ConversationState.AWAITING_SUBJECT
        db.commit()
        return "What *subject* are you looking for?"

    conversation.state = ConversationState.AWAITING_BUDGET
    db.commit()
    return await show_teacher_options(db, conversation, parent, subjects[0], grade)


async def show_teacher_options(
    db: Session,
    conversation: Conversation,
    parent: Parent,
    subject: str,
    grade: int
) -> str:
    """Show available teachers for subject/grade."""
    teachers = search_teachers(db, subject=subject, grade=grade)

    if not teachers:
        return (
            f"Sorry, no tutors available for *{subject}* (Grade {grade}) right now. 😔\n"
            "Would you like me to notify you when someone joins, or try a different subject/grade?"
        )

    # Store teacher options in context
    context = json.loads(conversation.context_data) if conversation.context_data else {}
    context["teacher_options"] = [
        {"id": t.id, "name": t.name, "rate": t.hourly_rate, "rating": t.rating}
        for t in teachers[:10]
    ]
    conversation.context_data = json.dumps(context)
    conversation.state = ConversationState.AWAITING_TEACHER_SELECTION
    db.commit()

    # Create interactive list
    sections = [{
        "title": f"Available {subject} Tutors (Grade {grade})",
        "rows": [
            {
                "id": f"teacher_{t.id}",
                "title": f"{t.name} — ${t.hourly_rate}/hr",
                "description": f"⭐ {t.rating:.1f} | {t.total_sessions} sessions"
            }
            for t in teachers[:10]
        ]
    }]

    # We'll send the list via WhatsApp interactive message
    # For now return text version
    teacher_list = "\n".join([
        f"{i+1}. *{t.name}* — ${t.hourly_rate}/hr | ⭐ {t.rating:.1f} ({t.total_sessions} sessions)"
        for i, t in enumerate(teachers[:5])
    ])

    return (
        f"Found *{len(teachers)}* tutors for *{subject}* (Grade {grade}):\n\n"
        f"{teacher_list}\n\n"
        f"Reply with the *number* (1-{min(5, len(teachers))}) to choose, or \"more\" to see more options."
    )


async def handle_teacher_selection(
    db: Session,
    conversation: Conversation,
    parent: Parent,
    classification: ClassificationResult,
    message_text: str
) -> str:
    """Handle teacher selection."""
    import re
    context = json.loads(conversation.context_data) if conversation.context_data else {}
    teacher_options = context.get("teacher_options", [])

    # Check for number selection
    num_match = re.search(r"\b(\d+)\b", message_text)
    if num_match:
        idx = int(num_match.group(1)) - 1
        if 0 <= idx < len(teacher_options):
            teacher = teacher_options[idx]
            context["selected_teacher_id"] = teacher["id"]
            context["selected_teacher_name"] = teacher["name"]
            context["selected_teacher_rate"] = teacher["rate"]
            conversation.context_data = json.dumps(context)

            conversation.state = ConversationState.AWAITING_SLOT_SELECTION
            db.commit()

            # Show available slots
            subject = context.get("subjects", [""])[0] if context.get("subjects") else ""
            grade = context.get("grade", 1)
            slots = get_available_slots(db, teacher["id"], subject, grade)

            if not slots:
                return f"Sorry, *{teacher['name']}* has no available slots right now. Try another tutor?"

            context["available_slots"] = [
                {"start": s.start_time.isoformat(), "end": s.end_time.isoformat(), "duration": s.duration_minutes}
                for s in slots[:10]
            ]
            conversation.context_data = json.dumps(context)

            slot_list = "\n".join([
                f"{i+1}. {s.start_time.strftime('%a %b %d, %I:%M %p')} — {s.end_time.strftime('%I:%M %p')} ({s.duration_minutes} min)"
                for i, s in enumerate(slots[:5])
            ])

            return (
                f"Great! *{teacher['name']}* has these available slots:\n\n"
                f"{slot_list}\n\n"
                f"Reply with the *number* (1-{min(5, len(slots))}) to book, or \"more\" for more slots."
            )

    return "Please reply with the *number* of the tutor you'd like to choose (e.g., \"1\")."


async def handle_slot_selection(
    db: Session,
    conversation: Conversation,
    parent: Parent,
    classification: ClassificationResult,
    message_text: str
) -> str:
    """Handle time slot selection."""
    import re
    context = json.loads(conversation.context_data) if conversation.context_data else {}
    available_slots = context.get("available_slots", [])

    num_match = re.search(r"\b(\d+)\b", message_text)
    if num_match:
        idx = int(num_match.group(1)) - 1
        if 0 <= idx < len(available_slots):
            slot = available_slots[idx]
            context["selected_slot"] = slot
            conversation.context_data = json.dumps(context)

            conversation.state = ConversationState.AWAITING_CONFIRMATION
            db.commit()

            teacher_name = context.get("selected_teacher_name", "the tutor")
            teacher_rate = context.get("selected_teacher_rate", 0)
            subject = context.get("subjects", [""])[0] if context.get("subjects") else ""
            grade = context.get("grade", 1)
            duration = slot["duration"]
            total_price = teacher_rate * (duration / 60)

            start_dt = datetime.fromisoformat(slot["start"])
            end_dt = datetime.fromisoformat(slot["end"])

            return (
                f"Perfect! Ready to book:\n\n"
                f"👨‍🏫 *Tutor:* {teacher_name}\n"
                f"📚 *Subject:* {subject} (Grade {grade})\n"
                f"📅 *Time:* {start_dt.strftime('%a %b %d, %I:%M %p')} – {end_dt.strftime('%I:%M %p')}\n"
                f"⏱ *Duration:* {duration} minutes\n"
                f"💰 *Rate:* ${teacher_rate}/hr\n"
                f"💵 *Total:* ${total_price:.2f}\n\n"
                f"Reply **\"confirm\"** to book, or **\"cancel\"** to go back."
            )

    return "Please reply with the *number* of the time slot you'd like (e.g., \"1\")."


async def handle_confirmation(
    db: Session,
    conversation: Conversation,
    parent: Parent,
    classification: ClassificationResult,
    message_text: str
) -> str:
    """Handle booking confirmation."""
    text_lower = message_text.lower().strip()

    if "confirm" in text_lower or text_lower in ["yes", "y", "book", "ok"]:
        context = json.loads(conversation.context_data) if conversation.context_data else {}

        # Get or create student
        student = None
        if parent.students:
            student = parent.students[0]  # Use first student for now
        else:
            # Create a default student
            student = Student(
                parent_id=parent.id,
                name="Child",
                grade=context.get("grade", 1)
            )
            db.add(student)
            db.flush()

        slot = context.get("selected_slot", {})
        teacher_id = context.get("selected_teacher_id")
        subject = context.get("subjects", [""])[0] if context.get("subjects") else ""
        grade = context.get("grade", 1)

        start_dt = datetime.fromisoformat(slot["start"])
        duration = slot["duration"]

        appointment = create_appointment(
            db=db,
            parent_id=parent.id,
            student_id=student.id,
            teacher_id=teacher_id,
            subject=subject,
            grade=grade,
            scheduled_at=start_dt,
            duration_minutes=duration
        )

        if not appointment:
            return "Sorry, that slot was just taken. Please choose another time."

        # Send confirmation to parent
        teacher_name = context.get("selected_teacher_name", "your tutor")
        end_dt = datetime.fromisoformat(slot["end"])

        confirmation_msg = (
            f"✅ *Booking Confirmed!*\n\n"
            f"👨‍🏫 *Tutor:* {teacher_name}\n"
            f"📚 *Subject:* {subject} (Grade {grade})\n"
            f"📅 *Date:* {start_dt.strftime('%a %b %d, %Y')}\n"
            f"🕐 *Time:* {start_dt.strftime('%I:%M %p')} – {end_dt.strftime('%I:%M %p')}\n"
            f"⏱ *Duration:* {duration} minutes\n"
            f"💵 *Total:* ${appointment.total_price:.2f}\n\n"
            f"Your tutor will send the meeting link before the session. "
            f"You'll receive a reminder 1 hour before. 📱\n\n"
            f"Need anything else? Just let me know!"
        )

        conversation.state = ConversationState.COMPLETED
        db.commit()
        return confirmation_msg

    elif "cancel" in text_lower or text_lower in ["no", "n", "back"]:
        conversation.state = ConversationState.AWAITING_TEACHER_SELECTION
        db.commit()
        return "No problem! Let me know if you'd like to choose a different tutor or time."

    return "Please reply **\"confirm\"** to book or **\"cancel\"** to go back."


# Teacher onboarding flow
async def handle_teacher_onboarding(
    db: Session,
    conversation: Conversation,
    parent: Parent,  # Reusing parent model for teacher contact
    classification: ClassificationResult,
    message_text: str
) -> str:
    """Handle teacher application flow."""
    context = json.loads(conversation.context_data) if conversation.context_data else {}
    step = context.get("teacher_step", "name")

    if step == "name":
        context["teacher_name"] = message_text.strip()
        context["teacher_step"] = "subjects"
        conversation.context_data = json.dumps(context)
        conversation.state = ConversationState.AWAITING_TEACHER_SUBJECTS
        db.commit()
        return (
            f"Nice to meet you, *{message_text.strip()}*! 👋\n\n"
            f"What *subject(s)* do you want to teach? "
            f"List them (e.g., \"Math, Physics\" or \"High School English\")."
        )

    elif step == "subjects":
        context["teacher_subjects"] = message_text.strip()
        context["teacher_step"] = "price"
        conversation.context_data = json.dumps(context)
        conversation.state = ConversationState.AWAITING_TEACHER_PRICE
        db.commit()
        return (
            f"Great! What's your *hourly rate* in USD? (e.g., \"25\" or \"30 per hour\")"
        )

    elif step == "price":
        import re
        price_match = re.search(r"(\d+(?:\.\d{2})?)", message_text)
        if not price_match:
            return "Please enter a *number* for your hourly rate (e.g., \"30\" or \"25.50\")."

        rate = float(price_match.group(1))
        if rate < 5 or rate > 200:
            return "Rate must be between *$5 and $200/hour*. Please enter a valid amount."

        context["teacher_rate"] = rate
        context["teacher_step"] = "availability"
        conversation.context_data = json.dumps(context)
        conversation.state = ConversationState.AWAITING_TEACHER_AVAILABILITY
        db.commit()
        return (
            f"Perfect — *${rate}/hour*.\n\n"
            f"Now tell me your *availability* (days and times in UTC).\n"
            f"Format: \"Mon 9-12, Tue 14-17, Wed 10-13\" or similar."
        )

    elif step == "availability":
        # Parse availability (simplified)
        context["teacher_availability"] = message_text.strip()
        conversation.context_data = json.dumps(context)

        # Create teacher record
        teacher_data = {
            "whatsapp_id": parent.whatsapp_id,
            "name": context.get("teacher_name"),
            "email": parent.email,
            "phone": parent.phone,
            "bio": f"Teaches: {context.get('teacher_subjects')}. Availability: {context.get('teacher_availability')}",
            "hourly_rate": context.get("teacher_rate"),
            "currency": "USD",
            "is_active": True,
            "is_verified": False,  # Admin verifies later
            "subjects": [
                {"subject": s.strip(), "grade_min": 1, "grade_max": 12, "is_primary": i == 0}
                for i, s in enumerate(context.get("teacher_subjects", "").split(","))
            ],
            "availability": []  # Parsed separately
        }

        teacher = create_teacher(db, teacher_data)

        conversation.state = ConversationState.COMPLETED
        db.commit()

        return (
            f"🎉 *Application submitted!*\n\n"
            f"Thanks *{teacher.name}*! Your profile is pending verification.\n"
            f"Our team will review and activate your account within 24 hours.\n\n"
            f"You'll receive a WhatsApp message once you're live and can start accepting students. 🚀"
        )

    return "Something went wrong. Let's start over — what's your name?"


# FAQ handler
async def handle_faq(
    db: Session,
    conversation: Conversation,
    parent: Parent,
    classification: ClassificationResult,
    message_text: str
) -> str:
    """Handle FAQ queries."""
    faqs = search_faqs(db, message_text, language=parent.preferred_language or "en", limit=3)

    if not faqs:
        return (
            "I don't have a specific answer for that. 🤔\n"
            "You can try rephrasing, or I can connect you with a human agent. "
            "Just say \"agent\" or \"talk to someone\"."
        )

    if len(faqs) == 1:
        return get_faq_answer(faqs[0])

    # Multiple matches - show options
    faq_list = "\n".join([
        f"{i+1}. {f.question}"
        for i, f in enumerate(faqs)
    ])
    return (
        f"Here are some related questions:\n\n"
        f"{faq_list}\n\n"
        f"Reply with the *number* to see the answer, or ask another question."
    )


# Main dispatcher
async def process_message(
    db: Session,
    whatsapp_id: str,
    message_text: str,
    message_type: str = "text",
    raw_payload: dict = None
) -> str:
    """Main message processing pipeline."""
    # Get or create parent/contact
    parent = db.query(Parent).filter(Parent.whatsapp_id == whatsapp_id).first()
    if not parent:
        parent = Parent(whatsapp_id=whatsapp_id)
        db.add(parent)
        db.flush()

    # Get or create conversation
    conversation = db.query(Conversation).filter(
        Conversation.parent_id == parent.id,
        Conversation.state != ConversationState.COMPLETED
    ).order_by(Conversation.last_message_at.desc()).first()

    if not conversation:
        conversation = Conversation(parent_id=parent.id, state=ConversationState.NEW)
        db.add(conversation)
        db.flush()

    # Log incoming message
    msg = Message(
        conversation_id=conversation.id,
        direction=MessageDirection.INBOUND,
        content=message_text,
        message_type=message_type,
        raw_payload=json.dumps(raw_payload) if raw_payload else None
    )
    db.add(msg)

    # Classify intent
    context = json.loads(conversation.context_data) if conversation.context_data else {}
    classification = await classify_intent(message_text, context)

    # Route to handler based on state
    reply = ""
    if conversation.state == ConversationState.NEW or conversation.state == ConversationState.AWAITING_INTENT:
        reply = await handle_new_conversation(db, conversation, parent, classification, message_text)

    elif conversation.state == ConversationState.AWAITING_SUBJECT:
        reply = await handle_subject_selection(db, conversation, parent, classification, message_text)

    elif conversation.state == ConversationState.AWAITING_GRADE:
        reply = await handle_grade_selection(db, conversation, parent, classification, message_text)

    elif conversation.state == ConversationState.AWAITING_BUDGET:
        reply = await handle_budget_selection(db, conversation, parent, classification, message_text)

    elif conversation.state == ConversationState.AWAITING_TEACHER_SELECTION:
        reply = await handle_teacher_selection(db, conversation, parent, classification, message_text)

    elif conversation.state == ConversationState.AWAITING_SLOT_SELECTION:
        reply = await handle_slot_selection(db, conversation, parent, classification, message_text)

    elif conversation.state == ConversationState.AWAITING_CONFIRMATION:
        reply = await handle_confirmation(db, conversation, parent, classification, message_text)

    elif conversation.state == ConversationState.AWAITING_TEACHER_ONBOARDING:
        reply = await handle_teacher_onboarding(db, conversation, parent, classification, message_text)

    elif conversation.state == ConversationState.AWAITING_TEACHER_SUBJECTS:
        reply = await handle_teacher_onboarding(db, conversation, parent, classification, message_text)

    elif conversation.state == ConversationState.AWAITING_TEACHER_PRICE:
        reply = await handle_teacher_onboarding(db, conversation, parent, classification, message_text)

    elif conversation.state == ConversationState.AWAITING_TEACHER_AVAILABILITY:
        reply = await handle_teacher_onboarding(db, conversation, parent, classification, message_text)

    elif conversation.state == ConversationState.HANDOFF:
        reply = "A human agent will be with you shortly. 🤝"

    else:
        reply = "I'm not sure how to proceed. Type \"menu\" to start over."

    # Log outgoing message
    out_msg = Message(
        conversation_id=conversation.id,
        direction=MessageDirection.OUTBOUND,
        content=reply,
        message_type="text"
    )
    db.add(out_msg)

    conversation.last_message_at = datetime.utcnow()
    db.commit()

    return reply


async def handle_budget_selection(
    db: Session,
    conversation: Conversation,
    parent: Parent,
    classification: ClassificationResult,
    message_text: str
) -> str:
    """Handle budget input - optional, just filter teachers."""
    import re
    budget_match = re.search(r"(\d+(?:,\d{3})*(?:\.\d{2})?)", message_text.replace(",", ""))
    context = json.loads(conversation.context_data) if conversation.context_data else {}

    if budget_match:
        budget = float(budget_match.group(1))
        context["max_budget"] = budget
        conversation.context_data = json.dumps(context)

    # Show teachers anyway (budget is optional filter)
    subjects = context.get("subjects", [])
    grade = context.get("grade", 1)
    if subjects:
        return await show_teacher_options(db, conversation, parent, subjects[0], grade)

    return "What subject are you looking for?"