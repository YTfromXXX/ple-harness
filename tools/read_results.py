"""Summarise runs/<run>/results.json: per-task score, status, seconds, tokens.

Usage: python tools/read_results.py runs/<run>/results.json
Only reads the file you give it.
"""
import json
import sys


def summarise(data):
    rows = []
    tasks = data.get("tasks") or data.get("results") or []
    if isinstance(tasks, dict):
        tasks = [dict(v, id=k) for k, v in tasks.items()]
    for t in tasks:
        tok = t.get("tokens") or {}
        rows.append({
            "id": t.get("id", "?"),
            "score": float(t.get("score") or 0.0),
            "status": t.get("status", ""),
            "seconds": t.get("seconds"),
            "tokens": sum(v for v in tok.values() if isinstance(v, (int, float))),
        })
    rows.sort(key=lambda r: r["id"])
    mean = sum(r["score"] for r in rows) / len(rows) if rows else 0.0
    return rows, mean


def main(path):
    rows, mean = summarise(json.load(open(path)))
    for r in rows:
        s = "-" if r["seconds"] is None else "%.0fs" % r["seconds"]
        print("%-40s %.3f  %-18s %8s  tok=%d" % (r["id"][:40], r["score"], r["status"][:18], s, r["tokens"]))
    print("tasks=%d mean=%.3f" % (len(rows), mean))


if __name__ == "__main__":
    main(sys.argv[1])
