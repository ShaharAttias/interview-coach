"""Tests for the report rules. No agent and no API is involved.

The scenarios come from a real interview in which the report was wrong.
"""
import unittest

from models import CoachAnalysis, FollowUpAnalysis, InterviewPlan
from services.feedback_report import (
    MAX_COMMUNICATION,
    MAX_PRACTICE,
    MAX_PRIORITIES,
    MAX_STRENGTHS,
    build_report,
)
from services.interview_session import InterviewSession, SessionStatus
from tests.test_coach_agent import (
    make_analysis,
    make_follow_up_analysis,
    make_update,
)
from tests.test_interviewer_agent import make_config, make_questions


def gap(topic, certainty="possible", quote=None, explanation="Explanation."):
    return {"topic": topic, "explanation": explanation,
            "certainty": certainty, "quote": quote}


class ReportRuleTests(unittest.TestCase):
    def setUp(self):
        self.session = InterviewSession(config=make_config())
        self.session.start(InterviewPlan(questions=make_questions()))

    def answer(self, analysis, text="Original answer"):
        """Answer the current original question."""
        self.session.record_answer(self.session.current_question.id, text)
        self.session.record_analysis(CoachAnalysis(**analysis))

    def follow_up(self, analysis, question="What else?", text="Follow-up answer"):
        self.session.ask_follow_up(question)
        self.session.record_answer(self.session.current_question.id, text)
        self.session.record_analysis(FollowUpAnalysis(**analysis))

    def next(self):
        self.session.continue_to_next()

    def report(self):
        if self.session.status == SessionStatus.DECIDING:
            self.next()
        while self.session.status != SessionStatus.COMPLETED:
            self.session.skip(self.session.current_question.id)
        return build_report(self.session)

    def test_omissions_that_a_follow_up_supplied_are_not_weaknesses(self):
        """Example B: the REST API follow-up explained what was missing."""
        self.answer(make_analysis(
            knowledge_gaps=[gap("Input validation"), gap("Error handling")],
            experience_quotes=["Original answer"],
            missing_details=["implementation"]
        ))
        self.follow_up(make_follow_up_analysis([
            make_update("q1-gap-1"),
            make_update("q1-gap-2"),
            make_update("q1-implementation"),
        ]))
        report = self.report()

        self.assertEqual(report.priorities, [])
        self.assertEqual([item.kind for item in report.practice_plan], ["skipped"])
        self.assertEqual(
            [c.status for c in report.questions[0].original.concerns],
            ["resolved"] * 3
        )

    def test_corrected_mistake_stays_with_the_original_answer(self):
        """Example C: O(1) was said once, and corrected in the follow-up."""
        self.answer(make_analysis(knowledge_gaps=[
            gap("Search without an index", "demonstrated", "always takes O(1)")
        ]))
        self.follow_up(make_follow_up_analysis([make_update("q1-gap-1")]))
        report = self.report()
        group = report.questions[0]

        self.assertEqual(report.priorities, [])
        self.assertEqual(group.follow_up.concerns, [])
        mistake = group.original.concerns[0]
        self.assertEqual((mistake.kind, mistake.status, mistake.quote),
                         ("mistake", "resolved", "always takes O(1)"))
        self.assertEqual(mistake.clarification.question_label, "1.1")

    def test_new_mistake_in_a_follow_up_belongs_to_the_follow_up(self):
        self.answer(make_analysis(knowledge_gaps=[gap("Validation")]))
        self.follow_up(make_follow_up_analysis(
            [make_update("q1-gap-1")],
            knowledge_gaps=[gap("Status codes", "demonstrated", "always 200")]
        ))
        priorities = self.report().priorities
        self.assertEqual([(c.question_label, c.topic) for c in priorities],
                         [("1.1", "Status codes")])

    def test_partial_and_missing_updates_stay_open(self):
        self.answer(make_analysis(
            knowledge_gaps=[gap("Validation"), gap("Logging")]
        ))
        self.follow_up(make_follow_up_analysis([
            make_update("q1-gap-1", "partially_resolved"),  # None for gap 2
        ]))
        self.assertEqual(
            [(c.topic, c.status) for c in self.report().priorities],
            [("Logging", "unresolved"), ("Validation", "partially_resolved")]
        )

    def test_a_missing_detail_is_not_reported_twice(self):
        details = {"experience_quotes": ["Some words"], "missing_details": ["result"]}
        self.answer(make_analysis(**details))
        self.follow_up(make_follow_up_analysis(
            [make_update("q1-result", "unresolved", None)], **details
        ))
        report = self.report()
        self.assertEqual(len(report.priorities), 1)
        self.assertEqual(report.priorities[0].question_label, "1")
        self.assertEqual(report.more_priorities, 0)

    def test_skipped_and_unanalyzed_follow_ups_change_nothing(self):
        self.answer(make_analysis(knowledge_gaps=[gap("Validation")]))
        self.session.ask_follow_up("What else?")
        self.session.skip(11)
        self.answer(make_analysis(knowledge_gaps=[gap("Logging")]))
        self.session.ask_follow_up("How do you log?")
        self.session.record_answer(12, "Kept answer")
        self.session.continue_without_analysis()
        report = self.report()

        self.assertEqual([c.status for c in report.priorities], ["unresolved"] * 2)
        self.assertTrue(all(c.clarification is None for c in report.priorities))
        self.assertEqual(report.questions[0].follow_up.status, "skipped")
        self.assertEqual(report.questions[1].follow_up.answer, "Kept answer")
        self.assertEqual(report.questions[1].follow_up.status, "not_analyzed")

    def test_most_important_findings_come_first_and_the_rest_are_counted(self):
        topics = ["Caching", "Transactions", "Rate limits", "Deployment", "OAuth",
                  "Pagination", "Webhooks", "Sharding"]
        for number, topic in enumerate(topics):
            self.answer(make_analysis(
                strengths=[f"You compared {topic} with an alternative"],
                communication_issues=[f"Start the {topic} answer with a summary"],
                knowledge_gaps=[gap(topic)] if number < 7 else [
                    gap("Consistency"), gap(topic, "demonstrated", "Some words")
                ]
            ))
            self.next()
        report = self.report()

        self.assertEqual(len(report.priorities), MAX_PRIORITIES)
        self.assertEqual(report.priorities[0].topic, "Sharding")
        self.assertEqual(report.more_priorities, 9 - MAX_PRIORITIES)
        self.assertEqual(len(report.strengths), MAX_STRENGTHS)
        self.assertEqual(len(report.communication), MAX_COMMUNICATION)
        self.assertEqual(len(report.practice_plan), MAX_PRACTICE + 1)  # + skipped

    def test_similar_findings_are_merged_with_all_question_labels(self):
        for quote in ("first words", "second words"):
            self.answer(make_analysis(
                strengths=["You gave a clear example of indexing."],
                knowledge_gaps=[gap("MongoDB indexes", "demonstrated", quote)],
                experience_quotes=[quote],
                missing_details=["method", "result"]
            ))
            self.next()
        report = self.report()

        self.assertEqual(len(report.strengths), 1)
        self.assertEqual(
            [(item.kind, item.question_labels) for item in report.practice_plan[:2]],
            [("mistake", ["1", "2"]), ("missing_detail", ["1", "2"])]
        )
        self.assertIn("the approach you took, the outcome",
                      report.practice_plan[1].text)

    def test_strong_answer_creates_no_criticism(self):
        self.answer(make_analysis())
        report = self.report()
        self.assertEqual((report.priorities, report.communication), ([], []))
        self.assertEqual(report.questions[0].original.concerns, [])
        self.assertIsNotNone(report.questions[0].suggested_explanation)

    def test_report_is_deterministic(self):
        self.answer(make_analysis(knowledge_gaps=[gap("A"), gap("B")]))
        self.assertEqual(self.report(), build_report(self.session))


if __name__ == "__main__":
    unittest.main()
