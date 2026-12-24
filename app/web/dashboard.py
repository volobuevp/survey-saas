"""Кабинет: список опросов, конструктор черновика, публикация, статистика."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import RedirectResponse
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.deps import get_session, set_flash
from app.errors import AppError
from app.rendering import render
from app.schemas.survey import QuestionIn, SurveyIn
from app.services import stats as stats_service
from app.services import surveys as survey_service
from app.web.common import public_url, user_or_401

router = APIRouter(tags=["cabinet"])


@router.get("/")
def root():
    return RedirectResponse("/dashboard", status_code=303)


@router.get("/dashboard")
def dashboard(request: Request, session: Session = Depends(get_session)):
    user = user_or_401(request, session)
    summaries = survey_service.list_surveys(session, user)
    return render(request, "surveys/dashboard.html", {"summaries": summaries})


@router.get("/surveys/new")
def new_survey_page(request: Request, session: Session = Depends(get_session)):
    user_or_401(request, session)
    return render(request, "surveys/new.html", {"title": "", "description": ""})


@router.post("/surveys")
def create_survey(
    request: Request,
    title: str = Form(""),
    description: str = Form(""),
    session: Session = Depends(get_session),
):
    user = user_or_401(request, session)
    try:
        payload = SurveyIn(title=title, description=description, questions=[])
    except ValidationError as exc:
        return render(
            request,
            "surveys/new.html",
            {"title": title, "description": description, "error": _first_error(exc)},
            status_code=422,
        )

    survey = survey_service.create_survey(session, user, payload)
    set_flash(request, "Черновик создан. Добавьте вопросы и опубликуйте.", "success")
    return RedirectResponse(f"/surveys/{survey.id}", status_code=303)


@router.get("/surveys/{survey_id}")
def edit_survey(
    request: Request, survey_id: int, session: Session = Depends(get_session)
):
    user = user_or_401(request, session)
    survey = survey_service.get_survey(session, user, survey_id)
    return render(
        request,
        "surveys/edit.html",
        {
            "survey": survey,
            "public_url": public_url(request, survey.public_token),
        },
    )


@router.post("/surveys/{survey_id}/questions")
def add_question(
    request: Request,
    survey_id: int,
    text: str = Form(""),
    kind: str = Form("single"),
    options: str = Form(""),
    session: Session = Depends(get_session),
):
    user = user_or_401(request, session)
    survey = survey_service.get_survey(session, user, survey_id)

    option_texts = [line.strip() for line in options.splitlines() if line.strip()]
    try:
        question_in = QuestionIn(
            text=text,
            kind=kind,
            options=[{"text": option} for option in option_texts],
        )
    except ValidationError as exc:
        set_flash(request, _first_error(exc))
        return RedirectResponse(f"/surveys/{survey.id}", status_code=303)

    survey_service.add_question(session, survey, question_in)
    set_flash(request, "Вопрос добавлен.", "success")
    return RedirectResponse(f"/surveys/{survey.id}", status_code=303)


@router.post("/surveys/{survey_id}/questions/{question_id}/delete")
def delete_question(
    request: Request,
    survey_id: int,
    question_id: int,
    session: Session = Depends(get_session),
):
    user = user_or_401(request, session)
    survey = survey_service.get_survey(session, user, survey_id)
    try:
        survey_service.delete_question(session, survey, question_id)
        set_flash(request, "Вопрос удалён.", "success")
    except AppError as exc:
        set_flash(request, exc.message)
    return RedirectResponse(f"/surveys/{survey.id}", status_code=303)


@router.post("/surveys/{survey_id}/publish")
def publish_survey(
    request: Request, survey_id: int, session: Session = Depends(get_session)
):
    user = user_or_401(request, session)
    survey = survey_service.get_survey(session, user, survey_id)
    try:
        survey_service.publish(session, survey)
        set_flash(request, "Опрос опубликован — ссылку можно отправлять.", "success")
    except AppError as exc:
        set_flash(request, exc.message)
    return RedirectResponse(f"/surveys/{survey.id}", status_code=303)


@router.post("/surveys/{survey_id}/close")
def close_survey(
    request: Request, survey_id: int, session: Session = Depends(get_session)
):
    user = user_or_401(request, session)
    survey = survey_service.get_survey(session, user, survey_id)
    try:
        survey_service.close(session, survey)
        set_flash(request, "Опрос закрыт, новые ответы не принимаются.", "success")
    except AppError as exc:
        set_flash(request, exc.message)
    return RedirectResponse(f"/surveys/{survey.id}", status_code=303)


@router.get("/surveys/{survey_id}/stats")
def survey_stats(
    request: Request, survey_id: int, session: Session = Depends(get_session)
):
    user = user_or_401(request, session)
    survey = survey_service.get_survey(session, user, survey_id)
    data = stats_service.survey_stats(session, survey)
    chart_data = [
        {
            "question": stat.question.text,
            "labels": [option.text for option in stat.options],
            "values": [option.count for option in stat.options],
        }
        for stat in data.questions
        if stat.options
    ]
    return render(
        request,
        "surveys/stats.html",
        {"survey": survey, "stats": data, "chart_data": chart_data},
    )


def _first_error(exc: ValidationError) -> str:
    error = exc.errors()[0]
    message = error.get("msg", "Недопустимое значение")
    if message.startswith("Value error, "):
        message = message.removeprefix("Value error, ")
    return message
