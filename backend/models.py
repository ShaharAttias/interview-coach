from typing import Self

from pydantic import BaseModel, model_validator


class Question(BaseModel):
    id: int
    text: str
    topic: str
    is_follow_up: bool = False
    parent_question_id: int | None = None

    @model_validator(mode="after")
    def validate_parent_question(self) -> Self:
        if self.is_follow_up and self.parent_question_id is None:
            raise ValueError("parent_question_id is required when is_follow_up is True")
        if not self.is_follow_up and self.parent_question_id is not None:
            raise ValueError("parent_question_id must be None when is_follow_up is False")
        return self
