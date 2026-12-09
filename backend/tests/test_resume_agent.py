from __future__ import annotations

import unittest

from backend.app.models.resume import ParsedResumeData
from backend.app.services.resume_agent import ResumeAgentService


class ResumeAgentSkipCopyTests(unittest.TestCase):
    def test_skip_uses_direct_questions_without_detection_warning(self) -> None:
        service = ResumeAgentService()
        started = service.start_session(user_id=7)

        response = service.handle_message(started.session_id, 7, "Skip")
        self.assertEqual(response.assistant_message, "What is your full name?")
        self.assertNotIn("could not detect", response.assistant_message.casefold())

        response = service.handle_message(started.session_id, 7, "Asha Rao")
        self.assertEqual(response.assistant_message, "What email address should I use on your resume?")
        self.assertNotIn("could not detect", response.assistant_message.casefold())

    def test_all_skipped_missing_prompts_keep_the_existing_flow(self) -> None:
        service = ResumeAgentService()
        started = service.start_session(user_id=8)
        response = service.handle_message(started.session_id, 8, "Skip")

        for _ in range(9):
            self.assertNotIn("could not detect", response.assistant_message.casefold())
            response = service.handle_message(started.session_id, 8, "Skip")
            if response.quick_actions == ["Provide LinkedIn URL", "Yes, Skip LinkedIn"]:
                response = service.handle_message(started.session_id, 8, "Yes, Skip LinkedIn")

        self.assertEqual(response.focus_field, "experience")
        self.assertIn("Add Experience", response.quick_actions)
        self.assertIn("Skip Experience", response.quick_actions)
        self.assertNotIn("could not detect", response.assistant_message.casefold())

    def test_previous_profile_answer_can_be_edited_without_advancing_flow(self) -> None:
        service = ResumeAgentService()
        started = service.start_session(user_id=9)
        service.handle_message(started.session_id, 9, "Skip")
        service.handle_message(started.session_id, 9, "Wrong Name")
        before = service.get_state(started.session_id, 9)

        edited = service.edit_profile_field(started.session_id, 9, "name", "Correct Name")

        self.assertEqual(edited.draft_resume.name, "Correct Name")
        self.assertEqual(edited.focus_field, before.focus_field)
        self.assertEqual(edited.stage, before.stage)

    def test_uploaded_value_uses_correct_and_edit_actions(self) -> None:
        service = ResumeAgentService()
        started = service.start_session(user_id=10)

        response = service.apply_uploaded_resume(
            started.session_id,
            10,
            ParsedResumeData(name="Asha Rao", email="asha@example.com"),
        )

        self.assertEqual(response.quick_actions, ["That's Correct", "Edit", "Skip"])
        self.assertNotIn("Looks Good", response.quick_actions)

        next_response = service.handle_message(started.session_id, 10, "That's Correct")
        self.assertEqual(next_response.focus_field, "email")
        self.assertIn("asha@example.com", next_response.assistant_message)

    def test_linkedin_answer_is_collected_once_and_advances_to_github(self) -> None:
        service = ResumeAgentService()
        started = service.start_session(user_id=11)
        response = service.handle_message(started.session_id, 11, "Skip")

        for answer in ["Asha Rao", "asha@example.com", "9876543210", "Bengaluru"]:
            response = service.handle_message(started.session_id, 11, answer)

        self.assertEqual(response.focus_field, "linkedin")
        response = service.handle_message(started.session_id, 11, "www.linkedin.in")

        self.assertEqual(response.draft_resume.linkedin, "www.linkedin.in")
        self.assertEqual(response.focus_field, "github")
        self.assertNotIn("linkedin", response.assistant_message.casefold())

    def test_linkedin_skip_requires_explicit_confirmation(self) -> None:
        service = ResumeAgentService()
        started = service.start_session(user_id=12)
        service.handle_message(started.session_id, 12, "Skip")
        for answer in ["Asha Rao", "asha@example.com", "9876543210", "Bengaluru"]:
            response = service.handle_message(started.session_id, 12, answer)

        response = service.handle_message(started.session_id, 12, "Skip")
        self.assertIn("create one", response.assistant_message.casefold())
        self.assertEqual(response.quick_actions, ["Provide LinkedIn URL", "Yes, Skip LinkedIn"])
        self.assertEqual(response.focus_field, "linkedin")

        response = service.handle_message(started.session_id, 12, "Yes, Skip LinkedIn")
        self.assertEqual(response.focus_field, "github")

    def test_ai_rewrite_requires_approval_and_can_restore_original(self) -> None:
        class FakeRewriter:
            def rewrite(self, field_label, original, context=""):
                self.last_request = (field_label, original, context)
                return "ATS-focused summary using only the approved facts."

        rewriter = FakeRewriter()
        service = ResumeAgentService(rewriter=rewriter)
        started = service.start_session(user_id=13)
        service.handle_message(started.session_id, 13, "Skip")
        for answer in [
            "Asha Rao",
            "asha@example.com",
            "9876543210",
            "Bengaluru",
            "linkedin.com/in/asha",
            "Skip",
            "Software Engineer",
        ]:
            response = service.handle_message(started.session_id, 13, answer)

        response = service.handle_message(started.session_id, 13, "Original summary")
        self.assertEqual(response.focus_field, "summary")
        self.assertIn("Write with AI", response.quick_actions)

        proposed = service.handle_message(started.session_id, 13, "Write with AI")
        self.assertIn("ATS-focused summary", proposed.assistant_message)
        self.assertEqual(proposed.draft_resume.summary, "Original summary")
        self.assertEqual(proposed.quick_actions, ["Approve & Continue", "Restore Original"])

        restored = service.handle_message(started.session_id, 13, "Restore Original")
        self.assertEqual(restored.draft_resume.summary, "Original summary")
        service.handle_message(started.session_id, 13, "Write with AI")
        approved = service.handle_message(started.session_id, 13, "Approve & Continue")
        self.assertEqual(approved.draft_resume.summary, "ATS-focused summary using only the approved facts.")
        self.assertEqual(approved.focus_field, "skills")

    def test_empty_summary_write_with_ai_collects_brief_before_rewriting(self) -> None:
        class FakeRewriter:
            def rewrite(self, field_label, original, context=""):
                self.last_request = (field_label, original, context)
                return "Software engineer experienced in Python APIs and reliable web applications."

        rewriter = FakeRewriter()
        service = ResumeAgentService(rewriter=rewriter)
        started = service.start_session(user_id=14)
        service.handle_message(started.session_id, 14, "Skip")
        for answer in [
            "Asha Rao",
            "asha@example.com",
            "9876543210",
            "Bengaluru",
            "linkedin.com/in/asha",
            "Skip",
            "Software Engineer",
        ]:
            response = service.handle_message(started.session_id, 14, answer)

        self.assertEqual(response.focus_field, "summary")
        self.assertEqual(response.quick_actions, ["Write with AI", "Skip"])

        brief_prompt = service.handle_message(started.session_id, 14, "Write with AI")
        self.assertIn("Briefly tell me about yourself", brief_prompt.assistant_message)
        self.assertEqual(brief_prompt.draft_resume.summary, "")

        proposal = service.handle_message(
            started.session_id,
            14,
            "I build Python APIs and reliable web applications.",
        )
        self.assertEqual(rewriter.last_request[0], "professional summary")
        self.assertIn("Python APIs", rewriter.last_request[1])
        self.assertEqual(proposal.draft_resume.summary, "")
        self.assertEqual(proposal.quick_actions, ["Approve & Continue", "Restore Original"])

        approved = service.handle_message(started.session_id, 14, "Approve & Continue")
        self.assertEqual(
            approved.draft_resume.summary,
            "Software engineer experienced in Python APIs and reliable web applications.",
        )
        self.assertEqual(approved.focus_field, "skills")


if __name__ == "__main__":
    unittest.main()
