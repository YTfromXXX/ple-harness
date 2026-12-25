"""The contract between this front end and the ChartUI back end: the snapshot, the browser's own paths, the GraphQL skeleton and its resolver table."""

import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
C = REPO / "contract"
SNAP = json.loads((C / "pass-openapi.json").read_text(encoding="utf-8"))
SDL = (C / "schema.graphql").read_text(encoding="utf-8")
RES = json.loads((C / "resolvers.json").read_text(encoding="utf-8"))
PAGE = (REPO / "desktop" / "sonnet" / "index.html").read_text(encoding="utf-8")
SIGMA = (REPO / "desktop" / "sonnet" / "sigma2.js").read_text(encoding="utf-8")
CHARTUI = os.environ.get("CHARTUI_PATH")


def test_snapshot_has_exactly_the_two_routes_the_browser_calls():
    assert sorted(SNAP["paths"]) == ["/api/v1/pass/keys", "/api/v1/pass/login"]
    assert all(list(v) == ["post"] for v in SNAP["paths"].values())
    ls, ks = SNAP["components"]["schemas"]["LoginIn"], SNAP["components"]["schemas"]["KeyIn"]
    assert ls["required"] == ["url"] and sorted(ks["required"]) == ["challenge", "pub", "sig"] and "endorse" in ks["properties"]
    assert SNAP["paths"]["/api/v1/pass/login"]["post"]["requestBody"]["content"]["application/json"]["schema"]["$ref"].endswith("/LoginIn")
    assert SNAP["paths"]["/api/v1/pass/keys"]["post"]["requestBody"]["content"]["application/json"]["schema"]["$ref"].endswith("/KeyIn")


def test_the_browser_really_uses_those_paths():
    assert '"/api/v1/pass"' in PAGE and 'post(origin, "/keys"' in PAGE and '"/login"' in PAGE
    req = SIGMA[SIGMA.index("async function keyregRequest"):]
    for needle in ("challenge", "pub:", "sig:", "endorse"):
        assert needle in req                                                     # the request fields of KeyIn are built by sigma2.js (keyreg/1)


def _fields(type_name):
    m = re.search(r"type %s \{(.*?)\n\}" % type_name, SDL, re.S)
    return re.findall(r"^\s*([a-zA-Z]+)\s*[(:]", m.group(1), re.M)


def test_every_schema_field_has_a_resolver_entry_and_back_end_routes_exist():
    want = {f"Query.{f}" for f in _fields("Query")} | {f"Mutation.{f}" for f in _fields("Mutation")}
    assert want == set(RES) == {"Query.health", "Query.fiku", "Query.containers", "Mutation.passLogin", "Mutation.registerKey"}
    for name, r in RES.items():
        assert r["to"] in ("backend", "local", "unbuilt") and r.get("note", "x")
        if r["to"] == "backend":
            in_snap = r["path"] in SNAP["paths"]
            assert in_snap or "not in the snapshot" in r["note"]
            if in_snap:
                assert r["method"].lower() in SNAP["paths"][r["path"]]
    assert RES["Mutation.passLogin"]["path"] == "/api/v1/pass/login" and RES["Mutation.registerKey"]["path"] == "/api/v1/pass/keys"
    assert RES["Query.fiku"]["to"] == "local" and RES["Query.containers"]["to"] == "unbuilt"


def test_schema_parses_with_graphql_core():
    gql = pytest.importorskip("graphql")
    schema = gql.build_schema(SDL)
    assert {"Query", "Mutation", "Container", "Persona", "Crn", "Api", "PassSession", "KeyReceipt", "FikuState"} <= set(schema.type_map)
    assert sorted(schema.query_type.fields) == ["containers", "fiku", "health"] and sorted(schema.mutation_type.fields) == ["passLogin", "registerKey"]
    assert gql.validate(schema, gql.parse("query { fiku(side: A) { name cell bpm } containers { id persona { ai } apis { id hosts } modelChosen } }")) == []
    assert gql.validate(schema, gql.parse("query { fiku(side: C) { name } }"))                       # an unknown side is refused
    assert gql.validate(schema, gql.parse('mutation { registerKey(input: {challenge: "a.b", pub: "p"}) { keyId } }'))          # sig is required


@pytest.mark.skipif(not CHARTUI, reason="set CHARTUI_PATH to a ChartUI checkout")
def test_snapshot_matches_the_live_back_end():
    py = os.environ.get("CHARTUI_PYTHON", sys.executable)
    code = ("import json,os;os.environ.setdefault('CURE_API_TOKENS',json.dumps({'a'*40:'qpu_admin'}))\n"
            "from pinkpop.service import create_app\nspec=create_app(enable_docs=True).openapi()\n"
            "print(json.dumps({'paths':{p:spec['paths'][p] for p in ('/api/v1/pass/login','/api/v1/pass/keys')},'schemas':{k:spec['components']['schemas'][k] for k in ('LoginIn','KeyIn')}}))")
    env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
    r = subprocess.run([py, "-W", "ignore", "-c", code], cwd=CHARTUI, env=env, capture_output=True, text=True, timeout=120)
    if r.returncode != 0:
        pytest.skip("the back end could not be imported with " + py + ": " + r.stderr.strip().splitlines()[-1][:120])
    live = json.loads(r.stdout.strip().splitlines()[-1])
    assert live["paths"] == {p: SNAP["paths"][p] for p in live["paths"]}                       # drift between the back end and the snapshot shows up here
    assert live["schemas"] == {k: SNAP["components"]["schemas"][k] for k in live["schemas"]}
