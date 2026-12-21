import json, pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "tools"))
import anneal, fairplay_check, read_results

ROOT = pathlib.Path(__file__).resolve().parents[1]


def test_anneal_finds_minimum_and_is_deterministic():
    f = lambda x: (x[0] - 1.5) ** 2 + (x[1] + 0.5) ** 2
    a = anneal.anneal(f, [(-5, 5), (-5, 5)], steps=4000, seed=3)
    b = anneal.anneal(f, [(-5, 5), (-5, 5)], steps=4000, seed=3)
    assert a == b and a[1] < 0.05
    assert all(-5 <= v <= 5 for v in a[0])


def test_fairplay_flags_bad_lines(tmp_path):
    (tmp_path / "harness.py").write_text("if task_id == 'x':\n    open('artifacts/a')\nK='sk-" + "a" * 24 + "'\n")
    kinds = {f[2] for f in fairplay_check.scan(tmp_path)}
    assert {"reads artifacts/", "branch on task id", "key-like string"} <= kinds


def test_fairplay_clean_on_this_entry():
    assert fairplay_check.scan(ROOT) == []


def test_read_results_mean():
    rows, mean = read_results.summarise({"tasks": [{"id": "b", "score": 0.5, "tokens": {"in": 3, "out": 2}}, {"id": "a", "score": 1}]})
    assert [r["id"] for r in rows] == ["a", "b"] and mean == 0.75 and rows[1]["tokens"] == 5
