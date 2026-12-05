"""WhatsApp broadcast through the WhatsApp Business Cloud API.

Meta only lets a business start a conversation with an approved message template,
and only with people who agreed to get messages. The template this sends is in the
README ("masjid_event_announcement"): an image header (the flyer) and four body
values: {{1}} event name, {{2}} when, {{3}} where, {{4}} details.
"""
from __future__ import annotations

import re
import time

import requests

from .config import settings
from .extract import FlyerReading


def _url(path: str) -> str:
    return f"https://graph.facebook.com/{settings.meta_graph_version}/{path}"


def _headers() -> dict:
    return {"Authorization": f"Bearer {settings.wa_token}"}


def _param(text: str, limit: int) -> str:
    """Template values may not contain new lines, tabs or more than 4 spaces in a row."""
    text = re.sub(r"\s+", " ", text or "").strip()
    return (text[: limit - 1] + "…") if len(text) > limit else (text or "-")


def upload_flyer(jpeg: bytes) -> str:
    r = requests.post(
        _url(f"{settings.wa_phone_number_id}/media"), headers=_headers(), timeout=120,
        data={"messaging_product": "whatsapp", "type": "image/jpeg"},
        files={"file": ("flyer.jpg", jpeg, "image/jpeg")},
    )
    if r.status_code >= 400:
        raise RuntimeError(f"WhatsApp media upload failed: {r.text[:300]}")
    return r.json()["id"]


def broadcast(reading: FlyerReading, jpeg: bytes, phones: list[str]) -> tuple[list[str], dict[str, str]]:
    """Send to every subscriber. Returns (sent, {phone: error})."""
    ev, posts = reading.event, reading.posts
    media_id = upload_flyer(jpeg)
    body = [
        _param(ev.title, 120),
        _param(posts.whatsapp_when, 120),
        _param(posts.whatsapp_where, 120),
        _param(posts.whatsapp_details, 400),
    ]
    template = {
        "name": settings.wa_template_name,
        "language": {"code": settings.wa_template_lang},
        "components": [
            {"type": "header", "parameters": [{"type": "image", "image": {"id": media_id}}]},
            {"type": "body", "parameters": [{"type": "text", "text": t} for t in body]},
        ],
    }
    sent: list[str] = []
    failed: dict[str, str] = {}
    for phone in phones:
        r = requests.post(
            _url(f"{settings.wa_phone_number_id}/messages"), headers=_headers(), timeout=30,
            json={"messaging_product": "whatsapp", "to": phone, "type": "template", "template": template},
        )
        if r.status_code < 400:
            sent.append(phone)
        else:
            try:
                failed[phone] = r.json().get("error", {}).get("message", r.text)[:200]
            except ValueError:
                failed[phone] = r.text[:200]
        time.sleep(0.25)  # stay well under Meta's per-second limits
    return sent, failed
