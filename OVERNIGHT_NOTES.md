# Overnight notes: drafts of steps 5 and 6

These are drafts for you to review. **There are no real results here.** Your labels
don't exist yet, so everything was tested on made-up headlines about made-up companies.
No scores from those runs are reported, because they would mean nothing.

Tip: press Cmd + Shift + V in VS Code to see this page formatted.

## What is new

| File | What it does |
|---|---|
| `sentiment/split.py` | Divides your labels into training, validation and test sets |
| `sentiment/score.py` | Scores FinBERT against your labels |
| `sentiment/finetune.py` | Trains DistilBERT or FinBERT on your labels |
| `tests/test_split.py`, `tests/test_score.py`, `tests/test_finetune.py` | Tests for the three files |
| `.gitignore` | Now also ignores `venv-ml/` and `models/` |

## What to do when you finish labeling

1. Commit your labels on `sentiment-stage`.
2. Review this branch. If you are happy with it, merge it into `sentiment-stage`.
3. Run these, in this order:

```bash
python3 -m sentiment.split
python3 -m sentiment.score
venv-ml/bin/python -m sentiment.finetune --model distilbert
venv-ml/bin/python -m sentiment.finetune --model finbert
```

4. Commit `eval/sentiment_split.csv`. It records which headlines are in the test set.

Only `finetune.py` needs `venv-ml`, the separate environment with the big ML packages.
If you ever need to build it again:

```bash
python3 -m venv venv-ml
venv-ml/bin/pip install -r requirements-ml.txt -r requirements-dev.txt
```

## New concepts

### Splitting the data

**Training, validation and test sets.** Think of a course. The training set is the
homework you learn from. The validation set is the practice exam that tells you which
way of studying works best. The test set is the final exam. If you see the final exam
early, your grade stops meaning anything.

**Data leakage.** When information from the test set reaches the model before the final
test. The score then looks better than it should.

**Stratified split.** A plain random split could, by bad luck, put very few bearish
headlines in the test set. Stratified means dividing each label separately, so all three
sets have about the same mix.

**Seed.** The starting number for a random generator. The same seed gives the same
"random" order every time, so anyone can repeat your split.

### Scoring

**Accuracy.** The share of all headlines the model got right.

**Precision.** When the model says bearish, how often is it right?

**Recall.** Of all the headlines you labelled bearish, how many did the model find?

A small example. You labelled 10 headlines bearish. The model says bearish 8 times and
is right 6 times.

- Precision is 6 out of 8, so 75%.
- Recall is 6 out of 10, so 60%.

**Confusion matrix.** A 3 by 3 table. Rows are your labels, columns are the model's
answers. Correct answers sit on the diagonal from top left to bottom right. Everything
else is a mistake, and its position tells you which kind.

**Majority baseline.** A fake model that always guesses the most common label. If 60% of
headlines are "neither", it gets 60% accuracy without reading anything. A real model has
to beat that to be useful.

### Training

**Pretrained model.** A model that has already learned from a lot of text. DistilBERT
learned general English. FinBERT learned from finance text and already gives sentiment
labels.

**Fine-tuning.** Training a pretrained model a bit more, on your own examples. It needs
far fewer examples than starting from nothing.

**Weights.** The numbers inside the model. DistilBERT has about 66 million and FinBERT
about 110 million. Training means changing them.

**Loss.** One number for how wrong the model is. It also counts confidence: being wrong
and very sure costs more than being wrong and unsure. Lower is better.

**Gradient.** For each weight, which direction makes the loss go up or down. Training
moves every weight a small step in the direction that lowers the loss.

**Learning rate.** How big that step is. Too big and the model forgets what it knew.
Too small and it barely learns.

**Batch.** A small group of headlines handled together. The weights change once per batch.

**Epoch.** One full pass through the training set.

**Overfitting.** Memorising the training headlines instead of learning a pattern that
works on new ones. The sign is training loss still falling while validation loss rises.

**Dropout.** During training, randomly switching off parts of the model so it can't
depend on any single part. It is turned off when the model is only predicting.

## Walking through `split.py`

**The settings at the top.** `VALIDATION_SHARE` and `TEST_SHARE` are both 0.20. What is
left, 60%, is for training. `LABELS` comes from your labeling tool, so the label names
are written in only one place.

**`check_labels`** stops if a label is misspelled or a headline appears twice. You may
fix mistakes in the CSV by hand, so a typo like "bulish" is likely at some point.

**`make_split`** does the real work. For each label it:

1. collects the ids and sorts them, so the order you labelled in doesn't matter
2. shuffles them with the fixed seed
3. gives the first 20% to test, the next 20% to validation and the rest to training

**`load_set`** returns the labelled headlines in one set. The other two scripts use it,
so they always agree on who is in which set.

**`main`** makes two safety checks before saving:

- If the split file already exists, it stops. A new split could move test headlines into
  the training set.
- If some headlines are still unlabelled, it stops. Otherwise you would lock in a split
  of only part of your data.

Then it saves two columns, `id` and `split`, and prints how many of each label went
where. Labels aren't copied into the split file. If you correct a label later, the
correction counts everywhere.

### Why 60/20/20

With 600 labels that is about 360 / 120 / 120.

- **Test.** A small test set makes the score depend on luck. With 120 headlines and a
  model that is right about 75% of the time, the true accuracy could easily be 8 points
  higher or lower. With 60 headlines it would be about 11 points.
- **Validation.** It is used to compare settings, which has the same luck problem.
- **Training.** More examples usually help, but a score you can't trust isn't worth much.

Look at the printed counts before you train anything. If one label has fewer than about
15 test headlines, its precision and recall will be very rough. The sizes are yours to
change, but do it before you score or train anything.

## Walking through `score.py`

**`accuracy`, `precision`, `recall`** are short because each one just counts. All three
take two lists in the same order: `truth` (your labels) and `guesses` (the model's).

Precision is `None`, printed as `-`, if the model never uses a label. You can't divide
by zero, and showing 0% would suggest it tried and failed.

**`confusion_matrix`** counts every pair of (your label, model's label) and puts the
counts in a grid.

**`most_common_label`** gives the baseline its one answer. It is found in the training
set, because a real model wouldn't be allowed to look at the other sets either.

**`report`** turns the scores into text. `finetune.py` uses it too, so every model is
scored in the same way.

**`main`** loads one set, matches FinBERT's saved answers to your labels by headline id,
and prints two reports: the baseline and FinBERT. It uses the validation set unless you
type `--set test`. Save that for step 7.

## Walking through `finetune.py`

**The settings.** Two learning rates (0.00002 and 0.00005), up to 4 epochs, and batches
of 16. These are ordinary starting values for models of this kind.

**`load_model`** downloads a pretrained model and names its three outputs after your
labels. Order matters here. FinBERT's outputs are positive, negative, neutral, in that
order. Yours are bullish, bearish, neither. They line up, so FinBERT keeps what it knows.
DistilBERT has never done this task, so its last layers start out random. You will see
a warning about "newly initialized" weights. That is expected.

**`run_model`** sends one batch through the model. The tokenizer turns headlines into
numbers. The model gives back the loss and three scores per headline.

**`train_one_epoch`** is where learning happens. For each batch:

1. `run_model` finds how wrong the model is
2. `optimizer.zero_grad()` clears the previous batch's gradients
3. `loss.backward()` works out the gradient for every weight
4. `optimizer.step()` moves every weight a little

**`evaluate`** measures loss and collects answers, but changes nothing. `torch.no_grad()`
says no gradients are needed.

**`main`** trains a fresh model for each learning rate. After every epoch it checks the
validation loss, and if that is the lowest so far, it saves the model in `models/`. So if
the model starts overfitting in epoch 3, the version from epoch 2 is the one you keep.

It loads only the training and validation sets, and a test checks this. Expect a few
minutes per model on your Mac. That is a guess based on the trial run.

**Reading the output.** The validation scores at the end are a bit too good, because the
same set picked the winner. Only the test set gives a fair number. If the best epoch is
the very last one, the model may still have been improving, so try a higher `EPOCHS`.

## Walking through the tests

All tests use made-up labels in a temporary folder that pytest creates. None of them
touch `eval/`.

- **`test_split.py`**: each label is divided 60/20/20, the same labels always give the
  same split, no headline is in two sets, and bad input is refused.
- **`test_score.py`**: compares the scores with answers worked out by hand on six
  headlines.
- **`test_finetune.py`**: builds a tiny DistilBERT with random weights, so nothing is
  downloaded. It checks that training teaches the model, that evaluating doesn't change
  it, and that the test set is never loaded.

Run everything with:

```bash
venv-ml/bin/python -m pytest
```

With the ordinary `venv`, `test_finetune.py` is skipped, because the ML packages aren't
installed there. The same happens on GitHub, which runs the tests on every push. **So
GitHub never checks `finetune.py`.** Run the command above yourself after changing it.

## Decisions I made, and why

| Decision | Why |
|---|---|
| 60/20/20 split | Explained above. The usual 80/10/10 leaves only 60 test headlines |
| Split only when all labels are done, and only once | Keeps the test set fixed |
| Scores written by hand, without scikit-learn | It adds no package, and you can explain every line |
| Training loop written by hand, without the `Trainer` class | You can see every step. `Trainer` also needs another package |
| Lowest validation loss picks the winner, not accuracy | With 120 headlines, accuracy moves in jumps of almost 1 point. Loss is smoother |
| Only learning rate and epochs are tried | Trying many settings on 120 headlines would mostly find lucky ones |
| Runs on the normal processor, not the Mac's graphics chip | Fast enough for 360 headlines, and simpler |
| The model reads only the headline, not the ticker | FinBERT's baseline also read only the headline, so the comparison is fair |
| `models/` is ignored by git | Each saved model is roughly 270 to 430 MB, too big for GitHub |

## Limits to know about

- **The model doesn't know which stock you mean.** You label for the stock in brackets,
  but the model never sees it. Some of its mistakes will come from that.
- **A few headlines are nearly the same.** Four pairs share at least 60% of their words.
  A pair could end up with one headline in training and one in test. That is a small
  leak, and I left it alone to keep the split simple.
- **Step 7 isn't built.** `score.py` scores plain FinBERT only. Scoring your fine-tuned
  models on the test set still needs a small script.
- **`PLAN.md` shows FinBERT's answers for a few sample headlines, in step 3.** Try not
  to look at that table again before you label.

## Anything that failed

- One test failed on its first run. It checks that training teaches the tiny model, and
  10 passes were too few for a model that starts from random weights. I tested longer
  runs, saw the loss fall close to zero, and set it to 60. The training code was fine.
- Nothing is left unfixed.

Both `--model distilbert` and `--model finbert` finished a trial run on 60 made-up
headlines, outside the project folder. The saved models loaded again and gave the same
validation loss as before saving.

## 10 interview questions

**1. Why do you need three sets and not two?**
I use the validation set to choose settings, so its score is a bit too good: I picked
whatever did best on it. The test set played no part in any choice, so its score is fair.

**2. What is a stratified split, and why use one?**
Each label is divided separately, so every set has about the same mix. With only 600
headlines, a plain random split could leave too few of one label in the test set.

**3. Why isn't accuracy enough?**
If most headlines are "neither", a model that always says "neither" gets a high accuracy
and is useless. Precision and recall for each label show that.

**4. What is the difference between precision and recall?**
Precision: when it says bearish, how often is it right? Recall: of all the bearish
headlines, how many did it find? A model that rarely says bearish can have high precision
and low recall.

**5. What does fine-tuning do?**
It starts from a model that already understands language and adjusts its weights slightly
using my labelled examples. That works with hundreds of examples instead of millions.

**6. How would you notice overfitting, and what do you do about it?**
Training loss keeps falling while validation loss starts to rise. I check validation loss
after every epoch and keep the version where it was lowest.

**7. What happens if the learning rate is too high or too low?**
Too high, and the steps are so big that the model loses what it already knew. Too low, and
it hardly changes. I try two values and let the validation set choose.

**8. Why compare DistilBERT with FinBERT?**
DistilBERT is smaller and general. FinBERT is bigger and already knows finance. Comparing
them shows how much finance knowledge helps when there are few labels.

**9. How sure are you about a score from 120 test headlines?**
Not very. At around 75% accuracy, the margin is about 8 points either way. I wouldn't call
one model better because of a 2 or 3 point difference.

**10. What are the weaknesses of your labels?**
One person made them, so they contain my judgement and my mistakes. I wrote rules first
and didn't look at the model's answers while labeling. A next step would be a second
person labeling some of the same headlines, to see how often we agree.
