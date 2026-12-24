"""Fine-tune DistilBERT or FinBERT on the hand labels.

    venv-ml/bin/python -m sentiment.finetune --model distilbert
    venv-ml/bin/python -m sentiment.finetune --model finbert

Trains on the training set and checks the model on the validation set after
every epoch (one full pass through the training headlines). It does this
once per learning rate, and keeps the version with the lowest validation
loss in models/<model>/.

The test set is never loaded here. It is only for the final comparison.
"""
import argparse
import random
from pathlib import Path

import torch
from transformers import AutoModelForSequenceClassification, AutoTokenizer

from sentiment.score import most_common_label, report
from sentiment.split import LABELS, load_set

ROOT = Path(__file__).resolve().parent.parent
MODELS_FOLDER = ROOT / "models"   # ignored by git: a trained model is 250 MB or more

MODEL_NAMES = {"distilbert": "distilbert-base-uncased", "finbert": "ProsusAI/finbert"}
LEARNING_RATES = [2e-5, 5e-5]   # how big each correction is; both are tried
EPOCHS = 4                      # the most passes through the training set
BATCH_SIZE = 16                 # headlines per correction
SEED = 42


def load_model(name: str):
    """A pretrained model with three outputs, named after our labels.

    The order matters for FinBERT. Its outputs are positive, negative,
    neutral, and LABELS is bullish, bearish, neither, so each output keeps
    its meaning. DistilBERT has no outputs for this yet, so it gets new
    random ones (transformers prints a warning about that, which is expected).
    """
    return AutoModelForSequenceClassification.from_pretrained(
        name,
        num_labels=len(LABELS),
        id2label=dict(enumerate(LABELS)),
        label2id={label: number for number, label in enumerate(LABELS)},
    )


def make_batches(rows: list[dict]) -> list[list[dict]]:
    return [rows[start:start + BATCH_SIZE] for start in range(0, len(rows), BATCH_SIZE)]


def run_model(model, tokenizer, batch: list[dict]):
    """The loss (how wrong the model is) and the raw scores for one batch."""
    inputs = tokenizer([row["title"] for row in batch], padding=True, truncation=True, return_tensors="pt")
    answers = torch.tensor([LABELS.index(row["label"]) for row in batch])
    output = model(**inputs, labels=answers)
    return output.loss, output.logits


def train_one_epoch(model, tokenizer, optimizer, rows: list[dict]) -> float:
    """Show the model every training headline once. Returns the average loss."""
    model.train()   # training mode: turns dropout on
    total = 0.0
    for batch in make_batches(random.sample(rows, len(rows))):   # a new order each epoch
        loss, _ = run_model(model, tokenizer, batch)
        optimizer.zero_grad()   # forget the previous batch's corrections
        loss.backward()         # work out which way to change each weight
        optimizer.step()        # change every weight a little
        total += loss.item() * len(batch)
    return total / len(rows)


def evaluate(model, tokenizer, rows: list[dict]) -> tuple[float, list[str]]:
    """The average loss and the model's answers, without learning anything."""
    model.eval()   # prediction mode: turns dropout off
    total, guesses = 0.0, []
    with torch.no_grad():
        for batch in make_batches(rows):
            loss, scores = run_model(model, tokenizer, batch)
            total += loss.item() * len(batch)
            guesses += [LABELS[number] for number in scores.argmax(dim=1).tolist()]
    return total / len(rows), guesses


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", required=True, choices=list(MODEL_NAMES))
    choice = parser.parse_args().model
    folder = MODELS_FOLDER / choice

    train_rows = load_set("train")
    validation_rows = load_set("validation")
    truth = [row["label"] for row in validation_rows]
    tokenizer = AutoTokenizer.from_pretrained(MODEL_NAMES[choice])

    best_loss, best_guesses, best_settings = float("inf"), [], ""
    for learning_rate in LEARNING_RATES:
        # Same seed and a fresh model each time, so only the learning rate differs.
        random.seed(SEED)
        torch.manual_seed(SEED)
        model = load_model(MODEL_NAMES[choice])
        optimizer = torch.optim.AdamW(model.parameters(), lr=learning_rate)

        for epoch in range(1, EPOCHS + 1):
            train_loss = train_one_epoch(model, tokenizer, optimizer, train_rows)
            validation_loss, guesses = evaluate(model, tokenizer, validation_rows)
            settings = f"learning rate {learning_rate}, epoch {epoch}"
            print(f"{settings}: training loss {train_loss:.3f}, validation loss {validation_loss:.3f}")
            if validation_loss < best_loss:
                best_loss, best_guesses, best_settings = validation_loss, guesses, settings
                model.save_pretrained(folder)
                tokenizer.save_pretrained(folder)

    common = most_common_label([row["label"] for row in train_rows])
    print(f"\nBest: {best_settings}. Saved in {folder}")
    print("These are validation scores, so they are a bit flattering: this set picked the winner.\n")
    print(report(f"Always guess {common}", truth, [common] * len(truth)))
    print()
    print(report(f"Fine-tuned {choice}", truth, best_guesses))


if __name__ == "__main__":
    main()
