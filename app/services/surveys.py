"""Опросы: создание, черновик, публикация, закрытие, доступ владельца.

Правило домена: структура (вопросы и варианты) редактируется только в черновике.
После публикации меняется только статус — иначе ответы сиротеют.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.constants import STATUS_CLOSED, STATUS_DRAFT, STATUS_PUBLISHED
from app.db.models import Option, Question, Submission, Survey, User
from app.errors import Conflict, ForbiddenAction, NotFound, ValidationFailed
from app.schemas.survey import QuestionIn, SurveyIn
from app.security import new_public_token

log = logging.getLogger("app.surveys")


@dataclass(frozen=True)
class SurveySummary:
    survey: Survey
    questions: int
    responses: int


def _now() -> datetime:
    return datetime.now(timezone.utc)


def create_survey(session: Session, owner: User, payload: SurveyIn) -> Survey:
    survey = Survey(
        user_id=owner.id,
        title=payload.title,
        description=payload.description,
        public_token=new_public_token(),
        status=STATUS_DRAFT,
    )
    session.add(survey)
    session.flush()

    for index, question_in in enumerate(payload.questions):
        _append_question(session, survey, question_in, index)

    session.commit()
    session.refresh(survey)
    log.info("создан опрос id=%s, вопросов %s", survey.id, len(payload.questions))
    return survey


def _append_question(session: Session, survey: Survey, question_in: QuestionIn, index: int) -> Question:
    question = Question(
        survey_id=survey.id,
        text=question_in.text,
        kind=question_in.kind,
        required=question_in.required,
        position=index,
    )
    session.add(question)
    session.flush()
    for option_index, option_in in enumerate(question_in.options):
        session.add(Option(question_id=question.id, text=option_in.text, position=option_index))
    session.flush()
    return question


def list_surveys(session: Session, owner: User) -> list[SurveySummary]:
    counts = dict(
        session.execute(
            select(Submission.survey_id, func.count(Submission.id)).group_by(Submission.survey_id)
        ).all()
    )
    question_counts = dict(
        session.execute(
            select(Question.survey_id, func.count(Question.id)).group_by(Question.survey_id)
        ).all()
    )
    surveys = session.execute(
        select(Survey)
        .where(Survey.user_id == owner.id)
        .order_by(Survey.created_at.desc(), Survey.id.desc())
    ).scalars().all()
    return [
        SurveySummary(
            survey=survey,
            questions=question_counts.get(survey.id, 0),
            responses=counts.get(survey.id, 0),
        )
        for survey in surveys
    ]


def get_survey(session: Session, owner: User, survey_id: int) -> Survey:
    survey = session.execute(
        select(Survey)
        .where(Survey.id == survey_id)
        .options(selectinload(Survey.questions).selectinload(Question.options))
    ).scalar_one_or_none()

    if survey is None:
        raise NotFound("Опрос не найден.")
    if survey.user_id != owner.id:
        # Чужой опрос: не подтверждаем существование, но отвечаем 403 — так честнее в тестах.
        raise ForbiddenAction("Опрос принадлежит другому аккаунту.")
    return survey


def add_question(session: Session, survey: Survey, question_in: QuestionIn) -> Question:
    _require_draft(survey)
    next_position = session.execute(
        select(func.coalesce(func.max(Question.position), -1)).where(Question.survey_id == survey.id)
    ).scalar_one()
    question = _append_question(session, survey, question_in, int(next_position) + 1)
    session.commit()
    return question


def delete_question(session: Session, survey: Survey, question_id: int) -> None:
    _require_draft(survey)
    question = session.get(Question, question_id)
    if question is None or question.survey_id != survey.id:
        raise NotFound("Вопрос не найден.")
    session.delete(question)
    session.commit()


def publish(session: Session, survey: Survey) -> Survey:
    if survey.status == STATUS_PUBLISHED:
        return survey
    if survey.status == STATUS_CLOSED:
        raise Conflict("Закрытый опрос снова опубликовать нельзя — создайте копию.")

    questions_count = session.execute(
        select(func.count(Question.id)).where(Question.survey_id == survey.id)
    ).scalar_one()
    if not questions_count:
        raise ValidationFailed("В опросе нет ни одного вопроса — публиковать нечего.")

    survey.status = STATUS_PUBLISHED
    survey.published_at = _now()
    if not survey.public_token:
        survey.public_token = new_public_token()
    session.commit()
    session.refresh(survey)
    log.info("опрос id=%s опубликован", survey.id)
    return survey


def close(session: Session, survey: Survey) -> Survey:
    if survey.status != STATUS_PUBLISHED:
        raise Conflict("Закрыть можно только опубликованный опрос.")
    survey.status = STATUS_CLOSED
    survey.closed_at = _now()
    session.commit()
    session.refresh(survey)
    log.info("опрос id=%s закрыт", survey.id)
    return survey


def _require_draft(survey: Survey) -> None:
    if survey.status != STATUS_DRAFT:
        raise Conflict("Структуру можно менять только в черновике. Создайте копию или новый опрос.")
