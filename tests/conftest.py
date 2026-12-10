"""Shared test setup.

The launcher (bench/cloud_queue.py) refuses to start outside its billing period, and its default period is the first
one (Nov 4 to Dec 5, 2026), so from Dec 6 every launcher test that runs a fake queue failed on the date alone (Dec 9:
31 tests, the same on main). Tests run the launcher against a period around today instead. The launcher's own default
and its refusal are unchanged: a real queue still needs --period-start/--period-end from the Maritime Billing page.
"""
import datetime as dt

import pytest


@pytest.fixture(autouse=True)
def _launcher_period_around_today(monkeypatch):
    try:
        from bench import cloud_queue as CQ
    except Exception:            # noqa: BLE001  a test run without the launcher's imports is unaffected
        return
    today = dt.datetime.now(dt.timezone.utc).date()
    monkeypatch.setattr(CQ, "PERIOD", ((today - dt.timedelta(days=15)).isoformat(),
                                       (today + dt.timedelta(days=16)).isoformat()))
