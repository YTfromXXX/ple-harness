"""Sonnet-Score: a browsing session written as a monochrome score (sonnetscore/1).

Each page visit becomes a note, and the time spent on the page sets its value:
    whole 4 beats · half 2 · quarter 1 · eighth 1/2 · sixteenth 1/4
    (nearest value on a log scale at `bpm`; longer than a whole note → tied wholes)
Navigation becomes the repeat and jump signs of the material:
    first visit to a page       → plain note (it may later open a repeat)
    visit to a page seen before → `:|` repeat end (the first visit gets `|:`)
    bookmark                    → segno 𝄋 on that note
    revisit of the bookmark     → D.S. (dal segno) instead of `:|`
    home                        → D.C. (da capo)
    Pop Pass login (/play)      → Coda
Privacy: only scheme://host/path is kept. Queries and fragments are dropped,
so login tickets never reach a score.
σ1 (sigma): HMAC-SHA256 over the canonical score, with SONNET_SIGMA_KEY — server
side only, never handed to users. User signatures use σ2 (ppc_sdk/sigma2.py).
The JS in desktop/sonnet/index.html builds the same score; tests keep both equal.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import math
import os
import re
import urllib.parse
from typing import Any

FORMAT = "sonnetscore/1"
SIGMA_ENV = "SONNET_SIGMA_KEY"
VALUES = (("whole", 4.0), ("half", 2.0), ("quarter", 1.0), ("eighth", 0.5), ("sixteenth", 0.25))
BEATS = dict(VALUES)
GLYPH = {"whole": "𝅝", "half": "𝅗𝅥", "quarter": "♩", "eighth": "♪", "sixteenth": "𝅘𝅥𝅯"}
ASCII = {"whole": "o", "half": "d", "quarter": "q", "eighth": "e", "sixteenth": "s"}
KINDS = ("visit", "home", "bookmark", "login")
MARKS = ("repeat_start", "repeat_end", "segno", "DS", "DC", "coda")


class ScoreError(ValueError):
    pass


def clean_url(url: str) -> str:
    p = urllib.parse.urlsplit(str(url))
    if p.scheme not in ("https", "http", "sonnet"):
        raise ScoreError(f"unsupported URL scheme {p.scheme!r}")
    return urllib.parse.urlunsplit((p.scheme, (p.hostname or "") + (f":{p.port}" if p.port else ""),
                                    p.path or "/", "", ""))


def quantize(seconds: float, bpm: int) -> tuple[str, int]:
    """(value, ties): the nearest note value on a log scale; ties = extra tied wholes."""
    beats = max(seconds, 0.0) * bpm / 60.0
    if beats > 4:
        return "whole", max(0, math.floor(beats / 4 + 0.5) - 1)  # half-up, as JS Math.round
    beats = max(beats, 0.25)
    name = min(VALUES, key=lambda v: abs(math.log2(beats) - math.log2(v[1])))[0]
    return name, 0


def build(events: list[dict], bpm: int = 90, end_at: float | None = None) -> dict:
    """events: [{"at": seconds, "url": str, "kind": visit|home|bookmark|login}] in time order.
    A bookmark marks the page that is open at that moment; it is not a note."""
    if not 40 <= int(bpm) <= 240:
        raise ScoreError("bpm must be 40-240")
    notes: list[dict] = []
    first_index: dict[str, int] = {}
    segno_url = None
    last_at = None
    for i, ev in enumerate(events):
        kind = ev.get("kind", "visit")
        if kind not in KINDS:
            raise ScoreError(f"event {i}: unknown kind {kind!r}")
        at = float(ev["at"])
        if last_at is not None and at < last_at:
            raise ScoreError(f"event {i}: time goes backwards")
        if kind == "bookmark":
            if not notes:
                raise ScoreError(f"event {i}: bookmark before any page")
            if "segno" not in notes[-1]["marks"]:
                notes[-1]["marks"].append("segno")
            segno_url = notes[-1]["url"]
            continue
        url = clean_url(ev["url"])
        if notes:
            notes[-1]["_end"] = at
        marks: list[str] = []
        if kind == "home":
            marks.append("DC")
        elif kind == "login":
            marks.append("coda")
        elif url in first_index:
            if url == segno_url:
                marks.append("DS")
            else:
                marks.append("repeat_end")
                start = notes[first_index[url]]["marks"]
                if "repeat_start" not in start:
                    start.insert(0, "repeat_start")
        if url not in first_index:
            first_index[url] = len(notes)
        notes.append({"url": url, "_at": at, "marks": marks})
        last_at = at
    if notes:
        notes[-1].setdefault("_end", end_at if end_at is not None else notes[-1]["_at"] + 60.0 / bpm)
    for n in notes:
        n["value"], n["ties"] = quantize(n.pop("_end") - n.pop("_at"), bpm)
    return {"format": FORMAT, "bpm": int(bpm), "time": "4/4", "notes": notes, "sigma": None}


def bars(score: dict) -> list[list[dict]]:
    out, cur, used = [], [], 0.0
    for n in score["notes"]:
        cur.append(n)
        used += BEATS[n["value"]] * (1 + n["ties"])
        if used >= 4:
            out.append(cur)
            cur, used = [], 0.0
    if cur:
        out.append(cur)
    return out


def canonical(score: dict) -> bytes:
    body = {k: score[k] for k in ("format", "bpm", "time", "notes")}
    return json.dumps(body, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode()


def sign(score: dict, key: bytes | None = None) -> dict:
    key = key or os.environ.get(SIGMA_ENV, "").encode()
    if len(key) < 32:
        raise ScoreError(f"{SIGMA_ENV} must be at least 32 characters")
    return dict(score, sigma=hmac.new(key, canonical(score), hashlib.sha256).hexdigest())


def verify(score: dict, key: bytes) -> bool:
    sig = score.get("sigma")
    return bool(sig) and hmac.compare_digest(sig, sign(score, key)["sigma"])


def validate(doc: Any) -> dict:
    if not isinstance(doc, dict) or doc.get("format") != FORMAT:
        raise ScoreError(f"not a {FORMAT} document")
    if not 40 <= int(doc.get("bpm", 0)) <= 240 or doc.get("time") != "4/4":
        raise ScoreError("bpm 40-240 and time 4/4 required")
    for i, n in enumerate(doc.get("notes", [])):
        if n.get("value") not in BEATS or not isinstance(n.get("ties"), int) or n["ties"] < 0:
            raise ScoreError(f"notes[{i}]: bad value or ties")
        if any(m not in MARKS for m in n.get("marks", [])):
            raise ScoreError(f"notes[{i}]: unknown mark")
        if "url" in n and clean_url(n["url"]) != n["url"]:
            raise ScoreError(f"notes[{i}]: url must have no query or fragment")
        tab = n.get("tab")
        if tab is not None and not (isinstance(tab, list) and len(tab) == 2 and 1 <= tab[0] <= 6 and 0 <= tab[1] <= 24):
            raise ScoreError(f"notes[{i}]: tab must be [string 1-6, fret 0-24]")
        if "leg" in n and not re.fullmatch(r"[A-Za-z0-9_-]{1,16}", str(n["leg"])):
            raise ScoreError(f"notes[{i}]: leg must be 1-16 letters, digits, _ or -")
        fing = n.get("fing")
        if fing is not None and not (isinstance(fing, int) and 0 <= fing < 4096):
            raise ScoreError(f"notes[{i}]: fing must be a 12-bit ocarina fingering (0-4095)")
        extra = set(n) - {"url", "value", "ties", "marks", "tab", "leg", "fing"}
        if extra:
            raise ScoreError(f"notes[{i}]: unknown fields {', '.join(sorted(extra))}")
    return doc


def render(score: dict, ascii_only: bool = False) -> str:
    g = ASCII if ascii_only else GLYPH
    seg, rep_s, rep_e = ("S", "|:", ":|") if ascii_only else ("𝄋", "‖:", ":‖")
    parts = []
    for bar in bars(score):
        cells = []
        for n in bar:
            m = n["marks"]
            cell = (rep_s + " " if "repeat_start" in m else "") + (seg if "segno" in m else "")
            cell += g[n["value"]] + ("~" * n["ties"])
            if "repeat_end" in m:
                cell += " " + rep_e
            for k, label in (("DS", "D.S."), ("DC", "D.C."), ("coda", "Coda")):
                if k in m:
                    cell += f" {label}"
            cells.append(cell)
        parts.append(" ".join(cells))
    head, end = ("q", "||") if ascii_only else ("♩", "‖")
    return f"{head}={score['bpm']} 4/4 | " + " | ".join(parts) + f" {end}"
