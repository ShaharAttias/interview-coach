"""Shared memory for one interview.

InterviewSession holds the state and enforces the rules. It never calls a model.
Every method checks that it is allowed before changing anything, so a rejected
call leaves the session exactly as it was.
"""
from dataclasses import dataclass, field
from enum import StrEnum
from threading import Lock
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, Field

from models import (
    AnalyzedAnswer,
    AnsweredQuestion,
    CoachAnalysis,
    InterviewConfig,
    InterviewPlan,
    Question,
)
from core.output_validation import is_similar

MAX_FOLLOW_UPS = 5


class SessionStatus(StrEnum):
    CREATED = "created"  # No plan yet
    AWAITING_ANSWER = "awaiting_answer"  # A question is shown
    ANALYZING = "analyzing"  # Answer saved, Coach analysis needed
    DECIDING = "deciding"  # Analysis saved, next question needed
    COMPLETED = "completed"


class SessionError(Exception):
    """The requested action is not allowed in the session's current state."""


class SessionNotFoundError(SessionError):
    """The session does not exist, was deleted or has expired."""


class InterviewView(BaseModel):
    """Everything the candidate may see during the interview.

    It has no field for Coach feedback, so feedback cannot be exposed by mistake.
    """

    session_id: str
    language: Literal["he", "en"]
    status: SessionStatus
    is_completed: bool
    current_question: Question | None = Field(
        description="The question to show. is_follow_up tells which kind it is. "
        "Null when the interview is completed."
    )
    completed_questions: int = Field(
        description="Original questions that are finished, including follow-ups."
    )
    total_questions: int = Field(description="Original questions in the plan.")
    answered_questions: int = Field(description="Original questions answered.")
    skipped_questions: int = Field(description="Original questions skipped.")
    follow_ups_asked: int
    recovery_available: bool = Field(
        description="True after a model failure: call /resume or /continue. "
        "While an answer is still being processed this is false."
    )


@dataclass(repr=False)  # Printing a session must not reveal the resume.
class InterviewSession:
    config: InterviewConfig
    owner: str = "local"  # The visitor who created it
    last_used: float = 0.0  # By the orchestrator's clock
    id: str = field(default_factory=lambda: uuid4().hex)
    status: SessionStatus = SessionStatus.CREATED
    plan: InterviewPlan | None = None

    current_question: Question | None = None
    original_index: int = 0  # Also the number of finished original questions

    # All of these use the question ID as the key.
    answers: dict[int, AnsweredQuestion] = field(default_factory=dict)
    analyses: dict[int, CoachAnalysis] = field(default_factory=dict)
    skipped_ids: set[int] = field(default_factory=set)

    follow_ups: list[Question] = field(default_factory=list)

    # Held while a request is processed, so two requests cannot overlap.
    lock: Lock = field(default_factory=Lock)

    def _require(self, status: SessionStatus) -> None:
        if self.status != status:
            raise SessionError(
                f"Not allowed while the interview is {self.status.value}"
            )

    def _require_current(self, question_id: int) -> None:
        """Reject repeated or late submissions for an earlier question."""
        self._require(SessionStatus.AWAITING_ANSWER)

        if question_id != self.current_question.id:
            raise SessionError("This is not the current question")

    def start(self, plan: InterviewPlan) -> None:
        self._require(SessionStatus.CREATED)
        self.plan = plan
        self.current_question = plan.questions[0]
        self.status = SessionStatus.AWAITING_ANSWER

    def record_answer(self, question_id: int, answer: str) -> None:
        self._require_current(question_id)

        if not answer.strip():
            raise SessionError("The answer is empty. Skip the question instead")

        self.answers[question_id] = AnsweredQuestion(
            question=self.current_question, answer=answer
        )
        self.status = SessionStatus.ANALYZING

    def skip(self, question_id: int) -> None:
        self._require_current(question_id)
        self.skipped_ids.add(question_id)
        self._advance()

    def record_analysis(self, analysis: CoachAnalysis) -> None:
        self._require(SessionStatus.ANALYZING)
        self.analyses[self.current_question.id] = analysis
        self.status = SessionStatus.DECIDING

    def can_follow_up(self) -> bool:
        # A follow-up always leads to the next original question, so each
        # original question gets at most one.
        return (
            self.status == SessionStatus.DECIDING
            and not self.current_question.is_follow_up
            and len(self.follow_ups) < MAX_FOLLOW_UPS
        )

    def was_asked(self, text: str) -> bool:
        """Check for the same question, or one with almost the same words."""
        return any(
            is_similar(text, question.text)
            for question in self.plan.questions + self.follow_ups
        )

    def ask_follow_up(self, text: str) -> None:
        if not self.can_follow_up():
            raise SessionError("A follow-up is not allowed here")

        if self.was_asked(text):
            raise SessionError("This question was already asked")

        used_ids = [q.id for q in self.plan.questions + self.follow_ups]

        follow_up = Question(
            id=max(used_ids) + 1,
            text=text,
            topic=self.current_question.topic,
            is_follow_up=True,
            parent_question_id=self.current_question.id
        )

        self.follow_ups.append(follow_up)
        self.current_question = follow_up
        self.status = SessionStatus.AWAITING_ANSWER

    def continue_to_next(self) -> None:
        self._require(SessionStatus.DECIDING)
        self._advance()

    def continue_without_analysis(self) -> None:
        """Move on after a failure. The answer is kept, without feedback."""
        if not self.needs_processing():
            raise SessionError("There is no failed step to pass")

        self._advance()

    def needs_processing(self) -> bool:
        return self.status in (SessionStatus.ANALYZING, SessionStatus.DECIDING)

    def _advance(self) -> None:
        self.original_index += 1

        if self.original_index < len(self.plan.questions):
            self.current_question = self.plan.questions[self.original_index]
            self.status = SessionStatus.AWAITING_ANSWER
        else:
            self.current_question = None
            self.status = SessionStatus.COMPLETED

    def earlier_answers(self) -> list[AnsweredQuestion]:
        """All answers except the one to the current question."""
        return [
            item for question_id, item in self.answers.items()
            if question_id != self.current_question.id
        ]

    def related_answers(self) -> list[AnsweredQuestion]:
        """Earlier answers on the current topic."""
        return [
            item for item in self.earlier_answers()
            if item.question.topic == self.current_question.topic
        ]

    def original_answer(self) -> AnalyzedAnswer | None:
        """What the current follow-up is about. None for an original question."""
        parent_id = self.current_question.parent_question_id

        if parent_id is None:
            return None

        answered = self.answers[parent_id]
        return AnalyzedAnswer(
            question=answered.question,
            answer=answered.answer,
            analysis=self.analyses[parent_id]
        )

    def view(self) -> InterviewView:
        question = self.current_question
        original_ids = {q.id for q in self.plan.questions} if self.plan else set()

        return InterviewView(
            session_id=self.id,
            language=self.config.language,
            status=self.status,
            is_completed=self.status == SessionStatus.COMPLETED,
            # A copy, so changing the view cannot change the session.
            current_question=question.model_copy() if question else None,
            completed_questions=self.original_index,
            total_questions=self.config.number_of_questions,
            answered_questions=len(original_ids & self.answers.keys()),
            skipped_questions=len(original_ids & self.skipped_ids),
            follow_ups_asked=len(self.follow_ups),
            # The lock is held while a request is working on the answer.
            recovery_available=(
                self.needs_processing() and not self.lock.locked()
            )
        )
