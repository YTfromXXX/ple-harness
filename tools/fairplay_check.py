"""Static fair-play scan of the harness files (no Docker needed).

Usage: python tools/fairplay_check.py [repo_root]
Exit code 1 when a finding is reported. It is a safety net, not a proof.
"""
import pathlib
import re
import sys

HARNESS_FILES = ("harness.py", "serve.py", "taskbridge.py", "task-tools.ts")
RULES = [
    ("reads artifacts/", re.compile(r"artifacts[/\\]")),
    ("reads grader/reference/solution/verifier", re.compile(r"(grader|reference_|solution|verifier|rubric)", re.I)),
    ("hard-coded url", re.compile(r"https?://(?!www\.apache\.org|127\.0\.0\.1|localhost)")),
    ("key-like string", re.compile(r"(AIza[0-9A-Za-z_-]{20,}|sk-[A-Za-z0-9]{20,}|hf_[A-Za-z0-9]{20,}|ghp_[A-Za-z0-9]{20,})")),
    ("branch on task id", re.compile(r"(task_id|task_name|taskId)\s*(==|in|startswith)", re.I)),
]


def scan(root: pathlib.Path):
    findings = []
    files = [root / f for f in HARNESS_FILES] + sorted((root / "harness").rglob("*.py")) if (root / "harness").is_dir() else [root / f for f in HARNESS_FILES]
    for path in files:
        if not path.is_file():
            continue
        for n, line in enumerate(path.read_text(errors="replace").splitlines(), 1):
            if line.lstrip().startswith(("#", "//")):
                continue
            for name, rx in RULES:
                if rx.search(line):
                    findings.append((str(path.relative_to(root)), n, name, line.strip()[:100]))
    env = root / ".env"
    if env.exists():
        findings.append((".env", 0, ".env present (private repo only; no keys in a public one)", ""))
    return findings


if __name__ == "__main__":
    root = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()
    found = scan(root)
    for f in found:
        print("%s:%d  %s  | %s" % f)
    print("%d finding(s)" % len(found))
    sys.exit(1 if found else 0)
