// Plan Approver: a human-in-the-loop viewer. It reads a plan file, shows the allow-listed steps, lets the user tick the ones they approve,
// and prints those commands to an output channel. It does NOT run commands, open terminals, make network calls or write files.
"use strict";
const vscode = require("vscode");
const lib = require("./lib");

async function openPlan() {
  const picked = await vscode.window.showOpenDialog({ canSelectMany: false, filters: { JSON: ["json"] }, openLabel: "Review this plan" });
  if (!picked || !picked[0]) return;
  let result;
  try {
    const bytes = await vscode.workspace.fs.readFile(picked[0]);
    result = lib.parsePlanText(Buffer.from(bytes).toString("utf8"));
  } catch (e) {
    vscode.window.showErrorMessage("Plan Approver: could not read the plan (" + e.message + ")");
    return;
  }
  if (result.refused.length) {
    vscode.window.showWarningMessage("Plan Approver: " + result.refused.length + " step(s) were refused and are not shown (not on the allow-list or already marked executed).");
  }
  if (!result.steps.length) return;
  const items = result.steps.map((s) => ({ label: s.command, description: (s.branch ? "branch " + s.branch + " · " : "") + "step " + s.index, step: s }));
  const chosen = await vscode.window.showQuickPick(items, { canPickMany: true, title: "Tick the steps YOU approve. Nothing is executed.", placeHolder: "Approve steps" });
  if (!chosen || !chosen.length) return;
  const out = vscode.window.createOutputChannel("Plan Approver");
  out.appendLine("# Approved by you. Run them yourself, one at a time, where you choose. This extension ran nothing.");
  out.appendLine(lib.approvedText(result.steps, chosen.map((c) => c.step.index)));
  out.show(true);
}

function activate(context) {
  context.subscriptions.push(vscode.commands.registerCommand("planApprover.open", openPlan));
}
function deactivate() {}
module.exports = { activate, deactivate };
