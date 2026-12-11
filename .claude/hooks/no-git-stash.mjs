#!/usr/bin/env node
/**
 * PreToolUse hook (Bash, PowerShell): refuse `git stash`, but `git stash list` and `git stash show` (the 2026-12-09
 * retro's action 2; finding #4201).
 *
 * The stash is one per repository, shared by every worktree: a worker's `git stash` in its worktree takes another
 * worker's changes, or gives it its own. Workers ran it twice in a week with "never stash" in their standing rules. A
 * rule to remember did not hold; this does.
 *
 * Each command of the command line is read by `gitCommands` (shell-commands.mjs: split at `;`, `&&`, `||` and
 * newlines, quotes kept whole, `git -C <path>` and other options before the subcommand skipped), so a message that
 * says "git stash" is not a stash.
 *
 * Reads the hook payload on stdin; exit 2 with a reason on stderr blocks the call. Any error in the hook itself allows
 * the call: a broken guard must not stop all shell use.
 */
import { readFileSync } from "node:fs";
import { gitCommands } from "./shell-commands.mjs";

const LOOKS = new Set(["list", "show"]);

/** The reason to refuse this command, or null to let it run. */
export function reasonToBlock(command) {
  const stash = gitCommands(command || "").find((step) => step.sub === "stash" && !LOOKS.has(step.args[0]));
  if (!stash) return null;
  return "`git stash` is refused: the stash is one per repository, shared by every worktree, so a stash in one " +
    "worktree takes or gives another's changes. Commit on your branch instead (or make another worktree with " +
    "`git worktree add`). `git stash list` and `git stash show` are allowed.";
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
