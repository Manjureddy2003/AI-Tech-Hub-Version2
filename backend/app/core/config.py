from __future__ import annotations

import os
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import List

from dotenv import load_dotenv


ROOT_DIR = Path(__file__).resolve().parents[3]
BACKEND_DIR = ROOT_DIR / "backend"

# Provider signing secrets stay backend-only and must match their Dashboard webhook.
load_dotenv(BACKEND_DIR / ".env")

DEFAULT_DRIVE_ROOT_URL = "https://drive.google.com/drive/folders/1iVHtan2gUbuRgOeTiEIFJniqgt4TJYR0?usp=sharing"


def _split_csv(value: str | None) -> List[str]:
    if not value:
        return ["http://localhost:5173", "http://127.0.0.1:5173"]
    return [item.strip() for item in value.split(",") if item.strip()]


def _parse_bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().casefold() in {"1", "true", "yes", "on"}


def _normalize_latex_engine(value: str | None) -> str:
    configured = (value or "pdflatex").strip() or "pdflatex"
    # A local Windows MiKTeX path must never be used inside the Linux Railway
    # container. The image provides pdflatex through TeX Live.
    if os.name != "nt" and (re.match(r"^[a-zA-Z]:[\\/]", configured) or configured.casefold().endswith(".exe")):
        return "pdflatex"
    return configured


def _normalize_base_url(value: str) -> str:
    normalized = value.strip().rstrip("/")
    if normalized.endswith("/openai/v1"):
        return f"{normalized}/"
    if normalized.endswith("/openai/v1/"):
        return normalized
    if normalized.endswith(".openai.azure.com") or normalized.endswith(".services.ai.azure.com"):
        return f"{normalized}/openai/v1/"
    return f"{normalized}/"


def _extract_drive_folder_id(value: str | None) -> str | None:
    if not value:
        return None
    cleaned = value.strip()
    if not cleaned:
        return None
    if "/drive/folders/" in cleaned:
        match = re.search(r"/drive/folders/([A-Za-z0-9_-]+)", cleaned)
        if match:
            return match.group(1)
    if re.fullmatch(r"[A-Za-z0-9_-]{20,}", cleaned):
        return cleaned
    return None


@dataclass(slots=True)
class Settings:
    app_name: str
    api_prefix: str
    allowed_origins: List[str]
    openai_base_url: str | None
    openai_api_key: str | None
    openai_model: str
    resume_ai_base_url: str | None
    resume_ai_api_key: str | None
    resume_ai_model: str
    auth_db_path: Path
    jwt_secret_key: str
    jwt_expiry_minutes: int
    google_client_id: str | None
    frontend_url: str
    password_reset_ttl_minutes: int
    email_provider: str
    resend_api_key: str | None
    email_from: str
    razorpay_key_id: str | None
    razorpay_key_secret: str | None
    razorpay_webhook_secret: str | None
    payment_voucher_code: str | None
    download_ttl_seconds: int
    template_path: Path
    enable_latex_resume: bool
    latex_engine: str
    latex_timeout_seconds: int
    ats_verification_enabled: bool
    ats_min_score: int
    default_output_dir: Path
    drive_root_folder_url: str | None
    drive_root_folder_id: str | None
    drive_index_cache_path: Path
    drive_index_refresh_hours: int
    supabase_db_url: str | None
    job_agent_database_url: str | None
    supabase_url: str | None
    supabase_service_role_key: str | None
    job_agent_storage_bucket: str
    job_agent_persistence_enabled: bool
    job_agent_signed_url_ttl_seconds: int
    serpapi_key: str | None
    job_discovery_refresh_token: str | None
    job_discovery_stale_hours: int
    job_discovery_max_queries: int
    mentor_voice_enabled: bool
    mentor_realtime_model: str
    mentor_realtime_voice: str
    mentor_realtime_reasoning_effort: str
    mentor_realtime_token_ttl_seconds: int
    mentor_transcription_model: str
    mentor_session_summary_enabled: bool
    mentor_session_summary_model: str
    mentor_transcript_max_chars: int
    mentor_memory_enabled: bool
    mentor_database_url: str
    mentor_demo_user_id: str
    mentor_save_transcripts: bool
    mentor_max_memory_sessions: int
    mentor_max_open_tasks_in_context: int
    mentor_max_memory_context_chars: int
    mentor_proof_review_enabled: bool
    mentor_proof_review_model: str
    mentor_max_proof_chars: int
    mentor_progress_lookback_days: int
    mentor_knowledge_enabled: bool
    mentor_knowledge_dir: str
    mentor_knowledge_search_limit: int
    mentor_knowledge_max_context_chars: int
    mentor_learning_plan_enabled: bool
    mentor_learning_plan_model: str
    mentor_default_learning_plan_weeks: int
    mentor_quality_enabled: bool
    mentor_evals_enabled: bool
    mentor_eval_model: str
    mentor_eval_cases_dir: str
    mentor_quality_min_score: int
    mentor_feedback_enabled: bool
    mentor_guardrails_enabled: bool
    mentor_max_eval_response_chars: int
    referral_admin_emails: tuple[str, ...] = ()
    referral_sample_account_enabled: bool = False
    referral_sample_payments_enabled: bool = False
    payout_data_encryption_key: str | None = None

    @property
    def azure_configured(self) -> bool:
        return bool(self.openai_base_url and self.openai_api_key and self.openai_model)

    @property
    def resume_ai_configured(self) -> bool:
        return bool(self.resume_ai_base_url and self.resume_ai_api_key and self.resume_ai_model)

    @property
    def text_ai_model(self) -> str:
        """Return a model suitable for non-realtime text generation."""
        if "realtime" in self.openai_model.casefold() and self.resume_ai_model:
            return self.resume_ai_model
        return self.openai_model

    @property
    def text_ai_base_url(self) -> str | None:
        if "realtime" in self.openai_model.casefold() and self.resume_ai_base_url:
            return self.resume_ai_base_url
        return self.openai_base_url

    @property
    def text_ai_api_key(self) -> str | None:
        if "realtime" in self.openai_model.casefold() and self.resume_ai_api_key:
            return self.resume_ai_api_key
        return self.openai_api_key

    @property
    def text_ai_configured(self) -> bool:
        return bool(self.text_ai_base_url and self.text_ai_api_key and self.text_ai_model)

    @property
    def drive_index_configured(self) -> bool:
        return bool(self.drive_root_folder_id)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    openai_base_url = os.getenv("OPENAI_BASE_URL")
    if not openai_base_url:
        azure_endpoint = os.getenv("AZURE_OPENAI_ENDPOINT", "").strip()
        if azure_endpoint:
            openai_base_url = azure_endpoint

    normalized_base_url = _normalize_base_url(openai_base_url) if openai_base_url else None
    openai_api_key = os.getenv("OPENAI_API_KEY") or os.getenv("AZURE_OPENAI_API_KEY")
    openai_model = (
        os.getenv("OPENAI_MODEL")
        or os.getenv("AZURE_OPENAI_DEPLOYMENT_NAME")
        or "gpt-4.1-mini"
    )
    dedicated_resume_base_url = os.getenv("RESUME_AI_BASE_URL", "").strip()
    dedicated_resume_api_key = os.getenv("RESUME_AI_API_KEY", "").strip()
    if dedicated_resume_base_url or dedicated_resume_api_key:
        # A key is scoped to its Azure resource. Never combine a dedicated
        # resume endpoint with the general OpenAI key (or the reverse).
        resume_ai_base_url = (
            _normalize_base_url(dedicated_resume_base_url)
            if dedicated_resume_base_url
            else None
        )
        resume_ai_api_key = dedicated_resume_api_key or None
    else:
        resume_ai_base_url = normalized_base_url
        resume_ai_api_key = openai_api_key
    resume_ai_model = os.getenv("RESUME_AI_MODEL", "").strip() or openai_model

    output_dir = BACKEND_DIR / ".generated"
    output_dir.mkdir(parents=True, exist_ok=True)

    drive_root_folder_url = os.getenv("DRIVE_ROOT_FOLDER_URL", DEFAULT_DRIVE_ROOT_URL).strip() or None
    drive_root_folder_id = _extract_drive_folder_id(
        os.getenv("DRIVE_ROOT_FOLDER_ID") or drive_root_folder_url
    )

    download_ttl_seconds = int(os.getenv("DOWNLOAD_TTL_SECONDS", "600"))
    supabase_db_url = os.getenv("SUPABASE_DB_URL") or None

    return Settings(
        app_name=os.getenv("APP_NAME", "Empowering Careers Resume API"),
        api_prefix=os.getenv("API_PREFIX", "/api/v1"),
        allowed_origins=_split_csv(os.getenv("ALLOWED_ORIGINS")),
        openai_base_url=normalized_base_url,
        openai_api_key=openai_api_key,
        openai_model=openai_model,
        resume_ai_base_url=resume_ai_base_url,
        resume_ai_api_key=resume_ai_api_key,
        resume_ai_model=resume_ai_model,
        auth_db_path=Path(os.getenv("AUTH_DB_PATH", str(output_dir / "auth.db"))),
        jwt_secret_key=os.getenv("JWT_SECRET_KEY", "change-this-in-production-please-use-a-32-char-secret"),
        jwt_expiry_minutes=int(os.getenv("JWT_EXPIRY_MINUTES", "10080")),
        google_client_id=os.getenv("GOOGLE_CLIENT_ID") or None,
        frontend_url=os.getenv("FRONTEND_URL", "http://localhost:5173").strip().rstrip("/"),
        password_reset_ttl_minutes=max(5, int(os.getenv("PASSWORD_RESET_TTL_MINUTES", "20"))),
        email_provider=os.getenv("EMAIL_PROVIDER", "resend").strip().lower(),
        resend_api_key=os.getenv("RESEND_API_KEY") or None,
        email_from=os.getenv("EMAIL_FROM", "AI Tech Hub <noreply@example.com>").strip(),
        razorpay_key_id=os.getenv("RAZORPAY_KEY_ID") or None,
        razorpay_key_secret=os.getenv("RAZORPAY_KEY_SECRET") or None,
        razorpay_webhook_secret=os.getenv("RAZORPAY_WEBHOOK_SECRET") or None,
        payment_voucher_code=os.getenv("PAYMENT_VOUCHER_CODE") or None,
        download_ttl_seconds=download_ttl_seconds,
        template_path=BACKEND_DIR / "app" / "templates" / "resume_template.docx",
        enable_latex_resume=_parse_bool(os.getenv("ENABLE_LATEX_RESUME"), False),
        latex_engine=_normalize_latex_engine(os.getenv("LATEX_ENGINE")),
        latex_timeout_seconds=int(os.getenv("LATEX_TIMEOUT_SECONDS", "30")),
        ats_verification_enabled=_parse_bool(os.getenv("ATS_VERIFICATION_ENABLED"), True),
        ats_min_score=int(os.getenv("ATS_MIN_SCORE", "80")),
        default_output_dir=output_dir,
        drive_root_folder_url=drive_root_folder_url,
        drive_root_folder_id=drive_root_folder_id,
        drive_index_cache_path=Path(os.getenv("DRIVE_INDEX_CACHE_PATH", str(output_dir / "drive_index.json"))),
        drive_index_refresh_hours=int(os.getenv("DRIVE_INDEX_REFRESH_HOURS", "24")),
        supabase_db_url=supabase_db_url,
        job_agent_database_url=os.getenv("JOB_AGENT_DATABASE_URL") or supabase_db_url,
        supabase_url=os.getenv("SUPABASE_URL") or None,
        supabase_service_role_key=os.getenv("SUPABASE_SERVICE_ROLE_KEY") or None,
        job_agent_storage_bucket=os.getenv("JOB_AGENT_STORAGE_BUCKET", "job-agent-artifacts"),
        job_agent_persistence_enabled=_parse_bool(os.getenv("JOB_AGENT_PERSISTENCE_ENABLED"), True),
        job_agent_signed_url_ttl_seconds=int(os.getenv("JOB_AGENT_SIGNED_URL_TTL_SECONDS", str(download_ttl_seconds))),
        serpapi_key=os.getenv("SERPAPI_KEY") or None,
        job_discovery_refresh_token=os.getenv("JOB_DISCOVERY_REFRESH_TOKEN") or None,
        job_discovery_stale_hours=max(1, int(os.getenv("JOB_DISCOVERY_STALE_HOURS", "12"))),
        job_discovery_max_queries=max(1, min(12, int(os.getenv("JOB_DISCOVERY_MAX_QUERIES", "8")))),
        mentor_voice_enabled=_parse_bool(os.getenv("MENTOR_VOICE_ENABLED"), True),
        mentor_realtime_model=os.getenv("MENTOR_REALTIME_MODEL", "gpt-realtime-2"),
        mentor_realtime_voice=os.getenv("MENTOR_REALTIME_VOICE", "marin"),
        mentor_realtime_reasoning_effort=os.getenv("MENTOR_REALTIME_REASONING_EFFORT", "low"),
        mentor_realtime_token_ttl_seconds=int(os.getenv("MENTOR_REALTIME_TOKEN_TTL_SECONDS", "60")),
        mentor_transcription_model=os.getenv("MENTOR_TRANSCRIPTION_MODEL", "gpt-4o-mini-transcribe"),
        mentor_session_summary_enabled=_parse_bool(os.getenv("MENTOR_SESSION_SUMMARY_ENABLED"), True),
        mentor_session_summary_model=os.getenv("MENTOR_SESSION_SUMMARY_MODEL", openai_model),
        mentor_transcript_max_chars=int(os.getenv("MENTOR_TRANSCRIPT_MAX_CHARS", "12000")),
        mentor_memory_enabled=_parse_bool(os.getenv("MENTOR_MEMORY_ENABLED"), True),
        mentor_database_url=os.getenv("MENTOR_DATABASE_URL", "sqlite:///./mentor_lab.db"),
        mentor_demo_user_id=os.getenv("MENTOR_DEMO_USER_ID", "local-demo-user"),
        mentor_save_transcripts=_parse_bool(os.getenv("MENTOR_SAVE_TRANSCRIPTS"), True),
        mentor_max_memory_sessions=max(1, int(os.getenv("MENTOR_MAX_MEMORY_SESSIONS", "5"))),
        mentor_max_open_tasks_in_context=max(1, int(os.getenv("MENTOR_MAX_OPEN_TASKS_IN_CONTEXT", "7"))),
        mentor_max_memory_context_chars=max(1000, int(os.getenv("MENTOR_MAX_MEMORY_CONTEXT_CHARS", "6000"))),
        mentor_proof_review_enabled=_parse_bool(os.getenv("MENTOR_PROOF_REVIEW_ENABLED"), True),
        mentor_proof_review_model=os.getenv("MENTOR_PROOF_REVIEW_MODEL", openai_model),
        mentor_max_proof_chars=max(500, int(os.getenv("MENTOR_MAX_PROOF_CHARS", "8000"))),
        mentor_progress_lookback_days=max(1, int(os.getenv("MENTOR_PROGRESS_LOOKBACK_DAYS", "14"))),
        mentor_knowledge_enabled=_parse_bool(os.getenv("MENTOR_KNOWLEDGE_ENABLED"), True),
        mentor_knowledge_dir=os.getenv("MENTOR_KNOWLEDGE_DIR", "./mentor_knowledge"),
        mentor_knowledge_search_limit=max(1, int(os.getenv("MENTOR_KNOWLEDGE_SEARCH_LIMIT", "5"))),
        mentor_knowledge_max_context_chars=max(1000, int(os.getenv("MENTOR_KNOWLEDGE_MAX_CONTEXT_CHARS", "5000"))),
        mentor_learning_plan_enabled=_parse_bool(os.getenv("MENTOR_LEARNING_PLAN_ENABLED"), True),
        mentor_learning_plan_model=os.getenv("MENTOR_LEARNING_PLAN_MODEL", openai_model),
        mentor_default_learning_plan_weeks=max(1, int(os.getenv("MENTOR_DEFAULT_LEARNING_PLAN_WEEKS", "4"))),
        mentor_quality_enabled=_parse_bool(os.getenv("MENTOR_QUALITY_ENABLED"), True),
        mentor_evals_enabled=_parse_bool(os.getenv("MENTOR_EVALS_ENABLED"), True),
        mentor_eval_model=os.getenv("MENTOR_EVAL_MODEL", openai_model),
        mentor_eval_cases_dir=os.getenv("MENTOR_EVAL_CASES_DIR", "./mentor_eval_cases"),
        mentor_quality_min_score=max(1, int(os.getenv("MENTOR_QUALITY_MIN_SCORE", "75"))),
        mentor_feedback_enabled=_parse_bool(os.getenv("MENTOR_FEEDBACK_ENABLED"), True),
        mentor_guardrails_enabled=_parse_bool(os.getenv("MENTOR_GUARDRAILS_ENABLED"), True),
        mentor_max_eval_response_chars=max(1000, int(os.getenv("MENTOR_MAX_EVAL_RESPONSE_CHARS", "6000"))),
        referral_admin_emails=tuple(email.strip().lower() for email in os.getenv("REFERRAL_ADMIN_EMAILS", "").split(",") if email.strip()),
        referral_sample_account_enabled=_parse_bool(os.getenv("REFERRAL_SAMPLE_ACCOUNT_ENABLED"), False),
        referral_sample_payments_enabled=_parse_bool(os.getenv("REFERRAL_SAMPLE_PAYMENTS_ENABLED"), False),
        payout_data_encryption_key=os.getenv("PAYOUT_DATA_ENCRYPTION_KEY") or None,
    )
