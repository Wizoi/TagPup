#!/usr/bin/env node
/**
 * PreToolUse hook (Bash): refuse an `until` or `while` loop that sleeps with no deadline (docs/plans/resource-health.md,
 * the session changes the owner approved 2026-12-20).
 *
 * A Claude session that died left four `until ...; do sleep N; done` loops polling for two days, holding their shells
 * and what they started, and nothing said so (tools/watch_resources.py's docstring). A loop bounded by `timeout`, by
 * the shell's `$SECONDS`, by `date +%s` or by a counter compared with a number ends on its own; one that only waits
 * for a file or a process to appear does not, whoever ran it.
 *
 * Reads the hook payload on stdin; exit 2 with a reason on stderr blocks the call. Any error in the hook itself allows
 * the call: a broken guard must not stop all shell use.
 */
import { readFileSync } from "node:fs";

const LOOP = /(?:^|[\s;&|(])(?:until|while)\s/;
const SLEEP = /(?:^|[\s;&|(])sleep\s/;
const DEADLINES = [
  /(?:^|[\s;&|(])timeout\s/,                  // the loop run under timeout N
  /\$\{?SECONDS\b/,                            // the shell's own clock
  /\bdate\s+\+%s\b/,                           // a deadline counted in epoch seconds
  /\s-(?:lt|le|gt|ge)\s+\$?\w/,                // [ $i -lt 30 ]: a counter
  /\(\([^)]*[<>]=?\s*\$?\w[^)]*\)\)/,          // (( i < 30 ))
];

/** The reason to refuse this command, or null to let it run. */
export function reasonToBlock(command) {
  const text = typeof command === "string" ? command : "";
  if (!LOOP.test(text) || !SLEEP.test(text)) return null;
  if (DEADLINES.some((deadline) => deadline.test(text))) return null;
  return "A loop that sleeps with no deadline is refused: if what it waits for never comes it polls until someone " +
    "kills it (a dead session left four for two days). Bound it: `timeout 540 bash -c 'until ...; do sleep 10; done'`, " +
    "or a counter (`for i in $(seq 1 54); do ... && break; sleep 10; done`). Better still, run the work with " +
    "run_in_background and be told when it ends.";
}

function main() {
  let payload;
  try {
    payload = JSON.parse(readFileSync(0, "utf8") || "{}");
  } catch {
    process.exit(0);
  }
  try {
    const reason = reasonToBlock(payload?.tool_input?.command);
    if (reason) {
      process.stderr.write(reason + "\n");
      process.exit(2);
    }
  } catch {
    // a broken guard says nothing
  }
  process.exit(0);
}

if (process.argv[1] && import.meta.url.endsWith(process.argv[1].replace(/\\/g, "/").split("/").pop())) {
  main();
}
