"""Модели БД: User → Survey → Question → Option, Submission → Answer.

Целостность держится на уровне схемы, а не только сервисов:
- составные внешние ключи не дают положить ответ на вопрос из другого опроса
  и на вариант из другого вопроса;
- CHECK-ограничения повторяют правила валидации (последняя линия обороны);
- составные индексы/уникальности защищают от дублей при гонке.
"""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text as sa_text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.constants import (
    ANSWER_TEXT_MAX,
    DESCRIPTION_MAX,
    EMAIL_MAX,
    OPTION_TEXT_MAX,
    QUESTION_TEXT_MAX,
    TITLE_MAX,
)
from app.db.base import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(EMAIL_MAX), unique=True, index=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    surveys: Mapped[list["Survey"]] = relationship(
        back_populates="owner", cascade="all, delete-orphan", passive_deletes=True
    )

    __table_args__ = (CheckConstraint("length(trim(email)) > 0", name="email_not_empty"),)

    def __repr__(self) -> str:  # pragma: no cover — отладка
        return f"<User id={self.id} email={self.email!r}>"


class Survey(Base):
    __tablename__ = "surveys"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    title: Mapped[str] = mapped_column(String(TITLE_MAX), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    public_token: Mapped[str] = mapped_column(String(32), unique=True, index=True, nullable=False)
    status: Mapped[str] = mapped_column(String(16), default="draft", nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    owner: Mapped[User] = relationship(back_populates="surveys")
    questions: Mapped[list["Question"]] = relationship(
        back_populates="survey",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="Question.position",
    )

    __table_args__ = (
        CheckConstraint("status IN ('draft','published','closed')", name="status_valid"),
        CheckConstraint("length(trim(title)) > 0", name="title_not_empty"),
        CheckConstraint(f"length(title) <= {TITLE_MAX}", name="title_length"),
        CheckConstraint(f"length(description) <= {DESCRIPTION_MAX}", name="description_length"),
        UniqueConstraint("id", "user_id", name="uq_surveys_id_user"),
        {"sqlite_autoincrement": True},
    )

    @property
    def is_open(self) -> bool:
        return self.status == "published"

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Survey id={self.id} status={self.status} title={self.title!r}>"


class Question(Base):
    __tablename__ = "questions"

    id: Mapped[int] = mapped_column(primary_key=True)
    survey_id: Mapped[int] = mapped_column(ForeignKey("surveys.id", ondelete="CASCADE"), nullable=False)
    text: Mapped[str] = mapped_column(String(QUESTION_TEXT_MAX), nullable=False)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    required: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    position: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    survey: Mapped[Survey] = relationship(back_populates="questions")
    options: Mapped[list["Option"]] = relationship(
        back_populates="question",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="Option.position",
    )

    __table_args__ = (
        UniqueConstraint("id", "survey_id", name="uq_questions_id_survey"),
        UniqueConstraint("survey_id", "position", name="uq_questions_position"),
        CheckConstraint("kind IN ('single','multiple','text')", name="kind_valid"),
        CheckConstraint("length(trim(text)) > 0", name="text_not_empty"),
        CheckConstraint(f"length(text) <= {QUESTION_TEXT_MAX}", name="text_length"),
        CheckConstraint("position >= 0", name="position_non_negative"),
        {"sqlite_autoincrement": True},
    )


class Option(Base):
    __tablename__ = "options"

    id: Mapped[int] = mapped_column(primary_key=True)
    question_id: Mapped[int] = mapped_column(
        ForeignKey("questions.id", ondelete="CASCADE"), nullable=False
    )
    text: Mapped[str] = mapped_column(String(OPTION_TEXT_MAX), nullable=False)
    position: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    question: Mapped[Question] = relationship(back_populates="options")

    __table_args__ = (
        UniqueConstraint("id", "question_id", name="uq_options_id_question"),
        UniqueConstraint("question_id", "position", name="uq_options_position"),
        CheckConstraint("length(trim(text)) > 0", name="text_not_empty"),
        CheckConstraint(f"length(text) <= {OPTION_TEXT_MAX}", name="text_length"),
        CheckConstraint("position >= 0", name="position_non_negative"),
        {"sqlite_autoincrement": True},
    )


class Submission(Base):
    __tablename__ = "submissions"

    id: Mapped[int] = mapped_column(primary_key=True)
    survey_id: Mapped[int] = mapped_column(ForeignKey("surveys.id", ondelete="CASCADE"), nullable=False)
    respondent_token: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    __table_args__ = (
        UniqueConstraint("id", "survey_id", name="uq_submissions_id_survey"),
        UniqueConstraint("survey_id", "respondent_token", name="uq_submissions_respondent"),
        CheckConstraint("length(respondent_token) >= 8", name="respondent_token_length"),
        Index("ix_submissions_survey_created", "survey_id", "created_at"),
        {"sqlite_autoincrement": True},
    )


class Answer(Base):
    __tablename__ = "answers"

    id: Mapped[int] = mapped_column(primary_key=True)
    survey_id: Mapped[int] = mapped_column(Integer, nullable=False)
    submission_id: Mapped[int] = mapped_column(Integer, nullable=False)
    question_id: Mapped[int] = mapped_column(Integer, nullable=False)
    option_id: Mapped[int | None] = mapped_column(Integer)
    text: Mapped[str | None] = mapped_column(Text)

    __table_args__ = (
        ForeignKeyConstraint(
            ["submission_id", "survey_id"],
            ["submissions.id", "submissions.survey_id"],
            ondelete="CASCADE",
            name="fk_answers_submission",
        ),
        ForeignKeyConstraint(
            ["question_id", "survey_id"],
            ["questions.id", "questions.survey_id"],
            ondelete="CASCADE",
            name="fk_answers_question",
        ),
        ForeignKeyConstraint(
            ["option_id", "question_id"],
            ["options.id", "options.question_id"],
            ondelete="RESTRICT",
            name="fk_answers_option",
        ),
        CheckConstraint("(option_id IS NULL) + (text IS NULL) = 1", name="answer_one_of"),
        CheckConstraint(
            f"text IS NULL OR (length(text) BETWEEN 1 AND {ANSWER_TEXT_MAX})", name="answer_text_length"
        ),
        UniqueConstraint("submission_id", "question_id", "option_id", name="uq_answers_option_once"),
        Index("ix_answers_question", "question_id"),
        Index("ix_answers_option", "option_id"),
        Index(
            "uq_answers_text_once",
            "submission_id",
            "question_id",
            unique=True,
            sqlite_where=sa_text("option_id IS NULL"),
        ),
        {"sqlite_autoincrement": True},
    )
