"""WhatsApp reminders via Meta WhatsApp Cloud API. Switched off while WHATSAPP_TOKEN / WHATSAPP_PHONE_ID are empty.

Business-initiated messages must use an approved template. Create one in WhatsApp Manager named
`appointment_reminder` (category Utility, language English) with body e.g.:
  Hi {{1}}, reminder: your appointment with {{2}} is on {{3}} at {{4}}. Reply STOP to opt out.
"""
import logging
import re

import httpx

from app.config import settings

log = logging.getLogger(__name__)
GRAPH = "https://graph.facebook.com/v21.0"


def to_e164_india(phone: str) -> str | None:
    """'98765 43210' / '+91-98765-43210' / '09876543210' → '919876543210'. None if not a usable number."""
    digits = re.sub(r"\D", "", phone or "")
    if len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    if len(digits) == 10:
        digits = "91" + digits
    return digits if 11 <= len(digits) <= 15 else None


def send_reminder(phone: str, params: list[str]) -> bool:
    """Send the reminder template. Never raises — a WhatsApp outage must not break the reminder job."""
    to = to_e164_india(phone)
    if not settings.whatsapp_enabled or not to:
        return False
    try:
        r = httpx.post(
            f"{GRAPH}/{settings.WHATSAPP_PHONE_ID}/messages",
            headers={"Authorization": f"Bearer {settings.WHATSAPP_TOKEN}"},
            json={
                "messaging_product": "whatsapp",
                "to": to,
                "type": "template",
                "template": {
                    "name": settings.WHATSAPP_TEMPLATE,
                    "language": {"code": "en"},
                    "components": [{"type": "body", "parameters": [{"type": "text", "text": p} for p in params]}],
                },
            },
            timeout=10,
        )
        if r.status_code >= 400:
            log.warning("WhatsApp send failed %s: %s", r.status_code, r.text[:300])
        return r.status_code < 400
    except httpx.HTTPError as e:
        log.warning("WhatsApp unreachable: %s", e)
        return False