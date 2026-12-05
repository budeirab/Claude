"""Flyer in -> website + Facebook + Instagram + WhatsApp out.

  python -m new_event --drive               check the Drive drop folder and publish (what GitHub Actions runs)
  python -m new_event --drive --dry-run     read new flyers and write the drafts, but post nothing and move nothing
  python -m new_event --flyer flyer.jpg     read one local flyer and print the drafts (posts nothing)
"""
from __future__ import annotations

import argparse
import json
import mimetypes
import os
import sys
import traceback
from pathlib import Path

from . import images
from .config import settings
from .extract import FlyerReading, blocking_problems, read_flyer

CHANNELS = [("web", "Website"), ("fb", "Facebook"), ("ig", "Instagram"), ("wa", "WhatsApp")]


def ready(ch: str) -> bool:
    return {"web": settings.website_ready, "fb": settings.facebook_ready,
            "ig": settings.instagram_ready, "wa": settings.whatsapp_ready}[ch]


def drafts_text(r: FlyerReading) -> str:
    ev, p = r.event, r.posts
    lines = [
        "EVENT DETAILS",
        f"Title: {ev.title}",
        f"Date: {ev.date or '-'}" + (f" to {ev.end_date}" if ev.end_date else "") + (f" ({ev.recurrence})" if ev.recurrence else ""),
        f"Time: {ev.time_text}",
        f"Where: {ev.location}",
    ]
    for label, val in (("Speakers", ", ".join(ev.speakers)), ("For", ev.audience), ("Cost", ev.cost),
                       ("Register", ev.registration_url), ("Contact", ev.contact)):
        if val:
            lines.append(f"{label}: {val}")
    if ev.missing_or_unclear:
        lines += ["", "PLEASE DOUBLE-CHECK", *[f"- {m}" for m in ev.missing_or_unclear]]
    lines += ["", "FACEBOOK", p.facebook_post, "", "INSTAGRAM", p.instagram_caption,
              "", "WHATSAPP", f"*{ev.title}*", f"🗓 {p.whatsapp_when}", f"📍 {p.whatsapp_where}", p.whatsapp_details,
              "", "WEBSITE (HTML)", p.website_html]
    return "\n".join(lines)


def publish_all(reading: FlyerReading, raw: bytes, mime: str, done: dict[str, str],
                subscribers=None) -> tuple[dict[str, str], dict[str, str]]:
    """Run each channel not already done. Returns (results, errors) keyed by channel."""
    from . import meta, website, whatsapp

    jpeg = images.flyer_jpeg(raw, mime)
    results: dict[str, str] = {}
    errors: dict[str, str] = {}
    for ch, name in CHANNELS:
        if done.get(ch) == "done":
            results[ch] = "already posted on an earlier run"
            continue
        if not ready(ch):
            results[ch] = "not set up yet: post the draft below by hand"
            continue
        try:
            if ch == "web":
                results[ch] = website.publish(reading, jpeg) or "published"
            elif ch == "fb":
                results[ch] = meta.post_facebook(jpeg, reading.posts.facebook_post)
            elif ch == "ig":
                results[ch] = meta.post_instagram(images.instagram_jpeg(raw, mime), reading.posts.instagram_caption)
            elif ch == "wa":
                phones = subscribers() if subscribers else []
                if not phones:
                    raise RuntimeError("The subscribers sheet has nobody marked 'Opted in: yes'.")
                sent, failed = whatsapp.broadcast(reading, jpeg, phones)
                results[ch] = f"sent to {len(sent)} of {len(phones)} subscribers"
                if failed:
                    results[ch] += "; failed: " + "; ".join(f"{p[-4:].rjust(len(p), '•')}: {e}" for p, e in list(failed.items())[:10])
                if not sent:
                    raise RuntimeError(results[ch])
            done[ch] = "done"
        except Exception as e:  # keep going: one broken channel shouldn't block the others
            errors[ch] = f"{type(e).__name__}: {e}"
            print(f"[{name}] failed:\n{traceback.format_exc()}", file=sys.stderr)
    return results, errors


def report(title: str, status: str, results: dict[str, str], errors: dict[str, str], reading: FlyerReading | None, problems=()) -> str:
    out = [f"STATUS: {status}", ""]
    for p in problems:
        out.append(f"⚠ {p}")
    for ch, name in CHANNELS:
        if ch in errors:
            out.append(f"✗ {name}: {errors[ch]}")
        elif ch in results:
            out.append(f"✓ {name}: {results[ch]}" if not results[ch].startswith("not set up") else f"– {name}: {results[ch]}")
    if reading:
        out += ["", drafts_text(reading)]
    return "\n".join(out)


def summary(md: str) -> None:
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if path:
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(md + "\n")
    print(md)


def run_drive(dry_run: bool) -> int:
    from .drive import Drive, is_supported

    if not settings.drive_ready:
        print("Google Drive isn't set up (GOOGLE_SERVICE_ACCOUNT_JSON and DRIVE_INBOX_FOLDER_ID).", file=sys.stderr)
        return 1
    drive = Drive()
    flyers = drive.new_flyers()
    if not flyers:
        print("No new flyers.")
        return 0
    failures = 0
    for f in flyers:
        name, props = f["name"], dict(f.get("appProperties") or {})
        summary(f"## {name}")
        if not is_supported(f):
            msg = f"STATUS: needs review\n\nThis file type ({f.get('mimeType')}) can't be read. Upload the flyer as a JPEG, PNG or PDF."
            if not dry_run:
                drive.save_progress(f["id"], props, msg)
                drive.move(f["id"], settings.drive_review_folder_id)
            summary(msg)
            continue
        # A volunteer can type corrections in the file's Drive description before (re)trying.
        note = "" if (f.get("description") or "").startswith("STATUS:") else (f.get("description") or "")
        try:
            raw = drive.download(f["id"])
            data, mime = images.for_claude(raw, f["mimeType"])
            reading = read_flyer(data, mime, note)
        except Exception as e:
            failures += 1
            summary(f"Couldn't read the flyer: {type(e).__name__}: {e}")
            continue  # stays in the inbox; retried next run

        problems = blocking_problems(reading.event)
        if "approved" in note.lower():
            problems = []  # a volunteer checked it and wrote "approved" in the description
        if dry_run:
            summary("```\n" + report(name, "dry run: nothing posted", {}, {}, reading, problems) + "\n```")
            continue
        if problems:
            text = report(name, "needs review: nothing was posted", {}, {}, reading, problems)
            text += ("\n\nTO FIX: replace this description with the correct details (or the word 'approved' "
                     "if everything above is right), then move the flyer back to the New Events folder.")
            drive.save_progress(f["id"], props, text)
            drive.move(f["id"], settings.drive_review_folder_id)
            summary("```\n" + text + "\n```")
            continue

        results, errors = publish_all(reading, raw, f["mimeType"], props, drive.subscribers)
        status = "published" if not errors else "partly published: see the ✗ lines"
        text = report(name, status, results, errors, reading)
        if errors:
            failures += 1
            text += "\n\nTO RETRY: fix the problem, then move the flyer back to the New Events folder. Channels marked ✓ won't post twice."
        drive.save_progress(f["id"], props, text)
        drive.move(f["id"], settings.drive_review_folder_id if errors else settings.drive_published_folder_id)
        summary("```\n" + text + "\n```")
    return 1 if failures else 0


def run_local(path: str, publish: bool) -> int:
    p = Path(path)
    raw = p.read_bytes()
    mime = mimetypes.guess_type(p.name)[0] or "image/jpeg"
    data, cmime = images.for_claude(raw, mime)
    reading = read_flyer(data, cmime)
    print(json.dumps(reading.event.model_dump(), indent=2, ensure_ascii=False))
    problems = blocking_problems(reading.event)
    if publish and not problems:
        results, errors = publish_all(reading, raw, mime, {})
        print(report(p.name, "published" if not errors else "partly published", results, errors, reading))
        return 1 if errors else 0
    print(report(p.name, "dry run: nothing posted", {}, {}, reading, problems))
    return 0


def cli() -> None:
    ap = argparse.ArgumentParser(prog="new_event", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--drive", action="store_true", help="process new flyers in the Google Drive drop folder")
    src.add_argument("--flyer", help="path to a local flyer image or PDF")
    ap.add_argument("--dry-run", action="store_true", help="Drive mode: read and draft only")
    ap.add_argument("--publish", action="store_true", help="local mode: actually post to every set-up channel")
    a = ap.parse_args()
    sys.exit(run_drive(a.dry_run) if a.drive else run_local(a.flyer, a.publish))
