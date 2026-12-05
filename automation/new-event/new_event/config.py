"""Settings, read from environment variables (GitHub Actions secrets and variables)."""
from __future__ import annotations

import os
from dataclasses import dataclass


def _env(name: str, default: str = "") -> str:
    return (os.environ.get(name) or default).strip()


@dataclass(frozen=True)
class Settings:
    # Masjid defaults used when the flyer leaves something out
    masjid_name: str = _env("MASJID_NAME", "Masjid Al-Momineen")
    masjid_address: str = _env("MASJID_ADDRESS", "837 N. Indian Creek Dr, Clarkston, GA 30021")
    timezone: str = _env("MASJID_TIMEZONE", "America/New_York")
    website_url: str = _env("MASJID_WEBSITE_URL")

    # Claude (reads the flyer, writes the posts)
    anthropic_api_key: str = _env("ANTHROPIC_API_KEY")
    claude_model: str = _env("CLAUDE_MODEL", "claude-opus-5-5")

    # Google Drive (the trigger)
    google_sa_json: str = _env("GOOGLE_SERVICE_ACCOUNT_JSON")
    drive_inbox_folder_id: str = _env("DRIVE_INBOX_FOLDER_ID")
    drive_published_folder_id: str = _env("DRIVE_PUBLISHED_FOLDER_ID")
    drive_review_folder_id: str = _env("DRIVE_REVIEW_FOLDER_ID")
    whatsapp_subscribers_sheet_id: str = _env("WHATSAPP_SUBSCRIBERS_SHEET_ID")

    # Website: WordPress
    wp_url: str = _env("WP_URL").rstrip("/")
    wp_user: str = _env("WP_USER")
    wp_app_password: str = _env("WP_APP_PASSWORD")
    wp_mode: str = _env("WP_MODE", "events_calendar")  # events_calendar | post
    wp_post_category_id: str = _env("WP_POST_CATEGORY_ID")

    # Meta: Facebook Page + Instagram business account
    meta_graph_version: str = _env("META_GRAPH_VERSION", "v23.0")
    fb_page_id: str = _env("FB_PAGE_ID")
    fb_page_token: str = _env("FB_PAGE_ACCESS_TOKEN")
    ig_user_id: str = _env("IG_USER_ID")

    # WhatsApp Cloud API
    wa_phone_number_id: str = _env("WA_PHONE_NUMBER_ID")
    wa_token: str = _env("WA_ACCESS_TOKEN")
    wa_template_name: str = _env("WA_TEMPLATE_NAME", "masjid_event_announcement")
    wa_template_lang: str = _env("WA_TEMPLATE_LANG", "en_US")

    @property
    def drive_ready(self) -> bool:
        return bool(self.google_sa_json and self.drive_inbox_folder_id)

    @property
    def website_ready(self) -> bool:
        return bool(self.wp_url and self.wp_user and self.wp_app_password)

    @property
    def facebook_ready(self) -> bool:
        return bool(self.fb_page_id and self.fb_page_token)

    @property
    def instagram_ready(self) -> bool:
        return bool(self.facebook_ready and self.ig_user_id)

    @property
    def whatsapp_ready(self) -> bool:
        return bool(self.wa_phone_number_id and self.wa_token and self.whatsapp_subscribers_sheet_id)


settings = Settings()
