"""Fixed reference dates so generation never depends on wall-clock time.

Using `end_date="now"`/`today` makes Faker sample within a range whose endpoint
moves every second, which breaks reproducibility across runs. Anchoring to a
fixed date keeps a given seed byte-for-byte deterministic.
"""
import datetime as dt

REF_DATE: dt.date = dt.date(2026, 1, 31)
REF_DATETIME: dt.datetime = dt.datetime(2026, 1, 31, 12, 0, 0)
HISTORY_DAYS: int = 90  # behaviour events span the 90 days before REF_DATETIME
