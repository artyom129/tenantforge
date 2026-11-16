<div align="center">

# TenantForge

**Мультитенантный бэкенд, который нужен любому B2B SaaS ещё до первой фичи.**

Организации, роли, приглашения, API-ключи, квоты тарифов, подписанные вебхуки оплаты и журнал аудита. Изоляция арендаторов встроена в каждый SQL-запрос.

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-async-009688?logo=fastapi&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-4169E1?logo=postgresql&logoColor=white)
![Redis](https://img.shields.io/badge/Redis-7-DC382D?logo=redis&logoColor=white)
![Tests](https://img.shields.io/badge/tests-128%20passing-2f7d4f)
![License](https://img.shields.io/badge/license-MIT-lightgrey)

[English](README.md) · **Русский** · [Қазақша](README.kk.md)

</div>

## Что внутри

| Область | Что есть |
|---|---|
| **Арендаторы** | Арендатор — это организация. Каждый запрос к её данным фильтруется по `organization_id` прямо в SQL; чужой получает `404`, без намёка, что запись существует. |
| **Вход** | Пароли на Argon2, короткие JWT, непрозрачные refresh-токены с ротацией, хранятся как хэши, выход и защита от повторного использования. |
| **Роли** | `OWNER`, `ADMIN`, `MEMBER` с явными правилами: владельца нельзя удалить, админ не может стать владельцем, участник не повысит сам себя. |
| **Приглашения** | Одноразовые токены, email должен совпасть с аккаунтом, принятие и членство фиксируются вместе. |
| **API-ключи** | Ключи `tf_live_` показываются один раз, хранятся как SHA-256, свой лимит запросов, учёт `last_used_at`. |
| **Квоты** | События использования только добавляются, итоги считаются по периоду, при записи блокируется строка, поэтому два запроса не потратят один и тот же остаток. |
| **Оплата** | Подписанные вебхуки в стиле Stripe, идемпотентные по ID события, обрабатываются воркером в порядке событий. |
| **Фоновые задачи** | Очередь в Redis с повторами (1, 2, 4 с), восстановлением незавершённых задач и списком «мёртвых» задач со скрытыми секретами. |
| **Эксплуатация** | ID запроса, структурные логи без учётных данных, метрики Prometheus, отдельные проверки liveness и readiness. |

## Архитектура

```mermaid
flowchart LR
    Client["Клиент / API-ключ"] --> API["FastAPI"]
    API --> PG[("PostgreSQL 16<br/>пользователи, арендаторы,<br/>использование, подписки, аудит")]
    API --> R[("Redis 7<br/>лимиты, очередь задач")]
    Provider["Платёжный провайдер"] -->|"подписанный вебхук"| API
    R --> W["Воркер"]
    W --> PG
    W --> DLQ["Список мёртвых задач"]
```

Маршруты проверяют вход и определяют вызывающего. Каждой бизнес-транзакцией владеет небольшой сервис. Всё долговременное лежит в PostgreSQL, Redis — расходная координация. Миграции выполняются отдельным шагом запуска, приложение само `create_all()` не вызывает.

## Что нового в этой версии

| Что | Как теперь работает |
|---|---|
| Квота учитывает статус подписки | Отменённая подписка считается по квоте `FREE`, пока её не продлят. Просроченная сохраняет тариф как льготный период. Сводка использования показывает тариф, который действует на самом деле. |
| События оплаты по порядку | Вебхук может содержать `created` (Unix-время). Событие старше последнего применённого к подписке помечается обработанным, записывается в аудит как `subscription.event_ignored` и подписку не меняет. Запоздавший `subscription.updated` больше не воскрешает отменённый тариф. |
| Миграция | `20261116_0002` добавляет `subscriptions.last_event_at`. |

## Роли

| Возможность | OWNER | ADMIN | MEMBER |
| --- | :---: | :---: | :---: |
| Читать организацию и проекты | ✓ | ✓ | ✓ |
| Менять настройки организации | ✓ | ✓ | |
| Создавать проекты и управлять ими | ✓ | ✓ | ✓ |
| Приглашать участников | ✓ | только участников | |
| Менять роли и удалять участников | ✓ | ограниченно | |
| Управлять API-ключами | ✓ | | |
| Читать журнал аудита | ✓ | ✓ | |
| Управлять подпиской | ✓ | | |
| Удалить организацию | ✓ | | |

## Тарифы и квоты

| Тариф | API-запросов в месяц |
| --- | ---: |
| `FREE` | 1 000 |
| `PRO` | 50 000 |
| `BUSINESS` | 500 000 |

`POST /organizations/{id}/usage/events` принимает API-ключ и записывает от 1 до 1000 запросов за вызов. При превышении поминутного лимита вернётся `429 rate_limit_exceeded`, при превышении месячной квоты — `429 quota_exceeded` с `Retry-After` до конца периода. Отклонённая запись ничего не сохраняет. `GET /organizations/{id}/usage` показывает тариф, израсходованное, лимит, остаток и точные границы периода.

## Вебхуки оплаты

```mermaid
sequenceDiagram
    participant P as Провайдер
    participant A as API
    participant DB as PostgreSQL
    participant W as Воркер
    P->>A: POST /webhooks/billing + Stripe-Signature
    A->>A: проверка HMAC и времени (5 мин)
    A->>DB: сохранить событие, уникально по ID
    A-->>P: 202 принято / дубликат
    A->>W: в очередь
    W->>DB: блокировка события и подписки
    W->>DB: применить, если новее last_event_at, отметить PROCESSED
```

Поддерживаются `subscription.created`, `subscription.updated`, `subscription.cancelled`, `invoice.payment_failed`. Повторная доставка возвращает сохранённый результат и не применяет изменение второй раз. Пример тела:

```json
{
  "id": "evt_123",
  "type": "subscription.updated",
  "created": 1763280000,
  "data": {"object": {"organization_id": "…", "plan": "PRO", "status": "ACTIVE"}}
}
```

Оплата здесь — адаптер для разработки, карты не списываются. `POST /organizations/{id}/subscription/change-plan` работает только при `APP_ENV` = `development` или `test`.

## Быстрый старт

```bash
cp .env.example .env          # PowerShell: Copy-Item .env.example .env
docker compose up --build
```

- API: <http://localhost:8000>, Swagger на `/docs`
- Метрики: `/metrics`, здоровье: `/health/live` и `/health/ready`

Compose поднимает PostgreSQL и Redis, ждёт их проверок, применяет миграции, запускает API, затем воркер. Перед тем как делиться окружением, смените оба секрета в `.env`.

Демо-данные (только локально):

```bash
docker compose run --rm api python scripts/seed_demo.py
```

| Роль | Email | Пароль |
| --- | --- | --- |
| OWNER | `owner@tenantforge.local` | `tenantforge-demo` |
| ADMIN | `admin@tenantforge.local` | `tenantforge-demo` |
| MEMBER | `member@tenantforge.local` | `tenantforge-demo` |

## Пример работы с API

```bash
curl -X POST localhost:8000/auth/register -H "Content-Type: application/json" \
  -d '{"email":"dev@example.com","password":"correct-horse-battery-staple"}'

TOKEN=$(curl -s -X POST localhost:8000/auth/login -H "Content-Type: application/json" \
  -d '{"email":"dev@example.com","password":"correct-horse-battery-staple"}' \
  | python -c "import json,sys; print(json.load(sys.stdin)['access_token'])")

ORG=$(curl -s -X POST localhost:8000/organizations -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" -d '{"name":"Example Labs","slug":"example-labs"}' \
  | python -c "import json,sys; print(json.load(sys.stdin)['id'])")

KEY=$(curl -s -X POST "localhost:8000/organizations/$ORG/api-keys" -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" -d '{"name":"usage-ingest"}' \
  | python -c "import json,sys; print(json.load(sys.stdin)['key'])")

curl -X POST "localhost:8000/organizations/$ORG/usage/events" -H "X-API-Key: $KEY" \
  -H "Content-Type: application/json" -d '{"quantity":25}'
```

| Область | Адреса |
| --- | --- |
| Вход | `POST /auth/register`, `/auth/login`, `/auth/refresh`, `/auth/logout`, `GET /auth/me` |
| Организации | `POST/GET /organizations`, `GET/PATCH/DELETE /organizations/{id}` |
| Участники | `GET /organizations/{id}/members`, `PATCH/DELETE …/members/{membership_id}` |
| Приглашения | `POST /organizations/{id}/invitations`, `POST /invitations/{token}/accept` |
| API-ключи | `POST/GET /organizations/{id}/api-keys`, `DELETE …/api-keys/{key_id}` |
| Проекты | `POST/GET /organizations/{id}/projects`, `GET/PATCH/DELETE …/projects/{project_id}` |
| Использование | `GET /organizations/{id}/usage`, `POST /organizations/{id}/usage/events` |
| Оплата | `GET /organizations/{id}/subscription`, `POST …/subscription/change-plan`, `POST /webhooks/billing` |
| Аудит | `GET /organizations/{id}/audit-log` |

## Тесты

```bash
python -m venv .venv
python -m pip install -e ".[dev]"
ruff check .
python -m pytest -q
```

128 тестов проходят примерно за 40 секунд на SQLite в памяти и FakeRedis. Ещё четыре требуют настоящего PostgreSQL для блокировок строк и конкурентной идемпотентности:

```bash
TEST_USE_EXTERNAL_SERVICES=1 \
DATABASE_URL=postgresql+asyncpg://tenantforge:tenantforge@localhost:5432/tenantforge_test \
REDIS_URL=redis://localhost:6379/0 \
python -m pytest -q
```

GitHub Actions запускает Ruff, применяет миграции к PostgreSQL и прогоняет весь набор с контейнерами PostgreSQL и Redis. Есть сокращения `make lint`, `make test`, `make migrate`, `make seed`, `make dev`, `make worker`.

## Безопасность

- Секреты по умолчанию отклоняются при `APP_ENV=production`.
- Токены приглашений, refresh-токены и полные API-ключи никогда не попадают в логи.
- Ошибки валидации и приложения отдаются в одном формате и не раскрывают трассировки.
- В метках метрик нет ID пользователей, организаций и запросов.
- Для боевого запуска: уникальные длинные `JWT_SECRET` и `BILLING_WEBHOOK_SECRET`, TLS на доверенном прокси, закрытая сеть для PostgreSQL и Redis.

## Структура

```text
app/
  api/              зависимости, роутер, маршруты
  core/             ошибки, логи запросов, метрики, константы
  infrastructure/   клиент Redis, ограничитель запросов, очередь
  models/           пользователи, арендаторы, ресурсы, оплата, аудит
  schemas/          модели запросов и ответов
  security/         пароли, JWT, непрозрачные токены, права
  services/         бизнес-операции и транзакции
  workers/          обработчики задач и процесс воркера
alembic/            миграции
scripts/            демо-данные
tests/              тесты API, сервисов, безопасности и инфраструктуры
```

## Компромиссы

- Фильтр по арендатору живёт в запросах приложения: его легко проверить и протестировать. Row-level security в PostgreSQL добавила бы второй слой ценой контекста арендатора на каждое соединение.
- Лимит с фиксированным окном прост и атомарен, но допускает всплеск на границе окна.
- Очередь на списках Redis восстанавливает задачи для одного воркера; для нескольких нужны аренды.
- Итоги использования считаются из сырых событий: это прозрачно, но при больших объёмах потребует свёрток.
- Оплата и почта сделаны адаптерами, поэтому локальный запуск не списывает деньги и не шлёт письма.

## Дальше

- Row-level security как дополнительная защита
- Настоящие провайдеры оплаты и почты
- Outbox для гарантированной публикации из базы в очередь
- Трассировка OpenTelemetry
- Свёртки использования, SSO, MFA, политики ротации ключей

## Автор

Koncha Artyom, [github.com/artyom129](https://github.com/artyom129). Беру фриланс по бэкенду.

## Лицензия

[MIT](LICENSE)
