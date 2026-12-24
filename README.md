# Survey SaaS — сервис опросов (учебный проект Zerocoder)

Мини-SaaS для создания опросов: конструктор, публичные ссылки без регистрации, сбор ответов,
статистика с графиками. Итоговый проект карьерного блока «Практика. Блок 1» — Задание 9 (⭐⭐⭐⭐).

**Стек:** Python 3.12, FastAPI, SQLAlchemy 2.0, SQLite, Jinja2, Chart.js (локально), pytest.

![Дашборд](docs/screenshots/02-dashboard.png)

## Что умеет

- **Аккаунты:** регистрация и вход, пароль — scrypt с солью, сессия в подписанной cookie.
- **Конструктор:** опрос создаётся черновиком, вопросы добавляются по одному — три типа:
  один вариант, несколько вариантов, текстовый ответ.
- **Публикация:** уникальная ссылка вида `/s/a82jd92k…` (128 бит энтропии), прохождение **без регистрации**.
- **Ответы:** серверная валидация (обязательные, чужие варианты, пустой текст, лимиты), одна отправка
  с браузера — повтор блокируется cookie-меткой респондента.
- **Статистика:** количество ответов, распределение по вариантам с графиком, последние отправки,
  все текстовые ответы, «ответов на респондента».
- **Жизненный цикл:** черновик → опубликован → закрыт. Структура меняется только в черновике —
  чтобы ответы не осиротели.
- **Ошибки:** HTML-страницы 401/403/404/409/422/500 для людей, JSON-конверт для `/api/*`,
  `request_id` в ответе и логах, полный трейсбек — только в `logs/errors.log`.

| Экран | Скриншот |
|---|---|
| Вход | ![](docs/screenshots/01-login.png) |
| Конструктор опубликованного опроса | ![](docs/screenshots/04-editor.png) |
| Публичная форма | ![](docs/screenshots/05-public-form.png) |
| Статистика с графиками | ![](docs/screenshots/03-stats.png) |
| Страница ошибки (с кодом обращения) | ![](docs/screenshots/07-error-404.png) |

## Почему выбран этот кейс

Задание 9 — единственное в списке, где сходятся все темы модулей: веб-сервис, база со связями,
внешний публичный маршрут без авторизации, генерация ссылок и аналитика. Для моей работы это
не учебная абстракция: сбор обратной связи от поставщиков и клиентов в закупках и продажах
обычно живёт в Excel и теряется — я хотел довести сервис до состояния, когда его можно показывать
заказчику как готовый продукт, а не как домашнюю работу. Дополнительно это проверка на зрелость:
публичная форма без авторизации — самое уязвимое место любого SaaS, и вся защита здесь видна.

## Быстрый старт (Windows)

```powershell
git clone https://github.com/volobuevp/survey-saas.git
cd survey-saas
python -m venv venv
venv\Scripts\python.exe -m pip install -r requirements.txt
copy .env.example .env          # вписать SECRET_KEY: python -c "import secrets; print(secrets.token_urlsafe(32))"
.\run.ps1
```

Откройте http://127.0.0.1:8000 — регистрация, создание опроса, публикация.
Документация API: http://127.0.0.1:8000/api/docs

Демо-данные (два опроса и 34 ответа каждый):

```powershell
venv\Scripts\python.exe -m app.db.seed
# demo@example.com / demo12345
```

Тесты:

```powershell
venv\Scripts\python.exe -m pip install -r requirements-dev.txt
venv\Scripts\python.exe -m pytest -q
```

## Структура проекта

```
app/
├── factory.py          # create_app(settings): сборка приложения, middleware, роутеры
├── main.py             # точка входа uvicorn (app.main:app)
├── config.py           # настройки из .env (pydantic-settings), проверка ключа и параметров
├── constants.py        # единые лимиты полей: Pydantic, CHECK в БД и maxlength в шаблонах берут отсюда
├── security.py         # scrypt-хеширование, генерация токенов
├── errors.py           # доменные исключения (401/403/404/409/422/503)
├── handlers.py         # глобальные обработчики: HTML-страницы и JSON-конверт, request_id
├── rendering.py        # render() шаблонов и конверт ошибок
├── deps.py             # зависимости FastAPI: сессия БД, текущий пользователь, flash
├── logging_config.py   # консоль + logs/app.log + logs/errors.log
├── db/
│   ├── base.py         # engine, PRAGMA (foreign_keys, WAL, busy_timeout), session factory
│   ├── models.py       # User → Survey → Question → Option, Submission → Answer
│   └── seed.py         # демо-данные
├── schemas/survey.py   # Pydantic-схемы входа (опрос, ответы)
├── services/
│   ├── auth.py         # регистрация/вход, защита от утечки существования email
│   ├── surveys.py      # создание, публикация, закрытие, права владельца
│   ├── responses.py    # валидация ответов и отправка одной транзакцией
│   └── stats.py        # агрегаты для статистики
├── api/                # JSON: surveys.py, public.py (responses + analytics)
├── web/                # HTML: auth.py, dashboard.py, public.py, common.py
├── templates/          # base, auth/, surveys/, public/, errors/
└── static/             # style.css, survey.js, vendor/chart.umd.min.js
tests/                  # 62 теста: схема, авторизация, конструктор, публичная форма, API, ошибки
docs/screenshots/       # скриншоты для README и сдачи
run.ps1                 # запуск одной командой
```

## Модель данных

```
users ─1:N─ surveys ─1:N─ questions ─1:N─ options
                │              │
                └─1:N─ submissions ─1:N─ answers ──(option_id)──┘
```

Что держит БД, а не только код:

- **составные внешние ключи** — нельзя сохранить ответ на вопрос из другого опроса
  (`answers(question_id, survey_id) → questions(id, survey_id)`) или на вариант из другого вопроса;
- `UNIQUE(submission_id, question_id, option_id)` — один вариант нельзя выбрать дважды;
- частичный уникальный индекс `WHERE option_id IS NULL` — ровно один текстовый ответ на вопрос;
- `CHECK ((option_id IS NULL) + (text IS NULL) = 1)` — либо вариант, либо текст;
- `UNIQUE(survey_id, respondent_token)` — повторная отправка с того же браузера;
- `ON DELETE CASCADE` + `PRAGMA foreign_keys=ON` на каждом соединении — удаление опроса чистит всё.

## HTTP-маршруты

| Метод | Путь | Назначение |
|---|---|---|
| GET | `/` | редирект на дашборд |
| GET/POST | `/register`, `/login`, `/logout` | аккаунт и сессия |
| GET | `/dashboard` | список опросов |
| GET/POST | `/surveys` | создание черновика |
| GET | `/surveys/{id}` | конструктор, публичная ссылка |
| POST | `/surveys/{id}/questions` | добавить вопрос |
| POST | `/surveys/{id}/questions/{qid}/delete` | удалить вопрос (только черновик) |
| POST | `/surveys/{id}/publish`, `/close` | публикация и закрытие |
| GET | `/surveys/{id}/stats` | статистика |
| GET/POST | `/s/{token}` | публичная форма и отправка |
| GET | `/s/{token}/thanks` | подтверждение |
| POST | `/api/surveys` | создать опрос (JSON) |
| GET | `/api/surveys`, `/api/surveys/{id}` | список и детали |
| POST | `/api/surveys/{id}/publish`, `/close` | статусы |
| GET | `/api/surveys/{id}/stats` | статистика в JSON (для графиков и интеграций) |
| POST | `/api/s/{token}/responses` | отправка ответов из внешней системы |
| GET | `/health`, `/api/docs` | живость и OpenAPI |

## Обработка ошибок

| Ситуация | Ответ |
|---|---|
| Нет сессии, веб | редирект на `/login?next=…` |
| Нет сессии, API | 401 `{"error": {"code": "auth_required"}}` |
| Чужой опрос | 403, чужой ресурс не подтверждаем содержимым |
| Неизвестный токен | 404 с подсказкой проверить ссылку |
| Невалидные ответы | 422, ошибки по полям `q_<id>` |
| Повторная отправка | 409 «с этого браузера ответы уже отправлены» |
| Необработанное исключение | 500 + `request_id`, трейсбек только в `logs/errors.log` |

Пример конверта:

```json
{
  "error": {"code": "validation_error", "message": "Проверьте заполнение полей.",
            "details": {"title": ["Обязательное поле."]}},
  "request_id": "8af3859eec14"
}
```

## Решения, которые стоит знать

- **Правка структуры только в черновике.** После публикации меняется только статус: иначе удаление
  вопроса делает ответы бессмысленными. Закрыть можно опубликованный, переопубликовать закрытый — нет.
- **Курс на «один браузер — один ответ».** Это best effort: cookie чистится. Полноценная защита —
  авторизация респондента или токен-ссылка на человека, для MVP consciously нет.
- **Chart.js лежит локально** (`static/vendor/`), а не тянется с CDN: демо работает без интернета.
- **SQLite с WAL, busy_timeout и `check_same_thread=False`** — приложение переживает параллельные запросы;
  переезд на PostgreSQL — смена `DATABASE_URL` и `psycopg`.
- **Пароль — scrypt из stdlib.** На Windows бинарные bcrypt/argon2 ломаются чаще, чем хочется;
  формат хеша версионирован (`scrypt$n$r$p$salt$hash`), параметры поднять можно без миграции.

## Тесты

`pytest -q` — 62 теста: ограничения БД (каскады, подмена вопроса/варианта, дубль текста), авторизация
и подмена cookie, конструктор и блокировка после публикации, публичная форма (валидация, дубли,
закрытый и черновой опрос), JSON API, обработчики ошибок и запись 500 в `errors.log`.

## Что дальше (осознанно не в MVP)

CSV-экспорт ответов, QR-код к ссылке, редактирование после публикации с версионированием,
командные аккаунты, лимиты и тарифы, PostgreSQL и Alembic, деплой за nginx.
