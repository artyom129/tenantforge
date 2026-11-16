<div align="center">

# TenantForge

**Кез келген B2B SaaS-қа алғашқы функциядан бұрын керек мультитенантты бэкенд.**

Ұйымдар, рөлдер, шақырулар, API кілттері, тариф квоталары, қол қойылған төлем вебхуктары және аудит журналы. Тенанттарды оқшаулау әр SQL сұранысына енгізілген.

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-async-009688?logo=fastapi&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-4169E1?logo=postgresql&logoColor=white)
![Redis](https://img.shields.io/badge/Redis-7-DC382D?logo=redis&logoColor=white)
![Tests](https://img.shields.io/badge/tests-128%20passing-2f7d4f)
![License](https://img.shields.io/badge/license-MIT-lightgrey)

[English](README.md) · [Русский](README.ru.md) · **Қазақша**

</div>

## Ішінде не бар

| Бағыт | Не бар |
|---|---|
| **Тенанттар** | Тенант — ұйым. Оның деректеріне әр сұраныс SQL ішінде `organization_id` бойынша сүзіледі; бөтен адам жазбаның бар екенін білдірмейтін `404` алады. |
| **Кіру** | Argon2 құпиясөздері, қысқа JWT, ротацияланатын мөлдір емес refresh-токендер хэш түрінде сақталады, шығу және қайта пайдаланудан қорғау. |
| **Рөлдер** | `OWNER`, `ADMIN`, `MEMBER` нақты ережелермен: иені жою мүмкін емес, админ ие бола алмайды, мүше өзін көтере алмайды. |
| **Шақырулар** | Бір реттік токендер, email аккаунтпен сәйкес болуы керек, қабылдау мен мүшелік бірге бекітіледі. |
| **API кілттері** | `tf_live_` кілттері бір рет көрсетіледі, SHA-256 ретінде сақталады, жеке сұраныс лимиті, `last_used_at` есебі. |
| **Квоталар** | Пайдалану оқиғалары тек қосылады, қорытынды кезең бойынша есептеледі, жазу кезінде жол құлыпталады, сондықтан екі сұраныс бір қалдықты жұмсай алмайды. |
| **Төлем** | Stripe стиліндегі қол қойылған вебхуктар, оқиға ID-і бойынша идемпотентті, воркер оқиғалар ретімен өңдейді. |
| **Фондық тапсырмалар** | Redis кезегі қайталаулармен (1, 2, 4 с), аяқталмаған тапсырмаларды қалпына келтіру және құпиялары жасырылған «өлі» тапсырмалар тізімі. |
| **Пайдалану** | Сұраныс ID-і, тіркелгі деректерінсіз құрылымды логтар, Prometheus метрикалары, бөлек liveness және readiness тексерістері. |

## Архитектура

```mermaid
flowchart LR
    Client["Клиент / API кілті"] --> API["FastAPI"]
    API --> PG[("PostgreSQL 16<br/>пайдаланушылар, тенанттар,<br/>пайдалану, жазылымдар, аудит")]
    API --> R[("Redis 7<br/>лимиттер, тапсырмалар кезегі")]
    Provider["Төлем провайдері"] -->|"қол қойылған вебхук"| API
    R --> W["Воркер"]
    W --> PG
    W --> DLQ["Өлі тапсырмалар тізімі"]
```

Маршруттар кірісті тексеріп, шақырушыны анықтайды. Әр бизнес-транзакцияға шағын сервис жауап береді. Барлық тұрақты деректер PostgreSQL-де, Redis — уақытша үйлестіру. Миграциялар іске қосудың бөлек қадамында орындалады, қосымша өзі `create_all()` шақырмайды.

## Осы нұсқада не жаңа

| Не | Қазір қалай жұмыс істейді |
|---|---|
| Квота жазылым күйін ескереді | Тоқтатылған жазылым жаңартылғанша `FREE` квотасымен есептеледі. Мерзімі өткені тарифін жеңілдік кезеңі ретінде сақтайды. Пайдалану қорытындысы шын мәнінде қолданылатын тарифті көрсетеді. |
| Төлем оқиғалары ретімен | Вебхукта `created` (Unix уақыты) болуы мүмкін. Жазылымға соңғы қолданылған оқиғадан ескі оқиға өңделді деп белгіленеді, аудитке `subscription.event_ignored` болып жазылады және жазылымды өзгертпейді. Кешіккен `subscription.updated` енді тоқтатылған тарифті қайта қоспайды. |
| Миграция | `20261116_0002` `subscriptions.last_event_at` бағанын қосады. |

## Рөлдер

| Мүмкіндік | OWNER | ADMIN | MEMBER |
| --- | :---: | :---: | :---: |
| Ұйым мен жобаларды оқу | ✓ | ✓ | ✓ |
| Ұйым баптауларын өзгерту | ✓ | ✓ | |
| Жоба жасау және басқару | ✓ | ✓ | ✓ |
| Мүше шақыру | ✓ | тек мүшелерді | |
| Рөлдерді өзгерту немесе мүшені шығару | ✓ | шектеулі | |
| API кілттерін басқару | ✓ | | |
| Аудит журналын оқу | ✓ | ✓ | |
| Жазылымды басқару | ✓ | | |
| Ұйымды жою | ✓ | | |

## Тарифтер мен квоталар

| Тариф | Айына API сұраныстары |
| --- | ---: |
| `FREE` | 1 000 |
| `PRO` | 50 000 |
| `BUSINESS` | 500 000 |

`POST /organizations/{id}/usage/events` API кілтін қабылдап, бір шақыруда 1-ден 1000-ға дейін сұранысты жазады. Минуттық лимиттен асса `429 rate_limit_exceeded`, айлық квотадан асса кезең соңына дейінгі `Retry-After` бар `429 quota_exceeded` қайтады. Қабылданбаған жазу ештеңе сақтамайды. `GET /organizations/{id}/usage` тарифті, жұмсалғанды, лимитті, қалдықты және кезеңнің нақты шекараларын көрсетеді.

## Төлем вебхуктары

```mermaid
sequenceDiagram
    participant P as Провайдер
    participant A as API
    participant DB as PostgreSQL
    participant W as Воркер
    P->>A: POST /webhooks/billing + Stripe-Signature
    A->>A: HMAC пен уақытты тексеру (5 мин)
    A->>DB: оқиғаны сақтау, ID бойынша бірегей
    A-->>P: 202 қабылданды / қайталама
    A->>W: кезекке
    W->>DB: оқиға мен жазылымды құлыптау
    W->>DB: last_event_at-тан жаңа болса қолдану, PROCESSED белгілеу
```

Қолдау көрсетілетін оқиғалар: `subscription.created`, `subscription.updated`, `subscription.cancelled`, `invoice.payment_failed`. Қайта жеткізу сақталған нәтижені қайтарады және өзгерісті екінші рет қолданбайды. Дене мысалы:

```json
{
  "id": "evt_123",
  "type": "subscription.updated",
  "created": 1763280000,
  "data": {"object": {"organization_id": "…", "plan": "PRO", "status": "ACTIVE"}}
}
```

Мұндағы төлем — әзірлеуге арналған адаптер, карталардан ақша алынбайды. `POST /organizations/{id}/subscription/change-plan` тек `APP_ENV` мәні `development` немесе `test` болғанда жұмыс істейді.

## Жылдам бастау

```bash
cp .env.example .env          # PowerShell: Copy-Item .env.example .env
docker compose up --build
```

- API: <http://localhost:8000>, Swagger `/docs` мекенжайында
- Метрикалар: `/metrics`, денсаулық: `/health/live` және `/health/ready`

Compose PostgreSQL мен Redis-ті көтеріп, олардың тексерістерін күтеді, миграцияларды қолданады, API-ды, сосын воркерді іске қосады. Ортаны бөліспес бұрын `.env` ішіндегі екі құпияны да өзгертіңіз.

Демо деректер (тек жергілікті):

```bash
docker compose run --rm api python scripts/seed_demo.py
```

| Рөл | Email | Құпиясөз |
| --- | --- | --- |
| OWNER | `owner@tenantforge.local` | `tenantforge-demo` |
| ADMIN | `admin@tenantforge.local` | `tenantforge-demo` |
| MEMBER | `member@tenantforge.local` | `tenantforge-demo` |

## API мысалы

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

| Бағыт | Мекенжайлар |
| --- | --- |
| Кіру | `POST /auth/register`, `/auth/login`, `/auth/refresh`, `/auth/logout`, `GET /auth/me` |
| Ұйымдар | `POST/GET /organizations`, `GET/PATCH/DELETE /organizations/{id}` |
| Мүшелер | `GET /organizations/{id}/members`, `PATCH/DELETE …/members/{membership_id}` |
| Шақырулар | `POST /organizations/{id}/invitations`, `POST /invitations/{token}/accept` |
| API кілттері | `POST/GET /organizations/{id}/api-keys`, `DELETE …/api-keys/{key_id}` |
| Жобалар | `POST/GET /organizations/{id}/projects`, `GET/PATCH/DELETE …/projects/{project_id}` |
| Пайдалану | `GET /organizations/{id}/usage`, `POST /organizations/{id}/usage/events` |
| Төлем | `GET /organizations/{id}/subscription`, `POST …/subscription/change-plan`, `POST /webhooks/billing` |
| Аудит | `GET /organizations/{id}/audit-log` |

## Тесттер

```bash
python -m venv .venv
python -m pip install -e ".[dev]"
ruff check .
python -m pytest -q
```

128 тест жадтағы SQLite және FakeRedis-те шамамен 40 секундта өтеді. Тағы төртеуіне жол құлыптары мен бәсекелес идемпотенттілік үшін нақты PostgreSQL керек:

```bash
TEST_USE_EXTERNAL_SERVICES=1 \
DATABASE_URL=postgresql+asyncpg://tenantforge:tenantforge@localhost:5432/tenantforge_test \
REDIS_URL=redis://localhost:6379/0 \
python -m pytest -q
```

GitHub Actions Ruff-ты іске қосады, миграцияларды PostgreSQL-ге қолданады және бүкіл жиынтықты PostgreSQL пен Redis контейнерлерімен өткізеді. `make lint`, `make test`, `make migrate`, `make seed`, `make dev`, `make worker` қысқартулары бар.

## Қауіпсіздік

- `APP_ENV=production` кезінде әдепкі құпиялар қабылданбайды.
- Шақыру токендері, refresh-токендер және толық API кілттері логқа ешқашан түспейді.
- Валидация мен қосымша қателері бір пішімде беріледі және трассировканы ашпайды.
- Метрика белгілерінде пайдаланушы, ұйым және сұраныс ID-лері жоқ.
- Нақты іске қосу үшін: бірегей ұзын `JWT_SECRET` және `BILLING_WEBHOOK_SECRET`, сенімді проксидегі TLS, PostgreSQL пен Redis үшін жабық желі.

## Құрылым

```text
app/
  api/              тәуелділіктер, роутер, маршруттар
  core/             қателер, сұраныс логтары, метрикалар, тұрақтылар
  infrastructure/   Redis клиенті, сұраныс шектегіші, кезек
  models/           пайдаланушылар, тенанттар, ресурстар, төлем, аудит
  schemas/          сұраныс және жауап модельдері
  security/         құпиясөздер, JWT, мөлдір емес токендер, рұқсаттар
  services/         бизнес-операциялар және транзакциялар
  workers/          тапсырма өңдеушілері және воркер процесі
alembic/            миграциялар
scripts/            демо деректер
tests/              API, сервис, қауіпсіздік және инфрақұрылым тесттері
```

## Ымыралар

- Тенант сүзгісі қосымша сұраныстарында тұр: оны тексеру және тестілеу оңай. PostgreSQL row-level security әр қосылымға тенант контексті есебінен екінші қабат қосар еді.
- Тұрақты терезелі лимит қарапайым және атомарлы, бірақ терезе шекарасында серпінге жол береді.
- Redis тізімдеріндегі кезек бір воркер үшін тапсырмаларды қалпына келтіреді; бірнеше воркерге жалға алу керек.
- Пайдалану қорытындысы шикі оқиғалардан есептеледі: бұл ашық, бірақ үлкен көлемде жинақтауды қажет етеді.
- Төлем мен пошта адаптер ретінде жасалған, сондықтан жергілікті іске қосу ақша алмайды және хат жібермейді.

## Әрі қарай

- Қосымша қорғаныс ретінде row-level security
- Нақты төлем және пошта провайдерлері
- Базадан кезекке кепілдік берілген жариялау үшін outbox
- OpenTelemetry трассировкасы
- Пайдаланудың жинақтамалары, SSO, MFA, кілттерді ауыстыру саясаттары

## Автор

Koncha Artyom, [github.com/artyom129](https://github.com/artyom129). Бэкенд бойынша фрилансқа ашықпын.

## Лицензия

[MIT](LICENSE)
