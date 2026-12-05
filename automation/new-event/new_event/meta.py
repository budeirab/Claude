"""Facebook Page and Instagram posts through Meta's Graph API."""
from __future__ import annotations

import time

import requests

from .config import settings


class MetaError(RuntimeError):
    pass


def _url(path: str) -> str:
    return f"https://graph.facebook.com/{settings.meta_graph_version}/{path}"


def _check(r: requests.Response) -> dict:
    data = r.json() if r.content else {}
    if r.status_code >= 400 or "error" in data:
        err = data.get("error", {})
        raise MetaError(f"{err.get('type', 'Error')} {err.get('code', r.status_code)}: {err.get('message', r.text)[:300]}")
    return data


def _upload_photo(jpeg: bytes, caption: str = "", published: bool = True) -> str:
    r = requests.post(
        _url(f"{settings.fb_page_id}/photos"),
        data={"access_token": settings.fb_page_token, "caption": caption, "published": str(published).lower()},
        files={"source": ("flyer.jpg", jpeg, "image/jpeg")},
        timeout=120,
    )
    return _check(r)["id"]


def _photo_url(photo_id: str) -> str:
    r = requests.get(_url(photo_id), params={"fields": "images", "access_token": settings.fb_page_token}, timeout=30)
    images = _check(r).get("images", [])
    if not images:
        raise MetaError("Facebook returned no image URL for the uploaded photo.")
    return max(images, key=lambda i: i.get("width", 0))["source"]


def post_facebook(jpeg: bytes, text: str) -> str:
    """Post the flyer with the text on the Page. Returns the post's URL."""
    photo_id = _upload_photo(jpeg, caption=text, published=True)
    r = requests.get(_url(photo_id), params={"fields": "link", "access_token": settings.fb_page_token}, timeout=30)
    return _check(r).get("link") or f"https://www.facebook.com/{photo_id}"


def post_instagram(jpeg: bytes, caption: str) -> str:
    """Instagram pulls the image from a public URL, so the picture is first stored on
    the Facebook Page as an unpublished photo (invisible on the Page) and its URL is used."""
    image_url = _photo_url(_upload_photo(jpeg, published=False))
    ig = settings.ig_user_id
    container = _check(requests.post(
        _url(f"{ig}/media"),
        data={"image_url": image_url, "caption": caption, "access_token": settings.fb_page_token}, timeout=60,
    ))["id"]
    for _ in range(30):  # wait up to ~1 minute for Instagram to fetch the image
        status = _check(requests.get(
            _url(container), params={"fields": "status_code", "access_token": settings.fb_page_token}, timeout=30,
        )).get("status_code")
        if status == "FINISHED":
            break
        if status in ("ERROR", "EXPIRED"):
            raise MetaError(f"Instagram couldn't process the image (status {status}).")
        time.sleep(2)
    media_id = _check(requests.post(
        _url(f"{ig}/media_publish"),
        data={"creation_id": container, "access_token": settings.fb_page_token}, timeout=60,
    ))["id"]
    link = _check(requests.get(
        _url(media_id), params={"fields": "permalink", "access_token": settings.fb_page_token}, timeout=30,
    )).get("permalink")
    return link or f"instagram media {media_id}"
