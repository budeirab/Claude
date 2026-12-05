"""Website: add the event to a WordPress site.

WP_MODE=events_calendar  -> an event in The Events Calendar plugin (shows on the site's calendar)
WP_MODE=post             -> a regular blog post, optionally in an "Events" category
Authentication uses a WordPress Application Password (Users -> Profile -> Application Passwords).
"""
from __future__ import annotations

import html
import re

import requests

from .config import settings
from .extract import FlyerReading


def _auth() -> tuple[str, str]:
    return settings.wp_user, settings.wp_app_password


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:60] or "event-flyer"


def upload_flyer(jpeg: bytes, title: str) -> dict:
    r = requests.post(
        f"{settings.wp_url}/wp-json/wp/v2/media",
        auth=_auth(), timeout=60,
        headers={"Content-Disposition": f'attachment; filename="{_slug(title)}.jpg"', "Content-Type": "image/jpeg"},
        data=jpeg,
    )
    r.raise_for_status()
    media = r.json()
    requests.post(f"{settings.wp_url}/wp-json/wp/v2/media/{media['id']}", auth=_auth(), timeout=30,
                  json={"alt_text": f"Flyer: {title}"})
    return media


def publish(reading: FlyerReading, jpeg: bytes) -> str:
    """Returns the public URL of the new event page."""
    ev, posts = reading.event, reading.posts
    media = upload_flyer(jpeg, ev.title)
    body = posts.website_html + f'\n<p><img src="{html.escape(media["source_url"])}" alt="Flyer: {html.escape(ev.title)}"></p>'

    if settings.wp_mode == "events_calendar" and ev.date:  # a weekly class with no date becomes a post
        start = f"{ev.date} {ev.start_time or '00:00'}:00"
        end_day = ev.end_date or ev.date
        end = f"{end_day} {ev.end_time or ev.start_time or '23:59'}:00"
        if ev.end_time is None and ev.start_time:
            # No end time printed: assume two hours so calendars show a sensible block.
            h, m = map(int, ev.start_time.split(":"))
            end = f"{end_day} {min(h + 2, 23):02d}:{m:02d}:00"
        payload = {
            "title": ev.title,
            "description": body,
            "start_date": start,
            "end_date": end,
            "all_day": ev.start_time is None,
            "timezone": settings.timezone,
            "image": media["id"],
            "status": "publish",
            "website": ev.registration_url or "",
            "cost": ev.cost or "",
        }
        r = requests.post(f"{settings.wp_url}/wp-json/tribe/events/v1/events", auth=_auth(), json=payload, timeout=60)
        r.raise_for_status()
        return r.json().get("url", "")

    payload = {
        "title": ev.title,
        "content": body,
        "status": "publish",
        "featured_media": media["id"],
    }
    if settings.wp_post_category_id:
        payload["categories"] = [int(settings.wp_post_category_id)]
    r = requests.post(f"{settings.wp_url}/wp-json/wp/v2/posts", auth=_auth(), json=payload, timeout=60)
    r.raise_for_status()
    return r.json().get("link", "")
