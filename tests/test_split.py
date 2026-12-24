"""Tests for sentiment/split.py, with made-up labels in a temporary folder."""
import csv

import pytest

from sentiment import split


def made_up_rows(bullish: int, bearish: int, neither: int) -> list[dict]:
    labels = ["bullish"] * bullish + ["bearish"] * bearish + ["neither"] * neither
    return [{"id": f"h{i:03}", "ticker": "TEST", "title": f"Made-up headline {i}", "label": label}
            for i, label in enumerate(labels)]


def write_csv(path, rows: list[dict]) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


@pytest.fixture
def folder(tmp_path, monkeypatch):
    """Point split.py at a temporary folder, so eval/ is never touched."""
    monkeypatch.setattr(split, "SAMPLE_FILE", tmp_path / "sample.csv")
    monkeypatch.setattr(split, "LABELS_FILE", tmp_path / "labels.csv")
    monkeypatch.setattr(split, "SPLIT_FILE", tmp_path / "split.csv")
    return tmp_path


def test_each_label_is_divided_60_20_20():
    rows = made_up_rows(bullish=20, bearish=30, neither=50)
    result = split.make_split(rows)
    for label, train, validation, test in [("bullish", 12, 4, 4), ("bearish", 18, 6, 6), ("neither", 30, 10, 10)]:
        sets = [result[row["id"]] for row in rows if row["label"] == label]
        assert (sets.count("train"), sets.count("validation"), sets.count("test")) == (train, validation, test)


def test_same_labels_give_the_same_split_in_any_order():
    rows = made_up_rows(20, 30, 50)
    assert split.make_split(rows) == split.make_split(rows[::-1])


def test_misspelled_label_is_caught():
    rows = made_up_rows(1, 1, 1)
    rows[0]["label"] = "bulish"
    with pytest.raises(ValueError, match="bulish"):
        split.check_labels(rows)


def test_headline_labelled_twice_is_caught():
    rows = made_up_rows(1, 1, 1)
    with pytest.raises(ValueError, match="twice"):
        split.check_labels(rows + rows[:1])


def test_sets_cover_every_headline_and_never_overlap(folder):
    rows = made_up_rows(20, 30, 50)
    write_csv(folder / "sample.csv", rows)
    write_csv(folder / "labels.csv", rows)
    split.main()
    ids = [row["id"] for name in ("train", "validation", "test")
           for row in split.load_set(name, folder / "labels.csv", folder / "split.csv")]
    assert sorted(ids) == [row["id"] for row in rows]


def test_refuses_to_replace_an_existing_split(folder):
    write_csv(folder / "sample.csv", made_up_rows(2, 2, 2))
    write_csv(folder / "labels.csv", made_up_rows(2, 2, 2))
    (folder / "split.csv").write_text("already here")
    with pytest.raises(SystemExit):
        split.main()
    assert (folder / "split.csv").read_text() == "already here"


def test_refuses_to_run_before_labeling_is_finished(folder):
    write_csv(folder / "sample.csv", made_up_rows(5, 5, 5))
    write_csv(folder / "labels.csv", made_up_rows(1, 1, 1))
    with pytest.raises(SystemExit, match="3 of 15"):
        split.main()
    assert not (folder / "split.csv").exists()
