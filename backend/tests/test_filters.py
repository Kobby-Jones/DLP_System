"""The shared date-range filter.

Calendar periods are the fiddly part: "today" has to mean today in the viewer's
timezone, not the server's, or someone in UTC+13 sees their day start mid-
afternoon.
"""
import datetime as dt

from app.api.filters import resolve


NOW = dt.datetime(2026, 7, 15, 10, 30, tzinfo=dt.timezone.utc)  # a Wednesday


def test_all_means_no_bounds():
    r = resolve("all", now=NOW)
    assert r.since is None and r.until is None
    assert r.is_open
    assert r.describe() == "all time"


def test_rolling_window_counts_back_from_now():
    r = resolve("7d", now=NOW)
    assert r.since == NOW - dt.timedelta(days=7)
    assert r.until is None


def test_today_is_bounded_to_the_calendar_day():
    r = resolve("today", now=NOW)
    assert r.since == dt.datetime(2026, 7, 15, tzinfo=dt.timezone.utc)
    assert r.until == dt.datetime(2026, 7, 16, tzinfo=dt.timezone.utc)


def test_today_respects_the_viewers_timezone():
    """In UTC+13 it is already the 15th->16th boundary story: local midnight is
    11:00 UTC the previous day."""
    r = resolve("today", tz_offset=13 * 60, now=NOW)
    assert r.since == dt.datetime(2026, 7, 14, 11, 0, tzinfo=dt.timezone.utc)
    assert r.until == dt.datetime(2026, 7, 15, 11, 0, tzinfo=dt.timezone.utc)


def test_yesterday_is_the_day_before_today():
    today = resolve("today", now=NOW)
    yesterday = resolve("yesterday", now=NOW)
    assert yesterday.until == today.since
    assert (today.since - yesterday.since) == dt.timedelta(days=1)


def test_this_week_starts_on_monday():
    r = resolve("this_week", now=NOW)          # NOW is a Wednesday
    assert r.since == dt.datetime(2026, 7, 13, tzinfo=dt.timezone.utc)   # Monday
    assert r.until == dt.datetime(2026, 7, 20, tzinfo=dt.timezone.utc)


def test_this_month_covers_the_whole_calendar_month():
    r = resolve("this_month", now=NOW)
    assert r.since == dt.datetime(2026, 7, 1, tzinfo=dt.timezone.utc)
    assert r.until == dt.datetime(2026, 8, 1, tzinfo=dt.timezone.utc)


def test_month_boundary_handles_short_months():
    feb = dt.datetime(2026, 2, 17, 8, 0, tzinfo=dt.timezone.utc)
    r = resolve("this_month", now=feb)
    assert r.until == dt.datetime(2026, 3, 1, tzinfo=dt.timezone.utc)


def test_this_year_covers_the_calendar_year():
    r = resolve("this_year", now=NOW)
    assert r.since == dt.datetime(2026, 1, 1, tzinfo=dt.timezone.utc)
    assert r.until == dt.datetime(2027, 1, 1, tzinfo=dt.timezone.utc)


def test_explicit_bounds_override_the_period():
    custom_since = dt.datetime(2026, 3, 1, tzinfo=dt.timezone.utc)
    r = resolve("this_month", since=custom_since, now=NOW)
    assert r.since == custom_since


def test_naive_bounds_are_treated_as_utc():
    r = resolve("all", since=dt.datetime(2026, 3, 1), now=NOW)
    assert r.since == dt.datetime(2026, 3, 1, tzinfo=dt.timezone.utc)


def test_unknown_period_degrades_to_all_rather_than_erroring():
    """A stale bookmark should show data, not an error page."""
    r = resolve("last_fortnight", now=NOW)
    assert r.is_open
