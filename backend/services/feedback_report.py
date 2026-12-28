"""Builds the final report from the saved Coach analyses.

Everything here is plain Python: no model is called, so the report cannot add
claims that are not already in the session.
"""
from typing import Literal

from pydantic import BaseModel, Field

from agents.coach_agent import MISSING_DETAIL_TEXTS
from services.interview_session import InterviewSession, SessionError, SessionStatus
from models import MissingDetail, Question


class Note(BaseModel):
    question_label: str
    text: str


class KnowledgeGapNote(BaseModel):
    question_label: str
    topic: str
    explanation: str


class MissingDetailNote(BaseModel):
    category: MissingDetail
    text: str


class VerifiedQuote(BaseModel):
    """The candidate's exact words, and the details they did not mention."""

    question_label: str
    quote: str
    missing_details: list[MissingDetailNote]


class Feedback(BaseModel):
    """Used for one question, and again for the whole interview."""

    strengths: list[Note]
    demonstrated_knowledge_gaps: list[KnowledgeGapNote] = Field(
        description="The answer said something incorrect."
    )
    possible_knowledge_gaps: list[KnowledgeGapNote] = Field(
        description="Something was missing or unclear. This is not a mistake."
    )
    communication_feedback: list[Note]
    verified_quotes: list[VerifiedQuote]
    suggested_explanations: list[Note] = Field(
        description="General explanations, not the candidate's experience."
    )


class QuestionFeedback(BaseModel):
    label: str = Field(description='"2" for a question, "2.1" for its follow-up.')
    question: Question
    status: Literal["analyzed", "not_analyzed", "skipped"]
    answer: str | None = Field(description="Null when the question was skipped.")
    feedback: Feedback | None = Field(description='Set only when "analyzed".')


class ReportStatistics(BaseModel):
    total_questions: int
    answered_questions: int
    skipped_questions: int
    follow_ups_asked: int
    follow_ups_answered: int
    follow_ups_skipped: int
    answers_not_analyzed: int


class FeedbackReport(BaseModel):
    session_id: str
    language: Literal["he", "en"]
    company_name: str
    interview_type: Literal["technical", "behavioral", "mixed"]
    notice: str
    statistics: ReportStatistics
    summary: Feedback = Field(description="All feedback, in interview order.")
    recommendations: list[str]
    questions: list[QuestionFeedback]


NOTICES = {
    "en": (
        "This feedback is for practice only. Quotes are your own transcribed "
        "words. Suggested explanations are general knowledge, not a description "
        "of your experience."
    ),
    "he": (
        "המשוב נועד לתרגול בלבד. הציטוטים הם המילים שלך כפי שתומללו. ההסברים "
        "המוצעים הם ידע כללי, ולא תיאור של הניסיון שלך."
    ),
}

RECOMMENDATIONS = {
    "en": {
        "demonstrated": "Review {topic}: there was a mistake (questions: {labels}).",
        "possible": (
            "Practice explaining {topic} more fully: something was missing or "
            "unclear (questions: {labels})."
        ),
        "communication": (
            "Answer these questions again using the communication feedback: "
            "{labels}."
        ),
        "details": (
            "Prepare the missing details for the experiences you mentioned "
            "(questions: {labels})."
        ),
        "skipped": "Practice the questions you skipped: {labels}.",
        "not_analyzed": (
            "These answers could not be analyzed, so review them yourself: "
            "{labels}."
        ),
    },
    "he": {
        "demonstrated": "כדאי לחזור על הנושא {topic}: הייתה טעות (שאלות: {labels}).",
        "possible": (
            "כדאי לתרגל הסבר מלא יותר של הנושא {topic}: משהו היה חסר או לא ברור "
            "(שאלות: {labels})."
        ),
        "communication": (
            "כדאי לענות שוב על השאלות האלה לפי המשוב על אופן ההסבר: {labels}."
        ),
        "details": (
            "כדאי להכין את הפרטים החסרים על הניסיון שהזכרת (שאלות: {labels})."
        ),
        "skipped": "כדאי לתרגל את השאלות שדילגת עליהן: {labels}.",
        "not_analyzed": (
            "לא ניתן היה לנתח את התשובות האלה, ולכן כדאי לעבור עליהן באופן "
            "עצמאי: {labels}."
        ),
    },
}


def label_questions(session: InterviewSession) -> list[tuple[str, Question]]:
    """List the questions in interview order: "1", "1.1", "2" and so on."""
    follow_ups = {q.parent_question_id: q for q in session.follow_ups}
    labeled = []

    for number, question in enumerate(session.plan.questions, start=1):
        labeled.append((str(number), question))

        if question.id in follow_ups:
            labeled.append((f"{number}.1", follow_ups[question.id]))

    return labeled


def build_question_feedback(
    session: InterviewSession,
    label: str,
    question: Question
) -> QuestionFeedback:
    answered = session.answers.get(question.id)
    analysis = session.analyses.get(question.id)

    if analysis is None:
        return QuestionFeedback(
            label=label,
            question=question,
            status="not_analyzed" if answered else "skipped",
            answer=answered.answer if answered else None,
            feedback=None
        )

    def notes(texts: list[str]) -> list[Note]:
        return [Note(question_label=label, text=text) for text in texts]

    def gaps(certainty: str) -> list[KnowledgeGapNote]:
        return [
            KnowledgeGapNote(
                question_label=label,
                topic=gap.topic,
                explanation=gap.explanation
            )
            for gap in analysis.knowledge_gaps if gap.certainty == certainty
        ]

    detail_texts = MISSING_DETAIL_TEXTS[session.config.language]

    return QuestionFeedback(
        label=label,
        question=question,
        status="analyzed",
        answer=answered.answer,
        feedback=Feedback(
            strengths=notes(analysis.strengths),
            demonstrated_knowledge_gaps=gaps("demonstrated"),
            possible_knowledge_gaps=gaps("possible"),
            communication_feedback=notes(analysis.communication_issues),
            verified_quotes=[
                VerifiedQuote(
                    question_label=label,
                    quote=experience.quote,
                    missing_details=[
                        MissingDetailNote(category=detail, text=detail_texts[detail])
                        for detail in experience.missing_details
                    ]
                )
                for experience in analysis.demonstrated_experience
            ],
            suggested_explanations=notes([analysis.suggested_answer])
        )
    )


def summarize(questions: list[QuestionFeedback]) -> Feedback:
    """Join the lists of all questions. Nothing is merged or reworded."""
    return Feedback(**{
        name: [
            item
            for question in questions if question.feedback
            for item in getattr(question.feedback, name)
        ]
        for name in Feedback.model_fields
    })


def build_recommendations(
    questions: list[QuestionFeedback],
    summary: Feedback,
    language: str
) -> list[str]:
    texts = RECOMMENDATIONS[language]
    result = []

    def add(kind: str, labels: list[str], topic: str = "") -> None:
        if labels:
            unique = ", ".join(dict.fromkeys(labels))  # Keeps the order.
            result.append(texts[kind].format(topic=topic, labels=unique))

    for kind, gaps in (
        ("demonstrated", summary.demonstrated_knowledge_gaps),
        ("possible", summary.possible_knowledge_gaps),
    ):
        for topic in dict.fromkeys(gap.topic for gap in gaps):
            add(kind, [g.question_label for g in gaps if g.topic == topic], topic)

    add("communication", [n.question_label for n in summary.communication_feedback])
    add("details", [
        q.question_label for q in summary.verified_quotes if q.missing_details
    ])
    add("skipped", [q.label for q in questions if q.status == "skipped"])
    add("not_analyzed", [q.label for q in questions if q.status == "not_analyzed"])

    return result


def build_report(session: InterviewSession) -> FeedbackReport:
    if session.status != SessionStatus.COMPLETED:
        raise SessionError("The report is available after the interview")

    questions = [
        build_question_feedback(session, label, question)
        for label, question in label_questions(session)
    ]
    summary = summarize(questions)

    def count(is_follow_up: bool, skipped: bool) -> int:
        return sum(
            q.question.is_follow_up == is_follow_up
            and (q.status == "skipped") == skipped
            for q in questions
        )

    return FeedbackReport(
        session_id=session.id,
        language=session.config.language,
        company_name=session.config.company_name,
        interview_type=session.config.interview_type,
        notice=NOTICES[session.config.language],
        statistics=ReportStatistics(
            total_questions=len(session.plan.questions),
            answered_questions=count(is_follow_up=False, skipped=False),
            skipped_questions=count(is_follow_up=False, skipped=True),
            follow_ups_asked=len(session.follow_ups),
            follow_ups_answered=count(is_follow_up=True, skipped=False),
            follow_ups_skipped=count(is_follow_up=True, skipped=True),
            answers_not_analyzed=sum(q.status == "not_analyzed" for q in questions)
        ),
        summary=summary,
        recommendations=build_recommendations(
            questions, summary, session.config.language
        ),
        questions=questions
    )
