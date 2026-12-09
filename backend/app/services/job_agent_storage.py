from __future__ import annotations

import logging
import re
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from backend.app.core.config import Settings
from backend.app.services.file_store import EphemeralFileStore

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class JobAgentStorageResult:
    filename: str
    media_type: str
    bucket: str
    path: str
    url: str = ""
    persisted: bool = False
    used_fallback: bool = False


class JobAgentStorage:
    def __init__(self, settings: Settings, fallback_store: EphemeralFileStore | None = None) -> None:
        self.settings = settings
        self.fallback_store = fallback_store
        self.bucket = settings.job_agent_storage_bucket
        self.enabled = bool(settings.supabase_url and settings.supabase_service_role_key and self.bucket)
        self._client: Any | None = None
        self._bucket_checked = False
        if not self.enabled:
            logger.warning(
                "AI Job Agent Supabase storage is not configured; generated files will use in-memory fallback in local dev."
            )

    @property
    def client(self) -> Any:
        if not self.enabled:
            raise RuntimeError("AI Job Agent Supabase storage is not configured.")
        if self._client is None:
            from supabase import create_client

            self._client = create_client(self.settings.supabase_url, self.settings.supabase_service_role_key)
        return self._client

    def upload_bytes(
        self,
        user_id: int,
        filename: str,
        media_type: str,
        content: bytes,
        sign: bool = False,
    ) -> JobAgentStorageResult:
        if not self.enabled:
            raise RuntimeError("AI Job Agent Supabase storage is not configured.")

        safe_filename = _safe_filename(filename)
        now = datetime.now(UTC)
        path = f"users/{user_id}/job-agent/{now:%Y}/{now:%m}/{uuid.uuid4()}-{safe_filename}"
        self._ensure_private_bucket()
        storage = self.client.storage.from_(self.bucket)
        storage.upload(
            path,
            content,
            file_options={
                "content-type": media_type,
                "upsert": "false",
            },
        )
        signed_url = self.create_signed_url(path) if sign else ""
        if sign and not signed_url:
            raise RuntimeError("Supabase did not return a signed download URL.")
        return JobAgentStorageResult(
            filename=safe_filename,
            media_type=media_type,
            bucket=self.bucket,
            path=path,
            url=signed_url,
            persisted=True,
        )

    def store_download(
        self,
        user_id: int,
        filename: str,
        media_type: str,
        content: bytes,
    ) -> JobAgentStorageResult:
        if self.enabled:
            return self.upload_bytes(user_id, filename, media_type, content, sign=True)
        if self.fallback_store is None:
            raise RuntimeError("AI Job Agent storage fallback is not available.")

        safe_filename = _safe_filename(filename)
        token = self.fallback_store.put(filename=safe_filename, media_type=media_type, content=content)
        return JobAgentStorageResult(
            filename=safe_filename,
            media_type=media_type,
            bucket="",
            path="",
            url=f"{self.settings.api_prefix}/job-agent/download/{token}",
            persisted=False,
            used_fallback=True,
        )

    def create_signed_url(self, path: str) -> str:
        response = self.client.storage.from_(self.bucket).create_signed_url(
            path,
            self.settings.job_agent_signed_url_ttl_seconds,
        )
        signed_url = _extract_signed_url(response)
        if signed_url.startswith("/"):
            return f"{self.settings.supabase_url.rstrip('/')}{signed_url}"
        return signed_url

    def _ensure_private_bucket(self) -> None:
        if self._bucket_checked:
            return
        self._bucket_checked = True
        try:
            self.client.storage.get_bucket(self.bucket)
            return
        except Exception:
            pass
        try:
            self.client.storage.create_bucket(self.bucket, options={"public": False})
        except Exception as exc:
            logger.warning("AI Job Agent could not verify/create private Supabase bucket '%s': %s", self.bucket, exc)


def _safe_filename(filename: str) -> str:
    name = filename.strip().replace("\\", "_").replace("/", "_")
    name = re.sub(r"[^A-Za-z0-9._ -]+", "_", name)
    name = re.sub(r"\s+", "_", name)
    return name[:140] or "job-agent-file"


def _extract_signed_url(response: Any) -> str:
    if isinstance(response, dict):
        for key in ("signedURL", "signed_url", "signedUrl"):
            if response.get(key):
                return str(response[key])
        data = response.get("data")
        if isinstance(data, dict):
            for key in ("signedURL", "signed_url", "signedUrl"):
                if data.get(key):
                    return str(data[key])
    signed_url = getattr(response, "signed_url", None) or getattr(response, "signedURL", None)
    return str(signed_url or "")
