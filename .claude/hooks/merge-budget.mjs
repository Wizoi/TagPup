#!/usr/bin/env node
/**
 * The merge budget, judged by git's `commit-msg` hook (`.githooks/commit-msg`, `core.hooksPath`; DECISIONS 2026-10-23
 * and 2026-12-09; findings #1806, #4206): refuse the commit that makes a merge whose message
 *   - has a subject that is only a `Worktree:` line (the line belongs in the body, under the owner's subject), or
 *   - merges a branch adding more than LIMIT lines (`git diff --numstat --no-renames`, the merge base against the branch
 *     tip, the count `tools/retro_metrics.py --branch` makes) and has no `Over budget: <reason>` line, or has one for a
 *     branch that removes fewer lines than it adds and whose unit no cited plan marks uncuttable: the message's
 *     `Plan: docs/plans/<name>.md` and `Unit: <id>` lines, the plan's `Uncuttable for <id>: <reason>` line, read at
 *     the branch tip (the plan as the branch leaves it), else at HEAD (DECISIONS 2026-12-18, the retro's action 3;
 *     #5060: 20 of 98 merges a week over the budget with a reason line, the line routine under a deadline wave). The
 *     lines' grammar is plan-first.mjs's, loaded when a commit is judged: one that cannot load lets it through, as any
 *     failure of the judge does,
 *   - merges a branch over that budget that adds a one-off: a `scripts/` program (a file with a `__main__` block) or a
 *     `tagpup/` module that only `scripts/` name at the branch tip (tests aside), the service only a script calls.
 *     No `Over budget:` line lets it through (DECISIONS 2026-11-13, the retro's action 1; #2923: the one-time Convert
 *     program and its service merged at 1,523 lines beside the clip panel's own service), or
 *   - merges a branch that deletes a one-off (a `scripts/` program that writes behind `--apply`) without a line, for
 *     each, naming it and saying its dry run's `0 left` (#2871: a script deleted while 7 rows still needed it), or
 *   - merges a branch (not one already in `main` or `origin/main`: a trunk merged into a working branch) that adds or changes (a rename counts; a deletion alone does not) a file under `web/`
 *     and adds or changes no `tests/*_in_a_browser.py` (#5383; DECISIONS 2026-12-19: a page change merges only with a
 *     browser scenario test of it). No line lets it through, or
 *   - merges a branch (not one already in `main` or `origin/main`, as above) that adds more test files
 *     (`tests/**\/test_*.py`, `tests/frontend/*.test.mjs`) than it deletes, a rename counting as neither (`-M`), with no
 *     `Tests added: <reason>` line and no `Lifted: <file>` line naming a test file it had before and changed (#6307;
 *     DECISIONS 2026-12-30, the retro: 652 -> 745 test files in the window).
 * A deletion is never over budget: only added lines count. A file `.gitattributes` marks `linguist-generated` (made
 * whole by a tool: the locks) counts none, the mark read from HEAD's `.gitattributes`, never the branch's (owner,
 * 2027-01-01, DECISIONS "A FILE A TOOL MAKES IS NOT COUNTED IN THE MERGE BUDGET").
 *
 * Git runs the hook on every commit that makes a merge, however the merge was typed (piped, #4205; finished by a later
 * `git commit` after its conflicts, #4202; `--no-commit` then `git commit`; in the main checkout or a worktree): the
 * merge is in progress (MERGE_HEAD), the message is the final one, the branch is MERGE_HEAD and HEAD the first parent.
 * A commit with no merge in progress is not looked at. Not judged: a fast-forward and a `--squash` merge, which make no
 * merge commit.
 *
 * `node merge-budget.mjs --commit-msg <message file>`: exit 1 with the reason on stderr refuses the commit, the merge
 * still in progress. Anything that goes wrong in the judging (git cannot count, the file cannot be read) lets the
 * commit through and says why on stderr: a broken guard must not stop every merge. Without `--commit-msg` (a session
 * still holding the old PreToolUse entry calls it with a payload on stdin) it allows at once.
 */
import { execFileSync } from "node:child_process";
import { existsSync, readFileSync } from "node:fs";
import path from "node:path";

export const LIMIT = 2000;   // owner, 2027-01-01 (was 1,200)
const OVER_BUDGET = /^Over budget: \S/m;
const WORKTREE = /^Worktree: \S/;
const MAIN_BLOCK = /__name__\s*==\s*["']__main__["']/;
const BROWSER_TEST = /^tests\/[^/]*_in_a_browser\.py$/;
const TEST_FILE = /^tests\/(?!fixtures\/)(?:.*\/)?test_[^/]*\.py$|^tests\/frontend\/[^/]*\.test\.mjs$/;
const TESTS_ADDED = /^Tests added: \S/m;
const LIFTED = /^Lifted: (\S+)/gm;
const NO_TESTS = Object.freeze({ net: 0, added: [], changed: [] });
const NO_ONE_OFF = Object.freeze({ added: [], deleted: [], pages: [], browserTest: false });

/** Whether a merge is in progress in `cwd`: its MERGE_HEAD is there (a worktree's own, wherever its git folder is). */
export function mergeInProgress(cwd) {
  const file = execFileSync("git", ["rev-parse", "--git-path", "MERGE_HEAD"],
                            { cwd, encoding: "utf8", stdio: ["ignore", "pipe", "pipe"] }).trim();
  return existsSync(path.resolve(cwd, file));
}

/** Whether the message has a line naming the one-off `file` that says its dry run left 0. */
function statesZeroLeft(message, file) {
  const name = new RegExp(`(^|[^A-Za-z0-9_])${path.posix.basename(file, ".py")}([^A-Za-z0-9_]|$)`);
  return (message || "").split(/\r?\n/).some((line) => name.test(line) && /(^|\s)0 left\b/.test(line));
}

/**
 * Whether the message cites a plan unit that plan (`readPlan(rel)`, its text or null) marks uncuttable, by `grammar`
 * (plan-first.mjs: `citedPlans`, `unitNamed`, `uncuttable`); with no grammar, no unit is.
 */
function citesUncuttable(message, readPlan, grammar) {
  const unit = grammar?.unitNamed(message);
  return Boolean(unit) && grammar.citedPlans(message).some((rel) => grammar.uncuttable(readPlan(rel), unit));
}

/**
 * The reason to refuse a merge of `added` lines with this message, or null. `oneOff` holds the one-offs the branch
 * adds and deletes (`oneOffs`); `removed` the lines it removes, `readPlan(rel)` a cited plan's text, null when absent,
 * `grammar` plan-first.mjs's exports, which read a message's and a plan's lines, `tests` the test files the branch
 * adds and changes (`testFiles`).
 */
export function reasonToBlock(message, added, oneOff = NO_ONE_OFF,
                              { removed = 0, readPlan = () => null, grammar = null, tests = NO_TESTS } = {}) {
  const subject = (message || "").split(/\r?\n/).find((l) => l.trim() !== "") ?? "";
  if (WORKTREE.test(subject.trim())) {
    return "The merge subject is only a `Worktree:` line. Write the subject first (what the merge does), then the " +
      "`Worktree: agent-<id>` line in the body.";
  }
  if (added > LIMIT && oneOff.added.length) {
    return `This branch adds ${added} lines, over the budget of ${LIMIT}, with a one-off: ${oneOff.added.join(", ")}. ` +
      "No `Over budget:` line lets a one-off through (DECISIONS 2026-11-13; #2923). Build the journaled service once, " +
      "as the feature's single place, in a merge within the budget, and make the one-time run its caller in another.";
  }
  const narrow = "A line `Over budget: <reason>` lets it through only when the branch removes at least as many lines " +
    "as it adds, or its plan marks the unit uncuttable: a line `Uncuttable for <unit>: <reason>` in the plan, cited in " +
    "the merge message by `Plan: docs/plans/<name>.md` and `Unit: <unit>` (DECISIONS 2026-12-18; #5060).";
  if (added > LIMIT && !OVER_BUDGET.test(message || "")) {
    return `This branch adds ${added} lines, over the budget of ${LIMIT} (CLAUDE.md, "Keeping the project small"). ` +
      `Cut it into merges that each leave the trunk whole. ${narrow} ` +
      "(`tools/retro_metrics.py --branch REF --allow-over REASON` prints the reason line.)";
  }
  if (added > LIMIT && removed < added && !citesUncuttable(message, readPlan, grammar)) {
    return `This branch adds ${added} lines and removes ${removed}, over the budget of ${LIMIT}, and its unit is not ` +
      `one a cited plan marks uncuttable. Cut it into merges that each leave the trunk whole. ${narrow}`;
  }
  const unsettled = oneOff.deleted.filter((file) => !statesZeroLeft(message, file));
  if (unsettled.length) {
    return `This branch deletes the one-off ${unsettled.join(", ")}. A one-off is deleted only when its dry run says ` +
      "0 left on every library it ran on (#2871: a script deleted while rows still needed it). Run it without " +
      "`--apply`, then put a line for each in the merge message: " +
      unsettled.map((file) => `\`${path.posix.basename(file, ".py")}: dry run 0 left\``).join(", ") + ".";
  }
  if (oneOff.pages.length && !oneOff.browserTest) {
    return `This branch changes the page (${oneOff.pages.slice(0, 6).join(", ")}${oneOff.pages.length > 6 ? ", ..." : ""}) ` +
      "and adds or changes no `tests/*_in_a_browser.py` (#5383; DECISIONS 2026-12-19, \"A page change merges only with " +
      "a browser scenario test of it\"). Add or extend a scenario test that opens the page in Chromium at 1440x900 and " +
      "390x844, as tests/test_a_stranger_sees_the_shared_page_in_a_browser.py does, and merge again.";
  }
  const lifted = [...(message || "").matchAll(LIFTED)].some(([, file]) => tests.changed.includes(file));
  if (tests.net > 0 && !TESTS_ADDED.test(message || "") && !lifted) {
    return `This branch adds ${tests.net} test file${tests.net === 1 ? "" : "s"} net ` +
      `(${tests.added.slice(0, 6).join(", ")}${tests.added.length > 6 ? ", ..." : ""}). Add or lift a scenario in a ` +
      "test file that is there and delete the granular ones it makes redundant (CLAUDE.md, \"Keeping the project " +
      "small\"), or put one of these lines in the merge message: `Tests added: <reason>`, or `Lifted: <file>` naming " +
      "a test file the branch changed (#6307; DECISIONS 2026-12-30).";
  }
  return null;
}

/** Whether the module `file` is named at `ref` by `scripts/` alone, its own file and tests aside. */
function onlyScriptsName(git, ref, file) {
  let naming;
  try {
    naming = git("grep", "-l", "-w", "-e", path.posix.basename(file, ".py"), ref, "--", "*.py");
  } catch {
    return false; // git grep exits 1 when nothing names it: not a script's alone
  }
  const callers = naming.split(/\r?\n/).filter(Boolean).map((line) => line.slice(ref.length + 1))
    .filter((name) => name !== file && !name.startsWith("tests/"));
  return callers.length > 0 && callers.every((name) => name.startsWith("scripts/"));
}

/**
 * The one-offs the branch `ref` adds and deletes against its merge base with HEAD: `added`, each new `scripts/`
 * program and each new `tagpup/` module only `scripts/` name; `deleted`, each `scripts/` program it removes that
 * writes behind `--apply`.
 */
export function oneOffs(ref, cwd) {
  const git = (...args) => execFileSync("git", args, { cwd, encoding: "utf8", stdio: ["ignore", "pipe", "ignore"] });
  const base = git("merge-base", "HEAD", ref).trim();
  const added = [];
  const deleted = [];
  const pages = [];
  let browserTest = false;
  for (const line of git("diff", "--name-status", "--no-renames", base, ref).split(/\r?\n/)) {
    const [status, file] = line.split("\t");
    if (status !== "D" && file?.startsWith("web/")) pages.push(file); // a rename is a deletion and an addition
    if (status !== "D" && BROWSER_TEST.test(file ?? "")) browserTest = true;
    if (!file?.endsWith(".py")) continue;
    if (status === "A" && file.startsWith("scripts/")) {
      if (MAIN_BLOCK.test(git("show", `${ref}:${file}`))) added.push(file);
    } else if (status === "A" && file.startsWith("tagpup/")) {
      if (onlyScriptsName(git, ref, file)) added.push(file);
    } else if (status === "D" && file.startsWith("scripts/")) {
      const text = git("show", `${base}:${file}`);
      if (MAIN_BLOCK.test(text) && text.includes("--apply")) deleted.push(file);
    }
  }
  return { added, deleted, pages, browserTest };
}

/**
 * The test files the branch `ref` brings against its merge base with HEAD, renames detected: `net`, how many more
 * there are; `added`, the new ones; `changed`, those there before whose text it changes (under their new names).
 */
export function testFiles(ref, cwd) {
  const git = (...args) => execFileSync("git", args, { cwd, encoding: "utf8", stdio: ["ignore", "pipe", "ignore"] });
  const base = git("merge-base", "HEAD", ref).trim();
  const found = { net: 0, added: [], changed: [] };
  for (const line of git("diff", "--name-status", "-M", base, ref).split(/\r?\n/).filter(Boolean)) {
    const [status, ...names] = line.split("\t");
    const before = status !== "A" && TEST_FILE.test(names[0]);
    const after = status !== "D" && TEST_FILE.test(names.at(-1));
    found.net += Number(after) - Number(before);
    if (after && !before) found.added.push(names.at(-1));
    if (after && before && status !== "R100") found.changed.push(names.at(-1));
  }
  return found;
}

/** The pathspec leaving out the files a tool makes (`.gitattributes`' `linguist-generated`), as retro_metrics.py's. */
export const NOT_GENERATED = ["--", ".", ":(exclude,attr:linguist-generated)"];

/**
 * Lines the branch `ref` adds and removes against its merge base with HEAD (a binary file counts none, nor a file a
 * tool makes, by HEAD's `.gitattributes`).
 */
export function changedLines(ref, cwd) {
  const git = (...args) => execFileSync("git", args, { cwd, encoding: "utf8", stdio: ["ignore", "pipe", "ignore"] });
  const base = git("merge-base", "HEAD", ref).trim();
  const count = (field) => (/^\d+$/.test(field ?? "") ? Number(field) : 0);
  return git("--attr-source=HEAD", "diff", "--numstat", "--no-renames", base, ref, ...NOT_GENERATED).split(/\r?\n/).reduce((sum, line) => {
    const [added, removed] = line.split("\t");
    return { added: sum.added + count(added), removed: sum.removed + count(removed) };
  }, { added: 0, removed: 0 });
}

/**
 * A reader of a plan's text in `cwd`'s repository at `ref` (the branch tip: a branch adding an `Uncuttable for` line to
 * a plan is judged by it), else at HEAD; null at neither.
 */
function planAt(ref, cwd) {
  return (rel) => {
    for (const at of [ref, "HEAD"]) {
      try {
        return execFileSync("git", ["show", `${at}:${rel}`],
                            { cwd, encoding: "utf8", stdio: ["ignore", "pipe", "ignore"] });
      } catch {
        // not there at this commit
      }
    }
    return null;
  };
}

/**
 * The reason to refuse the commit about to be made in `cwd` with the message in `messageFile`, or null: null at once
 * when it makes no merge. The message's comment lines (`#`) are not judged; `grammar` reads its `Plan:` and `Unit:`.
 */
export function judgeCommit(messageFile, cwd, grammar = null) {
  if (!mergeInProgress(cwd)) return null;
  const message = readFileSync(path.resolve(cwd, messageFile), "utf8").split(/\r?\n/)
    .filter((line) => !line.startsWith("#")).join("\n");
  const { added, removed } = changedLines("MERGE_HEAD", cwd);
  const found = oneOffs("MERGE_HEAD", cwd);
  // a trunk merged into a working branch brings others' pages and tests, not its own: the page and test-file rules skip a
  // merged ref already in main
  // (the stage workflow merges on a branch of its own, so the branch's name says nothing; a ref missing counts as not in)
  const inTrunk = ["main", "origin/main"].some((trunk) => {
    try {
      execFileSync("git", ["merge-base", "--is-ancestor", "MERGE_HEAD", trunk], { cwd, stdio: "ignore" });
      return true;
    } catch {
      return false;
    }
  });
  return reasonToBlock(message, added, inTrunk ? { ...found, pages: [] } : found,
                       { removed, readPlan: planAt("MERGE_HEAD", cwd), grammar,
                         tests: inTrunk ? NO_TESTS : testFiles("MERGE_HEAD", cwd) });
}

const STILL_IN_PROGRESS = "The merge is not committed and is still in progress: fix the message and `git commit` " +
  "again (`-m` for each paragraph, or `-e` to edit the one git offers), or `git merge --abort`.";

async function main(args) {
  const at = args.indexOf("--commit-msg");
  if (at < 0) process.exit(0);
  try {
    const grammar = await import("./plan-first.mjs");
    const reason = judgeCommit(args[at + 1] ?? "", process.cwd(), grammar);
    if (reason) {
      process.stderr.write(`${reason}\n${STILL_IN_PROGRESS}\n`);
      process.exit(1);
    }
  } catch (error) {
    process.stderr.write("The merge budget could not judge this commit and lets it through " +
      `(.claude/hooks/merge-budget.mjs): ${String(error?.message ?? error).split(/\r?\n/)[0]}\n`);
  }
  process.exit(0);
}

if (process.argv[1] && import.meta.url.endsWith(process.argv[1].replace(/\\/g, "/").split("/").pop())) {
  main(process.argv.slice(2));
}
