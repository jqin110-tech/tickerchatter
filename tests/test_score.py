"""Tests for sentiment/score.py, with made-up labels in a temporary folder."""
import pytest

from sentiment import score, split

# Worked out by hand: 4 of 6 right. Order of the matrix: bullish, bearish, neither.
TRUTH = ["bullish", "bullish", "bearish", "bearish", "neither", "neither"]
GUESSES = ["bullish", "neither", "bearish", "bearish", "neither", "bearish"]


def test_accuracy():
    assert score.accuracy(TRUTH, GUESSES) == pytest.approx(4 / 6)


def test_precision_and_recall():
    # It says bearish three times and is right twice, and it finds both real ones.
    assert score.precision(TRUTH, GUESSES, "bearish") == pytest.approx(2 / 3)
    assert score.recall(TRUTH, GUESSES, "bearish") == 1.0
    # It says bullish once, correctly, but misses the other one.
    assert score.precision(TRUTH, GUESSES, "bullish") == 1.0
    assert score.recall(TRUTH, GUESSES, "bullish") == 0.5


def test_precision_is_none_when_the_label_is_never_guessed():
    assert score.precision(TRUTH, ["neither"] * 6, "bullish") is None


def test_confusion_matrix_has_your_labels_as_rows():
    assert score.confusion_matrix(TRUTH, GUESSES) == [[1, 0, 1],
                                                      [0, 2, 0],
                                                      [0, 1, 1]]


def test_most_common_label():
    assert score.most_common_label(["bullish", "neither", "neither"]) == "neither"


def test_main_scores_finbert_and_the_baseline(tmp_path, monkeypatch, capsys):
    ids = [f"h{i}" for i in range(6)]
    (tmp_path / "labels.csv").write_text(
        "id,label\n" + "".join(f"{i},{t}\n" for i, t in zip(ids, TRUTH)) + "t1,neither\n")
    (tmp_path / "split.csv").write_text(
        "id,split\n" + "".join(f"{i},validation\n" for i in ids) + "t1,train\n")
    # Listed backwards, to check that rows are matched by id and not by position.
    (tmp_path / "predictions.csv").write_text(
        "id,finbert_label\n" + "".join(f"{i},{g}\n" for i, g in reversed(list(zip(ids, GUESSES)))))
    monkeypatch.setattr(score, "load_set", lambda name: split.load_set(
        name, tmp_path / "labels.csv", tmp_path / "split.csv"))
    monkeypatch.setattr(score, "PREDICTIONS", tmp_path / "predictions.csv")
    monkeypatch.setattr("sys.argv", ["score"])

    score.main()
    printed = capsys.readouterr().out
    assert "Always guess neither: 33% accuracy on 6 headlines" in printed
    assert "FinBERT: 67% accuracy on 6 headlines" in printed
