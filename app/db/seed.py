"""Демо-данные: два опроса и ответы, чтобы статистика и графики были живыми.

Запуск:  python -m app.db.seed
Повторный запуск ничего не дублирует — если демо-пользователь уже есть, скрипт выходит.
"""

from __future__ import annotations

import random
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings
from app.db.base import Base, create_engine_for, create_session_factory
from app.db.models import Answer, Option, Question, Submission, Survey, User
from app.schemas.survey import QuestionIn, SurveyIn
from app.security import hash_password, new_public_token
from app.services import responses as responses_service
from app.services import surveys as survey_service
from app.schemas.survey import SubmissionIn, AnswerIn

DEMO_EMAIL = "demo@example.com"
DEMO_PASSWORD = "demo12345"

SUPPLIER_SURVEY = SurveyIn(
    title="Оценка поставщика — IV квартал 2026",
    description="Анкета для оценки действующих поставщиков: сроки, качество, документы.",
    questions=[
        QuestionIn(text="Как оцениваете соблюдение сроков поставки?", kind="single",
                   options=[{"text": "Всегда в срок"}, {"text": "Иногда задержки"}, {"text": "Систематически опаздывают"}]),
        QuestionIn(text="Что нужно улучшить в первую очередь?", kind="multiple",
                   options=[{"text": "Сроки"}, {"text": "Качество документов"}, {"text": "Цена"}, {"text": "Упаковка"}]),
        QuestionIn(text="Качество сопроводительных документов", kind="single",
                   options=[{"text": "Отлично"}, {"text": "Есть замечания"}, {"text": "Много ошибок"}]),
        QuestionIn(text="Комментарий для закупок", kind="text"),
    ],
)

NPS_SURVEY = SurveyIn(
    title="NPS: удовлетворённость клиентов",
    description="Короткий опрос после проекта: порекомендуете ли нас коллегам.",
    questions=[
        QuestionIn(text="Насколько вероятно, что порекомендуете нас?", kind="single",
                   options=[{"text": "Точно да"}, {"text": "Скорее да"}, {"text": "Скорее нет"}, {"text": "Точно нет"}]),
        QuestionIn(text="Что понравилось больше всего?", kind="text"),
        QuestionIn(text="Что стоит улучшить?", kind="text"),
    ],
)

COMMENTS_SUPPLIER = [
    "Сроки держат, но накладные приходят с опечатками.",
    "Стабильно, вопросов нет.",
    "Просим заранее присылать график отгрузок.",
    "Цена выше рынка на 5–7%, обсуждаем.",
    "Упаковка приходит повреждённой в 1 из 10 поставок.",
]
COMMENTS_POSITIVE = [
    "Быстро отвечали на вопросы, всё по делу.",
    "Помогли с документами для банка.",
    "Понравился контроль сроков и отчёты.",
]
COMMENTS_NEGATIVE = [
    "Хотелось бы смету в Excel, а не PDF.",
    "Больше примеров в кейсах.",
    "Уточнить сроки на этапе согласования.",
]


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def seed(session: Session, settings: Settings, responses_count: int = 34, rng: random.Random | None = None) -> User:
    rng = rng or random.Random(42)
    existing = session.execute(select(User).where(User.email == DEMO_EMAIL)).scalar_one_or_none()
    if existing is not None:
        return existing

    user = User(
        email=DEMO_EMAIL,
        password_hash=hash_password(DEMO_PASSWORD, n=settings.scrypt_n, r=settings.scrypt_r, p=settings.scrypt_p),
    )
    session.add(user)
    session.commit()

    surveys: list[Survey] = []
    for payload in (SUPPLIER_SURVEY, NPS_SURVEY):
        survey = survey_service.create_survey(session, user, payload)
        survey_service.publish(session, survey)
        surveys.append(survey)

    for survey in surveys:
        _fill_responses(session, survey, responses_count, rng)
    return user


def _fill_responses(session: Session, survey: Survey, count: int, rng: random.Random) -> None:
    session.refresh(survey)
    questions = sorted(survey.questions, key=lambda item: item.position)
    for index in range(count):
        answers: list[AnswerIn] = []
        for question in questions:
            options = sorted(question.options, key=lambda item: item.position)
            if question.kind == "text":
                text = _pick_text(survey, question, rng)
                answers.append(AnswerIn(question_id=question.id, text=text))
            elif question.kind == "single":
                chosen = _weighted_single(options, rng)
                answers.append(AnswerIn(question_id=question.id, option_ids=[chosen.id]))
            else:
                chosen_many = rng.sample(options, k=rng.randint(1, min(3, len(options))))
                answers.append(
                    AnswerIn(question_id=question.id, option_ids=[option.id for option in chosen_many])
                )

        submission = responses_service.submit_response(
            session, survey, SubmissionIn(answers=answers), respondent_token=f"demo-{survey.id}-{index}-{rng.randrange(10**6)}"
        )
        # Разносим отправки по последним двум неделям — «Последние отправки» выглядят правдоподобно.
        stamp = _utcnow() - timedelta(days=rng.randint(0, 13), hours=rng.randint(0, 20))
        session.query(Submission).filter(Submission.id == submission.id).update({"created_at": stamp})
        session.commit()


def _weighted_single(options: list[Option], rng: random.Random) -> Option:
    # Первый вариант чаще — так распределение выглядит как жизнь, а не как генератор.
    weights = [max(1, len(options) - index) for index in range(len(options))]
    return rng.choices(options, weights=weights, k=1)[0]


def _pick_text(survey: Survey, question: Question, rng: random.Random) -> str:
    if "NPS" in survey.title:
        pool = COMMENTS_POSITIVE if question.position == 1 else COMMENTS_NEGATIVE
    else:
        pool = COMMENTS_SUPPLIER
    return rng.choice(pool)


def main() -> int:
    settings = Settings()
    engine = create_engine_for(settings.database_url)
    Base.metadata.create_all(engine)
    factory = create_session_factory(engine)
    session = factory()
    try:
        user = seed(session, settings)
        print(f"Демо-пользователь: {user.email} / {DEMO_PASSWORD}")
        print(f"Опросов: {len(user.surveys)}")
    finally:
        session.close()
        engine.dispose()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
