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

    company_name: str = Field(min_length=1)
    company_description: str = Field(min_length=1)
    job_description: str = Field(min_length=1)
    resume: str = Field(min_length=1)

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


# Personal details an answer can leave out. Fixed categories, unlike free text,
# leave the model no room to guess what the missing detail is.
MissingDetail = Literal["method", "diagnosis", "implementation", "result"]


class DemonstratedExperience(BaseModel):
    """Experience in the candidate's own words, and what they left out."""

    model_config = ConfigDict(str_strip_whitespace=True)

    quote: str = Field(min_length=1)
    missing_details: list[MissingDetail]


class CoachAnalysis(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    # Fields have no defaults, so the model must state every one explicitly.
    strengths: list[Annotated[str, Field(min_length=1)]]
    knowledge_gaps: list[KnowledgeGap]
    communication_issues: list[Annotated[str, Field(min_length=1)]]

    # Kept apart so that general advice cannot be mistaken for real experience.
    demonstrated_experience: list[DemonstratedExperience]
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

        if self.follow_up_focus == "experience" and not any(
            experience.missing_details
            for experience in self.demonstrated_experience
        ):
            raise PydanticCustomError(
                UNSUPPORTED_FOLLOW_UP,
                "An experience follow-up needs a missing detail"
            )

        return self


class FollowUpDecision(BaseModel):
    """The Interviewer's decision after reading one answer."""

    model_config = ConfigDict(str_strip_whitespace=True)

    # Internal explanation. It is never shown to the candidate.
    reason: str = Field(min_length=1)

    action: Literal["continue", "ask_knowledge", "ask_experience"]

    # ask_knowledge: the model writes the question.
    knowledge_question: Annotated[str, Field(min_length=1)] | None

    # ask_experience: the model picks these and Python writes the question.
    quote: Annotated[str, Field(min_length=1)] | None
    missing_detail: MissingDetail | None

    @model_validator(mode="after")
    def validate_action_fields(self) -> Self:
        required = {
            "continue": set(),
            "ask_knowledge": {"knowledge_question"},
            "ask_experience": {"quote", "missing_detail"},
        }[self.action]

        provided = {
            name for name in ("knowledge_question", "quote", "missing_detail")
            if getattr(self, name) is not None
        }

        if provided != required:
            raise ValueError("The follow-up fields do not match the action")

        return self
