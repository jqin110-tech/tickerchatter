"""Tests for sentiment/finetune.py, with made-up labels in a temporary folder.

The model is a tiny DistilBERT with random weights, built here, so nothing
is downloaded. Needs the packages in requirements-ml.txt. Without them (as
in the hourly job on GitHub) these tests are skipped.
"""
import random

import pytest

torch = pytest.importorskip("torch")
transformers = pytest.importorskip("transformers")

from sentiment import finetune, split  # noqa: E402 (has to come after the skip)

# Each label has its own giveaway word, so even a tiny model can learn them.
WORDS = {"bullish": "soars", "bearish": "sinks", "neither": "waits"}


def made_up_rows(per_label: int) -> list[dict]:
    return [{"title": f"stock {word}", "label": label}
            for label, word in WORDS.items() for _ in range(per_label)]


@pytest.fixture
def tiny_model(tmp_path):
    """The folder of a very small model that loads like the real ones."""
    folder = tmp_path / "tiny"
    folder.mkdir()
    vocabulary = ["[PAD]", "[UNK]", "[CLS]", "[SEP]", "[MASK]", "stock", *WORDS.values()]
    (folder / "vocab.txt").write_text("\n".join(vocabulary))
    transformers.DistilBertTokenizerFast(vocab_file=str(folder / "vocab.txt")).save_pretrained(folder)
    torch.manual_seed(0)
    config = transformers.DistilBertConfig(vocab_size=len(vocabulary), dim=16, hidden_dim=32, n_layers=1, n_heads=2)
    transformers.DistilBertModel(config).save_pretrained(folder)
    return str(folder)


def test_model_outputs_are_named_after_our_labels(tiny_model):
    model = finetune.load_model(tiny_model)
    assert model.config.id2label == {0: "bullish", 1: "bearish", 2: "neither"}


def test_training_teaches_the_model(tiny_model):
    random.seed(0)
    rows = made_up_rows(per_label=16)
    model = finetune.load_model(tiny_model)
    tokenizer = transformers.AutoTokenizer.from_pretrained(tiny_model)
    optimizer = torch.optim.AdamW(model.parameters(), lr=0.01)
    before, _ = finetune.evaluate(model, tokenizer, rows)
    for _ in range(60):   # many passes, because this model starts from nothing
        finetune.train_one_epoch(model, tokenizer, optimizer, rows)
    after, guesses = finetune.evaluate(model, tokenizer, rows)
    assert after < before / 2
    assert guesses == [row["label"] for row in rows]


def test_evaluating_does_not_change_the_model(tiny_model):
    model = finetune.load_model(tiny_model)
    tokenizer = transformers.AutoTokenizer.from_pretrained(tiny_model)
    before = [weights.clone() for weights in model.parameters()]
    finetune.evaluate(model, tokenizer, made_up_rows(per_label=2))
    assert all(torch.equal(old, new) for old, new in zip(before, model.parameters()))


def test_main_saves_a_model_and_never_loads_the_test_set(tiny_model, tmp_path, monkeypatch, capsys):
    rows = [{"id": f"h{i:02}", **row} for i, row in enumerate(made_up_rows(per_label=10))]
    (tmp_path / "labels.csv").write_text(
        "id,title,label\n" + "".join(f"{r['id']},{r['title']},{r['label']}\n" for r in rows))
    (tmp_path / "split.csv").write_text(
        "id,split\n" + "".join(f"{i},{name}\n" for i, name in split.make_split(rows).items()))
    loaded = []

    def load_from_temporary_folder(name):
        loaded.append(name)
        return split.load_set(name, tmp_path / "labels.csv", tmp_path / "split.csv")

    monkeypatch.setattr(finetune, "load_set", load_from_temporary_folder)
    monkeypatch.setattr(finetune, "MODEL_NAMES", {"distilbert": tiny_model})
    monkeypatch.setattr(finetune, "MODELS_FOLDER", tmp_path / "models")
    monkeypatch.setattr("sys.argv", ["finetune", "--model", "distilbert"])

    finetune.main()
    assert sorted(set(loaded)) == ["train", "validation"]
    assert (tmp_path / "models" / "distilbert" / "model.safetensors").exists()
    assert "on 6 headlines" in capsys.readouterr().out
