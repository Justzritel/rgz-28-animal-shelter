# Приют для животных

[![CI/CD](https://github.com/Justzritel/rgz-28-animal-shelter/actions/workflows/pipeline.yml/badge.svg)](https://github.com/Justzritel/rgz-28-animal-shelter/actions/workflows/pipeline.yml)

Расчётно-графическое задание по дисциплине «Разработка программных приложений», вариант 28. Приложение обрабатывает заявки на усыновление.

## Запуск

Скопируйте `.env.example` в `.env` и задайте своё значение переменной `POSTGRES_PASSWORD`. Для CI и временного развёртывания используется одноимённый секрет GitHub Actions.

```sh
cp .env.example .env
docker compose up -d --build
curl http://localhost:8000/health
docker compose down
```

Пример создания заявки:

```sh
curl -X POST http://localhost:8000/api/v1/adoption-requests \
  -H "Content-Type: application/json" \
  -H "X-Role: candidate" \
  -H "X-Actor: Иван" \
  -d '{"candidate_name":"Иван","candidate_age":25,"phone":"+7 900 000 00 00","animal_name":"Марта","housing_confirmed":true}'
```

Схема базы создаётся сервисом `migrate`. Все операции API доступны в [Swagger UI](http://localhost:8000/docs). При создании и выполнении действий передавайте имя исполнителя в `X-Actor`, а роль в `X-Role`. Коды ролей — `candidate`, `curator`, `volunteer`, `vet`, `system`. Для записи результата проверки передайте `result`, при повторной отправке черновика можно исправить поля заявки.

## Проверки

Для локального запуска проверок с Python 3.12 задайте `POSTGRES_PASSWORD` для доступной базы PostgreSQL 16 `shelter` с пользователем `postgres` и при необходимости укажите `POSTGRES_HOST`. Порт базы — 5432.

```sh
python -m pip install -r requirements.txt
python -m scripts.create_schema
ruff check
python -m pytest -q
```

[BPMN](docs/process.png) · [Диаграмма состояний](docs/states.png) · [Таблица переходов](docs/transitions.md)
