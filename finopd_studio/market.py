"""Market-specific sessions. New markets must bring their own factors and rules."""
from datetime import datetime, timedelta, timezone
import exchange_calendars as xcals
import pandas as pd

US_UNIVERSE = ["JPM", "GS", "JNJ", "NVDA", "CSCO", "WMT"]
PROFILES = {
    "US": {"enabled": True, "calendar": "XNYS", "timezone": "America/New_York", "currency": "USD", "factor_profile": "basic-us-v1"},
    "CN": {"enabled": False, "calendar": "XSHG", "timezone": "Asia/Shanghai", "currency": "CNY", "reason": "Local factors, price limits, T+1 inventory and costs must be validated first."},
    "HK": {"enabled": False, "calendar": "XHKG", "timezone": "Asia/Hong_Kong", "currency": "HKD", "reason": "Local factors, board lots, stamp duty and costs must be validated first."},
}

def last_completed_session(now=None):
    now = pd.Timestamp(now or datetime.now(timezone.utc))
    now = now.tz_localize("UTC") if now.tzinfo is None else now.tz_convert("UTC")
    calendar = xcals.get_calendar("XNYS")
    days = calendar.sessions_in_range((now - timedelta(days=14)).date(), now.date())
    completed = [day for day in days if calendar.session_close(day) + pd.Timedelta(minutes=20) <= now]
    if not completed:
        raise ValueError("No completed US session in calendar range")
    return completed[-1].date()
