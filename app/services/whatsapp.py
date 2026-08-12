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