from types import SimpleNamespace

from backend.app.services.roadmap_intent import RoadmapIntentService


def _service() -> RoadmapIntentService:
    settings = SimpleNamespace(text_ai_configured=False)
    return RoadmapIntentService(settings)


def test_forward_is_clarified_instead_of_silently_changed_to_frontend() -> None:
    result = _service().interpret("forward", [])

    assert result.status == "clarify"
    assert "Frontend Developer" in result.options
    assert "Forward Deployed Engineer" in result.options


def test_forward_developer_is_also_treated_as_ambiguous() -> None:
    result = _service().interpret("forward developer", [])

    assert result.status == "clarify"
    assert result.normalized_query == ""


def test_obvious_spelling_error_is_safely_corrected() -> None:
    result = _service().interpret("phyton developer", [])

    assert result.status == "clear"
    assert result.normalized_query == "python developer"


def test_python_engineer_is_clarified_before_roadmap_search() -> None:
    result = _service().interpret("Python engineer", [])

    assert result.status == "clarify"
    assert "Python Developer" in result.options
    assert "AI Engineer using Python" in result.options
    assert result.normalized_query == ""
