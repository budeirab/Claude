"""Google Drive: the 'New Events' drop folder that starts everything."""
from __future__ import annotations

import csv
import io
import json

from google.oauth2 import service_account
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseDownload

from .config import settings
from .images import SUPPORTED

SCOPES = ["https://www.googleapis.com/auth/drive"]


class Drive:
    def __init__(self) -> None:
        info = json.loads(settings.google_sa_json)
        creds = service_account.Credentials.from_service_account_info(info, scopes=SCOPES)
        self.api = build("drive", "v3", credentials=creds, cache_discovery=False)

    def new_flyers(self) -> list[dict]:
        q = f"'{settings.drive_inbox_folder_id}' in parents and trashed = false and mimeType != 'application/vnd.google-apps.folder'"
        res = self.api.files().list(
            q=q, orderBy="createdTime",
            fields="files(id,name,mimeType,description,appProperties,webViewLink)",
            supportsAllDrives=True, includeItemsFromAllDrives=True, pageSize=50,
        ).execute()
        return res.get("files", [])

    def download(self, file_id: str) -> bytes:
        buf = io.BytesIO()
        req = self.api.files().get_media(fileId=file_id, supportsAllDrives=True)
        dl = MediaIoBaseDownload(buf, req)
        done = False
        while not done:
            _, done = dl.next_chunk()
        return buf.getvalue()

    def save_progress(self, file_id: str, props: dict[str, str], description: str | None = None) -> None:
        """Remember which channels are done, so a retry never posts twice."""
        body: dict = {"appProperties": props}
        if description is not None:
            body["description"] = description[:25000]
        self.api.files().update(fileId=file_id, body=body, supportsAllDrives=True).execute()

    def move(self, file_id: str, to_folder: str) -> None:
        if not to_folder:
            return
        self.api.files().update(
            fileId=file_id, addParents=to_folder, removeParents=settings.drive_inbox_folder_id,
            supportsAllDrives=True, fields="id",
        ).execute()

    def subscribers(self) -> list[str]:
        """Phone numbers from the subscribers Google Sheet (columns: Name, Phone, Opted in)."""
        raw = self.api.files().export(fileId=settings.whatsapp_subscribers_sheet_id, mimeType="text/csv").execute()
        rows = csv.DictReader(io.StringIO(raw.decode("utf-8-sig")))
        phones: list[str] = []
        for row in rows:
            row = {(k or "").strip().lower(): (v or "").strip() for k, v in row.items()}
            if row.get("opted in", "").lower() not in ("yes", "y", "true", "1", "✓"):
                continue
            digits = "".join(ch for ch in row.get("phone", "") if ch.isdigit())
            if len(digits) == 10:  # US number written without the country code
                digits = "1" + digits
            if len(digits) >= 11 and digits not in phones:
                phones.append(digits)
        return phones


def is_supported(f: dict) -> bool:
    return f.get("mimeType") in SUPPORTED
