#!/usr/bin/env python3
"""Receive the back-end pieces this front end needs from a local ChartUI checkout, pinned by commit and sha256.

  python intake/sync_from_chartui.py sync   /path/to/ChartUI     copy the files in WANT, rewrite intake/chartui/MANIFEST.json
  python intake/sync_from_chartui.py verify                      check the copied files against the manifest (no network, no checkout needed)

Nothing is fetched from the network and no secret is read. Only the paths in WANT are copied; keys, local/, node_modules and .env are never matched.
"""
import hashlib
import json
import pathlib
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
DEST = HERE / "chartui"
MANIFEST = DEST / "MANIFEST.json"
WANT = [  # (source path or directory in ChartUI, relative to its root)
    "schema/apollo_book_rack.graphql",
    "schema/letter_rack.graphql",
    "schema/JSON/handshake_mail_vault.json",
    "schema/JSON/handshake_hmac_vector.json",
    "python_vm_api/sample_queries.graphql",
    "docs/mobile/conformance_vectors.json",
    "docs/mobile/README.md",
    "docs/mobile/automotive_design.md",
    "docs/mobile/dock_demo.svg",
    "frontend_next_spec",
]
SKIP_PARTS = {"node_modules", ".git", ".next", "keys", "local", "local_memory", "chartui_local", "__pycache__"}
SKIP_SUFFIX = (".sigkey", ".pem", ".env")


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def files_of(root, rel):
    p = root / rel
    if p.is_file():
        yield p
    else:
        for f in sorted(p.rglob("*")):
            if f.is_file() and not (set(f.relative_to(root).parts) & SKIP_PARTS) and not f.name.endswith(SKIP_SUFFIX) and not f.name.startswith(".env"):
                yield f


def sync(src):
    src = pathlib.Path(src).resolve()
    head = subprocess.run(["git", "-C", str(src), "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
    dirty = subprocess.run(["git", "-C", str(src), "status", "--porcelain", "--untracked-files=no"], capture_output=True, text=True).stdout.strip()
    if dirty:
        sys.exit("refusing: the ChartUI checkout has uncommitted changes; the pin must name a real commit")
    entries = {}
    for rel in WANT:
        for f in files_of(src, rel):
            r = f.relative_to(src).as_posix()
            out = DEST / r
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(f.read_bytes())
            entries[r] = sha(out)
    MANIFEST.write_text(json.dumps({"format": "intake/1", "source_repo": "YTfromXXX/ChartUI", "source_commit": head, "files": entries}, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print("received", len(entries), "files from", head[:12])


def verify():
    m = json.loads(MANIFEST.read_text(encoding="utf-8"))
    bad = [r for r, h in m["files"].items() if not (DEST / r).is_file() or sha(DEST / r) != h]
    extra = [f.relative_to(DEST).as_posix() for f in DEST.rglob("*") if f.is_file() and f.name != "MANIFEST.json" and f.relative_to(DEST).as_posix() not in m["files"]]
    for r in bad:
        print("mismatch/missing:", r)
    for r in extra:
        print("not in manifest:", r)
    print("ok" if not bad and not extra else "FAILED", len(m["files"]), "files, pinned to", m["source_commit"][:12])
    return 0 if not bad and not extra else 1


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "sync":
        sync(sys.argv[2])
    elif len(sys.argv) == 2 and sys.argv[1] == "verify":
        sys.exit(verify())
    else:
        sys.exit(__doc__)
