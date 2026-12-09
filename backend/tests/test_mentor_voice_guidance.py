from backend.app.api.routes.mentor import _append_memory_context
from backend.app.services.mentor_voice_service import build_mentor_instructions


def test_mentor_instructions_require_specific_adaptive_coaching() -> None:
    instructions = build_mentor_instructions(
        {
            "mentor_mode": "senior_mentor",
            "current_level": "fresher",
            "interest_area": "Python",
            "goal": "general guidance",
        }
    )

    assert "solving one level-appropriate problem regularly" in instructions
    assert "presenting meaningful work on GitHub" in instructions
    assert "only when the user says they are looking for work" in instructions
    assert "Do not force coding problems or GitHub" in instructions
    assert "occasional mentoring conversation" in instructions
    assert "normal day from morning to evening" in instructions
    assert "Instagram, YouTube, gaming, coding, studying" in instructions
    assert "do not call that exploring studies or learning" in instructions
    assert "ask for confirmation instead of inventing a meaning" in instructions
    assert "Do not repeatedly say" in instructions
    assert "one complete mentoring session" in instructions
    assert "answer the question directly and specifically" in instructions
    assert "Never ignore a question" in instructions
    assert "exactly three measurable next actions" in instructions
    assert "do this this week" in instructions
    assert "will focus on that later" in instructions
    assert "adaptive graduate career mentoring session" in instructions
    assert "Keep a mental coverage checklist" in instructions
    assert "examine one strong project" in instructions
    assert "Never supply achievements" in instructions
    assert "exactly three measurable commitments" in instructions
    assert "Use the example flow as a model, never as a source of facts" in instructions


def test_returning_session_memory_requires_progress_and_difficulty_check_in() -> None:
    instructions = _append_memory_context(
        "Base mentor instructions",
        "Previous goal: learn Python. Open task: finish a small API project.",
    )

    assert "Do not assume the user attends frequently" in instructions
    assert "what brought the user to this session today" in instructions
    assert "anything felt difficult" in instructions
    assert "Do not repeat an old plan unchanged" in instructions
