"""Pydantic-схемы границы: типы, длины, обязательность. Смысловые правила — в сервисах."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.constants import (
    ANSWER_TEXT_MAX,
    DESCRIPTION_MAX,
    OPTION_TEXT_MAX,
    QUESTION_MAX_OPTIONS,
    QUESTION_MIN_OPTIONS,
    QUESTION_TEXT_MAX,
    SURVEY_MAX_QUESTIONS,
    TITLE_MAX,
)

Kind = Literal["single", "multiple", "text"]


class OptionIn(BaseModel):
    text: Annotated[str, Field(min_length=1, max_length=OPTION_TEXT_MAX)]

    @field_validator("text")
    @classmethod
    def strip_text(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Пустой вариант ответа")
        return cleaned


class QuestionIn(BaseModel):
    text: Annotated[str, Field(min_length=1, max_length=QUESTION_TEXT_MAX)]
    kind: Kind = "single"
    required: bool = True
    options: list[OptionIn] = Field(default_factory=list)

    @field_validator("text")
    @classmethod
    def strip_text(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Пустой текст вопроса")
        return cleaned

    @model_validator(mode="after")
    def check_options(self) -> "QuestionIn":
        cleaned = [option.text.lower() for option in self.options]
        if len(cleaned) != len(set(cleaned)):
            raise ValueError("Варианты ответа не должны повторяться")

        if self.kind == "text":
            if self.options:
                raise ValueError("У текстового вопроса не должно быть вариантов")
            return self

        if not QUESTION_MIN_OPTIONS <= len(self.options) <= QUESTION_MAX_OPTIONS:
            raise ValueError(
                f"У вопроса с выбором нужно от {QUESTION_MIN_OPTIONS} до {QUESTION_MAX_OPTIONS} вариантов"
            )
        return self


class SurveyIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    title: Annotated[str, Field(min_length=1, max_length=TITLE_MAX)]
    description: Annotated[str, Field(default="", max_length=DESCRIPTION_MAX)] = ""
    questions: list[QuestionIn] = Field(default_factory=list, max_length=SURVEY_MAX_QUESTIONS)


class RegisterIn(BaseModel):
    email: Annotated[str, Field(min_length=3, max_length=254)]
    password: Annotated[str, Field(min_length=8, max_length=128)]


class LoginIn(BaseModel):
    email: Annotated[str, Field(min_length=3, max_length=254)]
    password: Annotated[str, Field(min_length=1, max_length=128)]


class AnswerIn(BaseModel):
    question_id: int
    option_ids: list[int] | None = None
    text: str | None = None

    @model_validator(mode="after")
    def check_payload(self) -> "AnswerIn":
        has_options = bool(self.option_ids)
        has_text = bool(self.text and self.text.strip())
        if has_options == has_text:
            raise ValueError("Нужно указать либо варианты, либо текст — что-то одно")
        if self.option_ids and len(self.option_ids) != len(set(self.option_ids)):
            raise ValueError("Варианты ответа повторяются")
        if self.text is not None:
            cleaned = self.text.strip()
            if len(cleaned) > ANSWER_TEXT_MAX:
                raise ValueError(f"Текст длиннее {ANSWER_TEXT_MAX} символов")
            self.text = cleaned
        return self


class SubmissionIn(BaseModel):
    answers: list[AnswerIn] = Field(min_length=1)
