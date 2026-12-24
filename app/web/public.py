"""Публичные страницы: опрос по ссылке и спасибо. Без входа в систему."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from fastapi.responses import RedirectResponse
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.deps import get_session
from app.errors import AppError, Conflict, NotFound
from app.rendering import render
from app.schemas.survey import AnswerIn, SubmissionIn
from app.services import responses as responses_service

router = APIRouter(tags=["public"])
COOKIE_PREFIX = "resp_"


@router.get("/s/{token}")
def public_survey(request: Request, token: str, session: Session = Depends(get_session)):
    survey = responses_service.find_by_public_token(session, token)
    return render(
        request,
        "public/survey.html",
        {"survey": survey, "errors": {}, "submitted_values": {}, "closed": survey.status != "published"},
    )


@router.post("/s/{token}")
async def submit_survey(
    request: Request, token: str, session: Session = Depends(get_session)
):
    survey = responses_service.find_by_public_token(session, token)
    if survey.status != "published":
        message = "Опрос ещё не опубликован." if survey.status == "draft" else "Опрос закрыт — ответы больше не принимаются."
        return render(
            request,
            "public/survey.html",
            {"survey": survey, "errors": {}, "submitted_values": {}, "closed": True, "notice": message},
            status_code=409,
        )

    form = await request.form()
    answers, submitted = _parse_answers(survey, form)
    if not answers:
        return render(
            request,
            "public/survey.html",
            {
                "survey": survey,
                "errors": {"_form": ["Отметьте хотя бы один ответ."]},
                "submitted_values": submitted,
                "closed": False,
            },
            status_code=422,
        )

    respondent_token = request.cookies.get(f"{COOKIE_PREFIX}{survey.id}")
    try:
        submission = responses_service.submit_response(
            session, survey, SubmissionIn(answers=answers), respondent_token
        )
    except AppError as exc:
        # Ошибки по полям показываем в форме; общий отказ — одним баннером сверху.
        return render(
            request,
            "public/survey.html",
            {
                "survey": survey,
                "errors": exc.details,
                "submitted_values": submitted,
                "closed": isinstance(exc, (Conflict, NotFound)),
                "notice": exc.message,
            },
            status_code=exc.status_code,
        )

    response = RedirectResponse(f"/s/{token}/thanks", status_code=303)
    response.set_cookie(
        f"{COOKIE_PREFIX}{survey.id}",
        submission.respondent_token,
        max_age=365 * 24 * 3600,
        httponly=True,
        samesite="lax",
        secure=request.app.state.settings.https_only,
    )
    return response


@router.get("/s/{token}/thanks")
def thanks(request: Request, token: str, session: Session = Depends(get_session)):
    survey = responses_service.find_by_public_token(session, token)
    return render(request, "public/thanks.html", {"survey": survey})


def _parse_answers(survey, form) -> tuple[list[AnswerIn], dict[int, list[str]]]:
    """Поля формы: q_<id>. Для multiple одно имя повторяется несколько раз."""
    answers: list[AnswerIn] = []
    submitted: dict[int, list[str]] = {}

    for question in survey.questions:
        field = f"q_{question.id}"
        raw_values = [value for value in form.getlist(field) if isinstance(value, str)]
        submitted[question.id] = raw_values
        if not raw_values:
            continue

        if question.kind == "text":
            text = raw_values[0].strip()
            if text:
                try:
                    answers.append(AnswerIn(question_id=question.id, text=text))
                except ValidationError:
                    continue
        else:
            option_ids = [int(value) for value in raw_values if value.isdigit()]
            if option_ids:
                try:
                    answers.append(AnswerIn(question_id=question.id, option_ids=option_ids))
                except ValidationError:
                    continue

    return answers, submitted
