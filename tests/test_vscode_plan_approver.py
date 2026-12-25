import json
import pathlib
import re
import shutil
import subprocess
import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
EXT = ROOT / "vscode/plan-approver"


@pytest.mark.skipif(shutil.which("node") is None, reason="Node is not installed")
def test_pure_functions_pass_their_node_tests():
    r = subprocess.run(["node", "--test", "test/lib.test.js"], cwd=EXT, capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr
    assert subprocess.run(["node", "--check", "extension.js"], cwd=EXT).returncode == 0


def test_the_extension_cannot_run_anything_or_reach_the_network():
    for f in ("extension.js", "lib.js"):
        code = "\n".join(l for l in (EXT / f).read_text(encoding="utf-8").splitlines() if not l.lstrip().startswith("//"))
        for bad in ("child_process", "require(\"os\")", "exec(", "spawn", "eval(", "new Function", "createTerminal", "sendText", "tasks.", "fetch(", "http", "net\"", "XMLHttpRequest",
                    "WebSocket", "writeFile", "openExternal", "env."):
            assert bad not in code, (f, bad)


def test_manifest_is_read_only_and_unpublished():
    m = json.loads((EXT / "package.json").read_text(encoding="utf-8"))
    assert m["private"] is True and m["activationEvents"] == [] and set(c["command"] for c in m["contributes"]["commands"]) == {"planApprover.open"}
    assert "dependencies" not in m and "devDependencies" not in m
    assert m["capabilities"]["untrustedWorkspaces"]["supported"] is False
    assert "never runs anything" in m["description"]


@pytest.mark.skipif(shutil.which("node") is None, reason="Node is not installed")
def test_mail_worker_node_tests_pass_and_the_worker_is_content_blind():
    r = subprocess.run(["node", "--test", "test/worker.test.js"], cwd=ROOT / "workers/mail-pairing", capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr
    src = "\n".join(l for l in (ROOT / "workers/mail-pairing/src/lib.js").read_text().splitlines() if not l.lstrip().startswith("//"))
    for bad in ("message.from", "message.to", "message.headers", "forward(", "reply(", "console.", "localStorage", "KV", "R2", "D1", "waitUntil"):
        assert bad not in src, bad
    toml = (ROOT / "workers/mail-pairing/wrangler.toml").read_text()
    assert "account_id" not in toml and "HMAC_KEY =" not in toml and "secret put" in toml
