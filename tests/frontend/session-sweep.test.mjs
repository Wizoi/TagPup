/**
 * The SessionStart hook that sweeps a dead session's orphans (docs/plans/resource-health.md, approved by the owner
 * 2026-12-20): a session started in a worktree, which has no venv, still sweeps with the checkout's interpreter.
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { fileURLToPath } from "node:url";
import path from "node:path";
import { interpreterFor } from "../../.claude/hooks/session-sweep.mjs";

const ROOT = path.join(path.dirname(fileURLToPath(import.meta.url)), "..", "..");

test("a session in a worktree sweeps with the checkout's venv; one with no venv anywhere is told so", () => {
  const checkout = mkdtempSync(path.join(tmpdir(), "sweep-"));
  try {
    const worktree = path.join(checkout, ".claude", "worktrees", "wt");
    mkdirSync(worktree, { recursive: true });
    assert.equal(interpreterFor(worktree), null);
    const python = path.join(checkout, ".venv", "Scripts", "python.exe");
    mkdirSync(path.dirname(python), { recursive: true });
    writeFileSync(python, "");
    assert.equal(interpreterFor(worktree), python);
    assert.equal(interpreterFor(checkout), python);
  } finally {
    rmSync(checkout, { recursive: true, force: true });
  }
});

test("the hook runs at every session start", () => {
  const settings = JSON.parse(readFileSync(path.join(ROOT, ".claude", "settings.json"), "utf8"));
  const commands = (settings.hooks.SessionStart || []).flatMap((e) => e.hooks.map((h) => h.command));
  assert.ok(commands.some((c) => c.includes("session-sweep.mjs")), "session-sweep.mjs is not a SessionStart hook");
});
