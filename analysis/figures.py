"""Figures 2 and 3 for the Writeup, from real `eval/run.py` results only.

    python analysis/figures.py fig2 LABEL=runs/<run>/results.json [LABEL=...] \
        [--x cost|tokens|seconds] [--prices analysis/prices.json] [--out writeup/fig2_score_cost.svg]
    python analysis/figures.py fig3 runs/<run>/results.json [--tags analysis/failure_tags.csv] \
        [--out writeup/fig3_failures.svg]
    python analysis/figures.py tags-template runs/<run>/results.json > analysis/failure_tags.csv

Figure 2 — score vs compute: one point per run (a model or a harness setting,
e.g. a thinking level), mean dev score against mean compute per task, with the
Pareto frontier (no other run is both cheaper and better) and the plateau
(the cheapest run within `--plateau` of the best score). Cost needs per-token
prices in prices.json; a model without prices is refused for `--x cost`, so
no price is ever guessed. Tokens (input + output) and runtime need no prices.

Figure 3 — failure breakdown on the dev tasks: the outcome of every task from
results.json (full marks, partial, zero, harness error, not started, grader or
evaluator fault), and, when failure_tags.csv is filled in by reading the
trajectories, how many lost tasks fall in each error class of the Writeup's
self-check. Standard library only; the output is SVG (fig1's style).
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import sys
from html import escape
from pathlib import Path

HERE = Path(__file__).resolve().parent
INK, MUTED, GRID, ACCENT, QUIET = "#1f2933", "#52606d", "#d9e2ec", "#d9480f", "#829ab1"
FONT = "Inter, Helvetica, Arial, sans-serif"

OUTCOMES = [  # (key, label, colour)
    ("full", "Full marks (score = 1)", "#2f9e44"),
    ("partial", "Partial score", "#94d82d"),
    ("zero", "Ran, scored 0", "#f59f00"),
    ("harness", "Harness error or timeout", ACCENT),
    ("not started", "Not started", "#c92a2a"),
    ("fault", "Grader / evaluator fault", QUIET),
    ("unmeasured", "Not measured", "#bcccdc"),
]
TAGS = [  # the self-check's error classes (Writeup §2) plus the rest
    ("path_format", "Wrong path or format"),
    ("units", "Missing or mixed units"),
    ("code_limit", "Code limit not checked"),
    ("stale", "Stale result after a change"),
    ("unfinished", "Unfinished at the deadline"),
    ("names", "Two names for one thing"),
    ("domain", "Domain reasoning wrong"),
    ("other", "Other"),
]


class FigureError(ValueError):
    pass


def load_results(path: str | Path) -> dict:
    p = Path(path)
    if p.is_dir():
        p = p / "results.json"
    try:
        doc = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        raise FigureError(f"cannot read {p}: {e}") from e
    if not isinstance(doc.get("tasks"), list) or not doc["tasks"]:
        raise FigureError(f"{p} lists no tasks (is it an eval/run.py results.json?)")
    return doc


def outcome(t: dict) -> str:
    kind = t.get("kind") or "not run"
    if t.get("measured"):
        s = float(t.get("score") or 0.0)
        if kind == "harness":
            return "harness"
        return "full" if s >= 1.0 else ("partial" if s > 0 else "zero")
    if kind == "not started":
        return "not started"
    if kind == "harness":
        return "harness"
    if kind in ("grader failed", "checks failed", "evaluator", "no reward", "harbor failed", "image", "task error"):
        return "fault"
    return "unmeasured"


def task_tokens(t: dict) -> tuple[int, int, int]:
    tok = t.get("tokens") or {}
    return int(tok.get("input", 0)), int(tok.get("cache", 0)), int(tok.get("output", 0))


def task_cost(t: dict, price: dict) -> float:
    """USD for one task. Harbor's input count includes cached tokens, so the
    cached part is billed at the cache rate and the rest at the input rate."""
    inp, cache, out = task_tokens(t)
    return ((inp - cache) * price["input_per_mtok"] + cache * price["cache_read_per_mtok"]
            + out * price["output_per_mtok"]) / 1e6


def summarise(label: str, doc: dict, x: str, prices: dict | None) -> dict:
    tasks = doc["tasks"]
    measured = [t for t in tasks if t.get("measured")]
    if not measured:
        raise FigureError(f"{label}: no measured task")
    score = sum(float(t.get("score") or 0) for t in tasks) / len(tasks)  # as eval/run.py: unmeasured = 0
    if x == "cost":
        model = doc.get("model") or ""
        price = (prices or {}).get(model)
        if not price or any(price.get(k) is None for k in ("input_per_mtok", "cache_read_per_mtok", "output_per_mtok")):
            raise FigureError(f"{label}: no price for model {model!r} in prices.json — fill it from the "
                              "official pricing page, or use --x tokens")
        vals = [task_cost(t, price) for t in measured]
    elif x == "tokens":
        vals = [task_tokens(t)[0] + task_tokens(t)[2] for t in measured]
    else:
        vals = [float(t.get("seconds") or 0) for t in measured]
    return {"label": label, "model": doc.get("model"), "score": score, "x": sum(vals) / len(vals),
            "n": len(tasks), "measured": len(measured), "complete": bool(doc.get("complete"))}


def pareto(points: list[dict]) -> list[dict]:
    """Points no other point beats on both axes (lower x, higher score)."""
    front, best = [], -1.0
    for p in sorted(points, key=lambda p: (p["x"], -p["score"])):
        if p["score"] > best:
            front.append(p)
            best = p["score"]
    return front


def plateau(points: list[dict], tol: float) -> dict:
    top = max(p["score"] for p in points)
    return min((p for p in points if p["score"] >= top - tol), key=lambda p: p["x"])


def _nice(lo: float, hi: float, n: int = 5) -> list[float]:
    if hi <= lo:
        hi = lo + 1
    raw = (hi - lo) / n
    mag = 10 ** math.floor(math.log10(raw))
    step = min((m * mag for m in (1, 2, 2.5, 5, 10) if m * mag >= raw), default=mag * 10)
    start = math.floor(lo / step) * step
    return [round(start + i * step, 10) for i in range(int(math.ceil((hi - start) / step)) + 1)]


def _fmt(v: float, x: str) -> str:
    if x == "cost":
        return f"${v:.3f}" if v < 1 else f"${v:,.2f}"
    if x == "tokens":
        return f"{v / 1e6:.1f}M" if v >= 1e6 else (f"{v / 1e3:.0f}k" if v >= 1e3 else f"{v:.0f}")
    return f"{v / 60:.0f} min" if v >= 120 else f"{v:.0f} s"


def _svg(w: int, h: int, body: list[str], title: str) -> str:
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" '
            f'font-family="{FONT}" role="img" aria-label="{escape(title)}">\n'
            f'<rect width="{w}" height="{h}" fill="#ffffff"/>\n' + "\n".join(body) + "\n</svg>\n")


XLABEL = {"cost": "Mean cost per task (USD, official per-token prices)",
          "tokens": "Mean tokens per task (input + output)", "seconds": "Mean agent runtime per task"}


def fig2(points: list[dict], x: str, tol: float, qualify: float | None) -> str:
    W, H, L, R, T, B = 1600, 900, 120, 60, 110, 110
    pw, ph = W - L - R, H - T - B
    xs = _nice(0, max(p["x"] for p in points) * 1.08)
    ys = [i / 10 for i in range(11)]
    top = max(p["score"] for p in points)
    ymax = min(1.0, max(0.2, math.ceil((top + 0.1) * 10) / 10))
    ys = [v for v in ys if v <= ymax + 1e-9]
    X = lambda v: L + pw * v / xs[-1]
    Y = lambda v: T + ph * (1 - v / ymax)
    front, plat = pareto(points), plateau(points, tol)
    best = max(points, key=lambda p: p["score"])
    out = [f'<text x="40" y="44" font-size="26" font-weight="700" fill="{INK}">'
           f'Figure 2 — dev score against {"cost" if x == "cost" else "compute"}: '
           f'{escape(plat["label"])} reaches the plateau</text>',
           f'<text x="40" y="74" font-size="16" fill="{MUTED}">{points[0]["n"]} dev tasks per run · '
           f'plateau = cheapest run within {tol:.2f} of the best mean score · line = Pareto frontier</text>']
    for v in ys:
        out.append(f'<line x1="{L}" x2="{L + pw}" y1="{Y(v):.1f}" y2="{Y(v):.1f}" stroke="{GRID}"/>')
        out.append(f'<text x="{L - 12}" y="{Y(v) + 5:.1f}" font-size="15" fill="{MUTED}" text-anchor="end">{v:.1f}</text>')
    for v in xs:
        out.append(f'<text x="{X(v):.1f}" y="{T + ph + 28}" font-size="15" fill="{MUTED}" text-anchor="middle">{_fmt(v, x)}</text>')
    out.append(f'<line x1="{L}" x2="{L + pw}" y1="{T + ph}" y2="{T + ph}" stroke="{INK}" stroke-width="1.5"/>')
    out.append(f'<text x="{L + pw / 2}" y="{H - 40}" font-size="16" fill="{INK}" text-anchor="middle">{XLABEL[x]}</text>')
    out.append(f'<text x="{L - 80}" y="{T + ph / 2}" font-size="16" fill="{INK}" text-anchor="middle" '
               f'transform="rotate(-90 {L - 80} {T + ph / 2})">Mean dev score (0–1)</text>')
    if qualify is not None and qualify <= ymax:
        out.append(f'<line x1="{L}" x2="{L + pw}" y1="{Y(qualify):.1f}" y2="{Y(qualify):.1f}" stroke="{QUIET}" stroke-dasharray="6 6"/>')
        out.append(f'<text x="{L + pw - 6}" y="{Y(qualify) - 8:.1f}" font-size="14" fill="{MUTED}" text-anchor="end">'
                   f'Stage 2 qualifying mean {qualify:g} (hidden test set)</text>')
    if len(front) > 1:
        pts = " ".join(f"{X(p['x']):.1f},{Y(p['score']):.1f}" for p in front)
        out.append(f'<polyline points="{pts}" fill="none" stroke="{INK}" stroke-width="2"/>')
    out.append(f'<line x1="{X(plat["x"]):.1f}" x2="{X(plat["x"]):.1f}" y1="{T}" y2="{T + ph}" stroke="{ACCENT}" stroke-dasharray="4 6"/>')
    out.append(f'<text x="{X(plat["x"]) + 8:.1f}" y="{T + 18}" font-size="14" fill="{ACCENT}">plateau</text>')
    if best["score"] < 1:
        out.append(f'<text x="{L + 8}" y="{T + 18}" font-size="14" fill="{MUTED}">headroom to 1.0: {1 - best["score"]:.2f} '
                   f'(best {best["score"]:.3f})</text>')
    on_front = {id(p) for p in front}
    for p in points:
        fill = ACCENT if p is plat else (INK if id(p) in on_front else "#ffffff")
        out.append(f'<circle cx="{X(p["x"]):.1f}" cy="{Y(p["score"]):.1f}" r="8" fill="{fill}" stroke="{INK}" stroke-width="2"/>')
    # direct labels beside each point; nudged apart vertically so they never collide
    placed: list[float] = []
    for p in sorted(points, key=lambda p: Y(p["score"])):
        px, py = X(p["x"]), Y(p["score"])
        ly = py - 14
        for q in sorted(placed):
            if abs(ly - q) < 22:
                ly = q + 22
        placed.append(ly)
        left = px > L + pw - 330
        tx = px - 14 if left else px + 14
        tail = "" if p["complete"] else f" · {p['measured']}/{p['n']} measured"
        out.append(f'<text x="{tx:.1f}" y="{ly:.1f}" font-size="15" fill="{INK}" stroke="#ffffff" stroke-width="5" paint-order="stroke" '
                   f'text-anchor="{"end" if left else "start"}">{escape(p["label"])} '
                   f'<tspan fill="{MUTED}">{p["score"]:.3f} · {_fmt(p["x"], x)}{tail}</tspan></text>')
    return _svg(W, H, out, "Figure 2: dev score against compute per run, with Pareto frontier and plateau")


def load_tags(path: str | Path | None) -> dict[str, str]:
    if not path or not Path(path).exists():
        return {}
    known = {k for k, _ in TAGS}
    tags = {}
    with open(path, encoding="utf-8") as fh:
        for i, row in enumerate(csv.DictReader(fh), start=2):
            tag = (row.get("tag") or "").strip()
            if not tag:
                continue
            if tag not in known:
                raise FigureError(f"{path}:{i}: unknown tag {tag!r}; use one of {', '.join(sorted(known))}")
            tags[row["task_id"].strip()] = tag
    return tags


def fig3(doc: dict, tags: dict[str, str]) -> str:
    W, H = 1600, 130 + len(TAGS) * 58 + 70
    tasks = doc["tasks"]
    counts = {k: 0 for k, _, _ in OUTCOMES}
    for t in tasks:
        counts[outcome(t)] += 1
    n = len(tasks)
    lost = [t["id"] for t in tasks if outcome(t) != "full"]
    full = counts["full"]
    out = [f'<text x="40" y="44" font-size="26" font-weight="700" fill="{INK}">'
           f'Figure 3 — dev failure breakdown: {n - full} of {n} tasks lost points</text>',
           f'<text x="40" y="74" font-size="16" fill="{MUTED}">model {escape(str(doc.get("model")))} · '
           f'mean score {float(doc.get("score") or 0):.3f} · from results.json'
           + (" and failure_tags.csv (read from trajectories)" if tags else "") + '</text>']
    # left: outcome bars, one row each
    L, T, bw, rh = 380, 130, 380, 58
    out.append(f'<text x="40" y="{T - 16}" font-size="18" font-weight="700" fill="{INK}">Outcome of every task</text>')
    for i, (k, label, colour) in enumerate(OUTCOMES):
        y, c = T + i * rh, counts[k]
        out.append(f'<text x="40" y="{y + 28}" font-size="16" fill="{INK}">{label}</text>')
        out.append(f'<rect x="{L}" y="{y + 8}" width="{bw}" height="30" fill="#f0f4f8"/>')
        out.append(f'<rect x="{L}" y="{y + 8}" width="{bw * c / n:.1f}" height="30" fill="{colour}"/>')
        out.append(f'<text x="{L + bw + 12}" y="{y + 29}" font-size="16" fill="{INK}" font-weight="700">{c}</text>')
    # right: error classes of the lost tasks
    L2, T2, bw2 = 1110, 130, 360
    out.append(f'<text x="840" y="{T2 - 16}" font-size="18" font-weight="700" fill="{INK}">Why the {len(lost)} lost tasks lost points</text>')
    tagged = {k: 0 for k, _ in TAGS}
    for tid in lost:
        if tid in tags:
            tagged[tags[tid]] += 1
    done = sum(tagged.values())
    if not tags:
        out.append(f'<text x="840" y="{T2 + 30}" font-size="16" fill="{MUTED}">Not tagged yet: run tags-template, read each</text>')
        out.append(f'<text x="840" y="{T2 + 54}" font-size="16" fill="{MUTED}">trajectory, and fill analysis/failure_tags.csv.</text>')
    else:
        top = max(1, max(tagged.values()))
        for i, (k, label) in enumerate(TAGS):
            y, c = T2 + i * rh, tagged[k]
            colour = ACCENT if k in ("path_format", "units", "code_limit", "stale", "unfinished", "names") else QUIET
            out.append(f'<text x="840" y="{y + 28}" font-size="16" fill="{INK}">{label}</text>')
            out.append(f'<rect x="{L2}" y="{y + 8}" width="{bw2 * c / top:.1f}" height="30" fill="{colour}"/>')
            out.append(f'<text x="{L2 + bw2 * c / top + 10:.1f}" y="{y + 29}" font-size="16" fill="{INK}" font-weight="700">{c}</text>')
        y = T2 + len(TAGS) * rh + 20
        out.append(f'<text x="840" y="{y}" font-size="15" fill="{MUTED}">orange = an error class the self-check targets · '
                   f'{done} of {len(lost)} lost tasks tagged</text>')
    return _svg(W, H, out, "Figure 3: outcome of every dev task and error classes of the lost tasks")


def tags_template(doc: dict) -> str:
    rows = ["task_id,score,kind,tag,note"]
    for t in doc["tasks"]:
        if outcome(t) != "full":
            rows.append(f"{t['id']},{float(t.get('score') or 0):.3f},{t.get('kind')},,")
    return "\n".join(rows) + "\n" + "# tags: " + " | ".join(k for k, _ in TAGS) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    a2 = sub.add_parser("fig2")
    a2.add_argument("runs", nargs="+", help="LABEL=path/to/results.json")
    a2.add_argument("--x", choices=("cost", "tokens", "seconds"), default="tokens")
    a2.add_argument("--prices", default=str(HERE / "prices.json"))
    a2.add_argument("--plateau", type=float, default=0.02)
    a2.add_argument("--qualify", type=float, default=0.138)
    a2.add_argument("--out", default="writeup/fig2_score_cost.svg")
    a3 = sub.add_parser("fig3")
    a3.add_argument("run")
    a3.add_argument("--tags", default=str(HERE / "failure_tags.csv"))
    a3.add_argument("--out", default="writeup/fig3_failures.svg")
    at = sub.add_parser("tags-template")
    at.add_argument("run")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "fig2":
            prices = None
            if a.x == "cost":
                prices = {k: v for k, v in json.loads(Path(a.prices).read_text(encoding="utf-8")).items()
                          if not k.startswith("_")}
            pts = []
            for spec in a.runs:
                label, sep, path = spec.partition("=")
                if not sep:
                    raise FigureError(f"{spec!r}: write LABEL=path/to/results.json")
                pts.append(summarise(label, load_results(path), a.x, prices))
            text = fig2(pts, a.x, a.plateau, a.qualify)
        elif a.cmd == "fig3":
            text = fig3(load_results(a.run), load_tags(a.tags))
        else:
            sys.stdout.write(tags_template(load_results(a.run)))
            return 0
    except FigureError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(text, encoding="utf-8")
    print(f"wrote {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
