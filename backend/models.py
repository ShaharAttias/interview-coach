from typing import Self, Literal
from pydantic import BaseModel, Field, model_validator, ConfigDict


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