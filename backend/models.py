from typing import Annotated, Self, Literal
from pydantic import BaseModel, Field, model_validator, ConfigDict
from pydantic_core import PydanticCustomError

# The error type for a follow-up that nothing in the analysis supports. The Coach
# recognizes this type, because it can recover from this problem alone.
UNSUPPORTED_FOLLOW_UP = "unsupported_follow_up"


class Question(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    id: int
    text: str = Field(min_length=1)
    topic: str = Field(min_length=1)
    is_follow_up: bool = False
    parent_question_id: int | None = None

    @model_validator(mode="after")
    def validate_parent_question(self) -> Self:
        if self.is_follow_up and self.parent_question_id is None:
            raise ValueError(
                "Follow-up question must have a parent question"
            )

        if not self.is_follow_up and self.parent_question_id is not None:
            raise ValueError(
                "A regular question cannot have a parent question"
            )

        return self


class InterviewConfig(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    # The setup form has the same limits.
    company_name: str = Field(min_length=1, max_length=200)
    company_description: str = Field(min_length=1, max_length=3000)
    job_description: str = Field(min_length=1, max_length=15000)
    resume: str = Field(min_length=1, max_length=20000)

    language: Literal["he", "en"]
    interview_type: Literal["technical", "behavioral", "mixed"]

    number_of_questions: int = Field(ge=10, le=25)


class InterviewPlan(BaseModel):
    questions: list[Question] = Field(min_length=10, max_length=25)

    @model_validator(mode="after")
    def validate_questions(self) -> Self:
        ids = [question.id for question in self.questions]

        if len(ids) != len(set(ids)):
            raise ValueError("Question IDs must be unique")

        if any(question.is_follow_up for question in self.questions):
            raise ValueError(
                "Initial interview plan cannot contain follow-up questions"
            )

        return self


class CoachContext(BaseModel):
    """The only parts of the interview configuration that the Coach may see.

    The resume and company details are left out on purpose: they are used by the
    Interviewer, while the Coach judges only what was said in the interview.
    """

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    job_description: str = Field(min_length=1)
    language: Literal["he", "en"]
    interview_type: Literal["technical", "behavioral", "mixed"]

    @classmethod
    def from_config(cls, config: InterviewConfig) -> Self:
        return cls(
            job_description=config.job_description,
            language=config.language,
            interview_type=config.interview_type
        )


class AnsweredQuestion(BaseModel):
    """A question together with the candidate's transcribed answer."""

    model_config = ConfigDict(str_strip_whitespace=True)

    question: Question
    answer: str = Field(min_length=1)


class KnowledgeGap(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    topic: str = Field(min_length=1)
    explanation: str = Field(min_length=1)

    # "demonstrated": the answer says something incorrect.
    # "possible": something is missing or unclear, so we cannot be sure.
    certainty: Literal["demonstrated", "possible"]

    # The incorrect words. This ties a mistake to the answer that contains it.
    quote: Annotated[str, Field(min_length=1)] | None

    @model_validator(mode="after")
    def validate_quote(self) -> Self:
        if self.certainty == "demonstrated" and self.quote is None:
            raise ValueError("A demonstrated mistake needs a quote")

        if self.certainty == "possible":
            self.quote = None  # Something that is missing cannot be quoted.

        return self


# Personal details an answer can leave out. Fixed categories, unlike free text,
# leave the model no room to guess what the missing detail is.
MissingDetail = Literal["method", "diagnosis", "implementation", "result"]


class CoachAnalysis(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    # Fields have no defaults, so the model must state every one explicitly.
    strengths: list[Annotated[str, Field(min_length=1)]]
    knowledge_gaps: list[KnowledgeGap]
    communication_issues: list[Annotated[str, Field(min_length=1)]]

    # Kept apart so that general advice cannot be mistaken for real experience.
    experience_quotes: list[Annotated[str, Field(min_length=1)]]
    # Judged on the whole answer. Not attached to a quote on purpose: a detail
    # outside the quoted words would then look missing.
    missing_details: list[MissingDetail]
    suggested_answer: str = Field(min_length=1)

    # What to clarify. The Interviewer decides and writes the actual question.
    follow_up_recommended: bool
    follow_up_focus: Literal["knowledge", "experience"] | None

    @model_validator(mode="after")
    def validate_follow_up(self) -> Self:
        if self.follow_up_recommended != (self.follow_up_focus is not None):
            raise ValueError(
                "A follow-up focus is required only when one is recommended"
            )

        if self.follow_up_focus == "knowledge" and not self.knowledge_gaps:
            raise PydanticCustomError(
                UNSUPPORTED_FOLLOW_UP,
                "A knowledge follow-up needs a knowledge gap"
            )

        if self.follow_up_focus == "experience" and not self.missing_details:
            raise PydanticCustomError(
                UNSUPPORTED_FOLLOW_UP,
                "An experience follow-up needs a missing detail"
            )

        return self


class Concern(BaseModel):
    """One thing to improve in an answer, with an ID that other data can use."""

    id: str
    kind: Literal["mistake", "unclear", "missing_detail"]
    topic: str
    explanation: str | None = None  # Not used for a missing detail
    quote: str | None = None  # Only for a mistake
    detail: MissingDetail | None = None  # Only for a missing detail


def list_concerns(question: Question, analysis: CoachAnalysis) -> list[Concern]:
    """Give every concern an ID such as "q3-gap-1" or "q3-method".

    The IDs are not stored. The same analysis always produces the same ones.
    """
    gaps = [
        Concern(
            id=f"q{question.id}-gap-{number}",
            kind="mistake" if gap.certainty == "demonstrated" else "unclear",
            topic=gap.topic,
            explanation=gap.explanation,
            quote=gap.quote
        )
        for number, gap in enumerate(analysis.knowledge_gaps, start=1)
    ]
    details = [
        Concern(
            id=f"q{question.id}-{detail}",
            kind="missing_detail",
            topic=question.topic,
            detail=detail
        )
        for detail in dict.fromkeys(analysis.missing_details)
    ]
    return gaps + details


class ConcernUpdate(BaseModel):
    """What a follow-up answer changed about one concern from the original."""

    model_config = ConfigDict(str_strip_whitespace=True)

    concern_id: str
    status: Literal["resolved", "partially_resolved", "unresolved"]
    # The words in the follow-up answer that address the concern.
    evidence: Annotated[str, Field(min_length=1)] | None
    explanation: str = Field(min_length=1)


class FollowUpAnalysis(CoachAnalysis):
    """The analysis of a follow-up answer.

    The inherited fields describe only the follow-up answer. The analysis of the
    original answer is never changed: concern_updates are stored next to it.
    """

    concern_updates: list[ConcernUpdate]


class AnalyzedAnswer(AnsweredQuestion):
    """An original answer and its analysis, as context for its follow-up."""

    analysis: CoachAnalysis

    def concerns(self) -> list[Concern]:
        return list_concerns(self.question, self.analysis)


class FollowUpDecision(BaseModel):
    """The Interviewer's decision after reading one answer."""

    model_config = ConfigDict(str_strip_whitespace=True)

    # Internal explanation. It is never shown to the candidate.
    reason: str = Field(min_length=1)

    action: Literal["continue", "ask_knowledge", "ask_experience"]

    # The question to show. Python checks it before the candidate sees it.
    question: Annotated[str, Field(min_length=1, max_length=400)] | None

    # ask_experience: what the question is based on.
    quote: Annotated[str, Field(min_length=1)] | None
    missing_detail: MissingDetail | None

    @model_validator(mode="after")
    def validate_action_fields(self) -> Self:
        required = {
            "continue": set(),
            "ask_knowledge": {"question"},
            "ask_experience": {"question", "quote", "missing_detail"},
        }[self.action]

        provided = {
            name for name in ("question", "quote", "missing_detail")
            if getattr(self, name) is not None
        }

        if provided != required:
            raise ValueError("The follow-up fields do not match the action")

        return self
