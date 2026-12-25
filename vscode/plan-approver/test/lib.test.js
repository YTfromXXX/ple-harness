"use strict";
const test = require("node:test");
const assert = require("node:assert");
const lib = require("../lib");

const good = { plan: [
  { step: 1, branch: "A", command: "zap 1", executed: false },
  { step: 2, branch: "A", command: "compile socket0", executed: false },
  { step: 3, branch: "B", command: "sync 98", executed: false },
] };

test("allow-listed steps are shown", () => {
  const r = lib.review(good);
  assert.deepStrictEqual(r.steps.map((s) => s.command), ["zap 1", "compile socket0", "sync 98"]);
  assert.strictEqual(r.refused.length, 0);
});

test("anything off the allow-list or already marked executed is refused", () => {
  const bad = ["rm -rf /", "zap 1; rm x", "curl http://evil", "zap $(id)", "zap\nrm", "zap " + "x".repeat(50), "open https://x", "ZAP 1", " zap 1", "zap  1", "", "sync a b c d"];
  const r = lib.review({ plan: bad.map((c) => ({ command: c, executed: false })).concat([{ command: "zap 1", executed: true }, { command: "zap 1" }, { command: 5, executed: false }, null]) });
  assert.strictEqual(r.steps.length, 0, JSON.stringify(r.steps));
  assert.strictEqual(r.refused.length, bad.length + 4);
});

test("accepts simulationPlan and bare lists; refuses unknown documents and oversize plans", () => {
  assert.strictEqual(lib.review({ simulationPlan: [{ command: "emerge", executed: false }] }).steps.length, 1);
  assert.strictEqual(lib.review([{ command: "emerge", executed: false }]).steps.length, 1);
  assert.throws(() => lib.review({ nothing: 1 }));
  assert.throws(() => lib.review(null));
  assert.throws(() => lib.review({ plan: new Array(lib.MAX_STEPS + 1).fill({ command: "zap 1", executed: false }) }));
  assert.throws(() => lib.parsePlanText("x".repeat(lib.MAX_BYTES + 1)));
  assert.throws(() => lib.parsePlanText("not json"));
});

test("only approved indexes are printed, in plan order", () => {
  const r = lib.review(good);
  assert.strictEqual(lib.approvedText(r.steps, [3, 1]), "zap 1\nsync 98");
  assert.strictEqual(lib.approvedText(r.steps, []), "");
  assert.strictEqual(lib.approvedText(r.steps, [99]), "");
});

test("verbs match the shell architect actions", () => {
  assert.deepStrictEqual(lib.VERBS.map((v) => v.toUpperCase()).sort(), ["COMPILE", "DEPLOY", "EMERGE", "MORPH", "SYNC", "ZAP"]);
});
