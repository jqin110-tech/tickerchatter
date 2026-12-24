# TickerChatter sentiment stage: the plan

Last updated: 24 December 2026. Branch: `sentiment-stage`.

Tip: press Cmd + Shift + V in VS Code to see this page formatted.

## Where you are right now

You are on step 4 of 7: labeling 600 headlines by hand. 0 are labelled so far.

| Step | What | Status |
|---|---|---|
| 1 | Make the branch and the `sentiment/` folder | Done |
| 2 | Pick a random sample of 600 headlines | Done |
| 3 | Run FinBERT on the sample | Done |
| 4 | Label the 600 headlines yourself | Tool is ready, labeling is next |
| 5 | Split the labels and score FinBERT | Not started |
| 6 | Train a small model on your labels | Not started |
| 7 | Compare the models and write it up | Not started |

To start labeling, open the terminal in VS Code (Terminal menu, New Terminal) and run:

```bash
python3 -m sentiment.label
```

## The goal

TickerChatter already spots stocks that are getting unusually many headlines.
It can't tell whether the news is good or bad. A spike for Nvidia could be
great earnings or an investigation into its CEO.

This stage reads the text of each headline and gives it one of three labels:

- bullish: good news for the stock
- bearish: bad news for the stock
- neither: neutral news, or not really about the stock

Later, the site could say "Nvidia is spiking, and the news is mostly bearish".

## How data flows

```
 watchlist of 40 stocks            pipeline/tickers.py
          |
 search Google News                pipeline/fetch.py
          |
 which stock is it about?          pipeline/extract.py
          |
 save it                           pipeline/run.py  ->  data/headlines.json
          |
          +-- publish times ("days")  ->  z-score  ->  website
          |                               pipeline/stats.py
          |
          +-- text ("headlines")      ->  sentiment stage
                                          sentiment/
```

1. For each stock, the pipeline runs one Google News search per California day.
2. It keeps headlines that name the company. It drops fund filings
   ("$AAPL Shares Sold by X LLC") and bank analysts talking about other companies.
3. It saves two things in `data/headlines.json`: publish times, used for
   counting, and the headline text, kept for 45 days.
4. The z-score detector compares today so far with the same hours on earlier days:
   `z = (today - mean) / max(std, sqrt(mean), 1)`. A z of 2 or more is a spike.
5. GitHub is scheduled to run all of this every hour from `main` and update the live site.

The detector only reads times. The sentiment stage only reads text. That is why
the new stage can sit beside the detector without changing `pipeline/stats.py`.

Inside the sentiment stage, files feed each other like this:

```
 data/headlines.json
          |  sentiment/sample.py
 eval/sentiment_sample.csv  (600 headlines, frozen)
          |
          +-- sentiment/finbert_baseline.py  ->  eval/finbert_predictions.csv
          |
          +-- you, with sentiment/label.py   ->  eval/sentiment_labels.csv
```

Step 5 puts the last two files side by side: FinBERT's answers against yours.

## The 7 steps in detail

### Step 1: set up (done)

A branch is a separate line of commits. All sentiment work is on
`sentiment-stage`, so `main` and the live site stay as they are.

### Step 2: pick a sample (done)

`sentiment/sample.py` picked 600 random headlines, covering all 40 stocks, from
26 October to 24 November 2026.

- Random, so the sample looks like the whole set and nobody hand-picks easy ones.
- The seed is fixed at 42, so the same input file gives the same picks.
- Saved to a CSV, because the main store deletes headlines after 45 days.

Don't run this script again. It would replace the 600 headlines with different
ones, and your labels would no longer match.

### Step 3: FinBERT baseline (done)

FinBERT is a model someone else already trained on finance text. We use it as it
is. Its score is the baseline: the number your own model has to beat.

How it works on one headline:

1. The tokenizer cuts the headline into word pieces and turns them into numbers.
2. The model gives three raw scores, one per label.
3. Softmax turns those into three probabilities that add up to 1.
4. The biggest one is the answer, and its size is the confidence.

Its answers on the 600: 336 neither, 154 bearish, 110 bullish. We can't say how
many are right until your labels exist. Mistakes spotted by reading them:

| Headline | FinBERT said | Problem |
|---|---|---|
| The Nike Kobe 9 EM Protro 'Philippines' Drops On November 18th | bearish, 96% sure | It's a sneaker release |
| EYPT: Wet AMD phase III missed its primary endpoint | bearish, 94% sure | AMD here is an eye disease |
| Shopify stock tanks as Q3 revenue misses Wall Street estimates | neither, 79% sure | Clearly bad news |

The lesson: a model can be very confident and still wrong.

### Step 4: label the headlines (you are here)

Your labels are the answer key. Every model gets graded against them, so this has
to be your own work.

1. Read `eval/LABELING_GUIDE.md` once.
2. Run `python3 -m sentiment.label`.
3. For each headline, type a key and press Enter:

| Key | Meaning |
|---|---|
| u | bullish (up) |
| d | bearish (down) |
| n | neither |
| q | quit |

- Each answer is saved right away. Run the same command later to carry on.
- Ask "is this good or bad for the stock in brackets?", not "does this sound happy?".
- If you can't decide in about five seconds, choose neither.
- 600 takes roughly an hour. Try 100 to 150 per sitting, and commit after each one.
- Made a mistake? Open `eval/sentiment_labels.csv`, fix the word at the end of that
  line, and save.
- Don't look at `eval/finbert_predictions.csv` until you finish. Seeing its answers
  would pull yours towards them.

### Step 5: split and score (next)

The labels get split into three groups:

- training set: the model learns from these
- validation set: used to choose settings
- test set: locked away until the end

A model tested on headlines it trained on could just memorise them. The test set
shows how it does on headlines it has never seen.

Then FinBERT gets its first real score:

- precision: when it says bearish, how often is it right?
- recall: of all the truly bearish headlines, how many did it find?
- confusion matrix: a 3 by 3 table of your label against the model's label

The split sizes aren't decided yet. We'll pick them once we see how many of each
label you have.

### Step 6: fine-tune (later)

Fine-tuning means taking a model that already understands English and training it a
bit more on your labels. We do it twice: with DistilBERT, a small general model, and
with FinBERT, which already knows finance.

New ideas here: epochs (passes through the training set), learning rate (how big each
correction is) and overfitting (memorising instead of learning).

### Step 7: compare (later)

Run plain FinBERT, your DistilBERT and your fine-tuned FinBERT on the test set, once,
and put the result in the README.

With only 600 labels, your model may not beat plain FinBERT. That is still a real
result worth writing up.

## What each file does

### Sentiment stage (new, on this branch)

| File | What it does |
|---|---|
| `sentiment/sample.py` | Picks the 600 headlines |
| `sentiment/finbert_baseline.py` | Runs FinBERT on them |
| `sentiment/label.py` | The labeling tool |
| `sentiment/__init__.py` | Empty. Tells Python the folder is a package |
| `eval/sentiment_sample.csv` | The 600 headlines |
| `eval/finbert_predictions.csv` | FinBERT's answers |
| `eval/sentiment_labels.csv` | Your answers. Appears after your first label |
| `eval/LABELING_GUIDE.md` | The labeling rules |
| `requirements-ml.txt` | The big ML libraries, kept out of the hourly job |
| `.github/workflows/finbert.yml` | Runs FinBERT on GitHub's computers |

### Pipeline (already there, runs the live site)

| File | What it does |
|---|---|
| `pipeline/run.py` | Runs everything in order |
| `pipeline/tickers.py` | The 40 stocks and the names headlines use for them |
| `pipeline/fetch.py` | Downloads headlines |
| `pipeline/extract.py` | Decides which stock a headline is about |
| `pipeline/stats.py` | The z-score detector. Not to be changed |
| `pipeline/live.py` | The one-company version that runs in the browser |
| `pipeline/check.py` | Looks for evidence behind each spike (price moves, shared story) |
| `pipeline/report.py` | Shows the share of stocks flagged and how often the checks agree |
| `pipeline/replay.py` | Re-scores past days to compare scoring rules |
| `pipeline/diagnose.py` | Prints day by day counts for a few stocks |

### Everything else

| Path | What it is |
|---|---|
| `site/` | The website. `site/py/` is copied from `pipeline/`, so don't edit it by hand |
| `worker/` | A small server for searching any company. Written, not deployed |
| `tests/` | 69 tests. Run them with `venv/bin/python -m pytest` |
| `data/` | Collected headlines. Git ignores this folder on purpose |
| `eval/spike_checks.csv` | Spikes checked by hand against the news |
| `.github/workflows/update.yml` | The hourly job, and the tests on every push |
| `Run TickerChatter.command` | Double-click to run the pipeline and open the site |
| `count_mentions.py` | The original small script |

## Decisions made, and why

| Decision | Why |
|---|---|
| Use news headlines, not social media posts | Headlines are the only text the project collects |
| Three labels, not four | A separate spam label would spread 600 examples too thin |
| One label per headline | Simple to build and explain |
| Only headlines naming exactly one stock | A headline about two stocks may be good for one and bad for the other |
| 600 headlines, not 300 | A bigger test set makes the scores less down to luck |
| Labeling tool lives in the repo | You can show and explain all of it in an interview |
| Leave `pipeline/stats.py` alone | It is the working detector |

## Saving your work with Git

Three words to know:

- Commit: save a snapshot on your Mac, with a short message.
- Push: send your commits to GitHub.
- Pull: bring commits from GitHub down to your Mac.

### In VS Code

1. Look at the bottom left corner. It should say `sentiment-stage`.
2. Click the Source Control icon on the left (a branch with dots), or press
   Control + Shift + G.
3. Under Changes, hover over the file you want and click the plus sign. This is
   called staging: choosing what goes in the commit.
4. Type a message in the box at the top, such as `Add project plan` or
   `Add hand labels`.
5. Click Commit.
6. Click Sync Changes. This pulls, then pushes. If VS Code asks to confirm, click OK.

### In the terminal

The same thing for your labels:

```bash
git add eval/sentiment_labels.csv
git commit -m "Add hand labels"
git pull --no-rebase
git push
```

### Watch out for

- Stay on `sentiment-stage`. Your Mac's copy of `main` is out of date, because `main`
  was rewritten on GitHub. Ask for help before switching to it.
- Don't delete `sentiment-stage` on GitHub. It isn't merged into `main`, so the
  branch is the only place this work lives there.
- If Git shows an error, stop and copy the message before trying anything else.
