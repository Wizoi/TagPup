#!/usr/bin/env node
/**
 * SessionStart hook: one orphan sweep, `tools/watch_resources.py --sweep` (docs/plans/resource-health.md, the session
 * changes the owner approved 2026-12-20). A session that died leaves its shells and loops behind; the next session to
 * start records them, ends an orphan shell past its hour, and its lines reach that session's context.
 *
 * A worktree has no venv of its own, so the interpreter is the checkout's: the project folder's, or the one above
 * `.claude/worktrees/<name>`. The sweep has a deadline; any failure here says one line and lets the session start.
 */
import { spawnSync } from "node:child_process";
import { existsSync } from "node:fs";
import path from "node:path";

const DEADLINE_MS = 60_000;

/** The checkout's python.exe for this project folder, or null. */
export function interpreterFor(project) {
  const here = path.resolve(project);
  const parts = here.split(path.sep);
  const at = parts.lastIndexOf("worktrees");
  const roots = [here];
  if (at > 0 && parts[at - 1] === ".claude") roots.push(parts.slice(0, at - 1).join(path.sep));
  for (const root of roots) {
    const python = path.join(root, ".venv", "Scripts", "python.exe");
    if (existsSync(python)) return python;
  }
  return null;
}

function main() {
  const project = process.env.CLAUDE_PROJECT_DIR || process.cwd();
  const python = interpreterFor(project);
  if (!python) {
    process.stdout.write("[session-sweep] no .venv for this checkout: the orphan sweep did not run.\n");
    return;
  }
  const run = spawnSync(python, [path.join(project, "tools", "watch_resources.py"), "--sweep"], {
    cwd: project, encoding: "utf8", timeout: DEADLINE_MS, windowsHide: true,
  });
  if (run.error || run.status !== 0) {
    process.stdout.write(`[session-sweep] the orphan sweep failed: ${run.error ? run.error.message : (run.stderr || "").trim().split("\n").pop()}\n`);
    return;
  }
  process.stdout.write(`[session-sweep] ${(run.stdout || "").trim()}\n`);
}

if (process.argv[1] && import.meta.url.endsWith(process.argv[1].replace(/\\/g, "/").split("/").pop())) {
  try { main(); } catch (error) { process.stdout.write(`[session-sweep] ${error.message}\n`); }
  process.exit(0);
}
