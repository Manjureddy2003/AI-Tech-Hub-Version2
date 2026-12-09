from types import SimpleNamespace

from backend.app.core.config import Settings


def test_realtime_model_is_not_used_for_text_generation() -> None:
    settings = SimpleNamespace(
        openai_model="gpt-realtime",
        resume_ai_model="gpt-4.1-mini",
        openai_base_url="https://realtime.example/openai/v1/",
        openai_api_key="realtime-key",
        resume_ai_base_url="https://text.example/openai/v1/",
        resume_ai_api_key="text-key",
    )

    assert Settings.text_ai_model.fget(settings) == "gpt-4.1-mini"
    assert Settings.text_ai_base_url.fget(settings) == "https://text.example/openai/v1/"
    assert Settings.text_ai_api_key.fget(settings) == "text-key"


def test_existing_text_model_remains_selected() -> None:
    settings = SimpleNamespace(
        openai_model="gpt-4.1-mini",
        resume_ai_model="gpt-4.1-mini",
        openai_base_url="https://text.example/openai/v1/",
        openai_api_key="text-key",
        resume_ai_base_url=None,
        resume_ai_api_key=None,
    )

    assert Settings.text_ai_model.fget(settings) == "gpt-4.1-mini"
