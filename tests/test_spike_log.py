"""The spike log must keep history, record the first sighting and never use an unfinished close."""
import json
from datetime import date, datetime, timedelta, timezone

from pipeline.spike_log import prices_around, update_log

SEEN = datetime(2026, 12, 1, 18, 0, tzinfo=timezone.utc)  # Tuesday 10am in California


def run_line(at, z=3.0):
    return {"at": at.isoformat(timespec="minutes"), "pacific_day": "2026-12-01",
            "spikes": [{"symbol": "NVDA", "z": z, "current": 30, "mean": 10}]}


def store_with(*titles):
    return {"headlines": {t: {"title": t, "source": "Reuters", "link": "x", "feed": "google-day",
                              "published": "2026-12-01T16:00:00+00:00"} for t in titles}}


def weekdays(until, price=100.0):
    """One bar per weekday from Nov 23; the close goes up by 1 each day."""
    bars, day = [], date(2026, 11, 23)
    while day <= until:
        if day.weekday() < 5:
            bars.append({"day": day, "close": price + len(bars), "volume": 1})
        day += timedelta(days=1)
    return bars


def read(folder):
    return json.loads((folder / "2026-12-01_NVDA.json").read_text())


def test_saves_a_live_spike_with_headlines_and_price(tmp_path):
    bars = weekdays(date(2026, 12, 1))
    assert update_log([run_line(SEEN)], store_with("Nvidia jumps"), tmp_path, SEEN, lambda s: bars) == (1, 1)
    spike = read(tmp_path)
    assert [h["title"] for h in spike["headlines"]] == ["Nvidia jumps"]
    assert spike["price_when_seen"] == bars[-1]["close"]
    assert [p["day"] for p in spike["prices"]] == ["2026-11-30"]  # today's close isn't final


def test_first_sighting_is_kept_when_later_runs_still_show_the_spike(tmp_path):
    later = SEEN + timedelta(hours=3)
    runs = [run_line(SEEN, z=2.1), run_line(later, z=5.0)]
    update_log(runs[:1], store_with("Nvidia jumps"), tmp_path, SEEN, lambda s: weekdays(date(2026, 12, 1)))
    update_log(runs, store_with("Nvidia jumps"), tmp_path, later, lambda s: weekdays(date(2026, 12, 1), price=500))
    spike = read(tmp_path)
    assert spike["z"] == 2.1
    assert spike["price_when_seen"] < 200


def test_done_after_five_trading_days_and_then_left_alone(tmp_path):
    runs, store = [run_line(SEEN)], store_with("Nvidia jumps")
    day5 = SEEN + timedelta(days=7)  # Tuesday Dec 8 is trading day 5, still open
    update_log(runs, store, tmp_path, day5, lambda s: weekdays(date(2026, 12, 8)))
    assert not read(tmp_path)["done"]
    update_log(runs, store, tmp_path, day5 + timedelta(days=1), lambda s: weekdays(date(2026, 12, 9)))
    spike = read(tmp_path)
    assert spike["done"]
    assert [p["day"] for p in spike["prices"]] == ["2026-11-30", "2026-12-01", "2026-12-02", "2026-12-03",
                                                   "2026-12-04", "2026-12-07", "2026-12-08"]
    # 60 days later the headlines are gone from the store, but not from the log.
    update_log(runs, {"headlines": {}}, tmp_path, SEEN + timedelta(days=60), lambda s: [])
    assert read(tmp_path) == spike


def test_failed_price_fetch_keeps_what_was_saved(tmp_path):
    runs, store = [run_line(SEEN)], store_with("Nvidia jumps")
    update_log(runs, store, tmp_path, SEEN + timedelta(days=2), lambda s: weekdays(date(2026, 12, 3)))
    before = read(tmp_path)
    update_log(runs, {"headlines": {}}, tmp_path, SEEN + timedelta(days=3), lambda s: [])
    assert read(tmp_path) == before
    assert before["price_when_seen"] is None  # first saved 2 days late, so there is no live price


def test_weekend_spike_starts_from_friday():
    bars = weekdays(date(2026, 12, 9))
    days = [p["day"] for p in prices_around(bars, bars, date(2026, 12, 5), date(2026, 12, 9))]
    assert days == ["2026-12-04", "2026-12-07", "2026-12-08"]


def test_spikes_whose_headlines_were_already_deleted_are_skipped(tmp_path):
    assert update_log([run_line(SEEN)], {"headlines": {}}, tmp_path, SEEN + timedelta(days=50), lambda s: []) == (0, 0)
