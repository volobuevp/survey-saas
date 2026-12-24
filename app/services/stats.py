"""Статистика опроса: агрегаты в SQL, а не перебор строк в Python."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.constants import RECENT_SUBMISSIONS_LIMIT
from app.db.models import Answer, Option, Question, Submission, Survey


@dataclass
class OptionStat:
    text: str
    count: int
    percent: float


@dataclass
class QuestionStat:
    question: Question
    answered: int
    options: list[OptionStat] = field(default_factory=list)
    texts: list[tuple[datetime, str]] = field(default_factory=list)


@dataclass
class SurveyStats:
    total_responses: int
    questions: list[QuestionStat]
    recent: list[Submission]
    average_answers: float


def survey_stats(session: Session, survey: Survey) -> SurveyStats:
    total = session.execute(
        select(func.count(Submission.id)).where(Submission.survey_id == survey.id)
    ).scalar_one()

    answers_total = session.execute(
        select(func.count(Answer.id)).where(Answer.survey_id == survey.id)
    ).scalar_one()

    questions = session.execute(
        select(Question).where(Question.survey_id == survey.id).order_by(Question.position)
    ).scalars().all()

    question_stats: list[QuestionStat] = []
    for question in questions:
        if question.kind == "text":
            question_stats.append(_text_stats(session, question))
        else:
            question_stats.append(_choice_stats(session, question))

    recent = session.execute(
        select(Submission)
        .where(Submission.survey_id == survey.id)
        .order_by(Submission.created_at.desc(), Submission.id.desc())
        .limit(RECENT_SUBMISSIONS_LIMIT)
    ).scalars().all()

    return SurveyStats(
        total_responses=total,
        questions=question_stats,
        recent=list(recent),
        average_answers=round(answers_total / total, 1) if total else 0.0,
    )


def _choice_stats(session: Session, question: Question) -> QuestionStat:
    rows = session.execute(
        select(Option, func.count(Answer.id))
        .outerjoin(Answer, Answer.option_id == Option.id)
        .where(Option.question_id == question.id)
        .group_by(Option.id)
        .order_by(Option.position)
    ).all()

    answered = session.execute(
        select(func.count(func.distinct(Answer.submission_id))).where(
            Answer.question_id == question.id
        )
    ).scalar_one()

    options = [
        OptionStat(text=option.text, count=int(count), percent=_percent(int(count), int(answered)))
        for option, count in rows
    ]
    return QuestionStat(question=question, answered=int(answered), options=options)


def _text_stats(session: Session, question: Question) -> QuestionStat:
    answered = session.execute(
        select(func.count(func.distinct(Answer.submission_id))).where(
            Answer.question_id == question.id
        )
    ).scalar_one()

    rows = session.execute(
        select(Submission.created_at, Answer.text)
        .join(Submission, Submission.id == Answer.submission_id)
        .where(Answer.question_id == question.id)
        .order_by(Submission.created_at.desc(), Submission.id.desc())
        .limit(20)
    ).all()

    texts = [(created_at, text or "") for created_at, text in rows]
    return QuestionStat(question=question, answered=int(answered), texts=texts)


def _percent(part: int, whole: int) -> float:
    if whole <= 0:
        return 0.0
    return round(part / whole * 100, 1)
