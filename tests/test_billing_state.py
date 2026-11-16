import json
import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy import select

from app.core.errors import AppError
from app.models.audit import AuditLog
from app.models.billing import Subscription, UsageEvent
from app.models.enums import Plan, SubscriptionStatus, WebhookStatus
from app.schemas.billing import BillingWebhook
from app.services.usage import get_usage_summary, record_usage
from app.services.webhooks import process_webhook_event, store_webhook_event

NOW = datetime(2026, 8, 15, tzinfo=UTC)


async def _subscription(db_session, organization_id) -> Subscription:
    return await db_session.scalar(
        select(Subscription).where(Subscription.organization_id == organization_id)
    )


async def _with_usage(db_session, organization, *, plan, status, used):
    subscription = await _subscription(db_session, organization.id)
    subscription.plan = plan
    subscription.status = status
    subscription.current_period_start = datetime(2026, 8, 1, tzinfo=UTC)
    subscription.current_period_end = datetime(2026, 9, 1, tzinfo=UTC)
    db_session.add(
        UsageEvent(
            organization_id=organization.id,
            metric="api_requests",
            quantity=used,
            created_at=NOW,
        )
    )
    await db_session.commit()


@pytest.mark.asyncio
async def test_cancelled_subscription_falls_back_to_free_quota(db_session, organization_factory):
    organization, _ = await organization_factory()
    await _with_usage(
        db_session, organization, plan=Plan.PRO, status=SubscriptionStatus.CANCELED, used=1_000
    )

    summary = await get_usage_summary(db_session, organization.id, now=NOW)
    assert summary.plan == Plan.FREE
    assert summary.limit == 1_000

    with pytest.raises(AppError) as error:
        await record_usage(db_session, organization.id, now=NOW)
    assert error.value.status_code == 429


@pytest.mark.asyncio
async def test_past_due_subscription_keeps_its_plan_as_grace(db_session, organization_factory):
    organization, _ = await organization_factory()
    await _with_usage(
        db_session, organization, plan=Plan.PRO, status=SubscriptionStatus.PAST_DUE, used=1_000
    )

    event = await record_usage(db_session, organization.id, now=NOW)
    assert event.quantity == 1
    summary = await get_usage_summary(db_session, organization.id, now=NOW)
    assert summary.plan == Plan.PRO


def _event(organization_id, event_type: str, created: int | None, plan: str = "PRO") -> bytes:
    payload: dict = {
        "id": f"evt_{uuid.uuid4().hex}",
        "type": event_type,
        "data": {"object": {"organization_id": str(organization_id), "plan": plan}},
    }
    if created is not None:
        payload["created"] = created
    return json.dumps(payload).encode()


async def _apply(db_session, body: bytes):
    stored, _ = await store_webhook_event(db_session, BillingWebhook.model_validate_json(body))
    await db_session.commit()
    result = await process_webhook_event(db_session, stored.id)
    await db_session.commit()
    return result


@pytest.mark.asyncio
async def test_late_update_does_not_revive_a_cancelled_subscription(
    db_session, organization_factory
):
    organization, _ = await organization_factory()
    await _apply(db_session, _event(organization.id, "subscription.updated", 1_000, "PRO"))
    await _apply(db_session, _event(organization.id, "subscription.cancelled", 3_000))

    # The provider retried an older update and it arrived last.
    event, applied = await _apply(
        db_session, _event(organization.id, "subscription.updated", 2_000, "BUSINESS")
    )

    subscription = await _subscription(db_session, organization.id)
    await db_session.refresh(subscription)
    assert applied is False
    assert event.status == WebhookStatus.PROCESSED
    assert subscription.status == SubscriptionStatus.CANCELED
    assert subscription.plan == Plan.PRO
    ignored = await db_session.scalar(
        select(AuditLog).where(AuditLog.action == "subscription.event_ignored")
    )
    assert ignored is not None


@pytest.mark.asyncio
async def test_events_without_timestamp_are_applied_in_arrival_order(
    db_session, organization_factory
):
    organization, _ = await organization_factory()
    await _apply(db_session, _event(organization.id, "subscription.cancelled", None))
    _, applied = await _apply(
        db_session, _event(organization.id, "subscription.updated", None, "PRO")
    )

    subscription = await _subscription(db_session, organization.id)
    await db_session.refresh(subscription)
    assert applied is True
    assert subscription.status == SubscriptionStatus.ACTIVE
