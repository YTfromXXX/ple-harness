"""Silhouette pipeline (detector -> tracker with memory bank -> 22 points) and the signed `silhouette/1` claim. Toy scale, numpy-free.

Pipeline shape follows the architecture picture in the notes: a prompt goes to a *detector* that finds masks in frame t, a *tracker* propagates the masks of
frame t-1 from a *memory bank*, and the two are merged. The segmenter is a plug-in: `ToySegmenter` here reads a labelled synthetic grid. It does NOT run any
real vision model, and nothing is fetched or called; a real model (with the player's own key) would implement the same `segment(frame, prompt)` method.

Point budget 22 = skeleton 19 + epidermis 3 (the "penguin: 骨格(19) 表皮(3)" example): epidermis = 3 spread-out boundary points, skeleton = 19 spread-out
interior points seeded at the deepest pixel. Coordinates are integers 0..255 inside the mask's own bounding square, so the claim has no floats.

Claim `silhouette/1`: the prompt is a blinded commitment (grid_claim.commit), the mask is bound by a digest, signed by the player's sigma2 key; other registered
keys may co-sign the same bytes. The colour effect level is the number of distinct valid, registered signers (max 7), computed by the verifier, never taken from the client.
"""
from __future__ import annotations

import hashlib
import secrets
from collections import deque

from . import grid_claim as gc
from .exercise_claim import ClaimError, canon

W, H, SKELETON, EPIDERMIS = 64, 40, 19, 3
FORMAT, DOMAIN = "silhouette/1", b"silhouette/1 sigma2\x00"
MAX_LEVEL = 7
PALETTE = ("#26A69A", "#4DB6AC", "#80CBC4", "#FFD166", "#EF476F", "#9B5DE5", "#00BBF9")   # level 1..7; level 1 is the base teal of the notes
Mask = frozenset


def _disc(cx, cy, r):
    return {(x, y) for y in range(H) for x in range(W) if (x - cx) ** 2 + (y - cy) ** 2 <= r * r}


def _ell(cx, cy, rx, ry):
    return {(x, y) for y in range(H) for x in range(W) if ((x - cx) * ry) ** 2 + ((y - cy) * rx) ** 2 <= (rx * ry) ** 2}


def penguin(cx, cy):
    return _ell(cx, cy, 5, 9) | _disc(cx, cy - 11, 3)


def ocarina(cx, cy):
    """A stand-in drawn here: egg body plus a mouthpiece. Not an asset from the notes."""
    return _ell(cx, cy, 15, 8) | {(x, y) for x in range(cx + 12, cx + 22) for y in range(cy - 3, cy + 3)}


def scene(t: int) -> dict:
    """Frame t: two penguins walk toward each other, stand touching for t=4..5 (one connected blob), then the right one walks away."""
    a = penguin(11 + 4 * min(t, 4), 24)
    b = penguin(53 - 4 * min(t, 4) + (4 * (t - 5) if t > 5 else 0), 24)
    labels = {p: "penguin" for p in a | b}
    return {"t": t, "labels": labels}


def components(pixels) -> list[Mask]:
    left, out = set(pixels), []
    while left:
        seed = min(left)
        comp, q = {seed}, deque([seed])
        left.discard(seed)
        while q:
            x, y = q.popleft()
            for n in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                if n in left:
                    left.discard(n); comp.add(n); q.append(n)
        out.append(Mask(comp))
    return sorted(out, key=min)


class ToySegmenter:
    def segment(self, frame: dict, prompt: str) -> list[Mask]:
        return components(p for p, l in frame["labels"].items() if l == prompt)


def centroid(m) -> tuple[float, float]:
    return sum(x for x, _ in m) / len(m), sum(y for _, y in m) / len(m)


class Tracker:
    """Memory bank of the last 3 masks per track. A detection that covers several propagated masks is split between them by nearest propagated centroid."""

    def __init__(self, segmenter=None, bank: int = 3):
        self.seg, self.bank, self.mem, self.next_id = segmenter or ToySegmenter(), bank, {}, 0

    def _propagate(self, tid):
        h = self.mem[tid]
        (cx, cy) = centroid(h[-1])
        vx, vy = ((cx - centroid(h[-2])[0], cy - centroid(h[-2])[1]) if len(h) > 1 else (0, 0))
        return round(cx + vx), round(cy + vy)

    def step(self, frame: dict, prompt: str) -> dict[int, Mask]:
        dets = self.seg.segment(frame, prompt)
        pred = {tid: self._propagate(tid) for tid in self.mem}
        out: dict[int, set] = {}
        for d in dets:
            inside = [tid for tid, (px, py) in pred.items() if (px, py) in d or any(abs(px - x) + abs(py - y) <= 2 for x, y in list(d)[:0])]
            if not inside:                                  # nothing propagated into it: a new object
                inside = [self.next_id]; self.next_id += 1
            for p in d:                                     # split the detection between the tracks that claim it
                tid = min(inside, key=lambda k: ((pred[k][0] - p[0]) ** 2 + (pred[k][1] - p[1]) ** 2) if k in pred else 0)
                out.setdefault(tid, set()).add(p)
        res = {tid: Mask(m) for tid, m in out.items()}
        for tid, m in res.items():
            self.mem[tid] = (self.mem.get(tid, []) + [m])[-self.bank:]
        return res


def _depth(m: Mask) -> dict:
    edge = [p for p in m if any(n not in m for n in ((p[0] + 1, p[1]), (p[0] - 1, p[1]), (p[0], p[1] + 1), (p[0], p[1] - 1)))]
    d, q = {p: 0 for p in edge}, deque(sorted(edge))
    while q:
        x, y = q.popleft()
        for n in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if n in m and n not in d:
                d[n] = d[(x, y)] + 1; q.append(n)
    return d


def _fps(cands: list, first, k: int) -> list:
    pts = [first]
    dist = {c: (c[0] - first[0]) ** 2 + (c[1] - first[1]) ** 2 for c in cands}
    while len(pts) < k:
        nxt = max(sorted(cands), key=lambda c: dist[c])
        pts.append(nxt)
        for c in cands:
            dist[c] = min(dist[c], (c[0] - nxt[0]) ** 2 + (c[1] - nxt[1]) ** 2)
    return pts


def points(m: Mask) -> dict:
    if len(m) < SKELETON + EPIDERMIS + 20:
        raise ClaimError("mask is too small for 22 points")
    d = _depth(m)
    edge = sorted(p for p, v in d.items() if v == 0)
    epi = _fps(edge, edge[0], EPIDERMIS)
    centre = max(sorted(d), key=lambda p: d[p])
    skel = _fps([p for p in sorted(m) if p not in epi], centre, SKELETON)
    xs, ys = [p[0] for p in m], [p[1] for p in m]
    x0, y0, span = min(xs), min(ys), max(max(xs) - min(xs), max(ys) - min(ys), 1)
    norm = lambda p: [(p[0] - x0) * 255 // span, (p[1] - y0) * 255 // span]
    return {"skeleton": [norm(p) for p in skel], "epidermis": [norm(p) for p in epi]}


def fiku_hint(pts: dict) -> str:
    """Coarse and integer-only: LINE (long and thin), MOUNTAIN (narrow top, wide base), CIRCLE (round), else OTHER. CROSS, TRIANGLE, SPIRAL, KNOT are not detected."""
    allp = pts["skeleton"] + pts["epidermis"]
    xs, ys = [p[0] for p in allp], [p[1] for p in allp]
    w, h = max(xs) - min(xs) + 1, max(ys) - min(ys) + 1
    if max(w, h) >= 3 * min(w, h):
        return "LINE"
    ymin = min(ys)
    top, bot = [p for p in allp if p[1] < ymin + h // 3], [p for p in allp if p[1] >= ymin + 2 * h // 3]
    spread = lambda ps: (max(q[0] for q in ps) - min(q[0] for q in ps)) if ps else 0
    if top and bot and 3 * spread(top) < w and 3 * spread(bot) >= 2 * w:
        return "MOUNTAIN"
    if 4 * max(w, h) <= 5 * min(w, h):
        return "CIRCLE"
    return "OTHER"


def mask_digest(m: Mask) -> str:
    return hashlib.sha256(canon(sorted([x, y] for x, y in m))).hexdigest()


BODY_KEYS = {"format", "prompt_commit", "frame", "track", "fiku", "skeleton", "epidermis", "mask_digest", "nonce", "iat"}


def make(prompt: str, blinder: bytes, frame: int, track: int, m: Mask, iat: int, nonce: str | None = None) -> dict:
    pts = points(m)
    return validate({"format": FORMAT, "prompt_commit": gc.commit(prompt, blinder)[0], "frame": frame, "track": track, "fiku": fiku_hint(pts),
                     "skeleton": pts["skeleton"], "epidermis": pts["epidermis"], "mask_digest": mask_digest(m), "nonce": nonce or secrets.token_hex(8), "iat": iat})


def _pt(p):
    return isinstance(p, list) and len(p) == 2 and all(isinstance(v, int) and not isinstance(v, bool) and 0 <= v <= 255 for v in p)


def validate(c) -> dict:
    ok = isinstance(c, dict) and BODY_KEYS <= set(c) and set(c) <= BODY_KEYS | {"sigma", "cosigs"}
    if not ok:
        raise ClaimError("claim must have exactly: " + ", ".join(sorted(BODY_KEYS)) + " (+ sigma, cosigs)")
    if c["format"] != FORMAT or not (isinstance(c["prompt_commit"], str) and gc._COMMIT.match(c["prompt_commit"])):
        raise ClaimError("bad format or prompt commitment")
    if not (isinstance(c["skeleton"], list) and len(c["skeleton"]) == SKELETON and all(_pt(p) for p in c["skeleton"])
            and isinstance(c["epidermis"], list) and len(c["epidermis"]) == EPIDERMIS and all(_pt(p) for p in c["epidermis"])):
        raise ClaimError(f"need {SKELETON} skeleton and {EPIDERMIS} epidermis points, integers 0..255")
    if c["fiku"] != fiku_hint(c):
        raise ClaimError("fiku hint does not follow from the points")
    for k in ("frame", "track", "iat"):
        if not (isinstance(c[k], int) and not isinstance(c[k], bool) and c[k] >= 0):
            raise ClaimError(f"{k} must be a non-negative integer")
    if not (isinstance(c["mask_digest"], str) and gc._HEX64.match(c["mask_digest"]) and isinstance(c["nonce"], str) and gc._NONCE.match(c["nonce"])):
        raise ClaimError("bad mask digest or nonce")
    if "cosigs" in c and not (isinstance(c["cosigs"], list) and len(c["cosigs"]) <= MAX_LEVEL - 1 and all(isinstance(s, str) for s in c["cosigs"])):
        raise ClaimError("cosigs: at most 6 signature strings")
    return c


def message(c: dict) -> bytes:
    return DOMAIN + canon({k: v for k, v in validate(c).items() if k not in ("sigma", "cosigs")})


def _sig(key, c) -> str:
    from ppc_sdk import sigma2
    return f"{sigma2.PREFIX}:{sigma2._b64(key.public)}:{sigma2._b64(sigma2.sign_bytes(key, message(c)))}"


def sign(c: dict, key) -> dict:
    return dict({k: v for k, v in c.items() if k != "sigma"}, sigma=_sig(key, c))


def cosign(c: dict, key) -> dict:
    sigs = list(c.get("cosigs", []))
    s = _sig(key, c)
    if s not in sigs:
        sigs.append(s)
    return dict(c, cosigs=sigs)


def verify(c: dict, trusted: set[str]) -> tuple[str, list[str]]:
    """Returns (primary key id, distinct valid registered co-signer ids). The primary signature and registration are mandatory; bad or unregistered co-signatures are ignored."""
    from ppc_sdk import sigma2
    msg = message(c)
    try:
        pub, sig = sigma2.parse(c.get("sigma"))
    except ValueError as e:
        raise ClaimError(str(e)) from None
    if not sigma2.verify_bytes(pub, sig, msg):
        raise ClaimError("signature does not match this claim")
    kid = sigma2.key_id(pub)
    if kid not in trusted:
        raise ClaimError(f"key {kid} is not registered")
    co: list[str] = []
    for s in c.get("cosigs", []):
        try:
            p, g = sigma2.parse(s)
        except ValueError:
            continue
        k = sigma2.key_id(p)
        if k != kid and k in trusted and k not in co and sigma2.verify_bytes(p, g, msg):
            co.append(k)
    return kid, co


def effect(level: int) -> dict:
    """Render spec only (what a front end would draw); level = 1 + valid co-signers, 0 = nothing verified."""
    level = max(0, min(MAX_LEVEL, int(level)))
    return {"level": level, "colors": list(PALETTE[:level]), "blades": 3 + level if level else 0, "spin_rpm": 6 * level, "puppet": level >= MAX_LEVEL}
