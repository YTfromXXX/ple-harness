import hashlib
import json
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
DEST = ROOT / "intake/chartui"
M = json.loads((DEST / "MANIFEST.json").read_text(encoding="utf-8"))
KEYLIKE = re.compile(r"(sk-[A-Za-z0-9]{20,}|AIza[0-9A-Za-z_-]{20,}|hf_[A-Za-z0-9]{20,}|ghp_[A-Za-z0-9]{20,}|-----BEGIN)")


def test_manifest_matches_files():
    assert M["format"] == "intake/1" and re.fullmatch(r"[0-9a-f]{40}", M["source_commit"])
    r = subprocess.run([sys.executable, str(ROOT / "intake/sync_from_chartui.py"), "verify"], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout


def test_expected_pieces_present_and_nothing_private():
    for need in ("schema/apollo_book_rack.graphql", "frontend_next_spec/package.json", "docs/mobile/conformance_vectors.json"):
        assert need in M["files"]
    for rel in M["files"]:
        assert not set(pathlib.PurePosixPath(rel).parts) & {"node_modules", "keys", "local", "local_memory", ".env"}, rel
        assert not rel.endswith((".sigkey", ".pem"))
        assert not KEYLIKE.search((DEST / rel).read_text(encoding="utf-8", errors="ignore")), rel
