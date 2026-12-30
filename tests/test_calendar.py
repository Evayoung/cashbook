from datetime import datetime, timezone

import pytest

from app.application.calendar import business_today


def test_business_today_uses_africa_lagos_across_utc_midnight() -> None:
    instant = datetime(2026, 12, 30, 23, 30, tzinfo=timezone.utc)
    assert business_today(instant).isoformat() == "2026-12-31"


def test_business_today_rejects_naive_clock_values() -> None:
    with pytest.raises(ValueError, match="timezone-aware"):
        business_today(datetime(2026, 12, 30, 23, 30))
