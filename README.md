# TickerChatter

Flags which of 40 large-cap stocks are getting unusually many news headlines today, using a z-score against each stock's own recent history.

**Live site:** https://jqin110-tech.github.io/tickerchatter

![TickerChatter front page](docs/screenshot.png)

## How it works

- **Ingestion.** For each stock, one Google News RSS search per California
  calendar day (`after:2026-11-09 before:2026-11-10`). A headline counts
  only if it was published that day and names the company (symbol, cashtag
  or known name). Repeats count once, and auto-generated fund-filing
  headlines ("$AAPL Shares Sold by X LLC") don't count. Google returns
  at most 100 results per search, so stocks that hit the cap switch to a
  narrower `"Name stock"` query for all 15 days.
- **Aggregation.** Today so far is compared with the same hours on each of
  the previous 14 days (at 3pm, every day is counted up to 3pm). Weekdays
  are compared only with weekdays: weekends get about half as many headlines.
- **Detection.** `z = (today − mean) / max(std, √mean, 1)`. `z ≥ 2` is a
  spike and `z ≥ 1` is elevated. A stock needs 3 comparable days of history
  before it gets a score.
- **Running it.** GitHub Actions is scheduled to run the pipeline every hour
  (`pipeline/run.py`) and redeploy the GitHub Pages site, but only after the
  tests pass. The collected data is saved to a `data` branch that keeps only
  its latest version, so the repo doesn't grow by 16 MB an hour. The site runs the same Python
  (`extract.py`, `stats.py`) in the browser with Pyodide. `worker/` is a
  Cloudflare Worker that would fetch headlines for any company typed into
  the search box. It is written but not deployed yet (`site/config.js` has
  no address), so searches currently cover the 40 tracked stocks.

## Results
All numbers come from runs of this code on 2026-11-09 and 10.

| Version | Stocks flagged as spiking |
|---|---|
| First version, after its first backfill | 28 of 40 (70%) |
| Rebuilt counting, fresh backfill | 6 of 40 (15%) |
| Rebuilt counting, first hourly run (Mon Nov 9, 21:01 Pacific) | 8 of 40 (20%) |
| With both fixes below, same Monday data replayed | 7 of 40 |

**The 70% bug.** The first version searched 2-day date ranges starting from
the UTC date, so from 4pm in California the newest range included a day that
hadn't happened yet. Its 100 results were packed into the hours that had, so
busy stocks looked like spikes all evening. `tests/test_bias.py` rebuilds this
with a steady fake stock: the old method gives z ≈ 5, the new one z ≈ 0.

**Checking the 8 Monday spikes against the news:**

- **4 real:** Nvidia (board investigation into the CEO; stock down about
  4%), Broadcom (up 8.8%), Eli Lilly (Phase 3 results), Berkshire (Q3 earnings).
- **1 minor:** Starbucks (holiday products and UK hiring).
- **3 false alarms:** Walmart (small counts), Bank of America (its analysts'
  notes about other companies), Costco (holiday coverage building for weeks).

**Fixes:** the √mean floor (next section), and analyst notes ("JPMorgan
downgrades Nike") no longer count for JPMorgan, Goldman Sachs and Bank of
America: a quarter to a third of their headlines. Replaying Monday, Walmart
and Bank of America drop out; Goldman Sachs comes in (6 vs a usual 1.9).

**Tried and rejected** for slow trends: a 5-weekday baseline (same 51 spikes
over 7 replayed weekdays) and a median baseline (74).

**Checking spikes automatically.** Every hour, `pipeline/check.py` looks for
evidence behind each spike of the past week. Market: the stock's move minus
the S&P 500's, and its volume, against the last 20 trading days (Yahoo's free
daily prices). Story: unusual words shared by at least 5 publishers ("special
dividend"). For Nov 3 to 10 it found evidence for 36 of 44 spikes and agreed
with all 9 hand checks it could compare. It also caught my mistake: Costco's
Nov 10 spike, which I'd put down to holiday coverage, was a $30 special dividend.

**Keeping history.** Headlines are deleted after 45 days, so `pipeline/spike_log.py`
saves each spike in its own file on the `spike-history` branch: when it was first
seen, that day's headlines, and the daily closes of the stock and the S&P 500 up to
5 trading days later. That branch is never overwritten. It is data for a later
test of whether spikes say anything about prices; nothing is predicted today.

**Measuring it.** `python -m pipeline.report` shows the share of stocks flagged
per day, the hand checks (`eval/spike_checks.csv`) and how often the automatic
check agrees. So far the hand checks cover Nov 9 and 10 only.

## Do spikes mean anything? A control test

The check above only looks at spike days, so "most spikes have a story" could
just mean "most days have a story". `pipeline/control.py` runs the same story
check on every weekday from Dec 1 to 28, 2026, for 37 stocks, and compares the
67 spike days with the 673 other days.

![Share of spike days and normal days with a shared story](docs/control_test.svg)

**Spike days had a shared story 51% of the time, normal days 10%.** Part of that
is only volume: busy days find stories more easily, and spike days are busy. If
spike days had more headlines and nothing else, 26% would have a story. The
remaining gap is 25 points (95% range 12 to 37, from resampling whole stocks).

It comes mainly from days with 30 or more headlines (79% against 37%). At 15 to
29 headlines the difference (25% against 17%) could be chance, and 5 spikes at
5 to 14 headlines are too few to say anything.

**Weak spots:**

- A "story" is unusual words shared by 5 or more publishers. It's a stand-in for
  real news, not proof of it, and about half of the spikes had none.
- The groups are wide. In the 30+ group, the median spike day had 48 headlines
  and the median normal day 37, so some of the volume effect is left. On the
  other hand, real stories create headlines, so grouping by count can also
  remove part of a true effect.
- A word must be 4 times as common as before. That is harder to pass for stocks
  with few earlier headlines, even on a day with the same headline count.
- Spike labels aren't fixed. `check.py` rechecks each day for a week, and by the
  last recheck only about 5 earlier weekdays are stored instead of 10. Using the
  site's own last run of each day instead gives 58% against an expected 28%.
- It covers four weeks around Christmas. Nvidia, Micron and Oracle are left out
  because they hit the 100-result cap, so many of their days couldn't be scored.
  With them included, the gap is 29 points.
- The groups were chosen before seeing results. The 26% estimate and the range
  were added after.

`eval/control_days.csv` holds every stock-day, so the numbers can be rebuilt with
`python -m pipeline.control`.

## Hardest bug: tiny counts, huge z-scores

A z-score divides by the standard deviation of the baseline days. For a
quiet stock, that number can be tiny by chance. Baseline counts of 0, 0, 1
have a standard deviation of 0.58, so 3 headlines today scored z = 4.6, a
"spike" from three articles. A floor of 1 fixed that case (z = 2.67).

It still let Walmart through on Nov 9: 11 headlines against a usual 6.7
scored z = 2.09. Headline counts behave roughly like a Poisson count,
which varies by about √mean from luck alone (here √6.7 ≈ 2.6). With only
about ten baseline days, the measured spread can come out smaller than
that. The fix was to divide by `max(std, √mean, 1)` (`spread_of` in
`pipeline/stats.py`). Walmart dropped to z = 1.66. When a stock's
baseline already varies by more than √mean, nothing changes.

`python -m pipeline.replay --rev 8a242ff` replays 7 weekdays (Oct 30 to
Nov 9, 276 stock-days) under both rules: 56 spikes become 51. In all 5
removed cases the baseline was steadier than chance alone allows. Tesla
on Nov 2 had 23 headlines against a usual 18.75, with a std of 1.26 where
√18.75 is 4.3, so it scored z = 3.37; it now scores 0.98. The large stories
(Nvidia, Berkshire, Lilly) didn't move.

## Run it locally (Python 3.9 or newer)

```bash
python3 -m venv venv && source venv/bin/activate
pip install -r requirements-dev.txt
mkdir -p data && git fetch origin data       # optional: start from the live site's data
git show origin/data:headlines.json > data/headlines.json
python -m pipeline.run                       # searches what's missing (15 days on a first run)
python -m http.server 8000 --directory site  # then open http://localhost:8000
python -m pytest                             # 84 tests, no network needed
python -m pipeline.check --today            # evidence behind each spike of the last week
python -m pipeline.spike_log                 # save spikes, headlines and later prices
python -m pipeline.report                    # share flagged, hand checks, agreement
python -m pipeline.control                   # spike days against normal days
```

On a Mac, double-clicking `Run TickerChatter.command` runs the pipeline and opens the site.

The tests cover spikes, flat days, tiny counts, missing days, empty input,
duplicates, time zones, the 100-result cap, the filters, and a regression
test for the 70% bug. The hourly deploy waits for them to pass.

Counts measure attention, not whether news is good or bad. Not trading advice.
