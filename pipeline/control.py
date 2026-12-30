"""Control test: are spike days more likely than normal days to have a shared story?

    python -m pipeline.control                compare, using eval/control_days.csv
    python -m pipeline.control --all-stocks   same, keeping the stocks in LEFT_OUT
    python -m pipeline.control --chart        also redraw docs/control_test.svg
    python -m pipeline.control --build        rebuild the CSV from the data branch

pipeline/check.py only looks at spike days, so "most spikes have a story"
could just mean "most days have a story". This runs the same story_signal on
every weekday of every stock and compares spike days with all the others.

Busy days find stories more easily (story_signal needs 5 publishers, so a day
with fewer than 5 headlines can never have one), and spike days are busy by
definition. So the comparison is made overall and within groups of days that
had a similar number of headlines.

The CSV is committed because the raw data doesn't last: the data branch is
overwritten every hour and headline text is dropped after 45 days.

The dates, groups and left-out stocks were set before looking at any results.
busy_only_rate and gap_range were added after seeing the first table.
"""
from __future__ import annotations

import argparse
import csv
import json
import random
import subprocess
from datetime import date, timedelta

from .check import STORY_BASE_DAYS, STORY_SKIP_DAYS, headlines_by_day, story_signal
from .replay import load_snapshot
from .run import ROOT
from .tickers import WATCHLIST

ROWS = ROOT / "eval" / "control_days.csv"
CHART = ROOT / "docs" / "control_test.svg"
DATA_REV = "origin/data"
START = date(2026, 12, 1)   # first day whose earlier headlines were all still stored
END = date(2026, 12, 28)    # last finished weekday when the CSV was built

# Headlines that day, both ends included. None = no upper limit.
GROUPS = [(0, 4), (5, 14), (15, 29), (30, None)]

# These hit Google's 100-result cap, so for part of the period the detector
# couldn't score them. "Not a spike" would really mean "unknown".
LEFT_OUT = {"NVDA", "MU", "ORCL"}


# ----------------------------------------------------------- building the rows

def stock_days(store: dict, checks: list[dict], start: date, end: date) -> list[dict]:
    """One row per stock per weekday: {day, symbol, headlines, spike, story}."""
    spikes = {(c["day"], c["symbol"]) for c in checks}
    rows = []
    for t in WATCHLIST:
        symbol = t["symbol"]
        by_day = headlines_by_day(store, symbol)
        day = start
        while day <= end:
            if day.weekday() < 5:
                today = by_day.get(day, [])
                # The same earlier days check.py compares a spike with.
                earlier = [h for k in range(STORY_SKIP_DAYS + 1, STORY_SKIP_DAYS + 1 + STORY_BASE_DAYS)
                           for h in by_day.get(day - timedelta(days=k), [])]
                rows.append({
                    "day": day.isoformat(),
                    "symbol": symbol,
                    "headlines": len(today),
                    "spike": (day.isoformat(), symbol) in spikes,
                    "story": story_signal(today, earlier, symbol)["evidence"],
                })
            day += timedelta(days=1)
    return sorted(rows, key=lambda r: (r["day"], r["symbol"]))


def load_checks(rev: str) -> list[dict]:
    shown = subprocess.run(["git", "show", f"{rev}:checks.json"], cwd=ROOT, capture_output=True, text=True)
    if shown.returncode != 0:
        raise SystemExit(f"No checks.json found at {rev}. Try: git fetch origin data")
    return json.loads(shown.stdout)["spikes"]


def build() -> None:
    store, checks = load_snapshot(DATA_REV), load_checks(DATA_REV)
    first_needed = START - timedelta(days=STORY_SKIP_DAYS + STORY_BASE_DAYS)
    oldest = min(min(headlines_by_day(store, t["symbol"]), default=END) for t in WATCHLIST)
    if oldest >= first_needed:  # the oldest stored day is usually cut off partway
        raise SystemExit(f"Headlines only go back to {oldest}; {START} needs all of {first_needed}. "
                         f"Keep the saved {ROWS.relative_to(ROOT)}.")
    rows = stock_days(store, checks, START, END)

    # For spike days check.py already saved an answer, so ours must match it.
    saved = {(c["day"], c["symbol"]): c["story"]["evidence"] for c in checks}
    spikes = [r for r in rows if r["spike"]]
    same = sum(r["story"] == saved[(r["day"], r["symbol"])] for r in spikes)
    print(f"{len(rows)} stock-days, {len(spikes)} of them spikes. "
          f"Story answer matches check.py on {same} of {len(spikes)} spikes.")
    write_rows(rows)


def write_rows(rows: list[dict], path=ROWS) -> None:
    with path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["day", "symbol", "headlines", "spike", "story"], lineterminator="\n")
        writer.writeheader()
        writer.writerows({**r, "spike": int(r["spike"]), "story": int(r["story"])} for r in rows)


def read_rows(path=ROWS) -> list[dict]:
    """CSV cells are all text, so turn them back into numbers and True/False."""
    with path.open(newline="") as f:
        return [{"day": r["day"], "symbol": r["symbol"], "headlines": int(r["headlines"]),
                 "spike": r["spike"] == "1", "story": r["story"] == "1"} for r in csv.DictReader(f)]


# ---------------------------------------------------------------- comparing

def group_label(low: int, high: int | None) -> str:
    return f"{low}+" if high is None else f"{low}-{high}"


def side(rows: list[dict]) -> dict:
    """How many of these days had a story. No days means no rate, not a rate of 0."""
    days, stories = len(rows), sum(r["story"] for r in rows)
    return {"days": days, "stories": stories, "rate": stories / days if days else None}


def split(rows: list[dict]) -> dict:
    return {"spike": side([r for r in rows if r["spike"]]),
            "normal": side([r for r in rows if not r["spike"]])}


def compare(rows: list[dict]) -> dict:
    """How often spike days and normal days have a story, overall and per group.

    Returns:
        {"overall": {"spike": SIDE, "normal": SIDE},
         "groups": [{"label": "0-4", "spike": SIDE, "normal": SIDE}, ...]}

    where SIDE is {"days": how many days, "stories": how many had a story,
    "rate": stories / days, or None if there were no days}. One entry per group in GROUPS, in that order,
    named with group_label.
    """
    groups = []
    for low, high in GROUPS:
        in_group = [r for r in rows if r["headlines"] >= low and (high is None or r["headlines"] <= high)]
        groups.append({"label": group_label(low, high), **split(in_group)})
    return {"overall": split(rows), "groups": groups}


def busy_only_rate(result: dict) -> float | None:
    """The story rate spike days would have if being a spike made no difference.

    Takes the normal days' rate in each group and averages those rates using
    the spike days' mix of groups. What spike days score above this can't be
    explained by them having more headlines (as far as the groups can tell).
    """
    used = [g for g in result["groups"] if g["spike"]["days"]]
    if not used or any(g["normal"]["rate"] is None for g in used):
        return None
    days = sum(g["spike"]["days"] for g in used)
    return sum(g["spike"]["days"] * g["normal"]["rate"] for g in used) / days


def gap_range(rows: list[dict], draws: int = 4000, seed: int = 42) -> tuple[float, float]:
    """95% range for (spike rate - busy_only_rate), by redrawing the stocks.

    Each draw picks as many stocks as we have, with repeats, and measures the
    gap again. Whole stocks are drawn instead of single days because days of
    the same stock are related: one story can run for several days.
    """
    by_stock: dict[str, list[dict]] = {}
    for r in rows:
        by_stock.setdefault(r["symbol"], []).append(r)
    stocks, rng, gaps = sorted(by_stock), random.Random(seed), []
    for _ in range(draws):
        result = compare([r for s in rng.choices(stocks, k=len(stocks)) for r in by_stock[s]])
        expected = busy_only_rate(result)
        if expected is not None:
            gaps.append(result["overall"]["spike"]["rate"] - expected)
    gaps.sort()
    return gaps[int(len(gaps) * 0.025)], gaps[int(len(gaps) * 0.975)]


# ------------------------------------------------------------------ showing

def show(result: dict) -> None:
    def cell(side: dict) -> str:
        rate = "n/a" if side["rate"] is None else f"{side['rate']:.0%}"
        return f"{rate:>4} ({side['stories']} of {side['days']})"

    print(f"{'Headlines':<11}{'Spike days with a story':<27}Normal days with a story")
    for label, part in [("Overall", result["overall"])] + [(g["label"], g) for g in result["groups"]]:
        print(f"{label:<11}{cell(part['spike']):<27}{cell(part['normal'])}")


def chart_svg(result: dict) -> str:
    """Paired columns, written as plain SVG so no plotting library is needed."""
    width, height, base, tall = 720, 400, 318, 200   # tall = pixels for 100%
    ink, soft, colors = "#191919", "#666666", {"spike": "#257de0", "normal": "#f47230"}
    parts = [("Overall", result["overall"])]
    parts += [(f"{g['label']} headlines", g) for g in result["groups"] if g["spike"]["days"]]
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" '
        'font-family="-apple-system, Segoe UI, Helvetica, Arial, sans-serif" role="img" '
        'aria-label="Share of spike days and normal days with a shared story, overall and by headline count">',
        f'<rect width="{width}" height="{height}" fill="#ffffff"/>',
        f'<text x="32" y="36" font-size="18" font-weight="600" fill="{ink}">'
        'Share of days with a shared news story</text>',
    ]
    for x, side_name, label in [(32, "spike", "Spike days"), (134, "normal", "Normal days")]:
        out.append(f'<rect x="{x}" y="55" width="12" height="12" rx="3" fill="{colors[side_name]}"/>')
        out.append(f'<text x="{x + 18}" y="66" font-size="13" fill="{soft}">{label}</text>')
    slot = (width - 64) / len(parts)
    for i, (label, part) in enumerate(parts):
        middle = 32 + slot * (i + 0.5)
        for side_name, x in [("spike", middle - 25), ("normal", middle + 1)]:
            rate = part[side_name]["rate"] or 0
            h = rate * tall
            if h:
                r = min(4, h)   # rounded top, square bottom
                out.append(f'<path d="M{x:.1f} {base}v{-(h - r):.1f}q0 {-r:.1f} {r:.1f} {-r:.1f}h{24 - 2 * r:.1f}'
                           f'q{r:.1f} 0 {r:.1f} {r:.1f}v{h - r:.1f}z" fill="{colors[side_name]}"/>')
            # Labels lean away from each other so two short columns don't collide.
            anchor, at = ("end", x + 22) if side_name == "spike" else ("start", x + 2)
            out.append(f'<text x="{at:.1f}" y="{base - h - 7:.1f}" font-size="13" font-weight="600" '
                       f'text-anchor="{anchor}" fill="{ink}">{rate:.0%}</text>')
        out.append(f'<text x="{middle:.1f}" y="{base + 21}" font-size="13" font-weight="600" text-anchor="middle" '
                   f'fill="{ink}">{label}</text>')
        out.append(f'<text x="{middle:.1f}" y="{base + 39}" font-size="12" text-anchor="middle" fill="{soft}">'
                   f'{part["spike"]["days"]} spike, {part["normal"]["days"]} normal</text>')
    out.append(f'<line x1="32" x2="{width - 32}" y1="{base}" y2="{base}" stroke="#d0d0d0"/>')
    out.append(f'<text x="32" y="{height - 14}" font-size="12" fill="{soft}">'
               'Days with 0-4 headlines are only in Overall: none were spikes, and a story needs 5 publishers.</text>')
    return "\n".join(out + ["</svg>"]) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description="Compare spike days with normal days.")
    parser.add_argument("--build", action="store_true", help="rebuild eval/control_days.csv from the data branch")
    parser.add_argument("--chart", action="store_true", help="also redraw docs/control_test.svg")
    parser.add_argument("--all-stocks", action="store_true", help=f"keep {', '.join(sorted(LEFT_OUT))}")
    args = parser.parse_args()

    if args.build:
        build()
        return
    rows = read_rows()
    if not args.all_stocks:
        rows = [r for r in rows if r["symbol"] not in LEFT_OUT]
    result = compare(rows)
    show(result)
    expected, (low, high) = busy_only_rate(result), gap_range(rows)
    gap = result["overall"]["spike"]["rate"] - expected
    print(f"\nIf spikes only had more headlines, {expected:.0%} would have a story.")
    print(f"Spike days are {gap * 100:.0f} points above that (95% range {low * 100:.0f} to {high * 100:.0f}).")
    if args.chart:
        CHART.write_text(chart_svg(result))


if __name__ == "__main__":
    main()
