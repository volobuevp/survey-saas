"""JSON API кабинета: опросы, публикация, закрытие. Поверх тех же сервисов, что и HTML."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.db.models import Question, Survey
from app.deps import get_session, require_user
from app.schemas.survey import SurveyIn
from app.services import surveys as survey_service

router = APIRouter(prefix="/api/surveys", tags=["surveys (API)"])


@router.post("", status_code=201, summary="Создать опрос")
def create_survey(payload: SurveyIn, request: Request, session: Session = Depends(get_session)):
    user = require_user(request, session)
    survey = survey_service.create_survey(session, user, payload)
    return survey_payload(survey, with_questions=True)


@router.get("", summary="Список своих опросов")
def list_surveys(request: Request, session: Session = Depends(get_session)):
    user = require_user(request, session)
    return [
        {
            "id": item.survey.id,
            "title": item.survey.title,
            "status": item.survey.status,
            "questions": item.questions,
            "responses": item.responses,
            "public_url": str(request.base_url).rstrip("/") + f"/s/{item.survey.public_token}",
        }
        for item in survey_service.list_surveys(session, user)
    ]


@router.get("/{survey_id}", summary="Опрос с вопросами")
def get_survey(survey_id: int, request: Request, session: Session = Depends(get_session)):
    user = require_user(request, session)
    survey = survey_service.get_survey(session, user, survey_id)
    return survey_payload(survey, with_questions=True)


@router.post("/{survey_id}/publish", summary="Опубликовать опрос")
def publish(survey_id: int, request: Request, session: Session = Depends(get_session)):
    user = require_user(request, session)
    survey = survey_service.get_survey(session, user, survey_id)
    survey = survey_service.publish(session, survey)
    return survey_payload(survey, with_questions=False)


@router.post("/{survey_id}/close", summary="Закрыть опрос")
def close(survey_id: int, request: Request, session: Session = Depends(get_session)):
    user = require_user(request, session)
    survey = survey_service.get_survey(session, user, survey_id)
    survey = survey_service.close(session, survey)
    return survey_payload(survey, with_questions=False)


def survey_payload(survey: Survey, *, with_questions: bool) -> dict:
    payload = {
        "id": survey.id,
        "title": survey.title,
        "description": survey.description,
        "status": survey.status,
        "public_token": survey.public_token,
        "created_at": survey.created_at.isoformat(),
        "published_at": survey.published_at.isoformat() if survey.published_at else None,
        "closed_at": survey.closed_at.isoformat() if survey.closed_at else None,
    }
    if with_questions:
        payload["questions"] = [_question_payload(question) for question in survey.questions]
    return payload


def _question_payload(question: Question) -> dict:
    return {
        "id": question.id,
        "text": question.text,
        "kind": question.kind,
        "required": question.required,
        "position": question.position,
        "options": [{"id": option.id, "text": option.text} for option in question.options],
    }
