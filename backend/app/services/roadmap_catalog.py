from __future__ import annotations

import json
import re
from pathlib import Path

from backend.app.models.roadmap import RoadmapEntry, RoadmapSearchResponse

_MIN_SCOPE_SCORE = 14
_QUERY_NOISE_TOKENS = {
    "a", "an", "and", "can", "course", "create", "for", "generate", "give",
    "i", "in", "learn", "learning", "make", "me", "need", "of", "please",
    "roadmap", "roadmaps", "show", "the", "to", "want",
}


class RoadmapCatalogService:
    def __init__(self, manifest_path: Path) -> None:
        self.manifest_path = manifest_path
        self._entries = self._load_manifest()

    def search(self, query: str) -> RoadmapSearchResponse:
        normalized_query = _normalize(query)
        entries = self._entries
        if not normalized_query:
            return RoadmapSearchResponse(
                matched=False,
                query=query,
                suggestions=[entry.title for entry in entries[:5]],
                message="Please enter a roadmap topic or role.",
            )

        best_entry = self.match_scope(query)
        if best_entry is None:
            return RoadmapSearchResponse(
                matched=False,
                query=query,
                suggestions=[entry.title for entry in entries[:5]],
                message="No exact roadmap match found yet. Try a role like AI Engineer, Generative AI Engineer, Python roadmap, or Data Analytics roadmap.",
            )

        return RoadmapSearchResponse(
            matched=True,
            query=query,
            result=best_entry,
            suggestions=[entry.title for entry in entries[:5] if entry.id != best_entry.id][:4],
            message=f'Showing the best roadmap match for "{query.strip()}".',
        )

    def match_scope(self, query: str) -> RoadmapEntry | None:
        normalized_query = _normalize(query)
        if not normalized_query:
            return None

        query_topics = _topic_tokens(normalized_query)
        best_entry = None
        best_score = 0
        for entry in self._entries:
            entry_corpus = _normalize(
                " ".join([entry.title, entry.role, entry.category, *entry.keywords])
            )
            if len(query_topics) > 1 and not query_topics.issubset(set(entry_corpus.split())):
                continue
            score = self._score_entry(entry, normalized_query)
            if score > best_score:
                best_entry = entry
                best_score = score

        if best_entry is None or best_score < _MIN_SCOPE_SCORE:
            return None
        return best_entry

    def featured(self) -> list[RoadmapEntry]:
        return self._entries[:5]

    def available_titles(self) -> list[str]:
        return [entry.title for entry in self._entries]

    def _load_manifest(self) -> list[RoadmapEntry]:
        if not self.manifest_path.exists():
            return []
        raw_items = json.loads(self.manifest_path.read_text(encoding="utf-8"))
        return [RoadmapEntry.model_validate(item) for item in raw_items]

    def _score_entry(self, entry: RoadmapEntry, normalized_query: str) -> int:
        query_tokens = set(normalized_query.split())
        score = 0

        for candidate in [entry.title, entry.role, entry.category, *entry.keywords]:
            normalized_candidate = _normalize(candidate)
            if not normalized_candidate:
                continue
            candidate_tokens = set(normalized_candidate.split())

            if normalized_query == normalized_candidate:
                score += 140
            if normalized_query in normalized_candidate:
                score += 90
            if normalized_candidate in normalized_query:
                score += 75

            overlap = query_tokens & candidate_tokens
            score += len(overlap) * 22

            if "roadmap" in query_tokens and "roadmap" in candidate_tokens:
                score += 12

        return score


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
