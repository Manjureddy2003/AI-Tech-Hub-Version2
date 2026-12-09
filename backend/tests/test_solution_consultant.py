from __future__ import annotations

import unittest

from backend.app.models.chat import ConsultantMessage
from backend.app.services.chatbot import CareerChatbotService, _add_consultant_pricing_notice
from backend.app.services.solution_consultant_agent import SolutionConsultantAgent


def message(role: str, content: str) -> ConsultantMessage:
    return ConsultantMessage(role=role, content=content)


class SolutionConsultantFallbackTests(unittest.TestCase):
    def setUp(self) -> None:
        self.service = CareerChatbotService.__new__(CareerChatbotService)

    def test_medical_is_accepted_as_an_industry_answer(self) -> None:
        answer = self.service._fallback_solution_consultant([
            message("user", "I need an AI chatbot for appointment booking"),
            message("assistant", "Got it. Which industry or business area is this for?"),
            message("user", "Medical"),
        ])

        self.assertNotIn("Which industry", answer)
        self.assertIn("Who will use", answer)

    def test_it_industry_is_accepted_as_an_industry_answer(self) -> None:
        answer = self.service._fallback_solution_consultant([
            message("user", "I need workflow automation"),
            message("assistant", "Got it. Which industry or business area is this for?"),
            message("user", "IT industry"),
        ])

        self.assertNotIn("Which industry", answer)
        self.assertIn("Who will use", answer)

    def test_direct_answers_advance_the_entire_discovery_flow(self) -> None:
        answer = self.service._fallback_solution_consultant([
            message("user", "I need an appointment chatbot"),
            message("assistant", "Which industry or business area is this for?"),
            message("user", "Medical"),
            message("assistant", "Who will use this solution?"),
            message("user", "Patients and clinic staff"),
            message("assistant", "What scale are you targeting: small, medium, or enterprise?"),
            message("user", "Medium"),
        ])

        self.assertIn("here is the AI solution we can build", answer)
        self.assertIn("Shall we proceed?", answer)

    def test_pricing_response_includes_ai_estimate_notice(self) -> None:
        answer = _add_consultant_pricing_notice(
            "Estimated Pricing:\n"
            "Basic: ₹18,000\n"
            "Standard: ₹28,000\n"
            "Advanced: ₹38,000"
        )

        self.assertIn("AI-generated estimates", answer)
        self.assertIn("confirm the final price", answer)

    def test_non_pricing_response_is_unchanged(self) -> None:
        answer = "Which industry or business area is this for?"

        self.assertEqual(_add_consultant_pricing_notice(answer), answer)

    def test_pricing_notice_is_not_duplicated(self) -> None:
        answer = (
            "Estimated Pricing:\nBasic: ₹18,000\nStandard: ₹28,000\nAdvanced: ₹38,000\n\n"
            "Note: These prices are AI-generated estimates. Our team will confirm the final price."
        )

        result = _add_consultant_pricing_notice(answer)

        self.assertEqual(result.count("AI-generated estimates"), 1)

    def test_backend_replaces_llm_generated_prices(self) -> None:
        answer = (
            "Estimated Pricing:\n"
            "Basic: ₹18,000 - Essential features\n"
            "Standard: ₹28,000 - All features\n"
            "Advanced: ₹38,000 - Custom features"
        )

        result = SolutionConsultantAgent.apply_calculated_pricing(
            answer,
            {"basic": 19000, "standard": 35000, "advanced": 56000},
        )

        self.assertIn("Basic: ₹19,000", result)
        self.assertIn("Standard: ₹35,000", result)
        self.assertIn("Advanced: ₹56,000", result)
        self.assertNotIn("₹38,000", result)

    def test_pricing_context_is_bounded(self) -> None:
        context = SolutionConsultantAgent._normalize_solution_context({
            "num_features": 99,
            "scale": "global",
            "integrations": -4,
            "complexity": "extreme",
        })

        self.assertEqual(context["num_features"], 12)
        self.assertEqual(context["scale"], "medium")
        self.assertEqual(context["integrations"], 0)
        self.assertEqual(context["complexity"], "medium")

    def test_estimator_returns_ordered_rounded_tiers(self) -> None:
        agent = SolutionConsultantAgent.__new__(SolutionConsultantAgent)
        pricing = agent.estimate_pricing({
            "num_features": 4,
            "scale": "large",
            "integrations": 2,
            "complexity": "medium",
            "is_enterprise": False,
        })

        self.assertLess(pricing["basic"], pricing["standard"])
        self.assertLess(pricing["standard"], pricing["advanced"])
        self.assertTrue(all(amount % 1000 == 0 for amount in pricing.values()))


if __name__ == "__main__":
    unittest.main()
