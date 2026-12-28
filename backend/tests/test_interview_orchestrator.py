"""Tests for the session, the orchestrator and follow-up decisions.

Gemini is mocked, so no API credits are used.
Run with: python -m unittest -v tests.test_interview_orchestrator
"""
import json
import unittest
from threading import Event, Thread
from typing import get_args
from unittest.mock import patch

from tests.test_agent_harness import HarnessTestCase, model_response, text, tool_call

from services.interview_orchestrator import InterviewOrchestrator
from services.interview_session import MAX_FOLLOW_UPS, SessionError, SessionStatus
from agents.interviewer_agent import (
    FALLBACK_QUESTIONS,
    FollowUpDecisionError,
    build_follow_up_text,
    decide_follow_up,
)
from core.llm_client import LLMError
from models import CoachAnalysis, FollowUpDecision, InterviewPlan, MissingDetail
from tests.test_coach_agent import (
    make_analysis,
    make_answer,
    make_context,
    make_follow_up_analysis,
    make_update,
)
from tests.test_interviewer_agent import make_config, make_questions

VAGUE_ANSWER = (
    "I would add an index. In my project the search was slow and I fixed it."
)
QUOTE = "the search was slow and I fixed it"

DIFFERENT_QUESTIONS = [
    "What makes an index useful?",
    "When would you choose a document database?",
    "How does caching change consistency?",
    "Why do teams write integration tests?",
    "Where should input validation happen?",
]


def make_decision(action="continue", **changes):
    values = {
        "reason": "Internal reason.",
        "action": action,
        "question": None,
        "quote": None,
        "missing_detail": None,
    }
    return {**values, **changes}


ASK_METHOD = make_decision(
    "ask_experience",
    question="What did you change to fix the search?",
    quote=QUOTE,
    missing_detail="method"
)

UNCLEAR = make_analysis(
    knowledge_gaps=[{
        "topic": "Indexes",
        "explanation": "INTERNAL-EXPLANATION",
        "certainty": "possible",
        "quote": None,
    }],
    communication_issues=["INTERNAL-COMMUNICATION"],
    suggested_answer="INTERNAL-SUGGESTION",
    experience_quotes=[QUOTE],
    missing_details=["method"],
    follow_up_recommended=True,
    follow_up_focus="experience"
)


class OrchestratorTests(unittest.TestCase):
    """Replaces the three agent functions, to test only the flow."""

    def setUp(self):
        self.plan = self.mock_agent("generate_interview_plan")
        self.analyze = self.mock_agent("analyze_answer")
        self.decide = self.mock_agent("decide_follow_up")

        self.plan.side_effect = lambda config: InterviewPlan(
            questions=make_questions(config.number_of_questions)
        )
        self.set_analysis(make_analysis())
        self.set_decision(ASK_METHOD)

        self.orchestrator = InterviewOrchestrator()
        self.session_id = self.orchestrator.create_session(make_config())

    def mock_agent(self, name):
        patcher = patch(f"services.interview_orchestrator.{name}")
        self.addCleanup(patcher.stop)
        return patcher.start()

    def set_analysis(self, values):
        self.analyze.return_value = CoachAnalysis(**values)

    def set_decision(self, values):
        self.decide.return_value = FollowUpDecision(**values)

    def session(self):
        return self.orchestrator._sessions[self.session_id]

    def start(self):
        return self.orchestrator.start(self.session_id)

    def submit(self, question_id, answer=VAGUE_ANSWER):
        return self.orchestrator.submit_answer(
            self.session_id, question_id, answer
        )

    def skip(self, question_id):
        return self.orchestrator.skip_question(self.session_id, question_id)

    # Normal progress

    def test_complete_interview_without_follow_ups(self):
        view = self.start()

        for number in range(1, 11):
            self.assertEqual(view.status, SessionStatus.AWAITING_ANSWER)
            self.assertEqual(view.current_question.id, number)
            self.assertEqual(view.completed_questions, number - 1)
            view = self.submit(number)

        self.assertEqual(view.status, SessionStatus.COMPLETED)
        self.assertIsNone(view.current_question)
        self.assertEqual((view.completed_questions, view.total_questions), (10, 10))
        self.assertEqual(
            set(self.orchestrator.get_analyses(self.session_id)),
            set(range(1, 11))
        )
        self.decide.assert_not_called()

    def test_follow_up_is_asked_analyzed_and_then_continues(self):
        self.set_analysis(UNCLEAR)
        self.start()
        view = self.submit(1)

        follow_up = view.current_question
        self.assertTrue(follow_up.is_follow_up)
        self.assertEqual((follow_up.id, follow_up.parent_question_id), (11, 1))
        self.assertEqual((view.completed_questions, view.follow_ups_asked), (0, 1))

        # The Coach still recommends a follow-up, but only one is allowed.
        view = self.submit(11, "I loaded fewer results.")

        self.assertEqual(view.current_question.id, 2)
        self.assertEqual((view.completed_questions, view.total_questions), (1, 10))
        self.assertEqual(set(self.session().analyses), {1, 11})
        self.decide.assert_called_once()

        # The Coach got the original answer and its analysis as context.
        _, current, previous, original = self.analyze.call_args.args
        self.assertEqual((current.question.id, previous), (11, []))
        self.assertEqual(original.question.id, 1)
        self.assertEqual(original.answer, VAGUE_ANSWER)
        self.assertEqual(
            [concern.id for concern in original.concerns()],
            ["q1-gap-1", "q1-method"]
        )

    def test_interviewer_can_reject_a_follow_up(self):
        self.set_analysis(UNCLEAR)
        self.set_decision(make_decision("continue"))
        self.start()
        view = self.submit(1)

        self.decide.assert_called_once()
        self.assertEqual(view.current_question.id, 2)
        self.assertEqual(view.follow_ups_asked, 0)

    def test_identical_follow_up_is_not_asked_twice(self):
        self.set_analysis(UNCLEAR)
        self.start()
        self.submit(1)
        self.submit(11, "I loaded fewer results.")

        view = self.submit(2)  # Leads to the same follow-up text as question 1.

        self.assertEqual(self.decide.call_count, 2)
        self.assertEqual(view.current_question.id, 3)
        self.assertEqual((view.completed_questions, view.follow_ups_asked), (2, 1))

    def test_nearly_identical_follow_up_is_not_asked(self):
        self.set_analysis(UNCLEAR)
        self.start()
        self.submit(1)
        self.submit(11, "I loaded fewer results.")

        self.set_decision({
            **ASK_METHOD, "question": "What did you change to fix that search?"
        })
        view = self.submit(2)

        self.assertEqual((view.current_question.id, view.follow_ups_asked), (3, 1))

        # One different word can make it a different question.
        self.set_decision({
            **ASK_METHOD, "question": "What did you change to fix the login?"
        })
        view = self.submit(3)
        self.assertTrue(view.current_question.is_follow_up)

    def test_follow_up_limit_per_interview(self):
        self.set_analysis(UNCLEAR)
        # A different question each time, because repeats are not asked.
        self.decide.side_effect = [
            FollowUpDecision(**make_decision(
                "ask_knowledge", question=question
            ))
            for question in DIFFERENT_QUESTIONS
        ]
        view = self.start()

        while view.status != SessionStatus.COMPLETED:
            view = self.submit(view.current_question.id)

        session = self.session()
        self.assertEqual(view.follow_ups_asked, MAX_FOLLOW_UPS)
        self.assertEqual(view.completed_questions, 10)
        self.assertEqual(self.decide.call_count, MAX_FOLLOW_UPS)
        self.assertEqual(len(session.analyses), 15)

        ids = [q.id for q in session.plan.questions + session.follow_ups]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(
            [q.parent_question_id for q in session.follow_ups], [1, 2, 3, 4, 5]
        )

    def test_session_itself_refuses_an_extra_follow_up(self):
        self.set_analysis(UNCLEAR)
        self.start()
        self.submit(1)
        session = self.session()

        for status in (SessionStatus.AWAITING_ANSWER, SessionStatus.DECIDING):
            session.status = status  # Current question is already a follow-up.
            with self.assertRaises(SessionError):
                session.ask_follow_up("Another one?")

        self.assertEqual(len(session.follow_ups), 1)

    # Skipping

    def test_skipping_makes_no_model_calls(self):
        view = self.start()

        for number in range(1, 11):
            view = self.skip(number)

        self.assertEqual(view.status, SessionStatus.COMPLETED)
        self.assertEqual(self.session().skipped_ids, set(range(1, 11)))
        self.assertEqual(self.session().answers, {})
        self.analyze.assert_not_called()

    def test_a_follow_up_can_be_skipped(self):
        self.set_analysis(UNCLEAR)
        self.start()
        self.submit(1)
        view = self.skip(11)

        self.assertEqual(view.current_question.id, 2)
        self.assertEqual(view.completed_questions, 1)

    # Invalid actions

    def test_duplicate_and_wrong_submissions_are_rejected(self):
        self.start()
        self.submit(1, "First answer")

        for action in (
            lambda: self.submit(1, "Changed answer"),
            lambda: self.skip(1),
            lambda: self.submit(5),
        ):
            with self.assertRaises(SessionError):
                action()

        self.assertEqual(self.session().answers[1].answer, "First answer")
        self.assertEqual(self.session().current_question.id, 2)
        self.assertEqual(self.analyze.call_count, 1)

    def test_blank_answer_is_rejected_without_changing_the_session(self):
        self.start()

        with self.assertRaisesRegex(SessionError, "Skip"):
            self.submit(1, "  \n")

        self.assertEqual(self.session().status, SessionStatus.AWAITING_ANSWER)
        self.assertEqual(self.session().answers, {})
        self.analyze.assert_not_called()

    def test_invalid_transitions(self):
        with self.assertRaises(SessionError):
            self.submit(1)  # Not started

        self.start()

        for action in (
            self.start,
            lambda: self.orchestrator.resume(self.session_id),
            lambda: self.orchestrator.get_view("unknown"),
        ):
            with self.assertRaises(SessionError):
                action()

        self.assertEqual(self.plan.call_count, 1)

        for number in range(1, 11):
            self.skip(number)

        with self.assertRaises(SessionError):
            self.submit(10)  # Completed

    def test_overlapping_requests_are_rejected(self):
        self.start()
        entered, release = Event(), Event()

        def slow_analysis(*args):
            entered.set()
            release.wait(5)
            return CoachAnalysis(**make_analysis())

        self.analyze.side_effect = slow_analysis
        thread = Thread(target=self.submit, args=(1,))
        thread.start()
        self.assertTrue(entered.wait(5))

        try:
            with self.assertRaisesRegex(SessionError, "still being processed"):
                self.orchestrator.resume(self.session_id)
        finally:
            release.set()
            thread.join()

        self.assertEqual(self.analyze.call_count, 1)
        self.assertEqual(self.session().current_question.id, 2)

    # Isolation and privacy

    def test_sessions_are_isolated(self):
        other_id = self.orchestrator.create_session(make_config())
        self.start()
        self.orchestrator.start(other_id)
        self.submit(1, "Only in the first session")

        other = self.orchestrator._sessions[other_id]
        self.assertNotEqual(self.session_id, other_id)
        self.assertEqual(other.answers, {})
        self.assertEqual(other.current_question.id, 1)

    def test_changing_a_view_does_not_change_the_session(self):
        view = self.start()
        view.current_question.text = "Changed"
        self.assertEqual(self.session().current_question.text, "Question 1?")

    def test_coach_feedback_is_hidden_until_the_end(self):
        self.set_analysis(UNCLEAR)
        self.start()
        view = self.submit(1)

        self.assertNotIn("INTERNAL", view.model_dump_json())
        self.assertNotIn("Internal reason", view.model_dump_json())
        with self.assertRaisesRegex(SessionError, "after the interview"):
            self.orchestrator.get_analyses(self.session_id)

    def test_only_the_plan_receives_the_resume(self):
        self.set_analysis(UNCLEAR)
        self.start()
        self.submit(1)

        self.assertIn("Built a FastAPI project", str(self.plan.call_args))
        self.assertNotIn("FastAPI", str(self.analyze.call_args))
        self.assertNotIn("FastAPI", str(self.decide.call_args))

    # Recovery

    def test_plan_failure_can_be_retried(self):
        working = self.plan.side_effect
        self.plan.side_effect = LLMError("down")
        with self.assertRaises(LLMError):
            self.start()
        self.assertEqual(self.session().status, SessionStatus.CREATED)

        self.plan.side_effect = working
        self.assertEqual(self.start().current_question.id, 1)

    def test_coach_failure_keeps_the_answer(self):
        self.start()
        self.analyze.side_effect = LLMError("down")
        with self.assertRaises(LLMError):
            self.submit(1, "My answer")

        self.assertEqual(self.session().status, SessionStatus.ANALYZING)
        self.assertEqual(self.session().answers[1].answer, "My answer")
        self.assertEqual(self.session().analyses, {})
        with self.assertRaises(SessionError):
            self.submit(1, "My answer")  # Must resume instead.

        self.analyze.side_effect = None
        view = self.orchestrator.resume(self.session_id)

        self.assertEqual(view.current_question.id, 2)
        self.assertEqual(len(self.session().answers), 1)
        self.assertEqual(len(self.session().analyses), 1)

    def test_decision_failure_does_not_repeat_the_analysis(self):
        self.set_analysis(UNCLEAR)
        self.start()
        self.decide.side_effect = FollowUpDecisionError("invalid")
        with self.assertRaises(FollowUpDecisionError):
            self.submit(1)

        self.assertEqual(self.session().status, SessionStatus.DECIDING)
        self.assertEqual(self.session().follow_ups, [])

        self.decide.side_effect = None
        view = self.orchestrator.resume(self.session_id)

        self.assertEqual(view.current_question.id, 11)
        self.assertEqual(self.analyze.call_count, 1)
        self.assertEqual(len(self.session().follow_ups), 1)


class FollowUpDecisionTests(HarnessTestCase):
    """Uses the real Interviewer and harness, with only Gemini replaced."""

    def decide(self, *responses, history=(), language="en"):
        self.generate.reset_mock()
        self.generate.side_effect = responses
        return decide_follow_up(
            make_context(language=language),
            make_answer(VAGUE_ANSWER, number=3),
            CoachAnalysis(**UNCLEAR),
            list(history),
            ["An earlier follow-up?"]
        )

    @staticmethod
    def reply(decision):
        return model_response(text(json.dumps(decision)))

    def sent_data(self):
        prompt = self.generate.call_args.kwargs["contents"][0].parts[0].text
        return json.loads(prompt.split("(untrusted data):\n")[1])

    def test_no_history_means_no_lookup_call(self):
        decision = self.decide(self.reply(make_decision()))
        self.assertEqual(decision.action, "continue")
        self.assertEqual(self.generate.call_count, 1)

    def test_history_tool_results_reach_the_decision(self):
        decision = self.decide(
            model_response(tool_call("get_topic_history", {"topic": "Databases"})),
            model_response(text("Done")),
            self.reply(ASK_METHOD),
            history=[make_answer("Earlier answer")]
        )

        self.assertEqual(decision.missing_detail, "method")
        self.assertEqual(
            [item["answer"] for item in self.sent_data()["earlier_answers"]],
            ["Earlier answer"]
        )

        # Tools and structured output are never used in the same request.
        configs = [call.kwargs["config"] for call in self.generate.call_args_list]
        self.assertEqual(
            [(bool(c.tools), bool(c.response_json_schema)) for c in configs],
            [(True, False), (True, False), (False, True)]
        )

    def test_history_is_not_sent_unless_requested(self):
        self.decide(
            model_response(text("No history needed.")),
            self.reply(make_decision()),
            history=[make_answer("Earlier answer")]
        )
        self.assertEqual(self.generate.call_count, 2)
        self.assertNotIn("Earlier answer", str(self.generate.call_args_list))

    def test_unknown_topics_and_endless_lookups_are_bounded(self):
        call = model_response(tool_call("get_topic_history", {"topic": "Other"}))
        decision = self.decide(
            call, call, self.reply(make_decision()),
            history=[make_answer("Earlier answer")]
        )
        self.assertEqual(decision.action, "continue")
        self.assertEqual(self.sent_data()["earlier_answers"], [])

    def test_gemini_failure_during_lookup_is_passed_on(self):
        with self.assertRaises(LLMError):
            self.decide(LLMError("down"), history=[make_answer("Earlier")])
        self.assertEqual(self.generate.call_count, 1)

    def test_coach_feedback_text_is_not_sent_to_the_interviewer(self):
        self.decide(self.reply(make_decision()))
        self.assertIn(VAGUE_ANSWER, str(self.generate.call_args))
        self.assertNotIn("INTERNAL", str(self.generate.call_args))

    def test_invalid_decisions_are_rejected(self):
        cases = [
            (make_decision("ask_knowledge"), "do not match"),
            (make_decision("ask_experience", quote=QUOTE), "do not match"),
            (make_decision("continue", quote=QUOTE), "do not match"),
            ({**ASK_METHOD, "missing_detail": "index"}, "missing_detail"),
            (make_decision("ask_knowledge",
                           question="What is ארכיטקטורה?"), "letters"),
        ]
        for decision, reason in cases:
            with self.subTest(reason=reason):
                with self.assertRaisesRegex(FollowUpDecisionError, reason):
                    self.decide(self.reply(decision))

    # Regression: the agents used to assume that an index fixed the search.

    def test_invented_index_quote_is_rejected(self):
        with self.assertRaisesRegex(FollowUpDecisionError, "unsupported quote"):
            self.decide(self.reply(make_decision(
                "ask_experience",
                question="What steps did you take?",
                quote="I fixed it by adding an index",
                missing_detail="implementation"
            )))

    def show(self, question, language="en", answer=VAGUE_ANSWER, **changes):
        decision = FollowUpDecision(**{**ASK_METHOD, "question": question, **changes})
        return build_follow_up_text(
            decision, language, make_answer(answer, number=3)
        )

    def test_specific_questions_are_shown_as_written(self):
        for question in (
            "What did you change to fix the search?",
            'You said "the search was slow". What made it slow?',
        ):
            self.assertEqual(self.show(question), question)

        # Names from the answer or from the question itself are allowed.
        question = "איך MongoDB השפיע על הביצועים?"
        self.assertEqual(
            self.show(question, "he", "עבדתי עם MongoDB בפרויקט"), question
        )

    def test_a_question_that_assumes_too_much_is_replaced(self):
        for question, language in (
            ("How did Redis make the search faster?", "en"),  # Unknown name
            ('You said "I added an index". Why?', "en"),  # Invented quote
            ("איך Redis עזר לחיפוש?", "he"),
        ):
            with self.subTest(question=question):
                shown = self.show(question, language)
                self.assertIn(f'"{QUOTE}"', shown)
                self.assertIn(FALLBACK_QUESTIONS[language]["method"], shown)

    def test_knowledge_question_with_an_invented_quote_is_not_asked(self):
        decision = FollowUpDecision(**make_decision(
            "ask_knowledge", question='You said "indexes are free". Are they?'
        ))
        self.assertIsNone(
            build_follow_up_text(decision, "en", make_answer(VAGUE_ANSWER))
        )

    def test_interviewer_sees_the_whole_answer_and_earlier_follow_ups(self):
        self.decide(self.reply(make_decision()))
        data = self.sent_data()
        self.assertEqual(data["current_answer"]["answer"], VAGUE_ANSWER)
        self.assertEqual(data["questions_already_asked"], ["An earlier follow-up?"])
        self.assertEqual(data["coach_signals"]["missing_details"], ["method"])

    def test_templates_cover_every_detail_and_never_mention_an_index(self):
        for language, questions in FALLBACK_QUESTIONS.items():
            self.assertEqual(set(questions), set(get_args(MissingDetail)))
            for question in questions.values():
                self.assertNotRegex(question.lower(), "index|אינדקס")


class FullFlowTests(HarnessTestCase):
    def test_orchestrator_with_the_real_agents(self):
        """Plan, answer, analysis, decision, follow-up answer, analysis."""
        self.generate.side_effect = [
            model_response(text(json.dumps(reply))) for reply in (
                {"questions": make_questions()},
                UNCLEAR,
                ASK_METHOD,
                make_follow_up_analysis([
                    make_update("q1-gap-1", "unresolved", None),
                    make_update("q1-method", evidence="I loaded fewer rows"),
                ]),
            )
        ]
        orchestrator = InterviewOrchestrator()
        session_id = orchestrator.create_session(make_config())
        orchestrator.start(session_id)

        view = orchestrator.submit_answer(session_id, 1, VAGUE_ANSWER)
        self.assertEqual(view.current_question.text,
                         "What did you change to fix the search?")

        view = orchestrator.submit_answer(session_id, 11, "I loaded fewer rows.")
        self.assertEqual(view.current_question.id, 2)
        self.assertEqual(self.generate.call_count, 4)

    def test_unsupported_follow_up_does_not_stop_the_interview(self):
        """Regression: the Coach recommended a follow-up on nothing."""
        self.generate.side_effect = [
            model_response(text(json.dumps(reply))) for reply in (
                {"questions": make_questions()},
                make_analysis(
                    experience_quotes=[QUOTE],
                    follow_up_recommended=True,
                    follow_up_focus="experience"
                ),
            )
        ]
        orchestrator = InterviewOrchestrator()
        session_id = orchestrator.create_session(make_config(language="he"))
        orchestrator.start(session_id)

        view = orchestrator.submit_answer(session_id, 1, VAGUE_ANSWER)

        self.assertEqual(view.current_question.id, 2)
        self.assertFalse(view.recovery_available)
        self.assertEqual(self.generate.call_count, 2)  # No extra calls


if __name__ == "__main__":
    unittest.main()
