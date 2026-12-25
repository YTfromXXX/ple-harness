// Pure functions (no vscode, no I/O): load and check a plan. The extension never runs a command.
"use strict";

const VERBS = ["zap", "compile", "deploy", "morph", "sync", "emerge"];
// same rule as ChartUI python_vm_api/letter_rack.py PLAN_LINE: an allow-listed verb and up to three plain-word arguments
const COMMAND = new RegExp("^(?:" + VERBS.join("|") + ")(?: [A-Za-z0-9_.-]{1,40}){0,3}$");
const MAX_STEPS = 500;
const MAX_BYTES = 1024 * 1024;

/** Accepts the FairySpiral script ({plan:[...]}), a LetterBenchmark result ({simulationPlan:[...]}) or a bare list. */
function extractSteps(doc) {
  const list = Array.isArray(doc) ? doc : Array.isArray(doc && doc.plan) ? doc.plan : Array.isArray(doc && doc.simulationPlan) ? doc.simulationPlan : null;
  if (!list) throw new Error("no plan list found (expected `plan`, `simulationPlan` or a list)");
  if (list.length > MAX_STEPS) throw new Error("plan has too many steps");
  return list;
}

/** Returns {steps, refused}: steps are safe to show; refused are listed with a fixed reason and never offered for approval. */
function review(doc) {
  const steps = [];
  const refused = [];
  extractSteps(doc).forEach((s, i) => {
    const command = s && typeof s.command === "string" ? s.command : null;
    if (command === null) return refused.push({ index: i + 1, reason: "no command text" });
    if (s.executed !== false) return refused.push({ index: i + 1, reason: "executed is not false" });
    if (!COMMAND.test(command)) return refused.push({ index: i + 1, reason: "command is not on the allow-list" });
    steps.push({ index: i + 1, command, branch: typeof s.branch === "string" && /^[A-Z]$/.test(s.branch) ? s.branch : "" });
  });
  return { steps, refused };
}

function parsePlanText(text) {
  if (typeof text !== "string" || Buffer.byteLength(text, "utf8") > MAX_BYTES) throw new Error("plan file is too large");
  return review(JSON.parse(text));
}

/** The text handed to the human for the approved steps only. Nothing here is executed by this extension. */
function approvedText(steps, approvedIdx) {
  const set = new Set(approvedIdx);
  return steps.filter((s) => set.has(s.index)).map((s) => s.command).join("\n");
}

module.exports = { VERBS, COMMAND, MAX_STEPS, review, parsePlanText, approvedText };
