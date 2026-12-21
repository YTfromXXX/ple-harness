"""`.sntab` — a light text form of sonnetscore/1, for remixing scores in the car-nav.

    SNTAB/1 q=90 4/4
    @0 sonnet://home/
    @1 sonnet://iqpar/scorecard
    | q@0 q~S@1 | s~r@2 q~D@1 o~R@3 | o5~C@0/3.5>L2 |
    #sigma 3f9a…

One token per note:  <value><ties>[~<marks>][@<url index>][/<string>.<fret>][><leg>]
    value   o whole · d half · q quarter · e eighth · s sixteenth
    ties    extra tied whole notes (digits, omitted when 0)
    marks   in order: r |:  R :|  S segno  D D.S.  C D.C.  K Coda
    @n      index into the URL table (each URL is written once)
    /s.f    optional tab position (string 1-6, fret 0-24) for a remix
    %hhh    optional 12-hole ocarina fingering, 3 hex digits (bit = hole open, ppc_sdk.ocarina.ORDER)
    >leg    optional car-nav route leg the note is synced to
`|` separates bars (recomputed on load). Each URL appears once, and the format
has no keys or quotes, so a session is a small fraction of its JSON (tests
check under 35 %). A score without URLs (a pure remix) is allowed.
"""

from __future__ import annotations

import re

from .sonnetscore import FORMAT, ScoreError, bars, validate

EXT = ".sntab"
MAGIC = "SNTAB/1"
V2C = {"whole": "o", "half": "d", "quarter": "q", "eighth": "e", "sixteenth": "s"}
C2V = {c: v for v, c in V2C.items()}
M2C = {"repeat_start": "r", "repeat_end": "R", "segno": "S", "DS": "D", "DC": "C", "coda": "K"}
C2M = {c: m for m, c in M2C.items()}
TOKEN = re.compile(r"^(?P<v>[odqes])(?P<ties>\d*)(?:~(?P<m>[rRSDCK]+))?(?:@(?P<u>\d+))?"
                   r"(?:/(?P<s>[1-6])\.(?P<f>\d{1,2}))?(?:%(?P<fing>[0-9a-f]{3}))?(?:>(?P<leg>[A-Za-z0-9_-]{1,16}))?$")


def dumps(score: dict) -> str:
    validate(score)
    urls: dict[str, int] = {}
    for n in score["notes"]:
        if "url" in n and n["url"] not in urls:
            urls[n["url"]] = len(urls)
    lines = [f"{MAGIC} q={score['bpm']} {score['time']}"] + [f"@{i} {u}" for u, i in urls.items()]
    out = []
    for bar in bars(score):
        toks = []
        for n in bar:
            t = V2C[n["value"]] + (str(n["ties"]) if n["ties"] else "")
            if n.get("marks"):
                t += "~" + "".join(M2C[m] for m in n["marks"])
            if "url" in n:
                t += f"@{urls[n['url']]}"
            if "tab" in n:
                t += f"/{n['tab'][0]}.{n['tab'][1]}"
            if "fing" in n:
                t += f"%{n['fing']:03x}"
            if "leg" in n:
                t += f">{n['leg']}"
            toks.append(t)
        out.append(" ".join(toks))
    lines.append("| " + " | ".join(out) + " |" if out else "| |")
    if score.get("sigma"):
        lines.append(f"#sigma {score['sigma']}")
    return "\n".join(lines) + "\n"


def loads(text: str) -> dict:
    lines = [ln.rstrip() for ln in text.strip().splitlines() if ln.strip()]
    if not lines:
        raise ScoreError("empty .sntab")
    head = re.fullmatch(rf"{re.escape(MAGIC)} q=(\d+) (4/4)", lines[0])
    if not head:
        raise ScoreError(f"first line must be '{MAGIC} q=<bpm> 4/4'")
    urls: list[str] = []
    notes, sigma = [], None
    for ln in lines[1:]:
        if ln.startswith("@"):
            idx, _, url = ln[1:].partition(" ")
            if not idx.isdigit() or int(idx) != len(urls) or not url:
                raise ScoreError(f"URL table must be @0, @1, … in order: {ln!r}")
            urls.append(url)
        elif ln.startswith("#sigma "):
            sigma = ln.split(" ", 1)[1].strip()
        elif ln.startswith("|"):
            for tok in ln.replace("|", " ").split():
                m = TOKEN.match(tok)
                if not m:
                    raise ScoreError(f"bad token {tok!r}")
                n: dict = {"marks": [C2M[c] for c in (m["m"] or "")], "value": C2V[m["v"]],
                           "ties": int(m["ties"] or 0)}
                if m["u"] is not None:
                    if int(m["u"]) >= len(urls):
                        raise ScoreError(f"token {tok!r}: no URL @{m['u']}")
                    n["url"] = urls[int(m["u"])]
                if m["s"]:
                    if int(m["f"]) > 24:
                        raise ScoreError(f"token {tok!r}: fret 0-24")
                    n["tab"] = [int(m["s"]), int(m["f"])]
                if m["fing"]:
                    n["fing"] = int(m["fing"], 16)
                if m["leg"]:
                    n["leg"] = m["leg"]
                notes.append(n)
        elif not ln.startswith("#"):
            raise ScoreError(f"unexpected line {ln!r}")
    return validate({"format": FORMAT, "bpm": int(head[1]), "time": head[2], "notes": notes, "sigma": sigma})
