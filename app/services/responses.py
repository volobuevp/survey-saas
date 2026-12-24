"""Публичное прохождение опроса: валидация ответов и одна транзакция на отправку."""

from __future__ import annotations

import logging

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.db.models import Answer, Question, Submission, Survey
from app.errors import Conflict, NotFound, ValidationFailed
from app.schemas.survey import SubmissionIn
from app.security import new_respondent_token

log = logging.getLogger("app.responses")


def find_by_public_token(session: Session, token: str) -> Survey:
    survey = session.execute(
        select(Survey)
        .where(Survey.public_token == token)
        .options(selectinload(Survey.questions).selectinload(Question.options))
    ).scalar_one_or_none()
    if survey is None:
        raise NotFound("Опрос по этой ссылке не найден.")
    return survey


def submit_response(
    session: Session, survey: Survey, payload: SubmissionIn, respondent_token: str | None
) -> Submission:
    if survey.status == "draft":
        raise Conflict("Опрос ещё не опубликован.")
    if survey.status == "closed":
        raise Conflict("Опрос закрыт — ответы больше не принимаются.")

    token = respondent_token or new_respondent_token()
    existing = session.execute(
        select(Submission.id).where(
            Submission.survey_id == survey.id, Submission.respondent_token == token
        )
    ).scalar_one_or_none()
    if existing is not None:
        raise Conflict("С этого браузера ответы уже отправлены. Спасибо!")

    questions = {question.id: question for question in survey.questions}
    errors = _validate_answers(payload, questions)
    if errors:
        raise ValidationFailed("Проверьте ответы.", details=errors)

    submission = Submission(survey_id=survey.id, respondent_token=token)
    session.add(submission)
    try:
        session.flush()
        for answer_in in payload.answers:
            question = questions[answer_in.question_id]
            if question.kind == "text":
                session.add(
                    Answer(
                        survey_id=survey.id,
                        submission_id=submission.id,
                        question_id=question.id,
                        text=answer_in.text.strip(),
                    )
                )
            else:
                for option_id in answer_in.option_ids or []:
                    session.add(
                        Answer(
                            survey_id=survey.id,
                            submission_id=submission.id,
                            question_id=question.id,
                            option_id=option_id,
                        )
                    )
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        log.warning("гонка при отправке ответов: %s", exc.orig)
        raise Conflict("Ответы уже отправлены с этого браузера.") from exc

    session.refresh(submission)
    log.info("опрос id=%s: получен ответ submission=%s", survey.id, submission.id)
    return submission


def _validate_answers(payload: SubmissionIn, questions: dict[int, Question]) -> dict[str, list[str]]:
    errors: dict[str, list[str]] = {}
    answered: set[int] = set()

    for answer in payload.answers:
        question = questions.get(answer.question_id)
        if question is None:
            errors[f"q_{answer.question_id}"] = ["Вопрос не относится к этому опросу."]
            continue
        if question.id in answered:
            errors[f"q_{question.id}"] = ["На этот вопрос ответ дан дважды."]
            continue

        field = f"q_{question.id}"
        if question.kind == "text":
            if not (answer.text and answer.text.strip()):
                errors[field] = ["Введите текст ответа."]
                continue
            if answer.option_ids:
                errors[field] = ["У текстового вопроса не может быть вариантов."]
                continue
        else:
            option_ids = answer.option_ids or []
            allowed = {option.id for option in question.options}
            if not option_ids:
                errors[field] = ["Выберите вариант ответа."]
                continue
            unknown = [option_id for option_id in option_ids if option_id not in allowed]
            if unknown:
                errors[field] = ["Выбран вариант из другого вопроса."]
                continue
            if question.kind == "single" and len(option_ids) != 1:
                errors[field] = ["В этом вопросе можно выбрать только один вариант."]
                continue
            if answer.text:
                errors[field] = ["У вопроса с выбором не должно быть текста."]
                continue

        answered.add(question.id)

    for question in questions.values():
        if question.required and question.id not in answered:
            errors.setdefault(f"q_{question.id}", ["Ответьте на обязательный вопрос."])

    return errors


def answers_by_question(session: Session, submission: Submission) -> dict[int, list[Answer]]:
    rows = session.execute(select(Answer).where(Answer.submission_id == submission.id)).scalars().all()
    grouped: dict[int, list[Answer]] = {}
    for answer in rows:
        grouped.setdefault(answer.question_id, []).append(answer)
    return grouped
