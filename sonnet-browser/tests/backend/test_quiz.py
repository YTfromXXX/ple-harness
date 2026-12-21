"""carquiz/1: generation, schema, state machine, and the browser mirror."""

import json
import math
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from ppc_sdk import quiz as Q

REPO = Path(__file__).resolve().parents[2]
PAGE = REPO / "desktop" / "sonnet" / "index.html"
KEY = "ef64d5f723289d1c"


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.delenv("CURE_API_TOKENS", raising=False)


def test_bank_is_deterministic_valid_and_distinct_enough():
    a, b = Q.bank(), Q.bank()
    assert a == b and set(a) == set(Q.NODE_IDS)
    for node, qs in a.items():
        assert len(qs) == 24 and all(q["node"] == node for q in qs)
        for q in qs:
            Q.validate(q)
            assert q["topic"] in Q.TOPICS
        assert len({q["prompt"] for q in qs}) >= 10          # enough distinct texts for a 5-question ride


def test_each_node_leans_on_its_own_topics():
    b = Q.bank()
    count = lambda node, t: sum(q["topic"] == t for q in b[node])
    assert count("N02", "salt_cap") > count("N03", "salt_cap")
    assert count("N03", "crust_hardness") > count("N01", "crust_hardness")
    assert count("N04", "fluid_dynamics") > count("N01", "fluid_dynamics")


def test_numeric_answers_match_independent_formulas():
    seen = set()
    for qs in Q.bank(60).values():
        for q in qs:
            if q["kind"] != "numeric":
                continue
            p = q["prompt"]
            if m := re.search(r"深さ ([\d,]+) m の海底での静水圧", p):
                exp, seen_k = 1030 * 9.81 * int(m[1].replace(",", "")) / 1e6, "sea"
            elif m := re.search(r"水で満たされた深さ ([\d,]+) m", p):
                exp, seen_k = 1000 * 9.81 * int(m[1].replace(",", "")) / 1e6, "land"
            elif m := re.search(r"孔隙圧が ([\d.]+) MPa のとき、孔隙圧比", p):
                z = int(re.search(r"深さ ([\d,]+) m の上載圧", p)[1].replace(",", ""))
                exp, seen_k = float(m[1]) / (2300 * 9.81 * z / 1e6), "lambda"
            elif m := re.search(r"k = (\d+) mD、粘度 μ = (\d+) mPa·s、圧力差 ΔP = (\d+) MPa、距離 L = (\d+) m", p):
                k, mu, dp, L = map(int, m.groups())
                exp, seen_k = k * 9.869233e-16 / (mu * 1e-3) * dp * 1e6 / L * 1e6, "darcy"
            elif m := re.search(r"孔隙圧が ([\d.]+) MPa、坑内の流体は密度 (\d+) kg/m³", p):
                z = int(re.search(r"深さ ([\d,]+) m の貯留層", p)[1].replace(",", ""))
                exp, seen_k = float(m[1]) - int(m[2]) * 9.81 * z / 1e6, "wellhead"
            else:
                pytest.fail("unrecognised numeric prompt: " + p)
            assert abs(exp - q["answer"]) <= q["tol"], (seen_k, p, exp, q["answer"])
            seen.add(seen_k)
    assert seen == {"sea", "land", "lambda", "darcy", "wellhead"}
    # a land site never asks about the seabed
    assert not any("海底" in q["prompt"] for n in ("N01", "N02", "N03", "N04") for q in Q.bank()[n])


def test_validate_rejects_bad_questions():
    q = Q.make("N01", 3)
    for bad in (dict(q, node="N09"), dict(q, difficulty=4), {k: v for k, v in q.items() if k != "explain"},
                dict(q, extra=1), dict(q, kind="mcq", answer=9, choices=["a", "b", "c"]),
                dict(q, kind="numeric", tol=0, unit="MPa", answer=1.0)):
        with pytest.raises(ValueError):
            Q.validate(bad)
    assert json.loads((REPO / "ppc_sdk/data/carquiz.schema.json").read_text()) == Q.SCHEMA


def test_ride_depends_on_key_and_is_stable():
    r = Q.ride("N03", KEY, 1)
    assert r == Q.ride("N03", KEY, 1) and r["format"] == "carquiz/1" and len(r["questions"]) == 5
    assert len({q["prompt"] for q in r["questions"]}) == 5
    assert [q["id"] for q in Q.ride("N03", "0" * 16, 1)["questions"]] != [q["id"] for q in r["questions"]]
    with pytest.raises(ValueError):
        Q.ride("N06", KEY)


def test_state_machine():
    run = Q.Run()
    assert run.octane == 98.0 and run.rate == 0.0 and not run.boosted
    qs = Q.bank()["N01"]
    easy = next(q for q in qs if q["difficulty"] == 1)
    r = run.answer(easy, easy["answer"] if easy["kind"] == "numeric" else easy["answer"])
    assert r["correct"] and r["gain"] == 2.0 and run.octane == 100.0 and run.streak == 1
    assert run.answer(easy, easy["answer"])["counted"] is False and run.octane == 100.0       # no farming
    hard = next(q for q in qs if q["difficulty"] == 3)
    wrong = hard["answer"] + 5 if hard["kind"] == "numeric" else (hard["answer"] + 1) % len(hard["choices"])
    assert run.answer(hard, wrong)["correct"] is False and run.streak == 0 and run.octane == 100.0
    # a long clean run passes 140 and stops at the cap; the rate never passes R_MAX
    run = Q.Run()
    for node in Q.bank().values():
        for q in node:
            run.answer(q, q["answer"])
    assert run.boosted and run.octane == 160.0 and 0 < run.rate < Q.R_MAX
    assert Q.drive_time(28, 0.0) == 28.0 and Q.drive_time(28, 0.25) == 21.0


def test_numeric_check_edges():
    q = {"kind": "numeric", "answer": 35.4, "tol": 0.2}
    assert Q.check(q, "35.2") and Q.check(q, 35.6) and not Q.check(q, 35.7) and not Q.check(q, "abc") and not Q.check(q, None)
    m = {"kind": "mcq", "answer": 1}
    assert Q.check(m, 1) and not Q.check(m, 0) and not Q.check(m, True) and not Q.check(m, "1")


JS = r"""
const {chromium} = require('playwright');
(async () => {
  const [page, spec] = [process.argv[2], JSON.parse(process.argv[3])];
  const b = await chromium.launch(); const errs = [];
  const p = await b.newPage({viewport: {width: 1280, height: 900}}); p.on('pageerror', e => errs.push(e.message));
  await p.route(/^https?:\/\//, r => /fonts\./.test(r.request().url()) ? r.abort() : (errs.push('net ' + r.request().url()), r.abort()));
  await p.goto('file://' + page, {waitUntil: 'domcontentloaded'});
  const r = {};
  r.rides = await p.evaluate(async c => { const o = []; for (const [n, k, rd] of c) o.push((await Quiz.ride(n, k, rd)).questions.map(q => q.id)); return o; }, spec.rides);
  r.card = await p.evaluate(seq => { const run = new Quiz.Run(); const out = [];
      for (const [n, i, given] of seq) { const q = SONNET_QUIZ.bank[n][i]; out.push(run.answer(q, given === null ? q.answer : given)); }
      return {x: run.x, octane: run.octane, rate: run.rate, streak: run.streak, best: run.best, correct: run.correct, wrong: run.wrong, gains: out.map(o => o.gain)}; }, spec.seq);
  // drive the page: choose a site and answer its five questions correctly
  await p.click('#pageList [data-go="sonnet://carnav/quiz"]');
  r.keyShown = await p.textContent('#qKey');
  await p.click('[data-node="N03"]');
  for (const q of spec.ride) {
    if (q.kind === 'mcq') await p.click(`[data-pick="${q.answer}"]`);
    else { await p.fill('#qAns', String(q.answer)); await p.click('#qSend'); }
    await p.waitForSelector('#qNext'); await p.click('#qNext');
  }
  r.summary = await p.textContent('#quizBox');
  r.rate = await p.evaluate(() => window.CARNAV_RATE); r.run = await p.evaluate(() => ({octane: Quiz.run.octane, correct: Quiz.run.correct}));
  await p.click('[data-go="sonnet://carnav/map"]');
  r.dur = await p.getAttribute('#mapSvg animateMotion', 'dur');
  r.tableRows = await p.evaluate(() => 0);
  await p.click('#pageList [data-go="sonnet://carnav/quiz"]');
  r.keysRows = await p.$$eval('table tr', t => t.length);
  r.errs = errs; console.log(JSON.stringify(r)); await b.close();
})().catch(e => { console.error(e.message); process.exit(3); });
"""


def test_browser_mirror_and_page_flow(tmp_path):
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    rides = [("N01", KEY, None), ("N03", "0" * 16, None), ("N05", KEY, 3), ("N02", "a" * 16, 7)]
    bank = Q.bank()
    seq = [("N01", i, None) for i in range(6)] + [("N04", 2, 9999), ("N04", 3, None), ("N01", 2, None), ("N05", 7, None)]
    zero_ride = Q.ride("N03", "0" * 16, None)
    spec = {"rides": rides, "seq": seq, "ride": zero_ride["questions"]}
    (tmp_path / "t.js").write_text(JS, encoding="utf-8")
    run = subprocess.run([node, str(tmp_path / "t.js"), str(PAGE), json.dumps(spec)], capture_output=True, text=True, timeout=120)
    if "Cannot find module" in run.stderr:
        pytest.skip("playwright not available")
    assert run.returncode == 0, run.stderr[-600:]
    r = json.loads(run.stdout)
    assert r["errs"] == []
    assert r["rides"] == [[q["id"] for q in Q.ride(n, k, rd)["questions"]] for n, k, rd in rides]

    py = Q.Run()
    gains = [py.answer(bank[n][i], bank[n][i]["answer"] if g is None else g)["gain"] for n, i, g in seq]
    c = r["card"]
    assert (c["x"], c["streak"], c["best"], c["correct"], c["wrong"]) == (py.octane_x100, py.streak, py.best_streak, py.correct, py.wrong)
    assert c["gains"] == gains and abs(c["rate"] - py.rate) <= 1e-4

    done = Q.Run()
    for q in zero_ride["questions"]:
        done.answer(q, q["answer"])
    assert "未入場" in r["keyShown"] and "到着" in r["summary"]
    assert r["run"] == {"octane": done.octane, "correct": 5} and abs(r["rate"] - done.rate) <= 1e-4
    assert r["dur"] == f"{28 * (1 - r['rate']):.1f}s" and float(r["dur"][:-1]) < 28.0
    assert r["keysRows"] >= 4                                  # the simulation table is on the page


def test_english_bank_mirrors_japanese():
    ja, en = Q.bank(6, "s", "ja"), Q.bank(6, "s", "en")
    assert ja.keys() == en.keys()
    jp = re.compile(r"[぀-ヿ一-鿿]")
    for nid in ja:
        for a, b in zip(ja[nid], en[nid]):
            for k in ("id", "kind", "topic", "answer", "tol", "difficulty"):
                assert a.get(k) == b.get(k), (nid, k)
            text = " ".join([b["prompt"], b.get("explain", "")] + [str(c) for c in b.get("choices", [])])
            assert not jp.search(text), (nid, text)


def test_english_competition_has_same_solution():
    ja, en = Q.competition("contest-salt-1", 5, "ja"), Q.competition("contest-salt-1", 5, "en")
    assert [(q["id"], q.get("kind"), q.get("tol")) for n in ja for q in ja[n]] == [(q["id"], q.get("kind"), q.get("tol")) for n in en for q in en[n]]
