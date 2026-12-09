from __future__ import annotations

from dataclasses import dataclass, field
from threading import Lock
from uuid import uuid4

from fastapi import HTTPException

from backend.app.models.resume import (
    CertificationItem,
    CustomSectionItem,
    EducationItem,
    ExperienceItem,
    ParsedResumeData,
    ProjectItem,
)
from backend.app.models.resume_agent import (
    ResumeAgentMessageResponse,
    ResumeAgentStage,
    ResumeAgentStartResponse,
    ResumeAgentStateResponse,
    ResumeAgentUploadResponse,
)
from backend.app.services.resume_field_rewriter import ResumeFieldRewriter

_FIELD_SEQUENCE = [
    ("name", "What is your full name?", False),
    ("email", "What email address should I use on your resume?", False),
    ("phone", "What phone number should I add?", False),
    ("location", "What location should I show? For example: Bengaluru, India.", True),
    ("linkedin", "Please paste your LinkedIn profile URL here, or click Skip if you do not want LinkedIn on the resume.", True),
    ("github", "Please paste your GitHub profile URL here, or click Skip if you do not want GitHub on the resume.", True),
    ("title", "What professional title should I use? For example: Data Analyst.", False),
    ("summary", "Give me a short professional summary for the top of your resume.", False),
    ("skills", "List your main skills separated by commas.", True),
]

_SECTION_SEQUENCE = ["experience", "projects", "education", "certifications", "custom_sections"]

_SECTION_CONFIG = {
    "experience": {
        "label": "experience",
        "item_label": "experience entry",
        "add_action": "Add Experience",
        "skip_action": "Skip Experience",
        "next_action": "Continue",
        "fields": [
            ("company", "What is the company name?", False),
            ("role", "What is your role there?", False),
            ("location", "What location should I use for this experience?", True),
            ("dates", "What dates should I show for this experience?", True),
            ("description", "Describe the work you did in this role.", False),
        ],
    },
    "projects": {
        "label": "project",
        "item_label": "project",
        "add_action": "Add Project",
        "skip_action": "Skip Projects",
        "next_action": "Continue",
        "fields": [
            ("name", "What is the project name?", False),
            ("technologies", "Which technologies did you use? Reply with comma-separated values.", True),
            ("dates", "What dates should I show for this project?", True),
            ("description", "Describe what you built in this project.", False),
        ],
    },
    "education": {
        "label": "education",
        "item_label": "education entry",
        "add_action": "Add Education",
        "skip_action": "Skip Education",
        "next_action": "Continue",
        "fields": [
            ("degree", "What degree should I show?", False),
            ("university", "What is the university or college name?", False),
            ("location", "What location should I use for this education entry?", True),
            ("dates", "What dates should I show for this education entry?", True),
        ],
    },
    "certifications": {
        "label": "certification",
        "item_label": "certification",
        "add_action": "Add Certification",
        "skip_action": "Skip Certifications",
        "next_action": "Continue",
        "fields": [
            ("name", "What is the certification name?", False),
            ("issuer", "Who issued this certification?", True),
            ("dates", "What dates or validity should I show for this certification?", True),
        ],
    },
    "custom_sections": {
        "label": "another section",
        "item_label": "custom section",
        "add_action": "Add Custom Section",
        "skip_action": "Skip Extra Sections",
        "next_action": "Continue",
        "fields": [
            ("title", "What is the section title? For example: Achievements, Languages, Volunteering.", False),
            ("content", "What content should I add in this section?", False),
        ],
    },
}

_AFFIRMATIVE = {
    "yes", "y", "ok", "okay", "looks good", "that's correct", "thats correct",
    "correct", "right", "continue",
}
_UPLOAD_CHOICES = {
    "upload",
    "upload old resume",
    "old resume",
    "i have old resume",
    "use old resume",
}
_SKIP_CHOICES = {"skip", "no old resume", "start from scratch", "scratch"}

_MANUAL_PROFILE_LINKS = {
    "linkedin": ("LinkedIn", "linkedin.com/"),
    "github": ("GitHub", "github.com/"),
}

_AI_PROFILE_FIELDS = {"summary"}
_AI_SECTION_FIELDS = {"description", "content"}
_WRITE_WITH_AI = "write with ai"
_APPROVE_AI = "approve & continue"
_RESTORE_ORIGINAL = "restore original"

_ROLE_SKILLS: dict[str, list[str]] = {
    "data analyst": ["SQL", "Excel", "Power BI", "Tableau", "Python", "Pandas", "Statistics"],
    "data scientist": ["Python", "Machine Learning", "Pandas", "NumPy", "Scikit-learn", "SQL", "Statistics"],
    "frontend developer": ["HTML", "CSS", "JavaScript", "React", "Tailwind CSS", "REST APIs", "Git"],
    "backend developer": ["Python", "FastAPI", "REST APIs", "SQL", "Docker", "Git", "PostgreSQL"],
    "full stack developer": ["HTML", "CSS", "JavaScript", "React", "Python", "FastAPI", "SQL"],
    "ai engineer": ["Python", "LLMs", "RAG", "Prompt Engineering", "LangChain", "Vector Databases", "Azure OpenAI"],
    "data engineer": ["Python", "SQL", "ETL", "Spark", "Airflow", "Data Warehousing", "Azure"],
}


@dataclass(slots=True)
class ResumeAgentSession:
    session_id: str
    user_id: int
    stage: ResumeAgentStage
    draft_resume: ParsedResumeData = field(default_factory=ParsedResumeData)
    field_index: int = 0
    suggested_skills: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    section_index: int = 0
    section_item_index: int = 0
    section_field_index: int = 0
    pending_new_item: bool = False
    pending_linkedin_skip: bool = False
    rewrite_original: str = ""
    rewrite_suggestion: str = ""
    rewrite_target: str = ""
    awaiting_ai_brief: bool = False


class ResumeAgentService:
    def __init__(self, rewriter: ResumeFieldRewriter | None = None) -> None:
        self._sessions: dict[str, ResumeAgentSession] = {}
        self._lock = Lock()
        self._rewriter = rewriter

    def start_session(self, user_id: int) -> ResumeAgentStartResponse:
        session = ResumeAgentSession(session_id=uuid4().hex, user_id=user_id, stage="awaiting_choice")
        with self._lock:
            self._sessions[session.session_id] = session
        return ResumeAgentStartResponse(
            session_id=session.session_id,
            stage=session.stage,
            assistant_message=(
                "Hi, welcome to Resume Builder. I will help you build your resume step by step. "
                "If you already have an old resume, upload it and I will parse and verify the details with you."
            ),
            quick_actions=["Upload Old Resume", "Skip"],
            draft_resume=session.draft_resume,
        )

    def get_state(self, session_id: str, user_id: int) -> ResumeAgentStateResponse:
        session = self._get_session(session_id, user_id)
        return ResumeAgentStateResponse(
            session_id=session.session_id,
            stage=session.stage,
            draft_resume=session.draft_resume,
            focus_field=self._current_field_name(session),
            suggested_skills=session.suggested_skills,
            completed=session.stage == "completed",
        )

    def edit_profile_field(
        self,
        session_id: str,
        user_id: int,
        field_name: str,
        value: str,
    ) -> ResumeAgentStateResponse:
        session = self._get_session(session_id, user_id)
        editable_fields = {item[0] for item in _FIELD_SEQUENCE}
        if field_name not in editable_fields:
            raise HTTPException(status_code=400, detail="This resume answer cannot be edited here.")

        cleaned = " ".join(value.split()).strip()
        if field_name == "skills":
            session.draft_resume.skills = _parse_skills(cleaned)
            session.draft_resume.skill_groups = []
        else:
            setattr(session.draft_resume, field_name, cleaned)
        if field_name == "title":
            session.suggested_skills = self._build_skill_suggestions(session.draft_resume)
        return self.get_state(session_id, user_id)

    def handle_message(self, session_id: str, user_id: int, message: str) -> ResumeAgentMessageResponse:
        session = self._get_session(session_id, user_id)
        cleaned = " ".join(message.split()).strip()
        lowered = cleaned.casefold()

        if session.awaiting_ai_brief:
            return self._handle_ai_brief(session, cleaned, lowered)

        if session.rewrite_target:
            return self._handle_pending_rewrite(session, cleaned, lowered)

        if session.pending_linkedin_skip:
            return self._handle_linkedin_skip_confirmation(session, cleaned, lowered)

        if lowered == _WRITE_WITH_AI:
            return self._propose_ai_rewrite(session)

        if session.stage == "awaiting_choice":
            if lowered in _UPLOAD_CHOICES:
                session.stage = "awaiting_upload"
                return self._response(
                    session,
                    "Please upload your old resume. If you do not have one, press Skip and I will collect the details one by one.",
                    quick_actions=["Skip"],
                )
            if lowered in _SKIP_CHOICES or lowered in _AFFIRMATIVE:
                session.stage = "collecting"
                session.field_index = 0
                return self._prompt_for_current_field(session)
            return self._response(
                session,
                "Please choose one option so I can continue.",
                quick_actions=["Upload Old Resume", "Skip"],
            )

        if session.stage == "awaiting_upload":
            if lowered in _SKIP_CHOICES or lowered in _AFFIRMATIVE:
                session.stage = "collecting"
                session.field_index = 0
                return self._prompt_for_current_field(session)
            return self._response(
                session,
                "Upload your old resume to continue, or press Skip if you want to enter the details manually.",
                quick_actions=["Skip"],
            )

        if session.stage in {"collecting", "verifying"}:
            if session.field_index < len(_FIELD_SEQUENCE):
                return self._handle_field_input(session, cleaned, lowered)
            return self._handle_section_input(session, cleaned, lowered)

        return self._response(
            session,
            "Your resume details are ready. You can review the form and generate the resume now.",
            quick_actions=["Review Form"],
        )

    def apply_uploaded_resume(
        self,
        session_id: str,
        user_id: int,
        parsed_resume: ParsedResumeData,
        warnings: list[str] | None = None,
    ) -> ResumeAgentUploadResponse:
        session = self._get_session(session_id, user_id)
        # Contact lines are often merged together by PDF/DOCX extraction. Never
        # trust an automatically extracted profile URL; collect it from the user.
        parsed_resume.linkedin = ""
        parsed_resume.github = ""
        session.draft_resume = parsed_resume
        session.warnings = list(warnings or [])
        session.stage = "verifying"
        session.field_index = 0
        session.suggested_skills = self._build_skill_suggestions(parsed_resume)

        prompt = self._prompt_for_current_field(session)
        return ResumeAgentUploadResponse(
            session_id=prompt.session_id,
            stage=prompt.stage,
            assistant_message=(
                "I parsed your old resume and filled the form. "
                "I will confirm the details I found, and for anything I could not detect clearly I will ask you to provide it. "
                f"{prompt.assistant_message}"
            ),
            quick_actions=prompt.quick_actions,
            focus_field=prompt.focus_field,
            draft_resume=prompt.draft_resume,
            suggested_skills=prompt.suggested_skills,
            completed=prompt.completed,
            warnings=session.warnings,
        )

    def _handle_field_input(self, session: ResumeAgentSession, cleaned: str, lowered: str) -> ResumeAgentMessageResponse:
        field_name, _, is_optional = _FIELD_SEQUENCE[session.field_index]
        current_value = getattr(session.draft_resume, field_name)
        was_collecting = session.stage == "collecting"

        if field_name in _MANUAL_PROFILE_LINKS:
            if lowered == "skip":
                if field_name == "linkedin":
                    session.pending_linkedin_skip = True
                    session.stage = "verifying"
                    return self._response(
                        session,
                        "LinkedIn is important because it helps recruiters verify your professional profile and experience. "
                        "If you do not have an account, please create one and provide the profile URL. Are you sure you want to skip LinkedIn?",
                        quick_actions=["Provide LinkedIn URL", "Yes, Skip LinkedIn"],
                        focus_field="linkedin",
                    )
                setattr(session.draft_resume, field_name, "")
            else:
                # Profile links are optional. Keep the user's answer and move on;
                # the editable review form remains the place to correct a typo.
                setattr(session.draft_resume, field_name, cleaned)
        elif field_name == "skills":
            if lowered == "add suggested skills":
                merged = _dedupe_list([*current_value, *session.suggested_skills]) if isinstance(current_value, list) else list(session.suggested_skills)
                session.draft_resume.skills = merged
                session.draft_resume.skill_groups = []
            elif lowered in _AFFIRMATIVE and current_value:
                pass
            elif lowered == "skip":
                session.draft_resume.skills = []
                session.draft_resume.skill_groups = []
            else:
                session.draft_resume.skills = _parse_skills(cleaned)
                session.draft_resume.skill_groups = []
        else:
            if lowered in _AFFIRMATIVE and str(current_value).strip():
                pass
            elif lowered == "skip":
                setattr(session.draft_resume, field_name, "")
            else:
                setattr(session.draft_resume, field_name, cleaned)
                if field_name == "title":
                    session.suggested_skills = self._build_skill_suggestions(session.draft_resume)

        if field_name in _AI_PROFILE_FIELDS and was_collecting and lowered != "skip":
            session.stage = "verifying"
            return self._prompt_for_current_field(session)

        session.field_index += 1
        if session.field_index >= len(_FIELD_SEQUENCE):
            session.section_index = 0
            session.section_item_index = 0
            session.section_field_index = 0
            session.pending_new_item = False
            return self._prompt_for_section(session)

        session.stage = "verifying" if self._current_field_has_value(session) else "collecting"
        return self._prompt_for_current_field(session)

    def _prompt_for_current_field(self, session: ResumeAgentSession) -> ResumeAgentMessageResponse:
        field_name, question, is_optional = _FIELD_SEQUENCE[session.field_index]
        current_value = getattr(session.draft_resume, field_name)

        if field_name in _MANUAL_PROFILE_LINKS:
            setattr(session.draft_resume, field_name, "")
            session.stage = "collecting"
            return self._response(
                session,
                question,
                quick_actions=["Skip"],
                focus_field=field_name,
            )

        if field_name == "skills":
            return self._prompt_for_skills(session, question, is_optional)

        if str(current_value).strip():
            session.stage = "verifying"
            message = f"I found this {field_name.replace('_', ' ')}: {current_value}. Is this correct? You can type the corrected value if needed."
            quick_actions = ["That's Correct", "Edit", "Skip"]
            if field_name in _AI_PROFILE_FIELDS:
                quick_actions.insert(0, "Write with AI")
        else:
            session.stage = "collecting"
            message = question
            quick_actions = ["Skip"]
            if field_name in _AI_PROFILE_FIELDS:
                quick_actions.insert(0, "Write with AI")

        return self._response(session, message, quick_actions=quick_actions, focus_field=field_name)

    def _prompt_for_skills(self, session: ResumeAgentSession, question: str, is_optional: bool) -> ResumeAgentMessageResponse:
        current_skills = _dedupe_list(session.draft_resume.skills)
        suggestions = self._build_skill_suggestions(session.draft_resume)
        session.suggested_skills = suggestions

        quick_actions: list[str] = []
        if current_skills:
            session.stage = "verifying"
            message = f"I found these skills: {', '.join(current_skills)}."
            if suggestions:
                message += f" I also recommend: {', '.join(suggestions)}."
                quick_actions.append("Add Suggested Skills")
            message += " Reply with That's Correct, Add Suggested Skills, choose Edit, or type a new comma-separated skills list."
            quick_actions.append("That's Correct")
            quick_actions.append("Edit")
            quick_actions.append("Skip")
        else:
            session.stage = "collecting"
            message = question
            if suggestions:
                message += f" Based on your profile, I recommend: {', '.join(suggestions)}."
                quick_actions.append("Add Suggested Skills")
            quick_actions.append("Skip")

        return self._response(session, message, quick_actions=quick_actions, focus_field="skills")

    def _response(
        self,
        session: ResumeAgentSession,
        assistant_message: str,
        quick_actions: list[str] | None = None,
        focus_field: str | None = None,
    ) -> ResumeAgentMessageResponse:
        return ResumeAgentMessageResponse(
            session_id=session.session_id,
            stage=session.stage,
            assistant_message=assistant_message,
            quick_actions=self._normalize_quick_actions(session, quick_actions or []),
            focus_field=focus_field or self._current_field_name(session),
            draft_resume=session.draft_resume,
            suggested_skills=session.suggested_skills,
            completed=session.stage == "completed",
            warnings=session.warnings,
        )

    def _handle_section_input(self, session: ResumeAgentSession, cleaned: str, lowered: str) -> ResumeAgentMessageResponse:
        section_name = _SECTION_SEQUENCE[session.section_index]
        section_config = _SECTION_CONFIG[section_name]
        items = getattr(session.draft_resume, section_name)
        add_action = section_config["add_action"].casefold()
        skip_action = section_config["skip_action"].casefold()
        next_action = section_config["next_action"].casefold()

        if session.pending_new_item:
            if lowered in {add_action, "add", "yes", "y", "okay", "ok"}:
                items.append(self._create_empty_item(section_name))
                session.pending_new_item = False
                session.section_item_index = len(items) - 1
                session.section_field_index = 0
                session.stage = "collecting"
                return self._prompt_for_section_field(session)
            if lowered in {skip_action, next_action, "skip", "continue", "done", "finish", "no"}:
                session.pending_new_item = False
                return self._move_to_next_section(session)
            return self._response(
                session,
                f"Choose whether you want to add a {section_config['label']} section now.",
                quick_actions=[section_config["add_action"], section_config["skip_action"]],
                focus_field=section_name,
            )

        field_name, _, is_optional = section_config["fields"][session.section_field_index]
        item = items[session.section_item_index]
        current_value = getattr(item, field_name)
        was_collecting = session.stage == "collecting"

        if field_name == "technologies":
            if lowered in _AFFIRMATIVE and current_value:
                pass
            elif lowered == "skip":
                setattr(item, field_name, [])
            else:
                setattr(item, field_name, _parse_skills(cleaned))
        else:
            if lowered in _AFFIRMATIVE and str(current_value).strip():
                pass
            elif lowered == "skip":
                setattr(item, field_name, "")
            else:
                setattr(item, field_name, cleaned)

        if field_name in _AI_SECTION_FIELDS and was_collecting and lowered != "skip":
            session.stage = "verifying"
            return self._prompt_for_section_field(session)

        session.section_field_index += 1
        if session.section_field_index >= len(section_config["fields"]):
            session.section_item_index += 1
            session.section_field_index = 0
            if session.section_item_index < len(items):
                return self._prompt_for_section_field(session)

            session.pending_new_item = True
            session.section_item_index = max(len(items) - 1, 0)
            session.stage = "collecting"
            return self._response(
                session,
                f"Do you want to add another {section_config['label']}?",
                quick_actions=[section_config["add_action"], section_config["next_action"]],
                focus_field=section_name,
            )

        session.stage = "verifying" if self._current_section_field_has_value(session) else "collecting"
        return self._prompt_for_section_field(session)

    def _prompt_for_section(self, session: ResumeAgentSession) -> ResumeAgentMessageResponse:
        if session.section_index >= len(_SECTION_SEQUENCE):
            session.stage = "completed"
            session.suggested_skills = self._build_skill_suggestions(session.draft_resume)
            return self._response(
                session,
                "I have organized the details into the right resume sections. If you want to add anything else, tell me now or click Review Form to see the full draft.",
                quick_actions=["Review Form"],
            )

        section_name = _SECTION_SEQUENCE[session.section_index]
        section_config = _SECTION_CONFIG[section_name]
        items = getattr(session.draft_resume, section_name)

        if items:
            session.pending_new_item = False
            session.section_item_index = 0
            session.section_field_index = 0
            return self._prompt_for_section_field(session)

        session.pending_new_item = True
        session.stage = "collecting"
        return self._response(
            session,
            f"Do you want to add {section_config['label']} details now?",
            quick_actions=[section_config["add_action"], section_config["skip_action"]],
            focus_field=section_name,
        )

    def _prompt_for_section_field(self, session: ResumeAgentSession) -> ResumeAgentMessageResponse:
        section_name = _SECTION_SEQUENCE[session.section_index]
        section_config = _SECTION_CONFIG[section_name]
        items = getattr(session.draft_resume, section_name)
        item = items[session.section_item_index]
        field_name, question, is_optional = section_config["fields"][session.section_field_index]
        current_value = getattr(item, field_name)
        item_number = session.section_item_index + 1

        if field_name == "technologies" and current_value:
            rendered_value = ", ".join(current_value)
        else:
            rendered_value = current_value

        if (isinstance(rendered_value, list) and rendered_value) or (not isinstance(rendered_value, list) and str(rendered_value).strip()):
            session.stage = "verifying"
            message = (
                f"For {section_config['item_label']} {item_number}, I found this {field_name.replace('_', ' ')}: "
                f"{rendered_value}. Is this correct? You can type the corrected value if needed."
            )
            quick_actions = ["That's Correct", "Edit", "Skip"]
            if field_name in _AI_SECTION_FIELDS:
                quick_actions.insert(0, "Write with AI")
        else:
            session.stage = "collecting"
            message = question
            quick_actions = ["Skip"]

        return self._response(session, message, quick_actions=quick_actions, focus_field=section_name)

    def _move_to_next_section(self, session: ResumeAgentSession) -> ResumeAgentMessageResponse:
        session.section_index += 1
        session.section_item_index = 0
        session.section_field_index = 0
        session.pending_new_item = False
        return self._prompt_for_section(session)

    def _current_section_field_has_value(self, session: ResumeAgentSession) -> bool:
        if session.section_index >= len(_SECTION_SEQUENCE):
            return False
        section_name = _SECTION_SEQUENCE[session.section_index]
        section_config = _SECTION_CONFIG[section_name]
        items = getattr(session.draft_resume, section_name)
        if not items:
            return False
        item = items[session.section_item_index]
        field_name = section_config["fields"][session.section_field_index][0]
        value = getattr(item, field_name)
        if isinstance(value, list):
            return bool(value)
        return bool(str(value).strip())

    def _current_field_has_value(self, session: ResumeAgentSession) -> bool:
        field_name = self._current_field_name(session)
        if field_name is None:
            return False
        value = getattr(session.draft_resume, field_name)
        if isinstance(value, list):
            return bool(value)
        return bool(str(value).strip())

    def _current_field_name(self, session: ResumeAgentSession) -> str | None:
        if session.field_index >= len(_FIELD_SEQUENCE):
            if session.section_index < len(_SECTION_SEQUENCE):
                return _SECTION_SEQUENCE[session.section_index]
            return None
        return _FIELD_SEQUENCE[session.field_index][0]

    def _handle_linkedin_skip_confirmation(
        self,
        session: ResumeAgentSession,
        cleaned: str,
        lowered: str,
    ) -> ResumeAgentMessageResponse:
        if lowered in {"provide linkedin url", "provide url", "go back", "no"}:
            session.pending_linkedin_skip = False
            session.stage = "collecting"
            return self._prompt_for_current_field(session)

        if lowered in {"yes, skip linkedin", "yes skip linkedin", "yes, skip", "confirm skip"}:
            session.pending_linkedin_skip = False
            session.draft_resume.linkedin = ""
            session.field_index += 1
            session.stage = "collecting"
            return self._prompt_for_current_field(session)

        if "linkedin" in lowered and "." in lowered:
            session.pending_linkedin_skip = False
            session.stage = "collecting"
            return self._handle_field_input(session, cleaned, lowered)

        return self._response(
            session,
            "Please provide your LinkedIn profile URL, or confirm that you want to continue without it.",
            quick_actions=["Provide LinkedIn URL", "Yes, Skip LinkedIn"],
            focus_field="linkedin",
        )

    def _propose_ai_rewrite(self, session: ResumeAgentSession) -> ResumeAgentMessageResponse:
        target = ""
        field_label = ""
        original = ""

        if session.field_index < len(_FIELD_SEQUENCE):
            field_name = _FIELD_SEQUENCE[session.field_index][0]
            if field_name in _AI_PROFILE_FIELDS:
                target = f"profile:{field_name}"
                field_label = field_name.replace("_", " ")
                original = str(getattr(session.draft_resume, field_name) or "").strip()
        elif session.section_index < len(_SECTION_SEQUENCE):
            section_name = _SECTION_SEQUENCE[session.section_index]
            section_config = _SECTION_CONFIG[section_name]
            items = getattr(session.draft_resume, section_name)
            if items and session.section_item_index < len(items):
                field_name = section_config["fields"][session.section_field_index][0]
                if field_name in _AI_SECTION_FIELDS:
                    target = f"section:{section_name}:{field_name}"
                    field_label = f"{section_config['item_label']} {field_name.replace('_', ' ')}"
                    original = str(getattr(items[session.section_item_index], field_name) or "").strip()

        if target == "profile:summary" and not original:
            session.awaiting_ai_brief = True
            session.stage = "collecting"
            return self._response(
                session,
                "Briefly tell me about yourself—your target role, experience, strongest skills, and the type of work or projects you have done. "
                "A few simple sentences are enough; AI will turn them into a professional resume summary.",
                quick_actions=["Cancel AI Writing", "Skip"],
                focus_field="summary",
            )

        if not target or not original:
            return self._response(
                session,
                "Enter some content first, then choose Write with AI and I will improve it for review.",
                quick_actions=["Edit", "Skip"],
            )

        context = self._rewrite_context(session.draft_resume)
        try:
            rewriter = self._rewriter or ResumeFieldRewriter()
            suggestion = rewriter.rewrite(field_label, original, context)
        except Exception:
            return self._response(
                session,
                "I could not generate an AI rewrite right now. Your original text is unchanged; you can retry or continue with it.",
                quick_actions=["Write with AI", "That's Correct", "Edit"],
            )

        session.rewrite_original = original
        session.rewrite_suggestion = suggestion
        session.rewrite_target = target
        session.stage = "verifying"
        return self._response(
            session,
            f"AI rewrite suggestion:\n\n{suggestion}\n\nYour original text is preserved until you approve this version.",
            quick_actions=["Approve & Continue", "Restore Original"],
        )

    def _handle_ai_brief(
        self,
        session: ResumeAgentSession,
        cleaned: str,
        lowered: str,
    ) -> ResumeAgentMessageResponse:
        if lowered == "cancel ai writing":
            session.awaiting_ai_brief = False
            session.stage = "collecting"
            return self._prompt_for_current_field(session)

        if lowered == "skip":
            session.awaiting_ai_brief = False
            session.stage = "collecting"
            return self._handle_field_input(session, "", "skip")

        context = self._rewrite_context(session.draft_resume)
        try:
            rewriter = self._rewriter or ResumeFieldRewriter()
            suggestion = rewriter.rewrite("professional summary", cleaned, context)
        except Exception:
            session.awaiting_ai_brief = False
            session.stage = "collecting"
            return self._response(
                session,
                "I could not generate the summary right now. Nothing was saved; you can retry Write with AI or enter the summary yourself.",
                quick_actions=["Write with AI", "Skip"],
                focus_field="summary",
            )

        session.awaiting_ai_brief = False
        session.rewrite_original = ""
        session.rewrite_suggestion = suggestion
        session.rewrite_target = "profile:summary"
        session.stage = "verifying"
        return self._response(
            session,
            f"AI-written summary suggestion:\n\n{suggestion}\n\nApprove this summary to use it, or restore the empty original and enter your own.",
            quick_actions=["Approve & Continue", "Restore Original"],
            focus_field="summary",
        )

    def _handle_pending_rewrite(
        self,
        session: ResumeAgentSession,
        cleaned: str,
        lowered: str,
    ) -> ResumeAgentMessageResponse:
        if lowered == _APPROVE_AI:
            suggestion = session.rewrite_suggestion
            target = session.rewrite_target
            self._clear_pending_rewrite(session)
            if target.startswith("profile:"):
                return self._handle_field_input(session, suggestion, suggestion.casefold())
            return self._handle_section_input(session, suggestion, suggestion.casefold())

        if lowered == _RESTORE_ORIGINAL:
            target = session.rewrite_target
            self._clear_pending_rewrite(session)
            session.stage = "verifying"
            if target.startswith("profile:"):
                return self._prompt_for_current_field(session)
            return self._prompt_for_section_field(session)

        return self._response(
            session,
            "Please approve the AI rewrite to use it, or restore your original text.",
            quick_actions=["Approve & Continue", "Restore Original"],
        )

    @staticmethod
    def _clear_pending_rewrite(session: ResumeAgentSession) -> None:
        session.rewrite_original = ""
        session.rewrite_suggestion = ""
        session.rewrite_target = ""

    @staticmethod
    def _rewrite_context(draft_resume: ParsedResumeData) -> str:
        return "\n".join(
            item
            for item in [
                f"Professional title: {draft_resume.title}" if draft_resume.title else "",
                f"Skills: {', '.join(draft_resume.skills)}" if draft_resume.skills else "",
                f"Experience roles: {', '.join(entry.role for entry in draft_resume.experience if entry.role)}",
                f"Projects: {', '.join(entry.name for entry in draft_resume.projects if entry.name)}",
            ]
            if item and not item.endswith(": ")
        )

    def _build_skill_suggestions(self, draft_resume: ParsedResumeData) -> list[str]:
        role_text = " ".join(
            filter(
                None,
                [
                    draft_resume.title,
                    " ".join(item.role for item in draft_resume.experience),
                    " ".join(item.name for item in draft_resume.projects),
                ],
            )
        ).casefold()
        for role_key, role_skills in _ROLE_SKILLS.items():
            if role_key in role_text:
                return [skill for skill in role_skills if skill.casefold() not in {item.casefold() for item in draft_resume.skills}]
        return []

    def _get_session(self, session_id: str, user_id: int) -> ResumeAgentSession:
        with self._lock:
            session = self._sessions.get(session_id)
        if session is None or session.user_id != user_id:
            raise HTTPException(status_code=404, detail="Resume agent session not found.")
        return session

    def _normalize_quick_actions(self, session: ResumeAgentSession, quick_actions: list[str]) -> list[str]:
        cleaned: list[str] = []
        seen: set[str] = set()
        for action in quick_actions:
            item = str(action).strip()
            if not item:
                continue
            key = item.casefold()
            if key in seen:
                continue
            seen.add(key)
            cleaned.append(item)

        if (
            session.stage in {"collecting", "verifying"}
            and not session.pending_linkedin_skip
            and not session.awaiting_ai_brief
            and not session.rewrite_target
            and "skip" not in seen
            and "review form" not in seen
        ):
            cleaned.append("Skip")
        return cleaned

    def _create_empty_item(self, section_name: str):
        if section_name == "experience":
            return ExperienceItem.model_construct(company="", role="", location="", dates="", description="")
        if section_name == "projects":
            return ProjectItem.model_construct(name="", technologies=[], dates="", description="")
        if section_name == "education":
            return EducationItem.model_construct(degree="", university="", location="", dates="")
        if section_name == "custom_sections":
            return CustomSectionItem.model_construct(id=f"custom-{uuid4().hex[:8]}", title="", content="")
        return CertificationItem.model_construct(name="", issuer="", dates="")


def _parse_skills(raw_value: str) -> list[str]:
    parts = [part.strip() for part in raw_value.replace("\n", ",").split(",")]
    return _dedupe_list([part for part in parts if part])


def _dedupe_list(values: list[str]) -> list[str]:
    seen: set[str] = set()
    cleaned: list[str] = []
    for value in values:
        item = str(value).strip()
        if not item:
            continue
        key = item.casefold()
        if key in seen:
            continue
        seen.add(key)
        cleaned.append(item)
    return cleaned
