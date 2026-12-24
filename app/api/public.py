"""JSON API публичного прохождения и статистики."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.orm import Session

from app.deps import get_session, require_user
from app.schemas.survey import SubmissionIn
from app.services import responses as responses_service
from app.services import stats as stats_service
from app.services import surveys as survey_service

public_router = APIRouter(prefix="/api/s", tags=["responses (API)"])
analytics_router = APIRouter(prefix="/api/surveys", tags=["analytics (API)"])


@public_router.post("/{token}/responses", status_code=201, summary="Отправить ответы")
def submit(
    token: str,
    payload: SubmissionIn,
    request: Request,
    response: Response,
    session: Session = Depends(get_session),
):
    survey = responses_service.find_by_public_token(session, token)
    respondent_token = request.cookies.get(f"resp_{survey.id}")
    submission = responses_service.submit_response(session, survey, payload, respondent_token)
    # Тот же механизм, что в HTML-форме: повтор с этого клиента отсечётся.
    response.set_cookie(
        f"resp_{survey.id}",
        submission.respondent_token,
        max_age=365 * 24 * 3600,
        httponly=True,
        samesite="lax",
        secure=request.app.state.settings.https_only,
    )
    return {"submission_id": submission.id, "created_at": submission.created_at.isoformat()}


@analytics_router.get("/{survey_id}/stats", summary="Статистика опроса")
def survey_stats(survey_id: int, request: Request, session: Session = Depends(get_session)):
    user = require_user(request, session)
    survey = survey_service.get_survey(session, user, survey_id)
    data = stats_service.survey_stats(session, survey)

    return {
        "survey_id": survey.id,
        "title": survey.title,
        "total_responses": data.total_responses,
        "average_answers": data.average_answers,
        "questions": [
            {
                "id": stat.question.id,
                "text": stat.question.text,
                "kind": stat.question.kind,
                "answered": stat.answered,
                "options": [
                    {"text": option.text, "count": option.count, "percent": option.percent}
                    for option in stat.options
                ],
                "texts": [text for _, text in stat.texts],
            }
            for stat in data.questions
        ],
        "recent": [
            {"submission_id": item.id, "created_at": item.created_at.isoformat()}
            for item in data.recent
        ],
    }
