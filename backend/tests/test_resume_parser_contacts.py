from backend.app.models.resume import ParsedResumeData
from backend.app.services.resume_parser import (
    _recover_text_contacts,
    _repair_pdf_email_candidates,
)


def test_pdf_icon_prefix_is_removed_from_email_candidate() -> None:
    text = "/envelope pepavansairoyal4@gmail.com | LinkedIn"

    repaired = _repair_pdf_email_candidates(
        text,
        ["pavansairoyal4@gmail.com"],
    )

    assert "pavansairoyal4@gmail.com" in repaired
    assert "pepavansairoyal4@gmail.com" not in repaired


def test_deterministic_text_email_overrides_ai_transcription() -> None:
    parsed = ParsedResumeData(email="pepavansairoyal4@gmail.com")

    recovered = _recover_text_contacts(
        parsed,
        "Beedupalli Pavan Sai Royal | pavansairoyal4@gmail.com",
    )

    assert recovered.email == "pavansairoyal4@gmail.com"


def test_legitimate_email_prefix_is_not_shortened_without_exact_fragment() -> None:
    text = "contact: supportpavansairoyal4@gmail.com"

    repaired = _repair_pdf_email_candidates(
        text,
        ["different@example.com"],
    )

    assert repaired == text
