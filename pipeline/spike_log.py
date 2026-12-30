"""Save every spike with its headlines and the prices that followed.

    python -m pipeline.spike_log

The site only needs recent data, so headlines are deleted after 45 days.
To find out later whether spikes say anything about the price, we need
history that is never deleted. Each spike gets its own small file, such as
data/spikes/2026-12-29_COIN.json:

  first_seen        the first run that showed this spike
  price_when_seen   the latest price at that moment (null if it wasn't saved live)
  headlines         that day's headlines, with the time each was published
  prices            daily closes for the stock and the S&P 500 (SPY), from the
                    last trading day before the spike to 5 trading days after
  done              true once all 5 later closes are in

This only collects facts. It doesn't predict anything.

Warning for later: "headlines" and "prices" include things that happened
after first_seen. A model may only learn from what was known at first_seen,
otherwise it is cheating by looking at the future.
"""
from __future__ import annotations

import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from .check import fetch_daily, headlines_by_day
from .run import KEEP_DAYS, ROOT, RUNS_LOG, STORE
from .stats import pacific_today

SPIKES = ROOT / "data" / "spikes"
DAYS_AFTER = 5                   # trading days to follow the price
LIVE = timedelta(minutes=30)     # a run older than this is history, not "now"


def new_spikes(runs: list[dict], folder: Path, today: date) -> dict[str, dict]:
    """Spikes in the run log that have no file yet. {file name: spike}

    The first run that shows a spike wins, so first_seen is when we could
    first have known about it. Days whose headlines are already deleted
    are skipped.
    """
    oldest = (today - timedelta(days=KEEP_DAYS - 1)).isoformat()
    found = {}
    for run in runs:
        for s in run["spikes"]:
            name = f"{run['pacific_day']}_{s['symbol']}.json"
            if run["pacific_day"] < oldest or name in found or (folder / name).exists():
                continue
            found[name] = {
                "day": run["pacific_day"], "symbol": s["symbol"], "first_seen": run["at"],
                "z": s["z"], "current": s["current"], "mean": s["mean"],
                "price_when_seen": None, "headlines": [], "prices": [], "done": False,
            }
    return found


def prices_around(bars: list[dict], spy: list[dict], day: date, today: date) -> list[dict]:
    """Closes from the last trading day before the spike to DAYS_AFTER days after it.

    Today is left out because its close isn't final yet.
    """
    spy_close = {b["day"]: b["close"] for b in spy}
    closes = [{"day": b["day"].isoformat(), "close": round(b["close"], 4), "spy": round(spy_close[b["day"]], 4)}
              for b in bars if b["day"] < today and b["day"] in spy_close]
    before = [c for c in closes if c["day"] < day.isoformat()][-1:]
    same_day = [c for c in closes if c["day"] == day.isoformat()]  # empty on weekends and holidays
    after = [c for c in closes if c["day"] > day.isoformat()][:DAYS_AFTER]
    return before + same_day + after


def update_spike(spike: dict, store: dict, bars: list[dict], spy: list[dict], now: datetime) -> None:
    """Fill in whatever is known by now. Called every run until the spike is done."""
    day, today = date.fromisoformat(spike["day"]), pacific_today(now)

    headlines = [{k: h[k] for k in ("title", "source", "published", "link")}
                 for h in headlines_by_day(store, spike["symbol"]).get(day, [])]
    if len(headlines) >= len(spike["headlines"]):  # never swap a full list for a shorter one
        spike["headlines"] = sorted(headlines, key=lambda h: h["published"])

    if bars and spike["price_when_seen"] is None and now - datetime.fromisoformat(spike["first_seen"]) < LIVE:
        spike["price_when_seen"] = round(bars[-1]["close"], 4)

    prices = prices_around(bars, spy, day, today)
    if len(prices) >= len(spike["prices"]):  # Yahoo fails sometimes; keep what we have
        spike["prices"] = prices
    spike["done"] = sum(p["day"] > spike["day"] for p in spike["prices"]) == DAYS_AFTER


def update_log(runs: list[dict], store: dict, folder: Path, now: datetime, fetch=fetch_daily) -> tuple[int, int]:
    """Add new spikes and update unfinished ones. Returns (added, unfinished)."""
    folder.mkdir(parents=True, exist_ok=True)
    added = new_spikes(runs, folder, pacific_today(now))
    saved = {p.name: json.loads(p.read_text()) for p in sorted(folder.glob("*.json"))}
    unfinished = {name: s for name, s in {**saved, **added}.items() if not s["done"]}

    symbols = {s["symbol"] for s in unfinished.values()}
    prices = {symbol: fetch(symbol) for symbol in sorted(symbols | {"SPY"})} if symbols else {}
    for name, spike in unfinished.items():
        update_spike(spike, store, prices[spike["symbol"]], prices["SPY"], now)
        (folder / name).write_text(json.dumps(spike, indent=1, ensure_ascii=False) + "\n")
    return len(added), sum(not s["done"] for s in unfinished.values())


def main() -> None:
    now = datetime.now(timezone.utc)
    runs = [json.loads(line) for line in RUNS_LOG.read_text().splitlines() if line.strip()]
    added, waiting = update_log(runs, json.loads(STORE.read_text()), SPIKES, now)
    total = len(list(SPIKES.glob("*.json")))
    print(f"Spike log: {added} new, {waiting} waiting for later prices, {total} in total.")


if __name__ == "__main__":
    main()
