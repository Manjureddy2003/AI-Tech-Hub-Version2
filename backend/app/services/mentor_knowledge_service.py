from __future__ import annotations

from datetime import datetime
import hashlib
import json
import re
from pathlib import Path
from typing import Any

import httpx
from sqlalchemy import delete, func, select, text

from backend.app.core.config import BACKEND_DIR, Settings
from backend.app.db.mentor_db import get_mentor_db_session
from backend.app.db.mentor_models import (
    MentorKnowledgeChunk,
    MentorKnowledgeSource,
    MentorLearningPlan,
    MentorLearningPlanItem,
    MentorTask,
    MentorTaskEvent,
)
from backend.app.services.mentor_memory_service import MentorMemoryService
from backend.app.services.mentor_voice_service import (
    _build_headers,
    _extract_response_text,
    _normalize_realtime_base_url,
)


ALLOWED_PLAN_STATUSES = {"active", "completed", "archived"}
ALLOWED_ITEM_STATUSES = {"todo", "in_progress", "completed", "skipped"}
ALLOWED_ITEM_TYPES = {"learning", "project", "practice", "review", "proof", "reflection"}
_CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_WHITESPACE_RE = re.compile(r"\s+")
_TOKEN_RE = re.compile(r"[a-zA-Z0-9_]{2,}")


def _clean_text(value: Any, default: str = "", max_length: int = 1000) -> str:
    if value is None:
        return default
    text_value = _CONTROL_CHARS_RE.sub(" ", str(value))
    text_value = _WHITESPACE_RE.sub(" ", text_value).strip()
    return (text_value or default)[:max_length]


def _clean_int(value: Any, default: int, low: int, high: int) -> int:
    if value is None or isinstance(value, bool):
        return default
    try:
        parsed = int(float(value))
    except (TypeError, ValueError):
        return default
    return min(high, max(low, parsed))


def _clean_float(value: Any, default: float, low: float, high: float) -> float:
    if value is None or isinstance(value, bool):
        return default
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        return default
    return min(high, max(low, parsed))


def _json_dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False)


def _json_loads(value: str, default: Any) -> Any:
    try:
        return json.loads(value or "")
    except (TypeError, ValueError):
        return default


def _choice(value: Any, default: str, allowed: set[str], max_length: int = 80) -> str:
    normalized = re.sub(r"[^a-z0-9]+", "_", str(value or "").lower()).strip("_")
    normalized = normalized[:max_length]
    return normalized if normalized in allowed else default


def _string_list(value: Any, max_items: int = 8, max_length: int = 280) -> list[str]:
    if not isinstance(value, list):
        return []
    items = []
    for item in value:
        text_value = _clean_text(item, "", max_length)
        if text_value:
            items.append(text_value)
        if len(items) >= max_items:
            break
    return items


class MentorKnowledgeService:
    def __init__(self, settings: Settings):
        self.settings = settings

    def _session(self):
        return get_mentor_db_session(self.settings)

    def _knowledge_dir(self, settings: Settings | None = None) -> Path:
        settings = settings or self.settings
        configured = Path(settings.mentor_knowledge_dir)
        if configured.is_absolute():
            return configured
        return BACKEND_DIR / configured

    def ensure_knowledge_dir(self, settings: Settings | None = None) -> Path:
        knowledge_dir = self._knowledge_dir(settings)
        knowledge_dir.mkdir(parents=True, exist_ok=True)
        return knowledge_dir

    def compute_content_hash(self, text_value: str) -> str:
        return hashlib.sha256(text_value.encode("utf-8")).hexdigest()

    def chunk_markdown(
        self,
        text_value: str,
        max_chars: int = 1400,
        overlap: int = 150,
    ) -> list[str]:
        text_value = text_value.strip()
        if not text_value:
            return []

        blocks = [block.strip() for block in re.split(r"\n{2,}", text_value) if block.strip()]
        chunks: list[str] = []
        current = ""

        for block in blocks:
            if not current:
                current = block
                continue
            if len(current) + len(block) + 2 <= max_chars:
                current = f"{current}\n\n{block}"
                continue
            chunks.append(current)
            tail = current[-overlap:] if overlap and len(current) > overlap else ""
            current = f"{tail}\n\n{block}".strip()

        if current:
            chunks.append(current)

        split_chunks: list[str] = []
        for chunk in chunks:
            if len(chunk) <= max_chars + overlap:
                split_chunks.append(chunk)
                continue
            start = 0
            while start < len(chunk):
                split_chunks.append(chunk[start : start + max_chars].strip())
                start += max_chars - overlap
        return [chunk for chunk in split_chunks if chunk]

    def _parse_markdown_metadata(self, path: Path, content: str) -> dict[str, Any]:
        title = path.stem.replace("_", " ").title()
        category = path.stem
        tags: list[str] = []

        for line in content.splitlines():
            stripped = line.strip()
            if stripped.startswith("# "):
                title = stripped[2:].strip() or title
                continue
            if stripped.lower().startswith("category:"):
                category = stripped.split(":", 1)[1].strip() or category
                continue
            if stripped.lower().startswith("tags:"):
                tags = [
                    tag.strip()
                    for tag in stripped.split(":", 1)[1].split(",")
                    if tag.strip()
                ][:12]
        return {"title": title, "category": category, "tags": tags}

    def _ensure_fts_table(self) -> bool:
        with self._session() as db:
            try:
                db.execute(
                    text(
                        "CREATE VIRTUAL TABLE IF NOT EXISTS mentor_knowledge_chunks_fts "
                        "USING fts5(text, title, category, "
                        "content='mentor_knowledge_chunks', content_rowid='id')"
                    )
                )
                db.commit()
                return True
            except Exception:
                db.rollback()
                return False

    def _rebuild_fts(self) -> bool:
        if not self._ensure_fts_table():
            return False
        with self._session() as db:
            try:
                db.execute(
                    text(
                        "INSERT INTO mentor_knowledge_chunks_fts(mentor_knowledge_chunks_fts) "
                        "VALUES('rebuild')"
                    )
                )
                db.commit()
                return True
            except Exception:
                db.rollback()
                return False

    def index_knowledge_files(self, settings: Settings | None = None) -> dict[str, Any]:
        settings = settings or self.settings
        knowledge_dir = self.ensure_knowledge_dir(settings)
        source_count = 0
        chunk_count = 0
        seen_keys: set[str] = set()

        for path in sorted(knowledge_dir.glob("*.md")):
            content = path.read_text(encoding="utf-8-sig")
            source_key = path.stem
            seen_keys.add(source_key)
            metadata = self._parse_markdown_metadata(path, content)
            content_hash = self.compute_content_hash(content)
            chunks = self.chunk_markdown(content)

            with self._session() as db:
                source = db.scalar(
                    select(MentorKnowledgeSource).where(
                        MentorKnowledgeSource.source_key == source_key
                    )
                )
                if source is None:
                    source = MentorKnowledgeSource(
                        source_key=source_key,
                        title=metadata["title"],
                        file_path=str(path),
                    )
                    db.add(source)
                    db.flush()

                changed = source.content_hash != content_hash
                source.title = metadata["title"]
                source.file_path = str(path)
                source.category = metadata["category"]
                source.tags_json = _json_dumps(metadata["tags"])
                source.content_hash = content_hash
                source.is_active = 1
                source.updated_at = datetime.utcnow()

                if changed:
                    db.execute(
                        delete(MentorKnowledgeChunk).where(
                            MentorKnowledgeChunk.source_id == source.id
                        )
                    )
                    for index, chunk in enumerate(chunks):
                        db.add(
                            MentorKnowledgeChunk(
                                source_id=source.id,
                                chunk_index=index,
                                title=metadata["title"],
                                category=metadata["category"],
                                tags_json=_json_dumps(metadata["tags"]),
                                text=chunk,
                                token_estimate=max(1, len(chunk) // 4),
                            )
                        )

                db.commit()
                source_count += 1
                chunk_count += len(chunks)

        with self._session() as db:
            stale_sources = db.scalars(
                select(MentorKnowledgeSource).where(
                    MentorKnowledgeSource.source_key.not_in(seen_keys)
                )
            ).all()
            for source in stale_sources:
                source.is_active = 0
                source.updated_at = datetime.utcnow()
            db.commit()

        fts_enabled = self._rebuild_fts()
        return {
            "source_count": source_count,
            "chunk_count": chunk_count,
            "fts_enabled": fts_enabled,
        }

    def list_sources(self) -> list[dict[str, Any]]:
        with self._session() as db:
            sources = db.scalars(
                select(MentorKnowledgeSource)
                .where(MentorKnowledgeSource.is_active == 1)
                .order_by(MentorKnowledgeSource.title.asc())
            ).all()
            return [self._source_to_dict(source, db=db) for source in sources]

    def get_source(self, source_id: int) -> dict[str, Any] | None:
        with self._session() as db:
            source = db.scalar(
                select(MentorKnowledgeSource).where(
                    MentorKnowledgeSource.id == source_id,
                    MentorKnowledgeSource.is_active == 1,
                )
            )
            return self._source_to_dict(source, include_chunks=True, db=db) if source else None

    def _search_tokens(self, query: str) -> list[str]:
        return [token.lower() for token in _TOKEN_RE.findall(query)][:12]

    def search(
        self,
        query: str,
        limit: int = 5,
        category: str | None = None,
    ) -> dict[str, Any]:
        query = _clean_text(query, "", 800)
        limit = _clean_int(limit, self.settings.mentor_knowledge_search_limit, 1, 20)
        category = _clean_text(category, "", 80) if category else None
        if not query:
            return {"results": []}

        fts_results = self._search_fts(query, limit, category)
        if fts_results:
            return {"results": fts_results}
        return {"results": self._search_like(query, limit, category)}

    def _search_fts(
        self,
        query: str,
        limit: int,
        category: str | None,
    ) -> list[dict[str, Any]] | None:
        tokens = self._search_tokens(query)
        if not tokens or not self._ensure_fts_table():
            return None
        match_query = " OR ".join(tokens)
        category_sql = " AND c.category = :category" if category else ""
        sql = text(
            "SELECT c.id AS chunk_id, c.source_id, c.chunk_index, c.title, "
            "c.category, c.text, s.title AS source_title, "
            "bm25(mentor_knowledge_chunks_fts) AS score "
            "FROM mentor_knowledge_chunks_fts f "
            "JOIN mentor_knowledge_chunks c ON c.id = f.rowid "
            "JOIN mentor_knowledge_sources s ON s.id = c.source_id "
            "WHERE mentor_knowledge_chunks_fts MATCH :query "
            "AND s.is_active = 1"
            f"{category_sql} "
            "ORDER BY score LIMIT :limit"
        )
        with self._session() as db:
            try:
                rows = db.execute(
                    sql,
                    {"query": match_query, "category": category, "limit": limit},
                ).mappings().all()
            except Exception:
                return None
        return [self._search_row_to_dict(row) for row in rows]

    def _search_like(
        self,
        query: str,
        limit: int,
        category: str | None,
    ) -> list[dict[str, Any]]:
        tokens = self._search_tokens(query)
        with self._session() as db:
            statement = (
                select(MentorKnowledgeChunk, MentorKnowledgeSource)
                .join(MentorKnowledgeSource, MentorKnowledgeSource.id == MentorKnowledgeChunk.source_id)
                .where(MentorKnowledgeSource.is_active == 1)
            )
            if category:
                statement = statement.where(MentorKnowledgeChunk.category == category)
            rows = db.execute(statement).all()

        scored = []
        for chunk, source in rows:
            haystack = f"{chunk.title} {chunk.category} {chunk.text}".lower()
            score = sum(haystack.count(token) for token in tokens)
            if score > 0:
                scored.append((score, chunk, source))
        scored.sort(key=lambda item: item[0], reverse=True)
        return [
            self._chunk_to_search_result(chunk, source, float(score))
            for score, chunk, source in scored[:limit]
        ]

    def build_knowledge_context(
        self,
        query: str,
        settings: Settings | None = None,
    ) -> dict[str, Any]:
        settings = settings or self.settings
        search_result = self.search(
            query,
            limit=settings.mentor_knowledge_search_limit,
        )
        snippets = search_result["results"]
        lines = []
        for snippet in snippets:
            text_value = snippet["text"][:900].strip()
            lines.append(
                f"- Source: {snippet['source_title']}\n  Guidance: {text_value}"
            )
        context_text = "\n".join(lines)[: settings.mentor_knowledge_max_context_chars]
        return {
            "query": query,
            "snippets": snippets,
            "context_text": context_text,
        }

    def build_profile_based_knowledge_query(
        self,
        profile: dict[str, Any],
        memory_context: dict[str, Any] | None,
        progress_snapshot: dict[str, Any] | None,
    ) -> str:
        parts = [
            profile.get("mentor_mode", ""),
            profile.get("current_level", ""),
            profile.get("interest_area", ""),
            profile.get("goal", ""),
        ]
        memory_context = memory_context or {}
        for task in (memory_context.get("open_tasks") or [])[:4]:
            parts.append(task.get("title", ""))
            parts.append(task.get("description", ""))
        progress_snapshot = progress_snapshot or memory_context.get("progress_snapshot") or {}
        for blocker in (progress_snapshot.get("blockers") or [])[:4]:
            parts.append(blocker)
        if progress_snapshot.get("next_focus"):
            parts.append(progress_snapshot["next_focus"])
        return " ".join(_clean_text(part, "", 300) for part in parts if part)

    async def generate_learning_plan(
        self,
        user_id: str,
        payload: dict[str, Any],
        settings: Settings,
    ) -> dict[str, Any]:
        if not settings.mentor_learning_plan_enabled:
            raise ValueError("Learning plan generation is disabled.")

        safe = self._sanitize_plan_request(payload, settings)
        memory_service = MentorMemoryService(settings)
        profile = memory_service.get_or_create_profile(user_id)
        memory_context = memory_service.build_memory_context(user_id, settings)
        progress_snapshot = memory_service.build_progress_snapshot(user_id, settings)
        query = self.build_profile_based_knowledge_query(
            {**profile, **safe, "mentor_mode": "learning_path_mentor"},
            memory_context,
            progress_snapshot,
        )
        knowledge_context = self.build_knowledge_context(query, settings)
        plan_payload = await self._create_ai_learning_plan(
            safe,
            memory_context,
            progress_snapshot,
            knowledge_context,
            settings,
        )
        saved = self.create_learning_plan(user_id, plan_payload)
        return {
            **saved,
            "knowledge_used": knowledge_context["snippets"],
        }

    def _sanitize_plan_request(
        self,
        payload: dict[str, Any] | None,
        settings: Settings,
    ) -> dict[str, Any]:
        raw = payload if isinstance(payload, dict) else {}
        return {
            "goal": _clean_text(raw.get("goal"), "Build steady learning progress", 700),
            "current_level": _clean_text(raw.get("current_level"), "fresher", 80),
            "interest_area": _clean_text(raw.get("interest_area"), "not_sure", 80),
            "weekly_hours": _clean_int(raw.get("weekly_hours"), 5, 1, 40),
            "weeks": _clean_int(
                raw.get("weeks"),
                settings.mentor_default_learning_plan_weeks,
                1,
                12,
            ),
            "mentor_style": _clean_text(raw.get("mentor_style"), "balanced", 50),
            "preferred_language": _clean_text(raw.get("preferred_language"), "English", 50),
        }

    async def _create_ai_learning_plan(
        self,
        safe: dict[str, Any],
        memory_context: dict[str, Any],
        progress_snapshot: dict[str, Any],
        knowledge_context: dict[str, Any],
        settings: Settings,
    ) -> dict[str, Any]:
        system_prompt = """You create realistic learning plans for students and freshers.
Return JSON only. Do not include markdown.
Rules:
- Be realistic for weekly_hours.
- Prefer 2 to 4 items per week.
- Every week should include at least one practical task.
- At least one item should produce proof.
- Do not mention jobs, resumes, or applications unless the user goal explicitly says so.
- Do not overpromise outcomes.
- Use the local knowledge snippets as supporting guidance, but do not copy them excessively.
- Do not browse the web or claim external research."""

        user_prompt = f"""Create a personalized learning plan.

User request:
- Goal: {safe['goal']}
- Current level: {safe['current_level']}
- Interest area: {safe['interest_area']}
- Weekly hours: {safe['weekly_hours']}
- Weeks: {safe['weeks']}
- Preferred language: {safe['preferred_language']}
- Mentor style: {safe['mentor_style']}

Progress snapshot:
{json.dumps(progress_snapshot, ensure_ascii=False)[:2500]}

Local knowledge snippets:
{knowledge_context.get('context_text') or 'No local knowledge snippets found.'}

Return this exact JSON shape:
{{
  "title": "string",
  "goal": "string",
  "assumptions": ["string"],
  "weeks": [
    {{
      "week_number": 1,
      "focus": "string",
      "outcomes": ["string"],
      "items": [
        {{
          "title": "string",
          "description": "string",
          "task_type": "learning|project|practice|review|proof|reflection",
          "estimated_hours": 1.5,
          "proof_required": "string"
        }}
      ]
    }}
  ],
  "what_to_avoid": ["string"],
  "success_criteria": ["string"],
  "first_action": "string"
}}"""

        request_payload = {
            "model": settings.mentor_learning_plan_model,
            "input": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }

        try:
            async with httpx.AsyncClient(timeout=35.0, trust_env=False) as client:
                response = await client.post(
                    f"{_normalize_realtime_base_url(settings)}/responses",
                    headers=_build_headers(settings),
                    json=request_payload,
                )
                response.raise_for_status()
                data = response.json()
            parsed = json.loads(_extract_response_text(data))
        except (httpx.HTTPError, ValueError, TypeError):
            parsed = self._fallback_plan(safe, knowledge_context)

        return self._normalize_plan_payload(parsed, safe)

    def _fallback_plan(
        self,
        safe: dict[str, Any],
        knowledge_context: dict[str, Any],
    ) -> dict[str, Any]:
        weeks = []
        for week_number in range(1, safe["weeks"] + 1):
            weeks.append(
                {
                    "week_number": week_number,
                    "focus": "Build basics and produce proof",
                    "outcomes": [
                        "Complete a small practical task",
                        "Write short notes about what was confusing",
                    ],
                    "items": [
                        {
                            "title": f"Week {week_number} focused practice",
                            "description": "Study one concept, practice it, and save proof.",
                            "task_type": "practice",
                            "estimated_hours": max(1, round(safe["weekly_hours"] / 2, 1)),
                            "proof_required": "Short notes or a small repository update.",
                        },
                        {
                            "title": f"Week {week_number} reflection",
                            "description": "Write what you learned and what blocked you.",
                            "task_type": "reflection",
                            "estimated_hours": 0.5,
                            "proof_required": "A short written reflection.",
                        },
                    ],
                }
            )
        return {
            "title": f"{safe['weeks']}-Week {safe['interest_area']} Learning Plan",
            "goal": safe["goal"],
            "assumptions": [
                "The plan is based on local mentor guidance and current profile.",
                "Knowledge snippets were limited."
                if not knowledge_context.get("snippets")
                else "Knowledge snippets were used as supporting guidance.",
            ],
            "weeks": weeks,
            "what_to_avoid": ["Do not switch resources every few days."],
            "success_criteria": ["Complete weekly proof and review blockers."],
            "first_action": "Start the first focused practice item.",
        }

    def _normalize_plan_payload(
        self,
        value: Any,
        safe: dict[str, Any],
    ) -> dict[str, Any]:
        data = value if isinstance(value, dict) else {}
        weeks = []
        raw_weeks = data.get("weeks") if isinstance(data.get("weeks"), list) else []
        for week_index, raw_week in enumerate(raw_weeks[: safe["weeks"]], start=1):
            if not isinstance(raw_week, dict):
                continue
            items = []
            raw_items = raw_week.get("items") if isinstance(raw_week.get("items"), list) else []
            for raw_item in raw_items[:4]:
                if not isinstance(raw_item, dict):
                    continue
                title = _clean_text(raw_item.get("title"), "", 180)
                if not title:
                    continue
                items.append(
                    {
                        "title": title,
                        "description": _clean_text(raw_item.get("description"), "", 700),
                        "task_type": _choice(
                            raw_item.get("task_type"),
                            "learning",
                            ALLOWED_ITEM_TYPES,
                        ),
                        "estimated_hours": _clean_float(
                            raw_item.get("estimated_hours"),
                            1.0,
                            0.25,
                            40.0,
                        ),
                        "proof_required": _clean_text(raw_item.get("proof_required"), "", 300),
                    }
                )
            if items:
                weeks.append(
                    {
                        "week_number": _clean_int(
                            raw_week.get("week_number"),
                            week_index,
                            1,
                            safe["weeks"],
                        ),
                        "focus": _clean_text(raw_week.get("focus"), "", 300),
                        "outcomes": _string_list(raw_week.get("outcomes"), 6, 220),
                        "items": items,
                    }
                )
        if not weeks:
            return self._fallback_plan(safe, {"snippets": []})
        return {
            "title": _clean_text(
                data.get("title"),
                f"{safe['weeks']}-Week Learning Plan",
                180,
            ),
            "goal": _clean_text(data.get("goal"), safe["goal"], 700),
            "assumptions": _string_list(data.get("assumptions"), 8, 260),
            "weeks": weeks,
            "what_to_avoid": _string_list(data.get("what_to_avoid"), 8, 260),
            "success_criteria": _string_list(data.get("success_criteria"), 8, 260),
            "first_action": _clean_text(data.get("first_action"), "", 360),
        }

    def create_learning_plan(
        self,
        user_id: str,
        plan_payload: dict[str, Any],
    ) -> dict[str, Any]:
        weeks = plan_payload.get("weeks") if isinstance(plan_payload.get("weeks"), list) else []
        with self._session() as db:
            active_plans = db.scalars(
                select(MentorLearningPlan).where(
                    MentorLearningPlan.user_id == user_id,
                    MentorLearningPlan.status == "active",
                )
            ).all()
            for plan in active_plans:
                plan.status = "archived"
                plan.updated_at = datetime.utcnow()

            plan = MentorLearningPlan(
                user_id=user_id,
                title=plan_payload["title"],
                goal=plan_payload.get("goal", ""),
                interest_area="",
                current_level="",
                weeks=max(1, len(weeks)),
                plan_json=_json_dumps(plan_payload),
                status="active",
            )
            db.add(plan)
            db.flush()

            created_items = []
            created_tasks = []
            for week in weeks:
                week_number = _clean_int(week.get("week_number"), 1, 1, 52)
                for item in week.get("items", []):
                    plan_item = MentorLearningPlanItem(
                        user_id=user_id,
                        learning_plan_id=plan.id,
                        week_number=week_number,
                        title=item["title"],
                        description=item.get("description", ""),
                        task_type=item.get("task_type", "learning"),
                        estimated_hours=item.get("estimated_hours", 1.0),
                        proof_required=item.get("proof_required", ""),
                        status="todo",
                    )
                    db.add(plan_item)
                    created_items.append(plan_item)

                    if week_number == 1:
                        task = MentorTask(
                            user_id=user_id,
                            session_id=None,
                            title=item["title"],
                            description=item.get("description", ""),
                            priority="medium",
                            suggested_time=f"{item.get('estimated_hours', 1)} hours",
                            status="todo",
                            source="learning_plan",
                        )
                        db.add(task)
                        created_tasks.append(task)

            db.flush()
            for task in created_tasks:
                db.add(
                    MentorTaskEvent(
                        user_id=user_id,
                        task_id=task.id,
                        event_type="created",
                        new_status=task.status,
                        note="Task created from learning plan.",
                        metadata_json=_json_dumps({"learning_plan_id": plan.id}),
                    )
                )
            db.commit()
            db.refresh(plan)
            for item in created_items:
                db.refresh(item)
            return {
                "learning_plan": self._plan_to_dict(plan, db=db),
                "items": [self._plan_item_to_dict(item) for item in created_items],
                "created_task_count": len(created_tasks),
            }

    def list_learning_plans(self, user_id: str) -> list[dict[str, Any]]:
        with self._session() as db:
            plans = db.scalars(
                select(MentorLearningPlan)
                .where(MentorLearningPlan.user_id == user_id)
                .order_by(MentorLearningPlan.created_at.desc())
            ).all()
            return [self._plan_to_dict(plan, db=db) for plan in plans]

    def get_learning_plan(self, user_id: str, plan_id: int) -> dict[str, Any] | None:
        with self._session() as db:
            plan = db.scalar(
                select(MentorLearningPlan).where(
                    MentorLearningPlan.user_id == user_id,
                    MentorLearningPlan.id == plan_id,
                )
            )
            if plan is None:
                return None
            items = db.scalars(
                select(MentorLearningPlanItem)
                .where(
                    MentorLearningPlanItem.user_id == user_id,
                    MentorLearningPlanItem.learning_plan_id == plan.id,
                )
                .order_by(
                    MentorLearningPlanItem.week_number.asc(),
                    MentorLearningPlanItem.id.asc(),
                )
            ).all()
            return {
                "learning_plan": self._plan_to_dict(plan, db=db),
                "items": [self._plan_item_to_dict(item) for item in items],
            }

    def get_active_learning_plan(self, user_id: str) -> dict[str, Any] | None:
        with self._session() as db:
            plan = db.scalar(
                select(MentorLearningPlan)
                .where(
                    MentorLearningPlan.user_id == user_id,
                    MentorLearningPlan.status == "active",
                )
                .order_by(MentorLearningPlan.created_at.desc())
                .limit(1)
            )
            if plan is None:
                return None
            items = db.scalars(
                select(MentorLearningPlanItem)
                .where(
                    MentorLearningPlanItem.user_id == user_id,
                    MentorLearningPlanItem.learning_plan_id == plan.id,
                    MentorLearningPlanItem.status.in_(("todo", "in_progress")),
                )
                .order_by(
                    MentorLearningPlanItem.week_number.asc(),
                    MentorLearningPlanItem.id.asc(),
                )
                .limit(8)
            ).all()
            data = self._plan_to_dict(plan, db=db)
            data["open_items"] = [self._plan_item_to_dict(item) for item in items]
            return data

    def update_learning_plan_item_status(
        self,
        user_id: str,
        item_id: int,
        status: str,
    ) -> dict[str, Any] | None:
        safe_status = _choice(status, "todo", ALLOWED_ITEM_STATUSES)
        with self._session() as db:
            item = db.scalar(
                select(MentorLearningPlanItem).where(
                    MentorLearningPlanItem.user_id == user_id,
                    MentorLearningPlanItem.id == item_id,
                )
            )
            if item is None:
                return None
            item.status = safe_status
            item.completed_at = datetime.utcnow() if safe_status == "completed" else None
            item.updated_at = datetime.utcnow()
            db.commit()
            db.refresh(item)
            return self._plan_item_to_dict(item)

    def _search_row_to_dict(self, row: Any) -> dict[str, Any]:
        return {
            "source_id": row["source_id"],
            "source_title": row["source_title"],
            "category": row["category"],
            "chunk_id": row["chunk_id"],
            "chunk_index": row["chunk_index"],
            "text": row["text"],
            "score": float(row["score"] or 0.0),
        }

    def _chunk_to_search_result(
        self,
        chunk: MentorKnowledgeChunk,
        source: MentorKnowledgeSource,
        score: float,
    ) -> dict[str, Any]:
        return {
            "source_id": source.id,
            "source_title": source.title,
            "category": chunk.category,
            "chunk_id": chunk.id,
            "chunk_index": chunk.chunk_index,
            "text": chunk.text,
            "score": score,
        }

    def _source_to_dict(
        self,
        source: MentorKnowledgeSource,
        include_chunks: bool = False,
        db=None,
    ) -> dict[str, Any]:
        chunk_count = 0
        chunks = []
        if db is not None:
            chunk_count = int(
                db.scalar(
                    select(func.count(MentorKnowledgeChunk.id)).where(
                        MentorKnowledgeChunk.source_id == source.id
                    )
                )
                or 0
            )
            if include_chunks:
                rows = db.scalars(
                    select(MentorKnowledgeChunk)
                    .where(MentorKnowledgeChunk.source_id == source.id)
                    .order_by(MentorKnowledgeChunk.chunk_index.asc())
                ).all()
                chunks = [self._chunk_to_dict(row) for row in rows]
        data = {
            "id": source.id,
            "source_key": source.source_key,
            "title": source.title,
            "file_path": source.file_path,
            "category": source.category,
            "tags": _json_loads(source.tags_json, []),
            "content_hash": source.content_hash,
            "is_active": bool(source.is_active),
            "chunk_count": chunk_count,
            "created_at": source.created_at.isoformat() if source.created_at else None,
            "updated_at": source.updated_at.isoformat() if source.updated_at else None,
        }
        if include_chunks:
            data["chunks"] = chunks
        return data

    def _chunk_to_dict(self, chunk: MentorKnowledgeChunk) -> dict[str, Any]:
        return {
            "id": chunk.id,
            "source_id": chunk.source_id,
            "chunk_index": chunk.chunk_index,
            "title": chunk.title,
            "category": chunk.category,
            "tags": _json_loads(chunk.tags_json, []),
            "text": chunk.text,
            "token_estimate": chunk.token_estimate,
            "created_at": chunk.created_at.isoformat() if chunk.created_at else None,
            "updated_at": chunk.updated_at.isoformat() if chunk.updated_at else None,
        }

    def _plan_to_dict(self, plan: MentorLearningPlan, db=None) -> dict[str, Any]:
        item_count = 0
        completed_item_count = 0
        if db is not None:
            item_count = int(
                db.scalar(
                    select(func.count(MentorLearningPlanItem.id)).where(
                        MentorLearningPlanItem.learning_plan_id == plan.id,
                        MentorLearningPlanItem.user_id == plan.user_id,
                    )
                )
                or 0
            )
            completed_item_count = int(
                db.scalar(
                    select(func.count(MentorLearningPlanItem.id)).where(
                        MentorLearningPlanItem.learning_plan_id == plan.id,
                        MentorLearningPlanItem.user_id == plan.user_id,
                        MentorLearningPlanItem.status == "completed",
                    )
                )
                or 0
            )
        return {
            "id": plan.id,
            "user_id": plan.user_id,
            "title": plan.title,
            "goal": plan.goal,
            "interest_area": plan.interest_area,
            "current_level": plan.current_level,
            "weeks": plan.weeks,
            "plan": _json_loads(plan.plan_json, {}),
            "status": plan.status,
            "item_count": item_count,
            "completed_item_count": completed_item_count,
            "created_at": plan.created_at.isoformat() if plan.created_at else None,
            "updated_at": plan.updated_at.isoformat() if plan.updated_at else None,
        }

    def _plan_item_to_dict(self, item: MentorLearningPlanItem) -> dict[str, Any]:
        return {
            "id": item.id,
            "user_id": item.user_id,
            "learning_plan_id": item.learning_plan_id,
            "week_number": item.week_number,
            "title": item.title,
            "description": item.description,
            "task_type": item.task_type,
            "estimated_hours": item.estimated_hours,
            "proof_required": item.proof_required,
            "status": item.status,
            "created_at": item.created_at.isoformat() if item.created_at else None,
            "updated_at": item.updated_at.isoformat() if item.updated_at else None,
            "completed_at": item.completed_at.isoformat() if item.completed_at else None,
        }

