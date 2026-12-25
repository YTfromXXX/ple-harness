"""IQ Par onboarding: a new player's first four Sonnet actions, scored as golf.

The four holes reuse the IQ Par ad's four fields, so the result is an
ordinary ppcinput/1 scorecard (source.device = "form"):

    HOLE 1  structure   open the IQ Par card                    PAR 3
    HOLE 2  civil       put a segno (bookmark) on a page        PAR 3
    HOLE 3  electrical  enter with a Pop Pass ticket (Coda)     PAR 4
    HOLE 4  mechanical  write a comment, then save the score    PAR 5

Strokes on a hole = actions from the end of the previous hole up to and
including the one that completes it (clipped to 1-20, the schema's range).
Holes are played in order. Action log entries:
    {"action": "nav", "url": ...} | {"action": "bookmark"} | {"action": "home"}
    {"action": "login", "ok": bool} | {"action": "comment", "chars": int}
    {"action": "export"}
The browser (desktop/sonnet) keeps the same log and the same rules; tests
keep both equal.
"""

from __future__ import annotations

from .inputs import validate

HOLES = (
    {"hole": 1, "field": "structure", "task_ja": "IQ Par カードを開く", "par": 3},
    {"hole": 2, "field": "civil", "task_ja": "ページに 𝄋 ブックマークを付ける", "par": 3},
    {"hole": 3, "field": "electrical", "task_ja": "Pop Pass チケットで入場する（Coda）", "par": 4},
    {"hole": 4, "field": "mechanical", "task_ja": "コメントを書いてスコアを保存する", "par": 5},
)
ACTIONS = ("nav", "bookmark", "home", "login", "comment", "export")
CARD_URL = "sonnet://iqpar/scorecard"


def _done(hole: int, a: dict, state: dict) -> bool:
    kind = a["action"]
    if hole == 1:
        return kind == "nav" and str(a.get("url", "")).split("?")[0].rstrip("/") == CARD_URL
    if hole == 2:
        return kind == "bookmark"
    if hole == 3:
        return kind == "login" and bool(a.get("ok"))
    if kind == "comment" and int(a.get("chars", 0)) > 0:
        state["commented"] = True
    return kind == "export" and state.get("commented", False)


def play(log: list[dict]) -> dict:
    """Progress through the holes: {"strokes": [..completed..], "current": hole or None}."""
    strokes, count, state = [], 0, {}
    for i, a in enumerate(log):
        if a.get("action") not in ACTIONS:
            raise ValueError(f"log[{i}]: unknown action {a.get('action')!r}")
        if len(strokes) == len(HOLES):
            break
        count += 1
        if _done(len(strokes) + 1, a, state):
            strokes.append(min(20, count))
            count = 0
    return {"strokes": strokes, "current": None if len(strokes) == len(HOLES) else len(strokes) + 1,
            "pending": count}


def scorecard(log: list[dict]) -> dict | None:
    """The completed holes as a validated ppcinput/1 document, or None before hole 1 is done."""
    got = play(log)["strokes"]
    if not got:
        return None
    rows = [dict(HOLES[i], strokes=s) for i, s in enumerate(got)]
    return validate({"schema": "ppcinput/1", "source": {"device": "form", "note_ja": "Sonnet オンボーディング"},
                     "iqpar": {"scorecard": rows}})
