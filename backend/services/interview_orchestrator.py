"""Connects the agents to the session.

The orchestrator decides which agent to call next. The session decides what is
allowed. Results are saved after every model call, so a failure loses only the
call that failed.

Known limitations:
- Off-topic answers: the Interviewer may follow up on what the candidate said
  instead of returning to the original question.
- History tool: the model decides whether to use it. In the live smoke test it
  never did, so the tool is proven only by mocked tests.
- Repeated follow-ups: questions with almost the same words are blocked in Python,
  but the same question in completely different words is not.
- If the Coach recommends no follow-up, the Interviewer is not asked.
- Sessions are lost on restart, and stay in memory until then.
"""
import logging
from collections.abc import Iterator
from contextlib import contextmanager

from agents.coach_agent import analyze_answer
from services.feedback_report import FeedbackReport, build_report
from services.interview_session import (
    InterviewSession,
    InterviewView,
    SessionError,
    SessionNotFoundError,
    SessionStatus,
)
from agents.interviewer_agent import (
    build_follow_up_text,
    decide_follow_up,
    generate_interview_plan,
)
from models import CoachAnalysis, CoachContext, InterviewConfig

logger = logging.getLogger(__name__)


class InterviewOrchestrator:
    """Runs interviews that are kept in memory.

    Methods raise SessionError if the action is not allowed. If a model call
    fails they raise RuntimeError (including LLMError). The candidate's answer is
    already saved by then, so call resume() instead of submitting it again.
    """

    def __init__(self):
        self._sessions: dict[str, InterviewSession] = {}

    def create_session(self, config: InterviewConfig) -> str:
        # A copy, so later changes to config cannot affect this session.
        session = InterviewSession(config=config.model_copy())
        self._sessions[session.id] = session
        return session.id

    def start(self, session_id: str) -> InterviewView:
        """Generate the plan and show the first question. Safe to retry."""
        with self._locked(session_id) as session:
            if session.status != SessionStatus.CREATED:
                raise SessionError("The interview has already started")

            session.start(generate_interview_plan(session.config))
            return session.view()

    def submit_answer(
        self,
        session_id: str,
        question_id: int,
        answer: str
    ) -> InterviewView:
        with self._locked(session_id) as session:
            session.record_answer(question_id, answer)
            return self._process(session)

    def skip_question(self, session_id: str, question_id: int) -> InterviewView:
        """Move on without an answer. This makes no model calls."""
        with self._locked(session_id) as session:
            session.skip(question_id)
            return session.view()

    def resume(self, session_id: str) -> InterviewView:
        """Continue after a failed model call, from the step that failed."""
        with self._locked(session_id) as session:
            if not session.needs_processing():
                raise SessionError("There is nothing to resume")

            return self._process(session)

    def continue_without_analysis(self, session_id: str) -> InterviewView:
        """Pass a step that keeps failing. This makes no model calls."""
        with self._locked(session_id) as session:
            session.continue_without_analysis()
            return session.view()

    def get_report(self, session_id: str) -> FeedbackReport:
        return build_report(self._get(session_id))

    def delete_session(self, session_id: str) -> None:
        """Forget the session and all its personal information.

        This works even while an answer is being processed. That request then
        finishes on its own, and its result is not stored anywhere.
        """
        if self._sessions.pop(session_id, None) is None:
            raise SessionNotFoundError("Unknown session")

    def get_view(self, session_id: str) -> InterviewView:
        return self._get(session_id).view()

    def get_analyses(self, session_id: str) -> dict[int, CoachAnalysis]:
        """Return the Coach's feedback by question ID, after the interview."""
        session = self._get(session_id)

        if session.status != SessionStatus.COMPLETED:
            raise SessionError("Feedback is available after the interview")

        return dict(session.analyses)

    def _process(self, session: InterviewSession) -> InterviewView:
        """Run the steps that remain after an answer was saved."""
        context = CoachContext.from_config(session.config)

        if session.status == SessionStatus.ANALYZING:
            answered = session.answers[session.current_question.id]
            original = session.original_answer()
            # A follow-up is analyzed only against its own original answer.
            previous = [] if original else session.related_answers()
            session.record_analysis(
                analyze_answer(context, answered, previous, original)
            )

        follow_up = self._choose_follow_up(session, context)

        if follow_up and not session.was_asked(follow_up):
            session.ask_follow_up(follow_up)
        else:
            session.continue_to_next()

        logger.info(
            "Session %s: %s, %d of %d questions completed",
            session.id, session.status.value,
            session.original_index, session.config.number_of_questions
        )
        return session.view()

    def _choose_follow_up(
        self,
        session: InterviewSession,
        context: CoachContext
    ) -> str | None:
        question_id = session.current_question.id
        analysis = session.analyses[question_id]

        # Check the free conditions first, to avoid unnecessary model calls.
        if not analysis.follow_up_recommended or not session.can_follow_up():
            return None

        answered = session.answers[question_id]
        decision = decide_follow_up(
            context,
            answered,
            analysis,
            session.earlier_answers(),
            [question.text for question in session.follow_ups]
        )
        return build_follow_up_text(decision, context.language, answered)

    def _get(self, session_id: str) -> InterviewSession:
        session = self._sessions.get(session_id)

        if session is None:
            raise SessionNotFoundError("Unknown session")

        return session

    @contextmanager
    def _locked(self, session_id: str) -> Iterator[InterviewSession]:
        """Allow one request at a time, for example if a button is clicked twice."""
        session = self._get(session_id)

        if not session.lock.acquire(blocking=False):
            raise SessionError("The previous request is still being processed")

        try:
            yield session
        finally:
            session.lock.release()
