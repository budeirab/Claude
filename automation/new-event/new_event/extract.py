"""Read a flyer with Claude: pull out the event details and write every post."""
from __future__ import annotations

import base64
import datetime as dt
from typing import Optional
from zoneinfo import ZoneInfo

import anthropic
from pydantic import BaseModel, Field

from .config import settings


class EventDetails(BaseModel):
    title: str = Field(description="Event name as printed on the flyer, in title case.")
    date: Optional[str] = Field(description="First (or only) date, YYYY-MM-DD. Null if the flyer has no date.")
    end_date: Optional[str] = Field(description="Last date for multi-day events, YYYY-MM-DD, else null.")
    start_time: Optional[str] = Field(description="24-hour HH:MM if a clock time is given, else null.")
    end_time: Optional[str] = Field(description="24-hour HH:MM, else null.")
    time_text: str = Field(description="Time as people would say it, e.g. '7:00 PM', 'After Maghrib', 'After Isha until 9 PM'.")
    recurrence: Optional[str] = Field(description="E.g. 'Every Saturday', or null for a one-off event.")
    location: str = Field(description="Venue. Use the masjid's name and address if the flyer gives none.")
    speakers: list[str] = Field(description="Speakers, imams or hosts named on the flyer.")
    audience: Optional[str] = Field(description="E.g. 'Sisters only', 'Youth 12-18', 'Families', or null.")
    cost: Optional[str] = Field(description="E.g. 'Free', '$10 per person', or null if not stated.")
    registration_url: Optional[str] = Field(description="Registration or info link exactly as printed, else null.")
    contact: Optional[str] = Field(description="Contact name/phone/email printed on the flyer, else null.")
    summary: str = Field(description="Two or three plain sentences describing the event, using only what the flyer says.")
    missing_or_unclear: list[str] = Field(description="Anything important that is missing, ambiguous or hard to read on the flyer.")


class EventPosts(BaseModel):
    website_html: str = Field(description="Event description for the website: 1-3 short <p> paragraphs plus a <ul> of key details. No <h1>.")
    facebook_post: str = Field(description="Facebook post, warm and clear, details on separate lines, 60-150 words, a few relevant emoji at most.")
    instagram_caption: str = Field(description="Instagram caption under 1,800 characters, details on separate lines, ending with 5-10 relevant hashtags.")
    whatsapp_when: str = Field(description="One line, max 80 chars: day, date and time, e.g. 'Saturday, Dec 13 at 7:00 PM'.")
    whatsapp_where: str = Field(description="One line, max 80 chars: the venue.")
    whatsapp_details: str = Field(description="One sentence, max 200 chars, no line breaks: what it is and who it is for.")


class FlyerReading(BaseModel):
    event: EventDetails
    posts: EventPosts


SYSTEM = """You read event flyers for {masjid} and announce the events to the community.

Rules:
- Use only facts on the flyer. Never invent speakers, prices, links, times or dates.
- Today is {today} in {tz}. If the flyer gives a day and month without a year, pick the next upcoming one.
- If no venue is printed, the event is at {masjid}, {address}.
- Keep Islamic terms as the flyer writes them (Jumu'ah, halaqa, iftar, etc.). An opening "Assalamu alaikum" is welcome; avoid hype.
- List in missing_or_unclear anything a volunteer should double-check before this goes public, such as no date, an unreadable time, or a date that does not match its weekday.
{site_line}"""


def _flyer_block(data: bytes, mime: str) -> dict:
    b64 = base64.standard_b64encode(data).decode("ascii")
    if mime == "application/pdf":
        return {"type": "document", "source": {"type": "base64", "media_type": mime, "data": b64}}
    return {"type": "image", "source": {"type": "base64", "media_type": mime, "data": b64}}


def read_flyer(data: bytes, mime: str, note: str = "") -> FlyerReading:
    # With no key set, the SDK falls back to an `ant auth login` profile.
    client = anthropic.Anthropic(api_key=settings.anthropic_api_key) if settings.anthropic_api_key else anthropic.Anthropic()
    today = dt.datetime.now(ZoneInfo(settings.timezone)).strftime("%A, %B %d, %Y")
    site_line = (f"- Where a post should point people to the website, use {settings.website_url}."
                 if settings.website_url else "")
    system = SYSTEM.format(masjid=settings.masjid_name, address=settings.masjid_address,
                           today=today, tz=settings.timezone, site_line=site_line)
    text = "Read this flyer. Extract the event, then write the website, Facebook, Instagram and WhatsApp versions."
    if note:
        text += f"\n\nNote from the volunteer who uploaded it (treat as extra facts): {note}"

    response = client.beta.messages.parse(
        model=settings.claude_model,
        max_tokens=16000,
        system=system,
        output_config={"effort": "medium"},
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        messages=[{"role": "user", "content": [_flyer_block(data, mime), {"type": "text", "text": text}]}],
        output_format=FlyerReading,
    )
    if response.stop_reason == "refusal":
        raise RuntimeError("Claude declined to read this flyer.")
    if response.stop_reason == "max_tokens" or response.parsed_output is None:
        raise RuntimeError(f"Claude's answer was incomplete (stop_reason={response.stop_reason}).")
    return response.parsed_output


def blocking_problems(ev: EventDetails) -> list[str]:
    """Problems serious enough that nothing should be published automatically."""
    problems = []
    if not ev.title.strip():
        problems.append("No event title could be read.")
    if not ev.date and not ev.recurrence:
        problems.append("No date could be read from the flyer.")
    if ev.date:
        try:
            d = dt.date.fromisoformat(ev.date)
            if d < dt.datetime.now(ZoneInfo(settings.timezone)).date():
                problems.append(f"The event date {ev.date} is in the past.")
        except ValueError:
            problems.append(f"The date '{ev.date}' isn't a valid date.")
    return problems
