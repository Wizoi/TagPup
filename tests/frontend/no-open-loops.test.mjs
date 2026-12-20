/**
 * The PreToolUse hook that refuses a sleeping loop with no deadline (docs/plans/resource-health.md, approved by the
 * owner 2026-12-20): a dead session's four `until ...; do sleep N; done` loops polled for two days.
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import path from "node:path";
import { reasonToBlock } from "../../.claude/hooks/no-open-loops.mjs";

const ROOT = path.join(path.dirname(fileURLToPath(import.meta.url)), "..", "..");
const HOOK = path.join(ROOT, ".claude", "hooks", "no-open-loops.mjs");

const blocks = {
  "a wait for a file to appear": "until [ -f out.txt ]; do sleep 10; done",
  "a wait for a log line": "until grep -q done run.log; do sleep 5; done; tail run.log",
  "a while on a process": "while tasklist | grep -q python; do sleep 30; done",
  "a loop after a cd": "cd /c/src/x && while ! curl -s localhost:8090 >/dev/null; do sleep 2; done",
  "a loop on its own line": "echo start\nuntil test -e x\ndo\n  sleep 1\ndone",
};

const allows = {
  "a loop under timeout": "timeout 540 bash -c 'until grep -q end f; do sleep 10; done'",
  "a deadline on the shell's clock": "until [ -f x ] || [ $SECONDS -gt 600 ]; do sleep 5; done",
  "a deadline in epoch seconds": "end=$(( $(date +%s) + 600 )); while [ ! -f x ]; do sleep 5; done",
  "a counter": "i=0; while [ $i -lt 30 ]; do sleep 1; i=$((i+1)); done",
  "an arithmetic counter": "n=0; until (( n >= 20 )); do sleep 1; ((n++)); done",
  "a for loop": "for i in $(seq 1 54); do test -f x && break; sleep 10; done",
  "a loop that does not sleep": "while read -r line; do echo \"$line\"; done < list.txt",
  "a sleep with no loop": "sleep 2 && curl -s localhost:8090",
  "a commit message that says until and sleep": "git commit -m \"until the run ends; sleep less\"",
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

test("as a hook: exit 2 and how to bound it on stderr to block, exit 0 to allow", () => {
  const run = (command) => spawnSync(process.execPath, [HOOK], {
    input: JSON.stringify({ tool_name: "Bash", tool_input: { command } }), encoding: "utf8",
  });
  const blocked = run("until [ -f x ]; do sleep 10; done");
  assert.equal(blocked.status, 2);
  assert.match(blocked.stderr, /no deadline/);
  assert.match(blocked.stderr, /timeout 540/);
  assert.equal(run("timeout 60 bash -c 'until [ -f x ]; do sleep 1; done'").status, 0);
  assert.equal(run(42).status, 0);
  assert.equal(spawnSync(process.execPath, [HOOK], { input: "not json", encoding: "utf8" }).status, 0);
});

test("the hook is registered for Bash", () => {
  const settings = JSON.parse(readFileSync(path.join(ROOT, ".claude", "settings.json"), "utf8"));
  const entry = settings.hooks.PreToolUse.find((e) => e.hooks.some((h) => h.command.includes("no-open-loops.mjs")));
  assert.ok(entry, "no-open-loops.mjs is not a PreToolUse hook");
  assert.match("Bash", new RegExp(`^(?:${entry.matcher})$`));
});
