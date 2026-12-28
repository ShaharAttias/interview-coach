"""Builds the final report from the saved Coach analyses.

Everything here is plain Python: no model is called, so the report cannot add
claims that are not already in the session.

The steps are:
1. Review every answer. A concern from an original answer also gets the status
   that the analysis of its follow-up gave it.
2. Choose what matters most: strengths, priorities and communication advice.
3. Turn all concerns that are still open into a practice plan.
"""
from collections.abc import Iterable
from typing import Literal

from pydantic import BaseModel, Field

from agents.coach_agent import MISSING_DETAIL_TEXTS
from core.output_validation import is_similar
from models import Concern, FollowUpAnalysis, MissingDetail, Question, list_concerns
from services.interview_session import InterviewSession, SessionError, SessionStatus

# The report starts with a short selection. Everything else stays available in
# the question-by-question part.
MAX_STRENGTHS = 4
MAX_PRIORITIES = 5
MAX_COMMUNICATION = 3
MAX_PRACTICE = 6

ConcernStatus = Literal["unresolved", "partially_resolved", "resolved"]


class Note(BaseModel):
    question_label: str
    text: str


class Clarification(BaseModel):
    """What the follow-up answer changed about a concern."""

    question_label: str = Field(description='The follow-up, such as "2.1".')
    explanation: str
    evidence: str | None = Field(
        description="Exact words from the follow-up answer. Null if unresolved."
    )


class ReportConcern(BaseModel):
    question_label: str = Field(description="The answer that has this concern.")
    kind: Literal["mistake", "unclear", "missing_detail"] = Field(
        description='Only "mistake" means that something incorrect was said.'
    )
    status: ConcernStatus
    topic: str
    text: str
    quote: str | None = Field(description="The incorrect words, for a mistake.")
    detail: MissingDetail | None = Field(description="Only for a missing detail.")
    clarification: Clarification | None = Field(
        description="Null if no analyzed follow-up answer dealt with it."
    )


class AnswerReview(BaseModel):
    label: str = Field(description='"2" for a question, "2.1" for its follow-up.')
    question: Question
    status: Literal["analyzed", "not_analyzed", "skipped"]
    answer: str | None = Field(description="Null when the question was skipped.")

    # Empty unless the answer was analyzed.
    strengths: list[str] = []
    concerns: list[ReportConcern] = []
    communication: list[str] = []
    experience_quotes: list[str] = []


class QuestionGroup(BaseModel):
    """An original question together with its follow-up."""

    original: AnswerReview
    follow_up: AnswerReview | None
    suggested_explanation: str | None = Field(
        description="General knowledge, not the candidate's experience."
    )


class PracticeItem(BaseModel):
    kind: Literal[
        "mistake", "unclear", "missing_detail", "skipped", "not_analyzed"
    ]
    text: str
    question_labels: list[str]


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
    strengths: list[Note]
    priorities: list[ReportConcern] = Field(
        description="The most important concerns that are not resolved."
    )
    more_priorities: int = Field(
        description="Open concerns that appear only in the questions."
    )
    communication: list[Note]
    practice_plan: list[PracticeItem]
    questions: list[QuestionGroup]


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

PRACTICE_TEXTS = {
    "en": {
        "mistake": "Review this, then explain it in your own words: {topic}",
        "unclear": "Practice a fuller explanation: {topic}",
        "missing_detail": (
            "Prepare a complete example: {topic}. Include {details}."
        ),
        "skipped": "Try answering the questions you skipped.",
        "not_analyzed": "Review the answers that could not be analyzed.",
    },
    "he": {
        "mistake": "כדאי לחזור על הנושא ולהסביר אותו שוב: {topic}",
        "unclear": "כדאי לתרגל הסבר מלא יותר: {topic}",
        "missing_detail": (
            "כדאי להכין דוגמה מלאה: {topic}. חשוב לכלול: {details}."
        ),
        "skipped": "כדאי לנסות לענות על השאלות שדילגת עליהן.",
        "not_analyzed": "כדאי לעבור על התשובות שלא היה אפשר לנתח.",
    },
}

DETAIL_NAMES: dict[str, dict[MissingDetail, str]] = {
    "en": {
        "method": "the approach you took",
        "diagnosis": "how the cause was found",
        "implementation": "the practical steps",
        "result": "the outcome",
    },
    "he": {
        "method": "הדרך שבחרת",
        "diagnosis": "איך נמצאה הסיבה",
        "implementation": "הצעדים המעשיים",
        "result": "התוצאה",
    },
}


# --- Step 1: review every answer ---------------------------------------------


def describe_concern(
    concern: Concern,
    label: str,
    language: str,
    follow_up: AnswerReview | None,
    follow_up_analysis: FollowUpAnalysis | None
) -> ReportConcern:
    """Join a concern with the update from the follow-up, if there is one."""
    updates = follow_up_analysis.concern_updates if follow_up_analysis else []
    update = next((u for u in updates if u.concern_id == concern.id), None)

    return ReportConcern(
        question_label=label,
        kind=concern.kind,
        status=update.status if update else "unresolved",
        topic=concern.topic,
        text=concern.explanation or MISSING_DETAIL_TEXTS[language][concern.detail],
        quote=concern.quote,
        detail=concern.detail,
        clarification=Clarification(
            question_label=follow_up.label,
            explanation=update.explanation,
            evidence=update.evidence
        ) if update else None
    )


def review_answer(
    session: InterviewSession,
    label: str,
    question: Question
) -> AnswerReview:
    """Everything about one answer, except its concerns."""
    answered = session.answers.get(question.id)
    analysis = session.analyses.get(question.id)

    if analysis is None:
        return AnswerReview(
            label=label,
            question=question,
            status="not_analyzed" if answered else "skipped",
            answer=answered.answer if answered else None
        )

    return AnswerReview(
        label=label,
        question=question,
        status="analyzed",
        answer=answered.answer,
        strengths=analysis.strengths,
        communication=analysis.communication_issues,
        experience_quotes=analysis.experience_quotes
    )


def review_question(
    session: InterviewSession,
    number: int,
    question: Question
) -> QuestionGroup:
    language = session.config.language
    follow_up_question = next(
        (q for q in session.follow_ups if q.parent_question_id == question.id), None
    )
    original = review_answer(session, str(number), question)
    analysis = session.analyses.get(question.id)
    follow_up = None
    follow_up_analysis = None

    if follow_up_question:
        follow_up = review_answer(session, f"{number}.1", follow_up_question)
        follow_up_analysis = session.analyses.get(follow_up_question.id)

    if analysis:
        original.concerns = [
            describe_concern(
                concern, original.label, language, follow_up, follow_up_analysis
            )
            for concern in list_concerns(question, analysis)
        ]

    if follow_up_analysis:
        # The original already tracks these missing details, with their status.
        tracked = analysis.missing_details
        follow_up.concerns = [
            describe_concern(concern, follow_up.label, language, None, None)
            for concern in list_concerns(follow_up_question, follow_up_analysis)
            if concern.detail is None or concern.detail not in tracked
        ]

    # The explanation after a follow-up covers the original question as well.
    latest = follow_up_analysis or analysis

    return QuestionGroup(
        original=original,
        follow_up=follow_up,
        suggested_explanation=latest.suggested_answer if latest else None
    )


# --- Step 2: choose what matters most ----------------------------------------


def select_notes(
    answers: list[AnswerReview],
    field: Literal["strengths", "communication"],
    limit: int
) -> list[Note]:
    """Take the first point of every answer, then the second ones, and so on.

    The Coach lists the most important point first. Similar texts appear once.
    """
    notes = [
        (position, Note(question_label=answer.label, text=text))
        for answer in answers
        for position, text in enumerate(getattr(answer, field))
    ]
    selected: list[Note] = []

    for _, note in sorted(notes, key=lambda item: item[0]):  # Keeps answer order
        if not any(is_similar(note.text, other.text) for other in selected):
            selected.append(note)

    return selected[:limit]


def rank_open_concerns(answers: list[AnswerReview]) -> list[ReportConcern]:
    """Mistakes first, then unclear knowledge, then missing details.

    Within a kind, concerns that nothing has clarified yet come first. A topic
    that appears in several answers is listed once per kind.
    """
    order = {"mistake": 0, "unclear": 1, "missing_detail": 2}
    concerns = [
        concern for answer in answers for concern in answer.concerns
        if concern.status != "resolved"
    ]
    concerns.sort(key=lambda concern: (
        order[concern.kind], concern.status == "partially_resolved"
    ))

    ranked: list[ReportConcern] = []
    for concern in concerns:
        if not any(is_same_concern(concern, other) for other in ranked):
            ranked.append(concern)

    return ranked


def is_same_concern(first: ReportConcern, second: ReportConcern) -> bool:
    return (
        first.kind == second.kind
        and first.detail == second.detail
        and is_similar(first.topic, second.topic)
    )


# --- Step 3: the practice plan -----------------------------------------------


def unique(values: Iterable[str]) -> list[str]:
    return list(dict.fromkeys(values))  # Keeps the order


def build_practice_plan(
    session: InterviewSession,
    answers: list[AnswerReview],
    ranked: list[ReportConcern]
) -> list[PracticeItem]:
    """One item per topic, from all open concerns, not only the priorities."""
    language = session.config.language
    texts = PRACTICE_TEXTS[language]
    every_open = [
        concern for answer in answers for concern in answer.concerns
        if concern.status != "resolved"
    ]
    items: list[PracticeItem] = []
    covered: list[ReportConcern] = []

    for concern in ranked:
        # A mistake and an unclear point on one topic need the same practice.
        # Preparing an example is a different task.
        if any(
            is_similar(concern.topic, other.topic)
            and (concern.detail is None) == (other.detail is None)
            for other in covered
        ):
            continue

        covered.append(concern)
        same = [
            other for other in every_open
            if other.kind == concern.kind and is_similar(other.topic, concern.topic)
        ]
        details = unique(
            DETAIL_NAMES[language][other.detail] for other in same if other.detail
        )

        items.append(PracticeItem(
            kind=concern.kind,
            text=texts[concern.kind].format(
                topic=concern.topic, details=", ".join(details)
            ),
            question_labels=unique(other.question_label for other in same)
        ))

    items = items[:MAX_PRACTICE]

    for status in ("skipped", "not_analyzed"):
        labels = [answer.label for answer in answers if answer.status == status]
        if labels:
            items.append(PracticeItem(
                kind=status, text=texts[status], question_labels=labels
            ))

    return items


# --- The report --------------------------------------------------------------


def count_answers(
    session: InterviewSession,
    answers: list[AnswerReview]
) -> ReportStatistics:
    def count(is_follow_up: bool, skipped: bool) -> int:
        return sum(
            answer.question.is_follow_up == is_follow_up
            and (answer.status == "skipped") == skipped
            for answer in answers
        )

    return ReportStatistics(
        total_questions=len(session.plan.questions),
        answered_questions=count(is_follow_up=False, skipped=False),
        skipped_questions=count(is_follow_up=False, skipped=True),
        follow_ups_asked=len(session.follow_ups),
        follow_ups_answered=count(is_follow_up=True, skipped=False),
        follow_ups_skipped=count(is_follow_up=True, skipped=True),
        answers_not_analyzed=sum(a.status == "not_analyzed" for a in answers)
    )


def build_report(session: InterviewSession) -> FeedbackReport:
    if session.status != SessionStatus.COMPLETED:
        raise SessionError("The report is available after the interview")

    questions = [
        review_question(session, number, question)
        for number, question in enumerate(session.plan.questions, start=1)
    ]
    answers = [
        answer for group in questions
        for answer in (group.original, group.follow_up) if answer
    ]
    ranked = rank_open_concerns(answers)
    priorities = ranked[:MAX_PRIORITIES]
    open_count = sum(
        concern.status != "resolved"
        for answer in answers for concern in answer.concerns
    )

    return FeedbackReport(
        session_id=session.id,
        language=session.config.language,
        company_name=session.config.company_name,
        interview_type=session.config.interview_type,
        notice=NOTICES[session.config.language],
        statistics=count_answers(session, answers),
        strengths=select_notes(answers, "strengths", MAX_STRENGTHS),
        priorities=priorities,
        more_priorities=open_count - len(priorities),
        communication=select_notes(answers, "communication", MAX_COMMUNICATION),
        practice_plan=build_practice_plan(session, answers, ranked),
        questions=questions
    )
