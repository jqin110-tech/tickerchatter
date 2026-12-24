"""Score a model's answers against the hand labels.

    python -m sentiment.score                 (validation set)
    python -m sentiment.score --set test      (only for the final comparison)

Compares FinBERT's answers in eval/finbert_predictions.csv with your labels
and prints accuracy, precision and recall for each label, and a confusion
matrix. It prints the same for a baseline that ignores the headline and
always guesses the most common label. A useful model has to beat that.

finetune.py uses the same functions, so every model is scored the same way.
"""
import argparse
from collections import Counter
from pathlib import Path
from typing import Optional

from sentiment.label import read_rows
from sentiment.split import LABELS, load_set

ROOT = Path(__file__).resolve().parent.parent
PREDICTIONS = ROOT / "eval" / "finbert_predictions.csv"


# In every function below, truth is your labels and guesses is the model's
# answers, as two lists in the same order.

def accuracy(truth: list[str], guesses: list[str]) -> float:
    """The share of all headlines the model got right."""
    right = sum(t == g for t, g in zip(truth, guesses))
    return right / len(truth)


def precision(truth: list[str], guesses: list[str], label: str) -> Optional[float]:
    """When the model says this label, how often is it right? None if it never says it."""
    said = guesses.count(label)
    right = sum(t == g == label for t, g in zip(truth, guesses))
    return right / said if said else None


def recall(truth: list[str], guesses: list[str], label: str) -> Optional[float]:
    """Of the headlines that really have this label, how many did the model find?"""
    real = truth.count(label)
    right = sum(t == g == label for t, g in zip(truth, guesses))
    return right / real if real else None


def confusion_matrix(truth: list[str], guesses: list[str]) -> list[list[int]]:
    """Counts of every (your label, model's label) pair. Rows are yours, columns the model's."""
    pairs = Counter(zip(truth, guesses))
    return [[pairs[(t, g)] for g in LABELS] for t in LABELS]


def most_common_label(labels: list[str]) -> str:
    """What the baseline always guesses."""
    return Counter(labels).most_common(1)[0][0]


def percent(value: Optional[float]) -> str:
    return "-" if value is None else f"{value:.0%}"


def report(name: str, truth: list[str], guesses: list[str]) -> str:
    """All the scores for one model, as text to print."""
    lines = [f"{name}: {percent(accuracy(truth, guesses))} accuracy on {len(truth)} headlines", ""]
    lines.append(f"{'':<10}{'precision':>10}{'recall':>10}")
    for label in LABELS:
        p, r = precision(truth, guesses, label), recall(truth, guesses, label)
        lines.append(f"{label:<10}{percent(p):>10}{percent(r):>10}")
    lines += ["", "Confusion matrix (rows: your label, columns: the model's label)"]
    lines.append(" " * 10 + "".join(f"{label:>10}" for label in LABELS))
    for label, counts in zip(LABELS, confusion_matrix(truth, guesses)):
        lines.append(f"{label:<10}" + "".join(f"{count:>10}" for count in counts))
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--set", default="validation", choices=["train", "validation", "test"])
    name = parser.parse_args().set
    if name == "test":
        print("This is the test set. Look at it once, at the very end, and don't change any model after.\n")

    rows = load_set(name)
    truth = [row["label"] for row in rows]
    finbert = {row["id"]: row["finbert_label"] for row in read_rows(PREDICTIONS)}
    # The baseline learns its one answer from the training set, like any other model.
    common = most_common_label([row["label"] for row in load_set("train")])

    print(report(f"Always guess {common}", truth, [common] * len(rows)))
    print()
    print(report("FinBERT", truth, [finbert[row["id"]] for row in rows]))


if __name__ == "__main__":
    main()
