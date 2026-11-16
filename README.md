<div align="center">

# TenantForge

**The multi-tenant backend every B2B SaaS needs before its first feature.**

Organizations, roles, invitations, API keys, plan quotas, signed billing webhooks and an audit log, with tenant isolation enforced inside every SQL query.

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-async-009688?logo=fastapi&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-4169E1?logo=postgresql&logoColor=white)
![Redis](https://img.shields.io/badge/Redis-7-DC382D?logo=redis&logoColor=white)
![Tests](https://img.shields.io/badge/tests-128%20passing-2f7d4f)
![License](https://img.shields.io/badge/license-MIT-lightgrey)

**English** · [Русский](README.ru.md) · [Қазақша](README.kk.md)

</div>

## What you get

| Area | What is built in |
|---|---|
| **Tenancy** | Organization is the tenant. Every tenant-owned query filters by `organization_id` in SQL; a stranger gets `404`, never a hint that the record exists. |
| **Auth** | Argon2 passwords, short-lived JWT access tokens, opaque rotating refresh tokens stored as hashes, logout and reuse protection. |
| **Roles** | `OWNER`, `ADMIN`, `MEMBER` with explicit rules: no owner removal, no admin-to-owner escalation, no self-promotion. |
| **Invitations** | One-time tokens, email must match the account, acceptance and membership commit together. |
| **API keys** | `tf_live_` keys shown once, stored as SHA-256, separate rate limit, `last_used_at` tracking. |
| **Quotas** | Append-only usage events, period-aware totals, row lock on write so two requests cannot spend the same remainder. |
| **Billing** | Stripe-style signed webhooks, idempotent by event ID, processed by a worker, applied in event order. |
| **Jobs** | Redis queue with retries (1, 2, 4 s), in-flight recovery and a dead-letter list with secrets redacted. |
| **Operations** | Request IDs, structured logs without credentials, Prometheus metrics, separate liveness and readiness probes. |

## Architecture

```mermaid
flowchart LR
    Client["Client / API key"] --> API["FastAPI"]
    API --> PG[("PostgreSQL 16<br/>users, tenants, usage,<br/>subscriptions, audit")]
    API --> R[("Redis 7<br/>rate limits, job queue")]
    Provider["Billing provider"] -->|"signed webhook"| API
    R --> W["Worker"]
    W --> PG
    W --> DLQ["Dead-letter list"]
```

Routes validate input and resolve the caller. Small services own each business transaction. PostgreSQL holds all durable state; Redis is disposable coordination. Migrations run as a controlled startup step, and the app never calls `create_all()` on its own.

## What is new in this version

| What | How it works now |
|---|---|
| Quota follows subscription status | A cancelled subscription is counted at the `FREE` quota until it is renewed. A past-due one keeps its plan as a grace period. The usage summary shows the plan that actually applies. |
| Billing events in order | Webhooks may carry `created` (Unix time). An event older than the last one applied to the subscription is recorded as processed, written to the audit log as `subscription.event_ignored`, and does not change the subscription. A late `subscription.updated` can no longer revive a cancelled plan. |
| Migration | `20261116_0002` adds `subscriptions.last_event_at`. |

## Roles

| Capability | OWNER | ADMIN | MEMBER |
| --- | :---: | :---: | :---: |
| Read organization and projects | ✓ | ✓ | ✓ |
| Change organization settings | ✓ | ✓ | |
| Create and manage projects | ✓ | ✓ | ✓ |
| Invite a member | ✓ | members only | |
| Change roles or remove members | ✓ | limited | |
| Manage API keys | ✓ | | |
| Read audit log | ✓ | ✓ | |
| Manage subscription | ✓ | | |
| Delete organization | ✓ | | |

## Plans and quotas

| Plan | Monthly API requests |
| --- | ---: |
| `FREE` | 1,000 |
| `PRO` | 50,000 |
| `BUSINESS` | 500,000 |

`POST /organizations/{id}/usage/events` takes an API key and records 1 to 1,000 requests per call. Over the per-minute limit you get `429 rate_limit_exceeded`; over the monthly quota, `429 quota_exceeded` with `Retry-After` set to the end of the period. A rejected write stores nothing. `GET /organizations/{id}/usage` shows plan, used, limit, remaining and the exact period.

## Billing webhooks

```mermaid
sequenceDiagram
    participant P as Provider
    participant A as API
    participant DB as PostgreSQL
    participant W as Worker
    P->>A: POST /webhooks/billing + Stripe-Signature
    A->>A: verify HMAC and timestamp (5 min)
    A->>DB: store event, unique by event ID
    A-->>P: 202 accepted / duplicate
    A->>W: enqueue
    W->>DB: lock event and subscription
    W->>DB: apply if newer than last_event_at, mark PROCESSED
```

Supported events: `subscription.created`, `subscription.updated`, `subscription.cancelled`, `invoice.payment_failed`. Redelivery returns the stored result without applying the change twice. Example body:

```json
{
  "id": "evt_123",
  "type": "subscription.updated",
  "created": 1763280000,
  "data": {"object": {"organization_id": "…", "plan": "PRO", "status": "ACTIVE"}}
}
```

Billing here is a development adapter: no card is charged. `POST /organizations/{id}/subscription/change-plan` works only when `APP_ENV` is `development` or `test`.

## Quick start

```bash
cp .env.example .env          # PowerShell: Copy-Item .env.example .env
docker compose up --build
```

- API: <http://localhost:8000>, Swagger at `/docs`
- Metrics: `/metrics`, health: `/health/live` and `/health/ready`

Compose starts PostgreSQL and Redis, waits for their health checks, applies migrations, starts the API and then the worker. Change both secrets in `.env` before sharing an environment.

Demo data (local only):

```bash
docker compose run --rm api python scripts/seed_demo.py
```

| Role | Email | Password |
| --- | --- | --- |
| OWNER | `owner@tenantforge.local` | `tenantforge-demo` |
| ADMIN | `admin@tenantforge.local` | `tenantforge-demo` |
| MEMBER | `member@tenantforge.local` | `tenantforge-demo` |

## API walkthrough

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

| Area | Endpoints |
| --- | --- |
| Auth | `POST /auth/register`, `/auth/login`, `/auth/refresh`, `/auth/logout`, `GET /auth/me` |
| Organizations | `POST/GET /organizations`, `GET/PATCH/DELETE /organizations/{id}` |
| Members | `GET /organizations/{id}/members`, `PATCH/DELETE …/members/{membership_id}` |
| Invitations | `POST /organizations/{id}/invitations`, `POST /invitations/{token}/accept` |
| API keys | `POST/GET /organizations/{id}/api-keys`, `DELETE …/api-keys/{key_id}` |
| Projects | `POST/GET /organizations/{id}/projects`, `GET/PATCH/DELETE …/projects/{project_id}` |
| Usage | `GET /organizations/{id}/usage`, `POST /organizations/{id}/usage/events` |
| Billing | `GET /organizations/{id}/subscription`, `POST …/subscription/change-plan`, `POST /webhooks/billing` |
| Audit | `GET /organizations/{id}/audit-log` |

## Tests

```bash
python -m venv .venv
python -m pip install -e ".[dev]"
ruff check .
python -m pytest -q
```

128 tests run in about 40 seconds on in-memory SQLite and FakeRedis. Four more need real PostgreSQL for row locks and concurrent idempotency:

```bash
TEST_USE_EXTERNAL_SERVICES=1 \
DATABASE_URL=postgresql+asyncpg://tenantforge:tenantforge@localhost:5432/tenantforge_test \
REDIS_URL=redis://localhost:6379/0 \
python -m pytest -q
```

GitHub Actions runs Ruff, applies migrations to PostgreSQL and runs the whole suite against PostgreSQL and Redis containers. `make lint`, `make test`, `make migrate`, `make seed`, `make dev` and `make worker` are shortcuts.

## Security notes

- Default secrets are refused when `APP_ENV=production`.
- Invitation tokens, refresh tokens and full API keys never reach logs.
- Validation and application errors share one response shape and never expose tracebacks.
- Metrics labels exclude user, organization and request IDs.
- For a real deployment: unique high-entropy `JWT_SECRET` and `BILLING_WEBHOOK_SECRET`, TLS at a trusted proxy, private network for PostgreSQL and Redis.

## Project layout

```text
app/
  api/              dependencies, router, resource routes
  core/             errors, request logging, metrics, constants
  infrastructure/   Redis client, rate limiter, job queue
  models/           identity, tenancy, resources, billing, audit
  schemas/          request and response models
  security/         passwords, JWT, opaque tokens, permissions
  services/         business operations and transactions
  workers/          job handlers and worker process
alembic/            migrations
scripts/            demo data
tests/              API, service, security and infrastructure tests
```

## Trade-offs

- Tenant filters live in application queries: easy to review and test. PostgreSQL row-level security would add a second layer at the cost of per-connection tenant context.
- Fixed-window rate limits are simple and atomic but allow bursts at a window edge.
- The Redis list queue recovers in-flight jobs for a single worker; several workers would need leases.
- Usage totals are summed from raw events, which keeps them auditable and will call for rollups at high volume.
- Billing and email are adapters, so local runs never charge cards or send mail.

## Next steps

- Row-level security as defense in depth
- Real billing and email providers
- Outbox for guaranteed database-to-queue publishing
- OpenTelemetry traces
- Usage rollups, SSO, MFA, key rotation policies

## Author

Built by [Koncha Artyom](https://github.com/artyom129). Open to freelance backend work.

## License

[MIT](LICENSE)
