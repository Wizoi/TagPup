/**
 * The PreToolUse hook that refuses `git stash` (finding #4201): the stash is one per repository, shared by every
 * worktree, and two workers' stashes took or gave another's changes in the week before the 2026-12-09 retro.
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import path from "node:path";
import { reasonToBlock } from "../../.claude/hooks/no-git-stash.mjs";

const ROOT = path.join(path.dirname(fileURLToPath(import.meta.url)), "..", "..");
const HOOK = path.join(ROOT, ".claude", "hooks", "no-git-stash.mjs");

const blocks = {
  "a bare stash": "git stash",
  "a stash before switching work": "git stash push -m wip && git checkout other",
  "a stash with untracked files": "git stash -u",
  "a pop": "git stash pop",
  "an apply, a drop, a clear": "git stash apply; git stash drop; git stash clear",
  "a stash in another folder": "git -C /c/src/x/.claude/worktrees/wt stash",
  "a stash after a cd": "cd C:\\src\\x\\.claude\\worktrees\\wt && git stash save wip",
  "a stash after a status, on its own line": "git status --short\ngit stash",
  "the git.exe of PowerShell": "git.exe stash push",
  "a stash with options before it": "git -c core.safecrlf=false stash",
};

const allows = {
  "the stash's list": "git stash list",
  "one stash shown": "git stash show -p stash@{0}",
  "a list in another folder": "git -C /c/src/x stash list",
  "a commit": "git commit -m \"fix: a thing\"",
  "a commit message that says stash": "git commit -m \"never git stash; commit instead\"",
  "a commit message by heredoc that says stash": "git commit -F - <<'EOF'\nfix: no git stash\nEOF",
  "a worktree instead": "git worktree add ../wt -b work",
  "a grep for the word": "grep -rn \"git stash\" .claude",
  "nothing at all": "",
};

for (const [name, command] of Object.entries(blocks)) {
  test(`blocks ${name}`, () => {
    assert.ok(reasonToBlock(command), command);
  });
}

for (const [name, command] of Object.entries(allows)) {
  test(`allows ${name}`, () => {
    assert.equal(reasonToBlock(command), null, command);
  });
}

test("as a hook: exit 2 and what to do instead on stderr to block, exit 0 to allow", () => {
  const run = (command, tool = "Bash") => spawnSync(process.execPath, [HOOK], {
    input: JSON.stringify({ tool_name: tool, tool_input: { command } }), encoding: "utf8",
  });
  const blocked = run("git stash");
  assert.equal(blocked.status, 2);
  assert.match(blocked.stderr, /shared by every worktree/);
  assert.match(blocked.stderr, /Commit on your branch/);
  assert.equal(run("git stash push", "PowerShell").status, 2);
  assert.equal(run("git stash list").status, 0);
  assert.equal(run(42).status, 0);
  assert.equal(spawnSync(process.execPath, [HOOK], { input: "not json", encoding: "utf8" }).status, 0);
});

test("the hook is registered for Bash and PowerShell", () => {
  const settings = JSON.parse(readFileSync(path.join(ROOT, ".claude", "settings.json"), "utf8"));
  const entry = settings.hooks.PreToolUse.find((e) => e.hooks.some((h) => h.command.includes("no-git-stash.mjs")));
  assert.ok(entry, "no-git-stash.mjs is not a PreToolUse hook");
  for (const tool of ["Bash", "PowerShell"]) assert.match(tool, new RegExp(`^(?:${entry.matcher})$`));
});
