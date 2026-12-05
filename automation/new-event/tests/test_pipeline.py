"""Offline tests: no network, no keys. Run with:  python -m pytest tests -q"""
import io
import json
import os
from unittest import mock

import httpx2 as httpx
from PIL import Image, ImageDraw

os.environ.update({
    "ANTHROPIC_API_KEY": "test", "WP_URL": "https://masjid.example", "WP_USER": "bot", "WP_APP_PASSWORD": "x",
    "FB_PAGE_ID": "111", "FB_PAGE_ACCESS_TOKEN": "tok", "IG_USER_ID": "222",
    "WA_PHONE_NUMBER_ID": "333", "WA_ACCESS_TOKEN": "wa", "WHATSAPP_SUBSCRIBERS_SHEET_ID": "sheet",
})

from new_event import extract, images, main  # noqa: E402

READING = {
    "event": {"title": "Family Night", "date": "2099-01-10", "end_date": None, "start_time": "19:00", "end_time": None,
              "time_text": "7:00 PM", "recurrence": None, "location": "Masjid Al-Momineen", "speakers": ["Imam Ali"],
              "audience": "Families", "cost": "Free", "registration_url": None, "contact": None,
              "summary": "A night for families.", "missing_or_unclear": []},
    "posts": {"website_html": "<p>Join us.</p>", "facebook_post": "Join us for Family Night!",
              "instagram_caption": "Family Night #masjid", "whatsapp_when": "Saturday, Jan 10 at 7:00 PM",
              "whatsapp_where": "Masjid Al-Momineen", "whatsapp_details": "Food,\n games and a short talk."},
}


def flyer(w=850, h=1100) -> bytes:
    img = Image.new("RGB", (w, h), (13, 75, 60))
    ImageDraw.Draw(img).text((50, 50), "FAMILY NIGHT", fill="white")
    buf = io.BytesIO(); img.save(buf, "PNG"); return buf.getvalue()


def test_instagram_padding_is_within_limits():
    out = Image.open(io.BytesIO(images.instagram_jpeg(flyer(), "image/png")))
    assert 0.8 <= out.width / out.height <= 1.91
    wide = Image.open(io.BytesIO(images.instagram_jpeg(flyer(3000, 800), "image/png")))
    assert 0.8 <= wide.width / wide.height <= 1.91


def test_claude_request_shape():
    seen = {}

    def handler(req: httpx.Request):
        seen["body"] = json.loads(req.content); seen["headers"] = req.headers
        return httpx.Response(200, json={
            "id": "msg_1", "type": "message", "role": "assistant", "model": "claude-opus-5-5",
            "content": [{"type": "text", "text": json.dumps(READING)}], "stop_reason": "end_turn",
            "stop_sequence": None, "usage": {"input_tokens": 1, "output_tokens": 1}})

    real = extract.anthropic.Anthropic
    with mock.patch.object(extract.anthropic, "Anthropic",
                           lambda **kw: real(**kw, http_client=httpx.Client(transport=httpx.MockTransport(handler)))):
        r = extract.read_flyer(*images.for_claude(flyer(), "image/png"))
    body = seen["body"]
    assert body["model"] == "claude-opus-5-5" and body["fallbacks"] == "default"
    assert body["output_config"]["format"]["type"] == "json_schema"
    assert body["messages"][0]["content"][0]["type"] == "image"
    assert "server-side-fallback-2026-07-01" in seen["headers"]["anthropic-beta"]
    assert r.event.title == "Family Night"


def test_blocking_problems():
    ev = extract.EventDetails(**{**READING["event"], "date": None})
    assert extract.blocking_problems(ev)
    ev = extract.EventDetails(**{**READING["event"], "date": "2000-01-01"})
    assert "past" in extract.blocking_problems(ev)[0]
    assert extract.blocking_problems(extract.EventDetails(**READING["event"])) == []


class FakeResp:
    def __init__(self, data, status=200):
        self._d, self.status_code, self.content, self.text = data, status, b"x", json.dumps(data)
    def json(self): return self._d
    def raise_for_status(self): assert self.status_code < 400


def test_publish_all_calls_every_channel():
    calls = []

    def post(url, **kw):
        calls.append(("POST", url, kw))
        if url.endswith("/wp/v2/media"): return FakeResp({"id": 9, "source_url": "https://masjid.example/f.jpg"})
        if "/tribe/events/" in url: return FakeResp({"url": "https://masjid.example/event/family-night"})
        if url.endswith("/photos"): return FakeResp({"id": "p1"})
        if url.endswith("/222/media"): return FakeResp({"id": "c1"})
        if url.endswith("/media_publish"): return FakeResp({"id": "m1"})
        if url.endswith("/333/media"): return FakeResp({"id": "wamedia"})
        if url.endswith("/messages"): return FakeResp({"messages": [{"id": "x"}]})
        return FakeResp({})

    def get(url, params=None, **kw):
        return FakeResp({"link": "https://facebook.com/p1", "images": [{"width": 10, "source": "https://cdn/x.jpg"}],
                         "status_code": "FINISHED", "permalink": "https://instagram.com/p/abc"})

    reading = extract.FlyerReading(**READING)
    done = {"fb": "done"}  # Facebook went out on an earlier run: must not post again
    with mock.patch("requests.post", post), mock.patch("requests.get", get):
        results, errors = main.publish_all(reading, flyer(), "image/png", done, lambda: ["14045550101", "14045550102"])
    assert errors == {}, errors
    assert results["fb"].startswith("already posted")
    assert results["web"].endswith("family-night")
    assert results["ig"] == "https://instagram.com/p/abc"
    assert results["wa"] == "sent to 2 of 2 subscribers"
    assert done == {"fb": "done", "web": "done", "ig": "done", "wa": "done"}
    assert not any(u.endswith("/111/photos") and k["data"]["published"] == "true" for _, u, k in calls)
    wa = [k["json"] for _, u, k in calls if u.endswith("/messages")][0]
    params = [p["text"] for p in wa["template"]["components"][1]["parameters"]]
    assert all("\n" not in p for p in params) and params[0] == "Family Night"
    event = [k["json"] for _, u, k in calls if "/tribe/" in u][0]
    assert event["start_date"] == "2099-01-10 19:00:00" and event["end_date"] == "2099-01-10 21:00:00"


def test_report_lists_drafts_for_unconfigured_channels():
    text = main.report("f.png", "published", {"fb": "not set up yet: post the draft below by hand"}, {},
                       extract.FlyerReading(**READING))
    assert "– Facebook: not set up" in text and "INSTAGRAM" in text and "Family Night #masjid" in text
