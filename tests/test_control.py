"""Tests for pipeline/control.py, with made-up rows and headlines (no network)."""
from datetime import date, datetime, timedelta, timezone
from xml.etree import ElementTree

from pipeline.control import GROUPS, busy_only_rate, chart_svg, compare, gap_range, read_rows, stock_days, write_rows


def rows(n: int, stories: int, headlines: int, spike: bool) -> list[dict]:
    """n days with the same headline count, the first `stories` of which have a story."""
    return [{"day": "2026-12-01", "symbol": "COST", "headlines": headlines, "spike": spike, "story": i < stories}
            for i in range(n)]


def group(result: dict, label: str) -> dict:
    return next(g for g in result["groups"] if g["label"] == label)


def test_spikes_can_look_better_overall_with_no_difference_inside_any_group():
    # Spike days are mostly busy and busy days find stories more often, but
    # at the same headline count a spike makes no difference.
    made_up = (rows(5, 1, 10, True) + rows(15, 9, 40, True)
               + rows(80, 16, 10, False) + rows(20, 12, 40, False))
    result = compare(made_up)
    assert result["overall"]["spike"] == {"days": 20, "stories": 10, "rate": 0.5}
    assert result["overall"]["normal"] == {"days": 100, "stories": 28, "rate": 0.28}
    for label in ("5-14", "30+"):
        assert group(result, label)["spike"]["rate"] == group(result, label)["normal"]["rate"]


def test_busy_only_rate_explains_a_gap_that_is_all_headline_count():
    made_up = (rows(5, 1, 10, True) + rows(15, 9, 40, True)
               + rows(80, 16, 10, False) + rows(20, 12, 40, False))
    # Spike days score 50% overall, and being busy alone predicts exactly that.
    assert abs(busy_only_rate(compare(made_up)) - 0.5) < 1e-9
    assert busy_only_rate(compare(rows(3, 1, 10, False))) is None   # no spikes to explain


def test_gap_range_surrounds_a_real_gap_and_repeats_exactly():
    made_up = []
    for k in range(12):   # 12 stocks: spikes have a story more often, by a different amount each
        stock = rows(4, 2 + k % 3, 40, True) + rows(10, 3, 40, False)
        made_up += [{**r, "symbol": f"S{k}"} for r in stock]
    low, high = gap_range(made_up, draws=300)
    assert 0 < low < 0.75 - 0.3 < high
    assert (low, high) == gap_range(made_up, draws=300)


def test_chart_is_valid_and_leaves_out_groups_without_spikes():
    svg = chart_svg(compare(rows(4, 3, 40, True) + rows(10, 1, 40, False) + rows(5, 0, 2, False)))
    ElementTree.fromstring(svg)   # raises if the file is broken
    assert "30+ headlines" in svg and "75%" in svg
    assert "0-4 headlines</text>" not in svg


def test_group_edges_belong_to_exactly_one_group():
    for headlines, label in [(0, "0-4"), (4, "0-4"), (5, "5-14"), (14, "5-14"),
                             (15, "15-29"), (29, "15-29"), (30, "30+"), (500, "30+")]:
        result = compare(rows(1, 1, headlines, True))
        assert [g["label"] for g in result["groups"] if g["spike"]["days"]] == [label]


def test_a_group_with_no_days_has_no_rate():
    # 0% would wrongly say "we looked and found no stories".
    result = compare(rows(3, 0, 2, False))
    assert group(result, "0-4")["spike"] == {"days": 0, "stories": 0, "rate": None}
    assert group(result, "0-4")["normal"]["rate"] == 0


def test_no_rows_at_all():
    result = compare([])
    assert result["overall"]["spike"]["rate"] is None
    assert len(result["groups"]) == len(GROUPS)


def headline(day: date, title: str, source: str) -> dict:
    noon = datetime(day.year, day.month, day.day, 20, tzinfo=timezone.utc)  # noon in California
    return {"title": title, "source": source, "published": noon.isoformat()}


def test_stock_days_marks_spikes_and_stories_and_skips_weekends():
    friday = date(2026, 12, 11)
    heads = [headline(friday, f"Costco declares special dividend, part {i}", f"Pub{i}") for i in range(6)]
    heads += [headline(friday - timedelta(days=k), f"Costco opens store number {k}", "Local") for k in range(3, 17)]
    store = {"headlines": {str(i): h for i, h in enumerate(heads)}}
    checks = [{"day": "2026-12-11", "symbol": "COST"}]

    out = [r for r in stock_days(store, checks, friday, friday + timedelta(days=3)) if r["symbol"] == "COST"]
    assert out == [
        {"day": "2026-12-11", "symbol": "COST", "headlines": 6, "spike": True, "story": True},
        {"day": "2026-12-14", "symbol": "COST", "headlines": 0, "spike": False, "story": False},
    ]


def test_saved_rows_read_back_the_same(tmp_path):
    made_up = rows(2, 1, 12, True) + rows(2, 1, 3, False)
    write_rows(made_up, tmp_path / "rows.csv")
    assert read_rows(tmp_path / "rows.csv") == made_up
