"""Split the hand labels into training, validation and test sets.

    python -m sentiment.split

Reads eval/sentiment_labels.csv and writes eval/sentiment_split.csv: one
row per headline, saying which set it belongs to.

- train (60%): the model learns from these
- validation (20%): used to choose settings
- test (20%): locked away until the final comparison

The split is stratified: each label is divided 60/20/20 on its own, so all
three sets have about the same mix of bullish, bearish and neither.

It runs once. If the split file already exists the script stops, because a
new split could move test headlines into the training set.
"""
import csv
import random
import sys
from pathlib import Path

from sentiment.label import KEYS, LABELS as LABELS_FILE, SAMPLE as SAMPLE_FILE, read_rows

ROOT = Path(__file__).resolve().parent.parent
SPLIT_FILE = ROOT / "eval" / "sentiment_split.csv"

LABELS = list(KEYS.values())   # bullish, bearish, neither
VALIDATION_SHARE = 0.20
TEST_SHARE = 0.20              # whatever is left (60%) is for training
SEED = 42   # any fixed number works; fixing it makes the shuffle repeatable


def check_labels(rows: list[dict]) -> None:
    """Stop if a label is misspelled or a headline was labelled twice."""
    seen = set()
    for row in rows:
        if row["label"] not in LABELS:
            raise ValueError(f"Unknown label {row['label']!r} for headline {row['id']}. Use one of {LABELS}.")
        if row["id"] in seen:
            raise ValueError(f"Headline {row['id']} is labelled twice. Delete one of the two lines.")
        seen.add(row["id"])


def make_split(rows: list[dict]) -> dict[str, str]:
    """Which set each headline goes in: {headline id: "train", "validation" or "test"}."""
    split = {}
    shuffler = random.Random(SEED)
    for label in LABELS:
        # Sort first, so the order you labelled them in makes no difference.
        ids = sorted(row["id"] for row in rows if row["label"] == label)
        shuffler.shuffle(ids)
        test_size = round(len(ids) * TEST_SHARE)
        validation_size = round(len(ids) * VALIDATION_SHARE)
        for position, headline_id in enumerate(ids):
            if position < test_size:
                split[headline_id] = "test"
            elif position < test_size + validation_size:
                split[headline_id] = "validation"
            else:
                split[headline_id] = "train"
    return split


def load_set(name: str, labels_file: Path = LABELS_FILE, split_file: Path = SPLIT_FILE) -> list[dict]:
    """The labelled headlines in one set. The other scripts use this."""
    if not split_file.exists():
        sys.exit(f"{split_file} doesn't exist yet. Run python -m sentiment.split first.")
    rows = read_rows(labels_file)
    check_labels(rows)
    set_of = {row["id"]: row["split"] for row in read_rows(split_file)}
    return [row for row in rows if set_of.get(row["id"]) == name]


def main() -> None:
    rows = read_rows(LABELS_FILE)
    sample_size = len(read_rows(SAMPLE_FILE))
    if SPLIT_FILE.exists():
        sys.exit(f"{SPLIT_FILE} already exists. Keep it, so the test set stays the same.")
    if len(rows) < sample_size:
        sys.exit(f"Only {len(rows)} of {sample_size} headlines are labelled. Finish labeling first.")
    check_labels(rows)

    split = make_split(rows)
    with SPLIT_FILE.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["id", "split"])
        writer.writerows(sorted(split.items()))

    for name in ("train", "validation", "test"):
        labels = [row["label"] for row in rows if split[row["id"]] == name]
        counts = ", ".join(f"{labels.count(label)} {label}" for label in LABELS)
        print(f"{name:<10} {len(labels):>3} headlines: {counts}")
    print(f"Saved to {SPLIT_FILE}")


if __name__ == "__main__":
    main()
