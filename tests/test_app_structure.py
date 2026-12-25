import hashlib
import json
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[1]
APP = ROOT / "src/app"


def test_dependencies_are_the_checked_set():
    p = json.loads((ROOT / "package.json").read_text())
    d = p["dependencies"]
    assert d["next"].startswith("^16.") and d["react"].startswith("^19.") and d["react-dom"].startswith("^19.")
    assert {"@apollo/client", "graphql", "graphql-ws", "bootstrap"} <= set(d)
    assert p["devDependencies"]["eslint"].startswith("^9.") and p["scripts"]["lint"] == "eslint ." and p["engines"]["node"] == ">=20.9"
    assert not (ROOT / ".eslintrc.json").exists() and (ROOT / "eslint.config.mjs").exists()
    t = json.loads((ROOT / "tsconfig.json").read_text())
    assert t["compilerOptions"]["paths"]["@chartui/*"] == ["./intake/chartui/frontend_next_spec/src/*"]


def test_two_root_layouts_keep_tailwind_and_bootstrap_apart():
    assert not (APP / "layout.tsx").exists()                                     # no shared root: each group is its own root layout
    imports = lambda f: "\n".join(l for l in f.read_text().splitlines() if l.startswith("import"))
    site = imports(APP / "(site)/layout.tsx")
    mon = imports(APP / "(monitor)/layout.tsx")
    assert "./globals.css" in site and "bootstrap" not in site
    assert "bootstrap/dist/css/bootstrap.min.css" in mon and "globals.css" not in mon and "tailwind" not in mon.lower()
    assert "@tailwind base" in (APP / "(site)/globals.css").read_text()
    for f in APP.rglob("*.tsx"):
        t = imports(f)
        if "(monitor)" in str(f):
            assert "globals.css" not in t, f
        if "(site)" in str(f):
            assert "bootstrap" not in t, f


def test_the_layer_is_used_through_the_alias_not_copied_or_edited():
    assert not (ROOT / "src/chartui").exists()
    assert 'from "@chartui/index"' in (APP / "(monitor)/monitor/page.tsx").read_text()
    m = json.loads((ROOT / "intake/chartui/MANIFEST.json").read_text())["files"]
    assert "docs/mobile/dock_demo.svg" in m


def test_the_moving_picture_in_public_is_the_pinned_one():
    a = (ROOT / "public/monitor/dock.svg").read_bytes()
    b = (ROOT / "intake/chartui/docs/mobile/dock_demo.svg").read_bytes()
    assert a == b and hashlib.sha256(b).hexdigest() == json.loads((ROOT / "intake/chartui/MANIFEST.json").read_text())["files"]["docs/mobile/dock_demo.svg"]
    t = a.decode()
    assert "<script" not in t and "href=" not in t and "DEMO / PROVISIONAL" in t
    page = (APP / "(monitor)/monitor/dock/page.tsx").read_text()
    assert re.search(r'<img src="/monitor/dock\.svg"', page) and "alt=" in page
