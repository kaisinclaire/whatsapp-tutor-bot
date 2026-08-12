import hmac
import hashlib
from fastapi import APIRouter, Request, HTTPException, Depends, Query
from fastapi.responses import PlainTextResponse
from sqlalchemy.orm import Session
from app.database import get_db
from app.config import settings
from app.services.whatsapp import send_whatsapp_message
from app.services.conversation import process_message
from app.schemas import SimulatorMessage


router = APIRouter()


def verify_webhook_signature(payload: bytes, signature: str) -> bool:
    """Verify WhatsApp webhook signature."""
    if not settings.whatsapp_app_secret:
        return True  # Skip in dev
    expected = hmac.new(
        settings.whatsapp_app_secret.encode(),
        payload,
        hashlib.sha256
    ).hexdigest()
    return hmac.compare_digest(f"sha256={expected}", signature)


@router.get("/webhook")
async def verify_webhook(
    hub_mode: str = Query(None, alias="hub.mode"),
    hub_challenge: str = Query(None, alias="hub.challenge"),
    hub_verify_token: str = Query(None, alias="hub.verify_token")
):
    """WhatsApp webhook verification endpoint."""
    if hub_mode == "subscribe" and hub_verify_token == settings.whatsapp_verify_token:
        return PlainTextResponse(hub_challenge)
    raise HTTPException(status_code=403, detail="Verification failed")


@router.post("/webhook")
async def receive_webhook(
    request: Request,
    db: Session = Depends(get_db)
):
    """Receive WhatsApp messages."""
    # Verify signature
    signature = request.headers.get("X-Hub-Signature-256", "")
    payload = await request.body()

    if not verify_webhook_signature(payload, signature):
        raise HTTPException(status_code=401, detail="Invalid signature")

    try:
        data = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON")

    # Process webhook payload
    # WhatsApp sends: { "object": "whatsapp_business_account", "entry": [...] }
    for entry in data.get("entry", []):
        for change in entry.get("changes", []):
            value = change.get("value", {})
            messages = value.get("messages", [])
            contacts = value.get("contacts", [])

            for message in messages:
                from_number = message.get("from")
                msg_type = message.get("type")
                msg_id = message.get("id")

                # Extract message content based on type
                message_text = ""
                if msg_type == "text":
                    message_text = message.get("text", {}).get("body", "")
                elif msg_type == "interactive":
                    interactive = message.get("interactive", {})
                    if interactive.get("type") == "button_reply":
                        message_text = interactive["button_reply"].get("title", "")
                    elif interactive.get("type") == "list_reply":
                        message_text = interactive["list_reply"].get("title", "")
                elif msg_type == "location":
                    loc = message.get("location", {})
                    message_text = f"Location: {loc.get('latitude')}, {loc.get('longitude')}"
                else:
                    message_text = f"[{msg_type} message]"

                if message_text and from_number:
                    # Process the message
                    reply = await process_message(
                        db=db,
                        whatsapp_id=from_number,
                        message_text=message_text,
                        message_type=msg_type,
                        raw_payload=data
                    )

                    # Send reply
                    if reply:
                        await send_whatsapp_message(to=from_number, message=reply)

    return {"status": "ok"}


# ===== TEST SIMULATOR ENDPOINTS =====

@router.post("/test/simulate")
async def simulate_message(
    sim_msg: SimulatorMessage,
    db: Session = Depends(get_db)
):
    """Simulate an incoming WhatsApp message for testing."""
    reply = await process_message(
        db=db,
        whatsapp_id=sim_msg.from_number,
        message_text=sim_msg.message,
        message_type=sim_msg.message_type
    )
    return {"reply": reply, "from": sim_msg.from_number}


@router.get("/test/conversation/{whatsapp_id}")
async def get_conversation_state(
    whatsapp_id: str,
    db: Session = Depends(get_db)
):
    """Get current conversation state for a test number."""
    from app.models import Parent, Conversation
    parent = db.query(Parent).filter(Parent.whatsapp_id == whatsapp_id).first()
    if not parent:
        return {"error": "No conversation found"}

    conversation = db.query(Conversation).filter(
        Conversation.parent_id == parent.id
    ).order_by(Conversation.last_message_at.desc()).first()

    if not conversation:
        return {"error": "No active conversation"}

    return {
        "whatsapp_id": whatsapp_id,
        "parent_name": parent.name,
        "state": conversation.state.value,
        "current_intent": conversation.current_intent,
        "context_data": conversation.context_data,
        "last_message_at": conversation.last_message_at
    }


@router.post("/test/reset/{whatsapp_id}")
async def reset_conversation(
    whatsapp_id: str,
    db: Session = Depends(get_db)
):
    """Reset conversation for testing."""
    from app.models import Parent, Conversation, Message
    parent = db.query(Parent).filter(Parent.whatsapp_id == whatsapp_id).first()
    if not parent:
        return {"error": "No conversation found"}

    # Mark all conversations as completed
    db.query(Conversation).filter(Conversation.parent_id == parent.id).update({
        Conversation.state: "completed"
    })
    db.commit()
    return {"status": "reset", "whatsapp_id": whatsapp_id}


@router.get("/test/health")
async def health_check():
    return {"status": "healthy", "service": "whatsapp-tutor-bot"}