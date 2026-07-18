from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from dateutil.relativedelta import relativedelta

from app.models import IntervalName, ProviderName, RangeName


@dataclass(frozen=True)
class RangeWindow:
    start: datetime
    end: datetime
    interval: str
    is_intraday: bool


def resolve_range(
    range_name: RangeName,
    requested_interval: IntervalName,
    provider: ProviderName,
) -> RangeWindow:
    now = datetime.now(timezone.utc)

    # Fetch buffers account for weekends, holidays and as-of FX joins.
    starts = {
        RangeName.ONE_DAY: now - timedelta(days=5),
        RangeName.FIVE_DAYS: now - timedelta(days=14),
        RangeName.ONE_MONTH: now - relativedelta(months=1, days=7),
        RangeName.THREE_MONTHS: now - relativedelta(months=3, days=7),
        RangeName.SIX_MONTHS: now - relativedelta(months=6, days=7),
        RangeName.ONE_YEAR: now - relativedelta(years=1, days=7),
        RangeName.THREE_YEARS: now - relativedelta(years=3, days=7),
        RangeName.FIVE_YEARS: now - relativedelta(years=5, days=7),
        RangeName.TEN_YEARS: now - relativedelta(years=10, days=7),
        RangeName.MAX: datetime(1970, 1, 1, tzinfo=timezone.utc),
    }

    if provider == ProviderName.MFAPI:
        return RangeWindow(starts[range_name], now, "1d", False)

    if requested_interval != IntervalName.AUTO:
        interval = requested_interval.value
    elif range_name == RangeName.ONE_DAY:
        interval = "5m"
    elif range_name == RangeName.FIVE_DAYS:
        interval = "30m"
    else:
        interval = "1d"

    is_intraday = interval in {"5m", "15m", "30m", "1h"}
    return RangeWindow(starts[range_name], now, interval, is_intraday)
