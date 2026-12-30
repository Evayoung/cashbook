"""Business-calendar helpers for user-entered cashbook dates."""

from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

BUSINESS_TIMEZONE = ZoneInfo("Africa/Lagos")


def business_today(now: datetime | None = None) -> date:
    """Return today's date in the cashbook's operating timezone.

    ``now`` is injectable so date-boundary behavior can be tested without
    depending on the host machine timezone or clock.
    """
    instant = now or datetime.now(timezone.utc)
    if instant.tzinfo is None:
        raise ValueError("now must be timezone-aware")
    return instant.astimezone(BUSINESS_TIMEZONE).date()
