import re
from typing import List, Optional
from sqlalchemy.orm import Session
from app.models import FAQ
from app.schemas import FAQCreate, FAQUpdate


def search_faqs(db: Session, query: str, language: str = "en", limit: int = 5) -> List[FAQ]:
    """Search FAQs by keyword matching and return best matches."""
    faqs = db.query(FAQ).filter(
        FAQ.is_active == True,
        FAQ.language == language
    ).order_by(FAQ.priority.desc()).all()

    if not faqs:
        return []

    query_lower = query.lower()
    scored_faqs = []

    for faq in faqs:
        score = 0
        # Check keywords
        if faq.keywords:
            keywords = [k.strip().lower() for k in faq.keywords.split(",")]
            for kw in keywords:
                if kw in query_lower:
                    score += 10
        # Check question text
        question_words = set(re.findall(r'\w+', faq.question.lower()))
        query_words = set(re.findall(r'\w+', query_lower))
        overlap = len(question_words & query_words)
        score += overlap * 2

        if score > 0:
            scored_faqs.append((score, faq))

    scored_faqs.sort(key=lambda x: x[0], reverse=True)
    return [faq for _, faq in scored_faqs[:limit]]


def get_faq_answer(faq: FAQ) -> str:
    """Format FAQ answer for WhatsApp."""
    return f"📋 *{faq.question}*\n\n{faq.answer}"


def create_faq(db: Session, faq_data: FAQCreate) -> FAQ:
    faq = FAQ(**faq_data.model_dump())
    db.add(faq)
    db.commit()
    db.refresh(faq)
    return faq


def update_faq(db: Session, faq_id: int, faq_data: FAQUpdate) -> Optional[FAQ]:
    faq = db.query(FAQ).filter(FAQ.id == faq_id).first()
    if not faq:
        return None

    update_data = faq_data.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(faq, field, value)

    db.commit()
    db.refresh(faq)
    return faq


def delete_faq(db: Session, faq_id: int) -> bool:
    faq = db.query(FAQ).filter(FAQ.id == faq_id).first()
    if not faq:
        return False
    db.delete(faq)
    db.commit()
    return True


def get_all_faqs(db: Session, language: str = None) -> List[FAQ]:
    query = db.query(FAQ).filter(FAQ.is_active == True)
    if language:
        query = query.filter(FAQ.language == language)
    return query.order_by(FAQ.priority.desc(), FAQ.category).all()