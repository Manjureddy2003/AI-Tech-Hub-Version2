from __future__ import annotations

import io
import re
import threading
from pathlib import Path
from urllib.request import Request, urlopen

from fastapi import APIRouter, Depends, HTTPException

try:
    from pypdf import PdfReader as _PdfReader
    _PYPDF_AVAILABLE = True
except ImportError:
    _PYPDF_AVAILABLE = False

from backend.app.core.config import Settings, get_settings
from backend.app.models.roadmap import (
    RoadmapIndexStatusResponse,
    RoadmapIndexSyncResponse,
    RoadmapIntentRequest,
    RoadmapIntentResponse,
    RoadmapSearchRequest,
    RoadmapSearchResponse,
)
from backend.app.services.auth_service import AuthenticatedUser, get_current_user
from backend.app.services.drive_roadmap_index import DriveRoadmapIndexService
from backend.app.services.roadmap_catalog import RoadmapCatalogService
from backend.app.services.roadmap_guidance import RoadmapGuidanceService
from backend.app.services.roadmap_intent import RoadmapIntentService

router = APIRouter(tags=["roadmaps"])
catalog_service = RoadmapCatalogService(
    Path(__file__).resolve().parents[2] / "data" / "roadmaps_manifest.json"
)
_drive_service_cache: DriveRoadmapIndexService | None = None
_guidance_service_cache: RoadmapGuidanceService | None = None
_intent_service_cache: RoadmapIntentService | None = None

# Background sync state — tracks whether a sync is currently running
_sync_running: bool = False
_sync_lock = threading.Lock()


def _contains_direct_materials(result) -> bool:
    if result is None:
        return False
    return any(
        not re.search(r"drive\.google\.com/drive/folders/", file.url, re.IGNORECASE)
        or bool(file.id or file.preview_url or file.download_url)
        for file in result.files
    )


def _start_background_sync(drive_service: DriveRoadmapIndexService) -> bool:
    global _sync_running

    with _sync_lock:
        if _sync_running:
            return False
        _sync_running = True

    def _run() -> None:
        global _sync_running
        try:
            drive_service.sync()
        finally:
            _sync_running = False

    threading.Thread(target=_run, daemon=True).start()
    return True


def get_drive_service(settings: Settings = Depends(get_settings)) -> DriveRoadmapIndexService:
    global _drive_service_cache
    if _drive_service_cache is None or _drive_service_cache.settings.drive_index_cache_path != settings.drive_index_cache_path:
        _drive_service_cache = DriveRoadmapIndexService(settings)
    return _drive_service_cache


def get_guidance_service(settings: Settings = Depends(get_settings)) -> RoadmapGuidanceService:
    global _guidance_service_cache
    if _guidance_service_cache is None:
        _guidance_service_cache = RoadmapGuidanceService(settings)
    return _guidance_service_cache


def get_intent_service(settings: Settings = Depends(get_settings)) -> RoadmapIntentService:
    global _intent_service_cache
    if _intent_service_cache is None:
        _intent_service_cache = RoadmapIntentService(settings)
    return _intent_service_cache


@router.post("/roadmaps/interpret", response_model=RoadmapIntentResponse)
def interpret_roadmap_intent(
    payload: RoadmapIntentRequest,
    _: AuthenticatedUser = Depends(get_current_user),
    intent_service: RoadmapIntentService = Depends(get_intent_service),
) -> RoadmapIntentResponse:
    return intent_service.interpret(payload.message, catalog_service.available_titles())


@router.get("/roadmaps/status", response_model=RoadmapIndexStatusResponse)
def roadmap_status(
    _: AuthenticatedUser = Depends(get_current_user),
    drive_service: DriveRoadmapIndexService = Depends(get_drive_service),
) -> RoadmapIndexStatusResponse:
    status = drive_service.status()
    status.sync_running = _sync_running
    return status


@router.post("/roadmaps/sync", response_model=RoadmapIndexSyncResponse)
def sync_roadmaps(
    _: AuthenticatedUser = Depends(get_current_user),
    drive_service: DriveRoadmapIndexService = Depends(get_drive_service),
) -> RoadmapIndexSyncResponse:
    if not _start_background_sync(drive_service):
        return RoadmapIndexSyncResponse(
            success=True,
            message="Sync is already running in the background. Please check status shortly.",
        )

    return RoadmapIndexSyncResponse(
        success=True,
        message="Sync started in the background. The roadmap library will be ready shortly.",
    )


@router.post("/roadmaps/search", response_model=RoadmapSearchResponse)
def search_roadmaps(
    payload: RoadmapSearchRequest,
    _: AuthenticatedUser = Depends(get_current_user),
    drive_service: DriveRoadmapIndexService = Depends(get_drive_service),
    guidance_service: RoadmapGuidanceService = Depends(get_guidance_service),
) -> RoadmapSearchResponse:
    status = drive_service.status()
    if status.configured and not status.ready and not _sync_running:
        _start_background_sync(drive_service)

    scope = catalog_service.match_scope(payload.query)
    drive_result = drive_service.search(payload.query, scope=scope)
    if drive_result.matched:
        drive_result.guidance = guidance_service.build_guidance(payload.query, drive_result.result)
        return drive_result

    catalog_result = catalog_service.search(payload.query)
    if catalog_result.matched and _contains_direct_materials(catalog_result.result):
        catalog_result.guidance = guidance_service.build_guidance(payload.query, catalog_result.result)
        catalog_result.source = "manifest"
        if status.configured and (not status.ready or _sync_running):
            catalog_result.message = (
                "Google Drive sync is unavailable right now, so we are showing the roadmap library fallback."
            )
            catalog_result.status_note = catalog_result.message
        return catalog_result

    suggestions = [entry.title for entry in catalog_service.featured()][:4]
    syncing_message = (
        "The roadmap library is syncing in the background. "
        "Please wait a moment and try the same search again."
    )
    return RoadmapSearchResponse(
        matched=False,
        query=payload.query,
        suggestions=suggestions,
        message=syncing_message if status.configured and (not status.ready or _sync_running) else guidance_service.waiting_status,
        status_note=syncing_message if status.configured and (not status.ready or _sync_running) else guidance_service.waiting_status,
        source="drive_index",
        indexed_files=drive_result.indexed_files,
        synced_at=drive_result.synced_at,
    )


@router.get("/roadmaps/extract-text/{file_id}")
def extract_pdf_text(
    file_id: str,
    _: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    """On-demand: download a PDF from Google Drive by file_id and extract its full text."""
    if not _PYPDF_AVAILABLE:
        raise HTTPException(status_code=503, detail="pypdf is not installed on this server.")

    _HEADERS = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/124.0.0.0 Safari/537.36"
        ),
        "Accept": "application/pdf,application/octet-stream,*/*",
        "Accept-Language": "en-US,en;q=0.9",
    }

    candidate_urls = [
        # Newest Google domain — bypasses virus-scan redirect for public files
        f"https://drive.usercontent.google.com/download?id={file_id}&export=download&authuser=0&confirm=t",
        # Classic URL with confirm bypass
        f"https://drive.google.com/uc?export=download&id={file_id}&confirm=t",
        # Plain download (may trigger HTML redirect for large files)
        f"https://drive.google.com/uc?export=download&id={file_id}",
    ]

    raw = b""
    last_html = ""

    for url in candidate_urls:
        try:
            req = Request(url, headers=_HEADERS)  # noqa: S310
            with urlopen(req, timeout=40) as resp:
                raw = resp.read()
            if raw[:5] == b"%PDF-":
                break
            last_html = raw.decode("utf-8", errors="ignore")
        except Exception:  # noqa: BLE001
            continue

    # If Drive returned an HTML confirmation page, extract the confirm token and retry
    if raw and raw[:5] != b"%PDF-":
        confirm_match = (
            re.search(r'[?&]confirm=([0-9A-Za-z_\-]+)', last_html)
            or re.search(r'name=["\']confirm["\']\s+value=["\']([^"\']+)["\']', last_html)
        )
        if confirm_match:
            token = confirm_match.group(1)
            retry_url = (
                f"https://drive.usercontent.google.com/download"
                f"?id={file_id}&export=download&authuser=0&confirm={token}"
            )
            try:
                req = Request(retry_url, headers=_HEADERS)  # noqa: S310
                with urlopen(req, timeout=40) as resp:
                    raw = resp.read()
            except Exception as exc:  # noqa: BLE001
                raise HTTPException(status_code=502, detail=f"PDF download failed after confirm retry: {exc}") from exc

    if not raw or raw[:5] != b"%PDF-":
        # Return a soft error so the frontend can show a helpful message instead of crashing
        html_hint = raw.decode("utf-8", errors="ignore") if raw else ""
        if "permission" in html_hint.lower() or "owner" in html_hint.lower():
            error_reason = "permission_denied"
        else:
            error_reason = "download_failed"
        return {
            "text": "",
            "pages": 0,
            "truncated": False,
            "error": error_reason,
        }

    try:
        reader = _PdfReader(io.BytesIO(raw))
        pages: list[dict] = []
        for i, page in enumerate(reader.pages, start=1):
            text = (page.extract_text() or "").strip()
            pages.append({"page": i, "text": text})

        full_text = "\n\n".join(
            f"[Page {p['page']}]\n{p['text']}" for p in pages if p["text"]
        )
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"Could not parse PDF: {exc}") from exc

    # Cap at 15 000 chars to stay within LLM context window
    truncated = False
    if len(full_text) > 15000:
        full_text = full_text[:15000]
        truncated = True

    return {"text": full_text, "pages": len(reader.pages), "truncated": truncated}
