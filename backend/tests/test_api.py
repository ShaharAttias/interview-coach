"""Tests for the REST API and the final report. The agents are mocked.

Run with: python -m unittest -v tests.test_api
"""
import json
import os
import unittest
from threading import Event, Thread
from unittest.mock import patch

from tests.test_interview_orchestrator import (
    ASK_METHOD,
    QUOTE,
    UNCLEAR,
    VAGUE_ANSWER,
)

from fastapi.testclient import TestClient

import main
from api import routes
from agents.coach_agent import CoachAnalysisError
from services.interview_orchestrator import InterviewOrchestrator
from core.llm_client import LLMError
from models import CoachAnalysis, FollowUpAnalysis, FollowUpDecision, InterviewPlan
from tests.test_coach_agent import (
    make_analysis,
    make_follow_up_analysis,
    make_update,
)
from tests.test_interviewer_agent import make_config, make_questions

STRONG = CoachAnalysis(**make_analysis())
VAGUE = CoachAnalysis(**UNCLEAR)
STRONG_FOLLOW_UP = FollowUpAnalysis(**make_follow_up_analysis([
    make_update("q1-gap-1", "partially_resolved", "Fewer results"),
    make_update("q1-method", "resolved", "Fewer results"),
]))
WRONG = CoachAnalysis(**make_analysis(knowledge_gaps=[{
    "topic": "Indexes",
    "explanation": "Not every query gets faster.",
    "certainty": "demonstrated",
    "quote": "Second answer",
}]))


class ApiTestCase(unittest.TestCase):
    def setUp(self):
        self.start_patch(patch.object(routes, "orchestrator", InterviewOrchestrator()))
        self.plan = self.mock_agent("generate_interview_plan")
        self.analyze = self.mock_agent("analyze_answer")
        self.decide = self.mock_agent("decide_follow_up")

        self.plan.side_effect = lambda config: InterviewPlan(
            questions=make_questions(config.number_of_questions)
        )
        self.analyze.return_value = STRONG
        self.decide.return_value = FollowUpDecision(**ASK_METHOD)

        # "with" keeps one event loop for all requests, like a real server.
        self.client = TestClient(main.app)
        self.client.__enter__()
        self.addCleanup(self.client.__exit__, None, None, None)

    def start_patch(self, patcher):
        self.addCleanup(patcher.stop)
        return patcher.start()

    def mock_agent(self, name):
        return self.start_patch(patch(f"services.interview_orchestrator.{name}"))

    def create(self, **changes):
        response = self.client.post(
            "/api/interviews", json=make_config(**changes).model_dump()
        )
        self.assertEqual(response.status_code, 201)
        self.url = f"/api/interviews/{response.json()['session_id']}"
        return response.json()

    def post(self, action, expected=200, **body):
        response = self.client.post(f"{self.url}/{action}", json=body)
        self.assertEqual(response.status_code, expected, response.text)
        return response.json()

    def answer(self, question_id, answer=VAGUE_ANSWER, expected=200):
        return self.post(
            "answer", expected, question_id=question_id, answer=answer
        )

    def skip_from(self, first):
        for number in range(first, 11):
            state = self.post("skip", question_id=number)
        return state

    def get(self, path="", expected=200):
        response = self.client.get(self.url + path)
        self.assertEqual(response.status_code, expected, response.text)
        return response.json()


class InterviewApiTests(ApiTestCase):
    def test_health(self):
        response = self.client.get("/health")
        self.assertEqual((response.status_code, response.json()),
                         (200, {"status": "ok"}))

    def test_create_returns_only_the_first_question(self):
        state = self.create()
        self.assertEqual(state, {
            "session_id": state["session_id"],
            "language": "en",
            "status": "awaiting_answer",
            "is_completed": False,
            "current_question": {
                "id": 1, "text": "Question 1?", "topic": "Python",
                "is_follow_up": False, "parent_question_id": None,
            },
            "completed_questions": 0,
            "total_questions": 10,
            "answered_questions": 0,
            "skipped_questions": 0,
            "follow_ups_asked": 0,
            "recovery_available": False,
        })
        self.assertEqual(self.get(), state)

    def test_answer_follow_up_and_skip(self):
        self.create()
        self.analyze.return_value = VAGUE

        state = self.answer(1)
        self.assertTrue(state["current_question"]["is_follow_up"])
        self.assertEqual(state["current_question"]["parent_question_id"], 1)
        self.assertEqual(
            (state["answered_questions"], state["completed_questions"]), (1, 0)
        )

        state = self.answer(state["current_question"]["id"], "Fewer results")
        self.assertEqual(state["current_question"]["id"], 2)
        self.assertEqual(state["completed_questions"], 1)

        state = self.post("skip", question_id=2)
        self.assertEqual(
            (state["answered_questions"], state["skipped_questions"]), (1, 1)
        )

    def test_invalid_input_is_not_repeated_in_the_response(self):
        config = {**make_config().model_dump(), "resume": "PRIVATE-RESUME",
                  "language": "fr"}
        response = self.client.post("/api/interviews", json=config)
        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.json()["code"], "validation_error")
        self.assertEqual(response.json()["invalid_fields"], ["language"])
        self.assertNotIn("PRIVATE", response.text)

        self.create()
        self.answer(1, "   ", expected=422)
        self.post("answer", 422, answer="No question ID")
        self.assertEqual(self.get()["answered_questions"], 0)

    def test_duplicate_wrong_and_early_actions(self):
        self.create()
        self.answer(1, "First")

        for error in (
            self.answer(1, "Again", expected=409),
            self.answer(7, expected=409),
            self.post("skip", 409, question_id=1),
            self.post("resume", 409),
            self.post("continue", 409),
            self.get("/report", expected=409),
        ):
            self.assertEqual(error["code"], "invalid_state")

        self.assertEqual(self.analyze.call_count, 1)

    def test_unknown_session_and_url(self):
        self.url = "/api/interviews/unknown"
        for error in (
            self.get(expected=404),
            self.get("/report", expected=404),
            self.answer(1, expected=404),
            self.post("skip", 404, question_id=1),
            self.post("resume", 404),
            self.post("continue", 404),
        ):
            self.assertEqual(error["code"], "session_not_found")

        self.assertEqual(self.client.get("/nope").json()["code"], "http_error")

    def test_sessions_are_isolated(self):
        first = self.create()
        first_url = self.url
        second = self.create()
        self.answer(1)

        self.assertNotEqual(first["session_id"], second["session_id"])
        self.assertEqual(self.client.get(first_url).json(), first)

    def test_delete(self):
        self.create()
        response = self.client.delete(self.url)
        self.assertEqual((response.status_code, response.content), (204, b""))
        self.get(expected=404)
        self.assertEqual(self.client.delete(self.url).status_code, 404)
        self.assertEqual(routes.orchestrator._sessions, {})

    def test_slow_model_does_not_block_other_requests(self):
        self.create()
        entered, release = Event(), Event()

        def slow(*args):
            entered.set()
            release.wait(5)
            return STRONG

        self.analyze.side_effect = slow
        thread = Thread(target=self.answer, args=(1,))
        thread.start()

        try:
            self.assertTrue(entered.wait(5))
            self.assertEqual(self.client.get("/health").status_code, 200)
            self.assertFalse(self.get()["recovery_available"])
            self.answer(1, expected=409)
            self.post("continue", 409)
            self.assertFalse(release.is_set())
        finally:
            release.set()
            thread.join()

        self.assertEqual(self.get()["current_question"]["id"], 2)
        self.assertEqual(self.analyze.call_count, 1)

    def test_cors_allows_only_the_frontend(self):
        for origin, allowed in (
            ("http://localhost:5173", "http://localhost:5173"),
            ("http://evil.example", None),
        ):
            response = self.client.get("/health", headers={"Origin": origin})
            self.assertEqual(
                response.headers.get("access-control-allow-origin"), allowed
            )

        with patch.dict(os.environ, {"ALLOWED_ORIGINS": "*"}):
            with self.assertRaises(ValueError):
                main.get_allowed_origins()


class FailureTests(ApiTestCase):
    def fail_answer(self, error=LLMError("PRIVATE"), status=503):
        self.create()
        self.analyze.side_effect = error
        body = self.answer(1, "My saved answer", expected=status)
        self.assertNotIn("PRIVATE", json.dumps(body))
        self.assertTrue(self.get()["recovery_available"])
        return body

    def test_failed_creation_stores_nothing(self):
        self.plan.side_effect = LLMError("down")
        response = self.client.post(
            "/api/interviews", json=make_config().model_dump()
        )
        self.assertEqual(response.status_code, 503)
        self.assertEqual(routes.orchestrator._sessions, {})

    def test_resume_after_failure(self):
        self.assertEqual(self.fail_answer()["code"], "model_unavailable")
        self.post("resume", 503)  # Still failing

        self.analyze.side_effect = None
        state = self.post("resume")

        self.assertEqual(state["current_question"]["id"], 2)
        self.assertEqual(state["answered_questions"], 1)
        self.assertFalse(state["recovery_available"])

    def test_continue_without_analysis_is_shown_in_the_report(self):
        body = self.fail_answer(CoachAnalysisError("PRIVATE"), 502)
        self.assertEqual(body["code"], "model_invalid_response")

        state = self.post("continue")
        self.assertEqual(state["current_question"]["id"], 2)
        self.skip_from(2)

        report = self.get("/report")
        first = report["questions"][0]
        self.assertEqual(
            (first["original"]["status"], first["original"]["answer"]),
            ("not_analyzed", "My saved answer")
        )
        self.assertIsNone(first["suggested_explanation"])
        self.assertEqual(report["statistics"]["answers_not_analyzed"], 1)
        self.assertEqual(
            (report["practice_plan"][-1]["kind"],
             report["practice_plan"][-1]["question_labels"]),
            ("not_analyzed", ["1"])
        )

    def test_continue_after_a_failed_decision_keeps_the_analysis(self):
        self.create()
        self.analyze.return_value = VAGUE
        self.decide.side_effect = LLMError("down")
        self.answer(1, expected=503)

        state = self.post("continue")
        self.assertEqual(state["follow_ups_asked"], 0)
        self.skip_from(2)
        self.assertEqual(
            self.get("/report")["questions"][0]["original"]["status"], "analyzed"
        )

    def test_unexpected_error_hides_and_does_not_log_details(self):
        self.create()
        self.analyze.side_effect = KeyError("PRIVATE")

        with self.assertLogs(level="ERROR") as logs:
            body = self.answer(1, expected=500)

        self.assertEqual(body["code"], "internal_error")
        self.assertNotIn("PRIVATE", json.dumps(body) + "".join(logs.output))


class ReportTests(ApiTestCase):
    def complete(self, **changes):
        """Answer question 1 and its follow-up, then question 2. Skip the rest."""
        self.create(resume="PRIVATE-RESUME", **changes)
        self.analyze.side_effect = [VAGUE, STRONG_FOLLOW_UP, WRONG]
        states = [self.answer(1), self.answer(11, "Fewer results were loaded"),
                  self.answer(2, "Second answer")]
        states.append(self.skip_from(3))
        return states, self.get("/report")

    def test_nothing_internal_is_exposed_before_completion(self):
        states, _ = self.complete()
        active = json.dumps(states[:-1])
        for private in ("INTERNAL", "Internal reason", "PRIVATE-RESUME",
                        "You defined an index", "Question 9?", "resolved"):
            self.assertNotIn(private, active)
        self.assertTrue(states[-1]["is_completed"])

    def test_report_content(self):
        _, report = self.complete()

        self.assertEqual(report["statistics"], {
            "total_questions": 10,
            "answered_questions": 2,
            "skipped_questions": 8,
            "follow_ups_asked": 1,
            "follow_ups_answered": 1,
            "follow_ups_skipped": 0,
            "answers_not_analyzed": 0,
        })

        # Each original question is grouped with its follow-up.
        groups = report["questions"]
        self.assertEqual([g["original"]["label"] for g in groups],
                         [str(number) for number in range(1, 11)])
        self.assertEqual(groups[0]["original"]["answer"], VAGUE_ANSWER)
        self.assertEqual(groups[0]["follow_up"]["label"], "1.1")
        self.assertEqual(groups[0]["follow_up"]["answer"],
                         "Fewer results were loaded")
        self.assertIsNone(groups[1]["follow_up"])
        self.assertEqual(groups[2]["original"]["status"], "skipped")

        # The same strength appears in all three answers, but is listed once.
        self.assertEqual(report["strengths"], [
            {"question_label": "1", "text": "You defined an index correctly."}
        ])
        # The missing method was resolved, so it is not a priority any more.
        self.assertEqual(
            [(c["kind"], c["status"], c["question_label"])
             for c in report["priorities"]],
            [("mistake", "unresolved", "2"),
             ("unclear", "partially_resolved", "1")]
        )
        self.assertEqual(report["more_priorities"], 0)
        self.assertEqual(report["practice_plan"], [
            {"kind": "mistake", "question_labels": ["2"], "text":
             "Review this, then explain it in your own words: Indexes"},
            {"kind": "skipped", "question_labels":
             [str(number) for number in range(3, 11)],
             "text": "Try answering the questions you skipped."},
        ])

    def test_resolved_concern_keeps_its_history(self):
        _, report = self.complete()
        group = report["questions"][0]
        method = group["original"]["concerns"][1]

        self.assertEqual((method["kind"], method["status"]),
                         ("missing_detail", "resolved"))
        self.assertEqual(method["text"], "The approach you used is not stated.")
        self.assertEqual(method["clarification"], {
            "question_label": "1.1",
            "explanation": "INTERNAL-UPDATE",
            "evidence": "Fewer results",
        })
        self.assertEqual(group["follow_up"]["concerns"], [])

    def test_report_has_no_resume_or_internal_decision(self):
        _, report = self.complete()
        self.assertNotIn("PRIVATE-RESUME", json.dumps(report))
        self.assertNotIn("Internal reason", json.dumps(report))

    def test_hebrew_report(self):
        _, report = self.complete(language="he")
        self.assertIn("לתרגול בלבד", report["notice"])
        self.assertIn("ולהסביר אותו שוב: Indexes", report["practice_plan"][0]["text"])
        method = report["questions"][0]["original"]["concerns"][1]
        self.assertEqual(method["text"], "לא צוין באיזו דרך פעלת.")

    def test_everything_skipped(self):
        self.create()
        self.skip_from(1)
        report = self.get("/report")
        self.assertEqual(report["statistics"]["skipped_questions"], 10)
        for section in ("strengths", "priorities", "communication"):
            self.assertEqual(report[section], [])
        self.assertEqual(len(report["practice_plan"]), 1)


if __name__ == "__main__":
    unittest.main()
