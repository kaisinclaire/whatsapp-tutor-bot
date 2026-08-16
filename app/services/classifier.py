import json
import re
from typing import Dict, Any, List, Optional
from app.schemas import IntentType, ClassificationResult
from app.config import settings


# Rule-based patterns for intent classification
INTENT_PATTERNS = {
    IntentType.GREETING: [
        r"\b(hi|hello|hey|good morning|good afternoon|good evening|hola|namaste)\b",
        r"^hi$|^hello$|^hey$",
    ],
    IntentType.TUTORING_INQUIRY: [
        r"\b(tutor|tutoring|tuition|lessons?|classes?|teach|learn|study|help with)\b",
        r"\b(math|physics|chemistry|biology|english|science|history|geography)\b",
        r"\b(grade|class|year)\s*\d+\b",
        r"\b(looking for|need|want|searching for).*tutor",
        r"^\s*parent\s*$",
        r"^\s*i am a parent\s*$",
    ],
    IntentType.TEACHER_APPLICATION: [
        r"\b(teacher|tutor|instructor|educator)\b.*\b(apply|application|join|work|teach|hire)\b",
        r"\b(i am|i'm)\s+(a\s+)?(teacher|tutor|instructor)",
        r"\b(want to|would like to)\s+teach",
        r"^\s*teacher\s*$",
        r"^\s*i am a teacher\s*$",
    ],
    IntentType.BOOKING: [
        r"\b(book|schedule|appointment|session|slot|time)\b",
        r"\b(when|what time|available|availability)\b",
    ],
    IntentType.CANCELLATION: [
        r"\b(cancel|cancellation|call off)\b",
    ],
    IntentType.RESCHEDULE: [
        r"\b(reschedule|change time|move|different time)\b",
    ],
    IntentType.PRICING: [
        r"\b(price|cost|fee|rate|charge|how much|expensive|cheap|budget)\b",
        r"\b(hourly|per hour|per session)\b",
    ],
    IntentType.SUBJECTS: [
        r"\b(subject|subjects|what do you teach|what subjects)\b",
    ],
    IntentType.AVAILABILITY: [
        r"\b(available|availability|when|time|schedule|open slots)\b",
    ],
    IntentType.HANDOFF: [
        r"\b(agent|human|person|representative|talk to someone|speak to)\b",
    ],
    IntentType.FAQ: [
        r"\b(how|what|where|when|why|which)\b",
        r"\b(FAQ|question|help|support)\b",
    ],
    # New intents for enhanced flows
    IntentType.TEACHER_NO_SHOW_REPORT: [
        r"\b(no.?show|no show|didn't show|did not show|missed class|student absent)\b",
        r"\b(report|reporting)\b.*\b(no.?show|no show)\b",
        r"\bstudent.*\b(no.?show|absent)\b",
        r"\bdidn't come|did not come\b",
    ],
    IntentType.TEACHER_ENHANCED_ONBOARDING: [
        r"\b(enhanced|complete|full).*\b(application|onboarding|apply)\b",
        r"\bvoice note|voice message|audio\b.*\b(background|experience|qualification)\b",
        r"\bresume|CV|curriculum vitae\b.*\b(upload|submit|send)\b",
    ],
}


COMPILED_PATTERNS = {
    intent: [re.compile(p, re.IGNORECASE) for p in patterns]
    for intent, patterns in INTENT_PATTERNS.items()
}


def classify_intent_rule_based(text: str) -> ClassificationResult:
    """Fast rule-based classification."""
    text_lower = text.lower().strip()
    scores: Dict[IntentType, int] = {}

    for intent, patterns in COMPILED_PATTERNS.items():
        score = 0
        for pattern in patterns:
            matches = len(pattern.findall(text_lower))
            score += matches
        if score > 0:
            scores[intent] = score

    if not scores:
        return ClassificationResult(
            intent=IntentType.UNKNOWN,
            confidence=0.1,
            entities={},
            suggested_reply=None
        )

    # Get top intent
    top_intent = max(scores, key=scores.get)
    max_score = scores[top_intent]
    total_score = sum(scores.values())
    confidence = min(0.9, max_score / max(total_score, 1))

    # Extract simple entities
    entities = extract_entities(text_lower)

    return ClassificationResult(
        intent=top_intent,
        confidence=confidence,
        entities=entities,
        suggested_reply=None
    )


def extract_entities(text: str) -> Dict[str, Any]:
    """Extract basic entities from text."""
    entities = {}

    # Grade extraction
    grade_match = re.search(r"\b(grade|class|year)\s*(\d{1,2})\b", text)
    if grade_match:
        grade = int(grade_match.group(2))
        if 1 <= grade <= 12:
            entities["grade"] = grade

    # Subject extraction (simple keyword matching)
    subjects = [
        "math", "mathematics", "physics", "chemistry", "biology",
        "english", "science", "history", "geography", "economics",
        "computer science", "coding", "programming", "french",
        "spanish", "german", "hindi", "sanskrit"
    ]
    found_subjects = [s for s in subjects if s in text.lower()]
    if found_subjects:
        entities["subjects"] = found_subjects

    # Budget/price extraction
    price_match = re.search(r"\b(\$?\d{1,3}(?:,\d{3})*(?:\.\d{2})?)\s*(?:per hour|/hour|hourly|usd|inr|rs)\b", text)
    if price_match:
        entities["budget"] = price_match.group(1)

    # Time/day extraction
    days = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
    found_days = [d for d in days if d in text.lower()]
    if found_days:
        entities["days"] = found_days

    time_match = re.search(r"\b(\d{1,2}):(\d{2})\s*(am|pm)?\b", text)
    if time_match:
        entities["time"] = f"{time_match.group(1)}:{time_match.group(2)} {time_match.group(3) or ''}"

    return entities


async def classify_intent_llm(text: str, context: Dict[str, Any] = None) -> ClassificationResult:
    """LLM-based classification for ambiguous cases."""
    if not settings.openrouter_api_key:
        return classify_intent_rule_based(text)

    try:
        import httpx

        system_prompt = """You are an intent classifier for a K-12 tutoring WhatsApp bot.
Classify the user's message into ONE of these intents:
- tutoring_inquiry: Parent seeking tutoring for their child
- teacher_application: Teacher wanting to join the platform
- faq: General question about the service
- booking: Want to book a session
- cancellation: Want to cancel a booking
- reschedule: Want to change booking time
- pricing: Asking about costs/rates
- subjects: Asking what subjects are taught
- availability: Asking when teachers are available
- handoff: Want to speak to human agent
- greeting: Simple greeting
- teacher_no_show_report: Teacher reporting a student no-show (needs student name and slate name)
- teacher_enhanced_onboarding: Teacher wanting to complete full onboarding with voice note and resume
- unknown: None of the above

Return JSON only: {"intent": "...", "confidence": 0.0-1.0, "entities": {}, "suggested_reply": "..."}"""

        user_prompt = f"Message: \"{text}\"\nContext: {json.dumps(context or {})}"

        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.post(
                f"{settings.openrouter_base_url}/chat/completions",
                headers={
                    "Authorization": f"Bearer {settings.openrouter_api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": settings.classifier_model,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt}
                    ],
                    "temperature": 0.1,
                    "max_tokens": 200,
                    "response_format": {"type": "json_object"}
                }
            )

        if response.status_code == 200:
            result = response.json()
            content = result["choices"][0]["message"]["content"]
            parsed = json.loads(content)
            return ClassificationResult(**parsed)
    except Exception:
        pass

    # Fallback to rule-based
    return classify_intent_rule_based(text)


async def classify_intent(text: str, context: Dict[str, Any] = None) -> ClassificationResult:
    """Main classification function - tries rules first, falls back to LLM for low confidence."""
    # Quick rule-based
    rule_result = classify_intent_rule_based(text)

    # High confidence rule match - use it
    if rule_result.confidence >= 0.7:
        return rule_result

    # Low confidence - try LLM
    llm_result = await classify_intent_llm(text, context)

    # Return the higher confidence result
    if llm_result.confidence > rule_result.confidence:
        return llm_result

    return rule_result