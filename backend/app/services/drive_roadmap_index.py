from __future__ import annotations

import io
import json
import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

try:
    from pypdf import PdfReader as _PdfReader
    _PYPDF_AVAILABLE = True
except ImportError:
    _PYPDF_AVAILABLE = False

from backend.app.core.config import Settings
from backend.app.models.roadmap import (
    RoadmapEntry,
    RoadmapFile,
    RoadmapIndexStatusResponse,
    RoadmapIndexSyncResponse,
    RoadmapSearchResponse,
)

_ENTRY_PATTERN_TEMPLATE = r'\\x22([A-Za-z0-9_-]{{20,}})\\x22,\\x5b\\x22{folder_id}\\x22\\x5d,\\x22(.+?)\\x22,\\x22(.+?)\\x22'
_FOLDER_MIME = "application/vnd.google-apps.folder"
_SUPPORTED_MIME_PREFIXES = (
    "application/pdf",
    "application/vnd.openxmlformats-officedocument",
    "application/vnd.ms-",
    "application/vnd.jupyter",
    "application/x-ipynb+json",
    "application/json",
    "text/plain",
)
_SUPPORTED_EXTENSIONS = {".pdf", ".ipynb", ".docx", ".pptx", ".txt", ".md"}
_QUERY_NOISE_TOKENS = {
    "a", "an", "and", "can", "course", "create", "for", "generate", "give",
    "i", "in", "learn", "learning", "make", "me", "need", "of", "please",
    "roadmap", "roadmaps", "show", "the", "to", "want",
}


@dataclass
class IndexedDriveFile:
    id: str
    name: str
    mime_type: str
    path: str
    parent_path: str
    view_url: str
    preview_url: str
    download_url: str
    size_label: str
    text_content: str = field(default="")

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "mime_type": self.mime_type,
            "path": self.path,
            "parent_path": self.parent_path,
            "view_url": self.view_url,
            "preview_url": self.preview_url,
            "download_url": self.download_url,
            "size_label": self.size_label,
            "text_content": self.text_content,
        }

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "IndexedDriveFile":
        return cls(
            id=payload.get("id", ""),
            name=payload.get("name", ""),
            mime_type=payload.get("mime_type", ""),
            path=payload.get("path", ""),
            parent_path=payload.get("parent_path", ""),
            view_url=payload.get("view_url", ""),
            preview_url=payload.get("preview_url", ""),
            download_url=payload.get("download_url", ""),
            size_label=payload.get("size_label", ""),
            text_content=payload.get("text_content", ""),
        )


class DriveRoadmapIndexService:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.cache_path = Path(settings.drive_index_cache_path)
        self.cache_path.parent.mkdir(parents=True, exist_ok=True)

    def status(self) -> RoadmapIndexStatusResponse:
        cache = self._load_cache()
        if not self.settings.drive_index_configured:
            return RoadmapIndexStatusResponse(
                configured=False,
                ready=False,
                root_folder_id="",
                message="Drive indexing is not configured yet.",
            )

        if cache is None:
            return RoadmapIndexStatusResponse(
                configured=True,
                ready=False,
                root_folder_id=self.settings.drive_root_folder_id or "",
                message="Drive index not built yet. Run a sync to crawl the shared folder.",
            )

        return RoadmapIndexStatusResponse(
            configured=True,
            ready=bool(cache.get("files")),
            root_folder_id=self.settings.drive_root_folder_id or "",
            indexed_files=len(cache.get("files", [])),
            indexed_folders=int(cache.get("indexed_folders", 0)),
            synced_at=cache.get("synced_at", ""),
            message="Drive index is ready.",
        )

    def sync(self) -> RoadmapIndexSyncResponse:
        if not self.settings.drive_index_configured:
            return RoadmapIndexSyncResponse(
                success=False,
                message="Drive indexing is not configured. Add a shared root folder URL or ID first.",
            )

        try:
            snapshot = self._crawl_drive()
        except Exception as exc:
            return RoadmapIndexSyncResponse(
                success=False,
                message=f"Drive sync failed: {exc}",
            )

        self.cache_path.write_text(json.dumps(snapshot, indent=2), encoding="utf-8")
        return RoadmapIndexSyncResponse(
            success=True,
            indexed_files=len(snapshot["files"]),
            indexed_folders=snapshot["indexed_folders"],
            synced_at=snapshot["synced_at"],
            message="Drive library synced successfully.",
        )

    def search(self, query: str, scope: RoadmapEntry | None = None) -> RoadmapSearchResponse:
        if not self.settings.drive_index_configured:
            return RoadmapSearchResponse(
                matched=False,
                query=query,
                message="Drive indexing is not configured.",
                source="drive_index",
            )

        cache = self._load_cache()
        if cache is None:
            return RoadmapSearchResponse(
                matched=False,
                query=query,
                message="Drive index is not ready yet. Sync the library and try again.",
                source="drive_index",
            )

        files = [IndexedDriveFile.from_dict(item) for item in cache.get("files", [])]
        if not files:
            return RoadmapSearchResponse(
                matched=False,
                query=query,
                message="No indexed files are available yet.",
                source="drive_index",
                synced_at=cache.get("synced_at", ""),
            )

        normalized_query = _normalize(query)
        query_tokens = set(normalized_query.split())
        scoped_files = self._filter_files_by_scope(files, scope) if scope else files
        ranked = []

        for file in scoped_files:
            score = self._score_file(file, normalized_query, query_tokens)
            if score > 0:
                ranked.append((score, file))

        ranked.sort(key=lambda item: (-item[0], item[1].path.casefold()))

        if not ranked:
            suggestions = self._suggestions_from_files(files)
            return RoadmapSearchResponse(
                matched=False,
                query=query,
                suggestions=suggestions,
                message="No exact indexed file match found yet. Try a role, language, or roadmap topic.",
                source="drive_index",
                indexed_files=len(files),
                synced_at=cache.get("synced_at", ""),
            )

        best_parent = ranked[0][1].parent_path
        parent_ranked = [item for item in ranked if item[1].parent_path == best_parent]

        if "roadmap" in query_tokens:
            roadmap_named = [item for item in parent_ranked if "roadmap" in _normalize(item[1].name)]
            if roadmap_named:
                parent_ranked = roadmap_named + [item for item in parent_ranked if item not in roadmap_named]

        top_files = [item[1] for item in parent_ranked[:24]]
        result = self._build_entry(query, top_files, scope)
        return RoadmapSearchResponse(
            matched=True,
            query=query,
            result=result,
            suggestions=self._suggestions_from_files(files, exclude=result.title),
            message=f'Showing exact Drive matches for "{query.strip()}".',
            source="drive_index",
            indexed_files=len(files),
            synced_at=cache.get("synced_at", ""),
        )

    def _filter_files_by_scope(self, files: list[IndexedDriveFile], scope: RoadmapEntry | None) -> list[IndexedDriveFile]:
        if scope is None:
            return files

        role_normalized = _normalize(scope.role)
        title_normalized = _normalize(scope.title.replace("Roadmap", ""))
        keywords = [_normalize(item) for item in scope.keywords]

        direct_parent_matches: list[IndexedDriveFile] = []
        title_parent_matches: list[IndexedDriveFile] = []
        keyword_parent_matches: list[IndexedDriveFile] = []
        keyword_path_matches: list[IndexedDriveFile] = []

        for file in files:
            parent_normalized = _normalize(file.parent_path)
            path_normalized = _normalize(file.path)
            if role_normalized and role_normalized in parent_normalized:
                direct_parent_matches.append(file)
                continue
            if title_normalized and title_normalized in parent_normalized:
                title_parent_matches.append(file)
                continue
            if any(keyword and keyword in parent_normalized for keyword in keywords[:4]):
                keyword_parent_matches.append(file)
                continue
            if any(keyword and keyword in path_normalized for keyword in keywords[:2]):
                keyword_path_matches.append(file)

        if direct_parent_matches:
            return direct_parent_matches
        if title_parent_matches:
            return title_parent_matches
        if keyword_parent_matches:
            return keyword_parent_matches
        if keyword_path_matches:
            return keyword_path_matches
        return []

    def _load_cache(self) -> dict[str, Any] | None:
        if not self.cache_path.exists():
            return None
        try:
            return json.loads(self.cache_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return None

    def _crawl_drive(self) -> dict[str, Any]:
        visited: set[str] = set()
        files: list[IndexedDriveFile] = []
        folder_count = 0

        def walk(folder_id: str, ancestors: list[str]) -> None:
            nonlocal folder_count
            if folder_id in visited:
                return
            visited.add(folder_id)
            folder_count += 1

            html = self._fetch_folder_page(folder_id)
            for child_id, child_name, mime_type in self._parse_entries(folder_id, html):
                if mime_type == _FOLDER_MIME:
                    walk(child_id, [*ancestors, child_name])
                    continue
                if not self._is_supported_file(child_name, mime_type):
                    continue

                parent_path = " / ".join(ancestors)
                file_path = " / ".join([*ancestors, child_name]) if ancestors else child_name
                files.append(
                    IndexedDriveFile(
                        id=child_id,
                        name=child_name,
                        mime_type=mime_type,
                        path=file_path,
                        parent_path=parent_path,
                        view_url=f"https://drive.google.com/file/d/{child_id}/view?usp=sharing",
                        preview_url=f"https://drive.google.com/file/d/{child_id}/preview",
                        download_url=f"https://drive.google.com/uc?export=download&id={child_id}",
                        size_label=_size_label_from_name(child_name),
                    )
                )

        walk(self.settings.drive_root_folder_id or "", [])
        files.sort(key=lambda item: item.path.casefold())

        return {
            "root_folder_id": self.settings.drive_root_folder_id,
            "synced_at": datetime.now(UTC).isoformat(),
            "indexed_folders": folder_count,
            "files": [file.to_dict() for file in files],
        }

    def _fetch_folder_page(self, folder_id: str) -> str:
        url = f"https://drive.google.com/drive/folders/{folder_id}"
        request = Request(
            url,
            headers={
                "User-Agent": "Mozilla/5.0",
                "Accept-Language": "en-US,en;q=0.9",
            },
        )
        try:
            with urlopen(request, timeout=30) as response:
                return response.read().decode("utf-8", errors="ignore")
        except HTTPError as exc:
            raise RuntimeError(f"Google Drive returned HTTP {exc.code} for folder {folder_id}") from exc
        except URLError as exc:
            raise RuntimeError(f"Could not reach Google Drive for folder {folder_id}") from exc

    def _extract_pdf_text(self, download_url: str) -> str:
        """Download a PDF from Google Drive and extract its text. Tries multiple URL strategies."""
        if not _PYPDF_AVAILABLE:
            return ""

        file_id_match = re.search(r'[?&]id=([A-Za-z0-9_-]+)', download_url)
        file_id = file_id_match.group(1) if file_id_match else ""

        # Try multiple download strategies in order of reliability
        candidate_urls = []
        if file_id:
            # Newest Google Drive download URL — most reliable for public files
            candidate_urls.append(
                f"https://drive.usercontent.google.com/download?id={file_id}&export=download&authuser=0&confirm=t"
            )
            # Classic URL with confirm bypass
            candidate_urls.append(
                f"https://drive.google.com/uc?export=download&id={file_id}&confirm=t"
            )
        candidate_urls.append(download_url)  # original as last resort

        headers = {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/124.0.0.0 Safari/537.36"
            ),
            "Accept": "application/pdf,application/octet-stream,*/*",
            "Accept-Language": "en-US,en;q=0.9",
        }

        raw = b""
        for url in candidate_urls:
            try:
                req = Request(url, headers=headers)  # noqa: S310
                with urlopen(req, timeout=30) as resp:
                    raw = resp.read()
                if raw[:5] == b"%PDF-":
                    break  # Got a valid PDF — stop trying
            except Exception:  # noqa: BLE001
                continue

        # If still not a PDF, the HTML may contain a confirm token (older Drive behaviour)
        if raw and raw[:5] != b"%PDF-" and file_id:
            html = raw.decode("utf-8", errors="ignore")
            confirm_match = re.search(r'[?&]confirm=([0-9A-Za-z_\-]+)', html) or \
                            re.search(r'name=["\']confirm["\']\s+value=["\']([^"\']+)["\']', html)
            if confirm_match:
                confirmed_url = (
                    f"https://drive.usercontent.google.com/download"
                    f"?id={file_id}&export=download&authuser=0&confirm={confirm_match.group(1)}"
                )
                try:
                    req = Request(confirmed_url, headers=headers)  # noqa: S310
                    with urlopen(req, timeout=30) as resp:
                        raw = resp.read()
                except Exception:  # noqa: BLE001
                    pass

        if not raw or raw[:5] != b"%PDF-":
            return ""

        try:
            reader = _PdfReader(io.BytesIO(raw))
            pages_text = [page.extract_text() or "" for page in reader.pages]
            full_text = "\n\n".join(t.strip() for t in pages_text if t.strip())
        except Exception:  # noqa: BLE001
            return ""

        # Cap at 14 000 chars to stay within LLM context window
        if len(full_text) > 14000:
            full_text = full_text[:14000] + "\n\n[Document truncated]"

        return full_text

    def _parse_entries(self, folder_id: str, html: str) -> list[tuple[str, str, str]]:
        pattern = _ENTRY_PATTERN_TEMPLATE.format(folder_id=re.escape(folder_id))
        matches = re.findall(pattern, html)
        entries: list[tuple[str, str, str]] = []
        seen: set[tuple[str, str]] = set()
        for child_id, name, mime_type in matches:
            key = (child_id, mime_type)
            if key in seen:
                continue
            seen.add(key)
            entries.append((child_id, name, mime_type.replace("\\/", "/")))
        return entries

    def _is_supported_file(self, name: str, mime_type: str) -> bool:
        normalized_mime = mime_type.replace("\\/", "/")
        if any(normalized_mime.startswith(prefix) for prefix in _SUPPORTED_MIME_PREFIXES):
            return True
        return Path(name).suffix.casefold() in _SUPPORTED_EXTENSIONS

    def _score_file(self, file: IndexedDriveFile, normalized_query: str, query_tokens: set[str]) -> int:
        name_normalized = _normalize(file.name)
        path_normalized = _normalize(file.path)
        parent_normalized = _normalize(file.parent_path)
        score = 0
        matched = False

        if normalized_query == name_normalized:
            score += 180
            matched = True
        if normalized_query in name_normalized:
            score += 120
            matched = True
        if parent_normalized and normalized_query == parent_normalized:
            score += 210
            matched = True
        if parent_normalized and normalized_query in parent_normalized:
            score += 145
            matched = True
        if normalized_query in path_normalized:
            score += 95
            matched = True

        name_tokens = set(name_normalized.split())
        path_tokens = set(path_normalized.split())
        parent_tokens = set(parent_normalized.split())
        requested_topics = _topic_tokens(normalized_query)
        candidate_tokens = name_tokens | path_tokens | parent_tokens
        if len(requested_topics) > 1 and not requested_topics.issubset(candidate_tokens):
            return 0
        name_overlap = len(query_tokens & name_tokens)
        path_overlap = len(query_tokens & path_tokens)
        parent_overlap = len(query_tokens & parent_tokens)
        if name_overlap:
            matched = True
            score += name_overlap * 40
        if parent_overlap:
            matched = True
            score += parent_overlap * 65
        if path_overlap:
            matched = True
            score += path_overlap * 18

        if "roadmap" in query_tokens and "roadmap" in name_tokens:
            score += 35
            matched = True
        if "python" in query_tokens and "python" in path_tokens:
            score += 25
            matched = True

        if matched and file.mime_type == "application/pdf":
            score += 8

        return score if matched else 0

    def _build_entry(self, query: str, files: list[IndexedDriveFile], scope: RoadmapEntry | None = None) -> RoadmapEntry:
        path_parts = [part for file in files for part in file.parent_path.split(" / ") if part]
        counts = Counter(path_parts)
        common_parts = [item for item, _ in counts.most_common(2)]

        category = scope.category if scope and scope.category else (common_parts[0] if common_parts else "")
        role = scope.role if scope and scope.role else (common_parts[1] if len(common_parts) > 1 else "")
        title = scope.title if scope else f'{query.strip().title()} Materials'
        description = (
            f'Showing the closest exact files found inside the "{role}" folder for "{query.strip()}".'
            if role
            else f'Showing the closest exact files found in your indexed Google Drive library for "{query.strip()}".'
        )

        return RoadmapEntry(
            id=_slugify(query) or "drive-index-result",
            title=title,
            category=category,
            role=role,
            description=description,
            keywords=[],
            files=[
                RoadmapFile(
                    id=file.id,
                    name=file.name,
                    url=file.view_url,
                    label=_label_for_file(file),
                    preview_url=file.preview_url,
                    download_url=file.download_url,
                    path=file.path,
                    mime_type=file.mime_type,
                    size_label=file.size_label,
                    text_content=file.text_content,
                )
                for file in files
            ],
        )

    def _suggestions_from_files(self, files: list[IndexedDriveFile], exclude: str = "") -> list[str]:
        tokens = Counter()
        for file in files:
            parts = [part for part in file.parent_path.split(" / ") if part]
            for part in parts[:2]:
                if len(part) > 2:
                    tokens[part] += 1
        suggestions = [name for name, _ in tokens.most_common(6) if name != exclude]
        return suggestions[:4]


def _normalize(value: str) -> str:
    cleaned = re.sub(r"[^a-z0-9]+", " ", value.casefold()).strip()
    cleaned = re.sub(r"\b(forntend|fronted|front end)\b", "frontend", cleaned)
    cleaned = re.sub(r"\bback end\b", "backend", cleaned)
    cleaned = re.sub(r"\b(phyton|pyhton|pythn)\b", "python", cleaned)
    cleaned = re.sub(r"\b(javasript|javscript)\b", "javascript", cleaned)
    cleaned = re.sub(r"\b(devloper|developper)\b", "developer", cleaned)
    cleaned = re.sub(r"\b(data scince|datascience)\b", "data science", cleaned)
    return re.sub(r"\s+", " ", cleaned)


def _topic_tokens(value: str) -> set[str]:
    return {
        token for token in _normalize(value).split()
        if token not in _QUERY_NOISE_TOKENS
    }


def _slugify(value: str) -> str:
    return _normalize(value).replace(" ", "-")


def _size_label_from_name(name: str) -> str:
    suffix = Path(name).suffix.casefold()
    if suffix == ".pdf":
        return "PDF"
    if suffix == ".ipynb":
        return "Notebook"
    if suffix == ".docx":
        return "DOCX"
    if suffix == ".pptx":
        return "PPTX"
    if suffix == ".txt":
        return "TXT"
    if suffix == ".md":
        return "Markdown"
    return suffix.replace(".", "").upper() if suffix else "File"


def _label_for_file(file: IndexedDriveFile) -> str:
    if file.parent_path:
        parts = [part for part in file.parent_path.split(" / ") if part]
        if parts:
            return parts[-1]
    return _size_label_from_name(file.name)
