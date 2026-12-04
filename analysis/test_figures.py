"""Tests for analysis/figures.py.

Every results.json here is SYNTHETIC (built by `fake_run`) to exercise the
code paths. None of these numbers is a PLE result or may appear in the Writeup.
"""

import json
import sys
from pathlib import Path
from xml.etree import ElementTree as ET

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import figures as F  # noqa: E402


def task(i, score, kind="ok", measured=True, inp=1000, cache=0, out=100, seconds=60.0):
    return {"id": f"synthetic-{i:02d}", "score": score, "kind": kind, "measured": measured,
            "seconds": seconds, "tokens": {"input": inp, "cache": cache, "output": out}}


def fake_run(tmp_path, name, tasks, model="synthetic/model", complete=True):
    doc = {"submission": "synthetic", "model": model, "complete": complete, "tasks": tasks,
           "score": sum(t["score"] for t in tasks) / len(tasks)}
    p = tmp_path / name / "results.json"
    p.parent.mkdir(parents=True)
    p.write_text(json.dumps(doc), encoding="utf-8")
    return p


def mixed(n=29):
    kinds = [(1.0, "ok", True), (0.5, "ok", True), (0.0, "ok", True), (0.0, "harness", False),
             (0.0, "not started", False), (0.0, "grader failed", False), (0.0, "not run", False)]
    return [task(i, *kinds[i % len(kinds)]) for i in range(n)]


def test_outcome_covers_every_kind():
    seen = {F.outcome(t) for t in mixed()}
    assert seen == {k for k, _, _ in F.OUTCOMES}
    assert F.outcome(task(0, 0.3, kind="harness")) == "harness"


def test_cost_bills_cached_input_at_cache_rate():
    price = {"input_per_mtok": 2.0, "cache_read_per_mtok": 0.5, "output_per_mtok": 10.0}
    t = task(0, 1.0, inp=1_000_000, cache=400_000, out=100_000)
    assert F.task_cost(t, price) == pytest.approx(0.6 * 2.0 + 0.4 * 0.5 + 0.1 * 10.0)


def test_cost_refuses_missing_price(tmp_path):
    doc = F.load_results(fake_run(tmp_path, "a", mixed()))
    with pytest.raises(F.FigureError, match="no price"):
        F.summarise("a", doc, "cost", {"synthetic/model": {"input_per_mtok": None}})


def test_score_counts_unmeasured_as_zero(tmp_path):
    doc = F.load_results(fake_run(tmp_path, "a", [task(0, 1.0), task(1, 0.0, kind="not run", measured=False)]))
    assert F.summarise("a", doc, "tokens", None)["score"] == 0.5


def test_pareto_and_plateau():
    pts = [{"x": 1, "score": 0.30}, {"x": 2, "score": 0.50}, {"x": 3, "score": 0.40},
           {"x": 4, "score": 0.51}, {"x": 8, "score": 0.52}]
    assert [p["x"] for p in F.pareto(pts)] == [1, 2, 4, 8]
    assert F.plateau(pts, 0.02)["x"] == 2


def test_fig2_and_fig3_are_valid_svg(tmp_path):
    a = fake_run(tmp_path, "low", [task(i, 0.2 * (i % 3), inp=2000) for i in range(29)])
    b = fake_run(tmp_path, "high", mixed(), complete=False)
    assert F.main(["fig2", f"low={a}", f"high={b}", "--x", "tokens", "--out", str(tmp_path / "f2.svg")]) == 0
    assert F.main(["fig3", str(b), "--tags", str(tmp_path / "none.csv"), "--out", str(tmp_path / "f3.svg")]) == 0
    for f in ("f2.svg", "f3.svg"):
        root = ET.parse(tmp_path / f).getroot()
        assert root.tag.endswith("svg")
    assert "Not tagged yet" in (tmp_path / "f3.svg").read_text()


def test_tags_roundtrip(tmp_path, capsys):
    run = fake_run(tmp_path, "r", mixed(7))
    assert F.main(["tags-template", str(run)]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[0] == "task_id,score,kind,tag,note"
    lost = [l.split(",")[0] for l in lines[1:] if not l.startswith("#")]
    assert len(lost) == 6  # every task except the one with full marks
    csv = tmp_path / "tags.csv"
    csv.write_text("task_id,score,kind,tag,note\n" + f"{lost[0]},0,ok,units,\n", encoding="utf-8")
    svg = F.fig3(F.load_results(run), F.load_tags(csv))
    assert "1 of 6 lost tasks tagged" in svg
    csv.write_text("task_id,score,kind,tag,note\n" + f"{lost[0]},0,ok,typo,\n", encoding="utf-8")
    with pytest.raises(F.FigureError, match="unknown tag"):
        F.load_tags(csv)


def test_bad_inputs_exit_nonzero(tmp_path):
    (tmp_path / "x.json").write_text("{}", encoding="utf-8")
    assert F.main(["fig3", str(tmp_path / "x.json"), "--out", str(tmp_path / "o.svg")]) == 1
    assert F.main(["fig2", str(tmp_path / "x.json"), "--out", str(tmp_path / "o.svg")]) == 1
