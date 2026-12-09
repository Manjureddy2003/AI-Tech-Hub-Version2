from backend.app.services.chatbot import FallbackChatbotResponder


DOCUMENT_TEXT = """
Primary Key (definition): A primary key uniquely identifies a row in a table.
Foreign Key (definition): A foreign key is a column that links one table to another.
Example: orders.customer_id links to customers.customer_id.
"""


def test_foreign_key_fallback_does_not_return_primary_key_definition() -> None:
    answer, used_ai = FallbackChatbotResponder().answer_preview_question(
        "Data Analyst Foundations.pdf",
        DOCUMENT_TEXT,
        "What is a foreign key?",
    )

    assert used_ai is False
    assert "column in one table that refers to the primary key in another table" in answer
    assert "orders.customer_id" in answer


def test_primary_key_fallback_is_specific_and_accurate() -> None:
    answer, used_ai = FallbackChatbotResponder().answer_preview_question(
        "Data Analyst Foundations.pdf",
        DOCUMENT_TEXT,
        "What is a primary key?",
    )

    assert used_ai is False
    assert "uniquely identifies every row" in answer
