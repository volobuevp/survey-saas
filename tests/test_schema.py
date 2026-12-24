"""Тесты на саму схему: ограничения БД должны ловить то, что не поймал сервис."""

from __future__ import annotations

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.db.models import Answer, Option, Question, Submission, Survey, User


def make_survey(db, email="owner@example.com", title="Опрос") -> Survey:
    user = User(email=email, password_hash="scrypt$test$hash")
    db.add(user)
    db.flush()
    survey = Survey(user_id=user.id, title=title, public_token=f"token-{email}", status="published")
    db.add(survey)
    db.flush()
    question = Question(survey_id=survey.id, text="Как дела?", kind="single", position=0)
    db.add(question)
    db.flush()
    option = Option(question_id=question.id, text="Хорошо", position=0)
    db.add(option)
    db.flush()
    submission = Submission(survey_id=survey.id, respondent_token="token-respondent-1")
    db.add(submission)
    db.flush()
    return survey


def test_foreign_keys_pragma_on(engine) -> None:
    with engine.connect() as conn:
        assert conn.execute(text("PRAGMA foreign_keys")).scalar() == 1


def test_cascade_delete_survey_cleans_everything(db, engine) -> None:
    survey = make_survey(db)
    db.delete(survey)
    db.commit()

    with engine.connect() as conn:
        for table in ("questions", "options", "submissions", "answers"):
            count = conn.execute(text(f"SELECT COUNT(*) FROM {table}")).scalar()
            assert count == 0, f"в {table} остались строки"


def test_answer_question_from_other_survey_rejected(db) -> None:
    survey_a = make_survey(db, email="a@example.com")
    survey_b = make_survey(db, email="b@example.com")

    submission_a = db.execute(
        text("SELECT id FROM submissions WHERE survey_id = :sid"), {"sid": survey_a.id}
    ).scalar()
    question_b = db.execute(
        text("SELECT id FROM questions WHERE survey_id = :sid"), {"sid": survey_b.id}
    ).scalar()

    db.add(Answer(survey_id=survey_a.id, submission_id=submission_a, question_id=question_b, text="подмена"))
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()


def test_answer_option_from_other_question_rejected(db) -> None:
    survey = make_survey(db)
    second_question = Question(survey_id=survey.id, text="Второй?", kind="single", position=1)
    db.add(second_question)
    db.flush()
    foreign_option = Option(question_id=second_question.id, text="Чужой вариант", position=0)
    db.add(foreign_option)
    db.flush()

    first_question = db.execute(
        text("SELECT id FROM questions WHERE survey_id = :sid ORDER BY position"), {"sid": survey.id}
    ).scalar()
    submission_id = db.execute(
        text("SELECT id FROM submissions WHERE survey_id = :sid"), {"sid": survey.id}
    ).scalar()

    db.add(
        Answer(
            survey_id=survey.id,
            submission_id=submission_id,
            question_id=first_question,
            option_id=foreign_option.id,
        )
    )
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()


def test_two_text_answers_same_question_rejected(db) -> None:
    survey = make_survey(db)
    question_id = db.execute(
        text("SELECT id FROM questions WHERE survey_id = :sid"), {"sid": survey.id}
    ).scalar()
    submission_id = db.execute(
        text("SELECT id FROM submissions WHERE survey_id = :sid"), {"sid": survey.id}
    ).scalar()

    db.add(Answer(survey_id=survey.id, submission_id=submission_id, question_id=question_id, text="раз"))
    db.commit()
    db.add(Answer(survey_id=survey.id, submission_id=submission_id, question_id=question_id, text="два"))
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()


def test_answer_requires_exactly_one_payload(db) -> None:
    survey = make_survey(db)
    question_id = db.execute(
        text("SELECT id FROM questions WHERE survey_id = :sid"), {"sid": survey.id}
    ).scalar()
    submission_id = db.execute(
        text("SELECT id FROM submissions WHERE survey_id = :sid"), {"sid": survey.id}
    ).scalar()

    db.add(Answer(survey_id=survey.id, submission_id=submission_id, question_id=question_id))
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()


def test_duplicate_respondent_token_rejected(db) -> None:
    survey = make_survey(db)
    db.add(Submission(survey_id=survey.id, respondent_token="token-respondent-1"))
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()


def test_status_check_constraint(db) -> None:
    user = User(email="status@example.com", password_hash="x")
    db.add(user)
    db.flush()
    db.add(Survey(user_id=user.id, title="Плохой статус", public_token="tok-bad", status="опубликован"))
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()
