/**
 * The merge budget as git's `commit-msg` hook (`.githooks/commit-msg`; #1806, #4206): the commit that makes a merge is
 * refused when its branch adds more than LIMIT lines (2,000; 1,200 until 2027-01-01) and its message has no `Over budget: <reason>` line, when its
 * subject is only a `Worktree:` line, or when it brings or deletes a one-off (#2923, #2871). The `Over budget:` line is
 * accepted only for a branch removing at least what it adds, or a unit its plan marks uncuttable (#5060: 20 of 98
 * merges in the week of the 2026-12-18 retro were over the budget with a reason line).
 *
 * The scenarios are the three merges the 2026-12-09 retro found over the budget with no reason, replayed from this
 * repository's own history in a clone whose `core.hooksPath` is this tree's `.githooks`: one finished by a later
 * `git commit` after its conflicts (85aaa017, #4202) and two typed with their output piped (c533ade9, cac143ea,
 * #4205); the Claude hook that read the typed command let all three through. Then the shapes a merge takes (at once,
 * `--no-commit`, in a worktree), the one-offs, test files added net (#6307), and the hook failing: node missing, the
 * judge throwing.
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { copyFileSync, existsSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { fileURLToPath } from "node:url";
import path from "node:path";
import { LIMIT } from "../../.claude/hooks/merge-budget.mjs";

const ROOT = path.join(path.dirname(fileURLToPath(import.meta.url)), "..", "..");
const HOOKS = path.join(ROOT, ".githooks");
const JUDGE = path.join(ROOT, ".claude", "hooks", "merge-budget.mjs");
const FILLER = (lines) => "y\n".repeat(lines);
/** A branch this many lines long is over the budget, and removes less than it adds from a main of 3,000. */
const OVER = LIMIT + 300;
/** A plan marking one unit uncuttable, and the lines of a merge message citing it. */
const PLAN = { "docs/plans/table.md": "# A table\nUncuttable for U1: one generated table; half of it is no table\n" };
const CITED = ["Plan: docs/plans/table.md", "Unit: U1"];

/**
 * Runs git in `cwd` as `t`, never throwing: `{ status, stdout, stderr }`. Its editor is `true`: a `git merge --continue`
 * opens the editor on the merge's message, and where none is set (GitHub's runner) that is vi, waiting on a terminal
 * there is none of until the file's 600 s were up.
 */
function gitIn(cwd, args, options = {}) {
  return spawnSync("git", ["-c", "user.name=t", "-c", "user.email=t@example.com", ...args],
                   { cwd, encoding: "utf8", ...options, env: { ...(options.env ?? process.env), GIT_EDITOR: "true" } });
}

/** A scratch folder, removed when the test ends. */
function scratch(t) {
  const dir = mkdtempSync(path.join(tmpdir(), "merge-budget-"));
  t.after(() => rmSync(dir, { recursive: true, force: true, maxRetries: 3 }));
  return dir;
}

/** The state of the merge in `dir`: whether one is in progress, and HEAD's parents. */
function state(dir) {
  const mergeHead = gitIn(dir, ["rev-parse", "--git-path", "MERGE_HEAD"]).stdout.trim();
  return {
    inProgress: existsSync(path.resolve(dir, mergeHead)),
    parents: gitIn(dir, ["log", "-1", "--format=%P"]).stdout.trim().split(/\s+/).length,
  };
}

/**
 * A repository of its own whose `main` holds `files`, judged by this tree's hook. `branch(name, files, gone)` commits a
 * branch off `main` that writes `files` and removes `gone`; `merge(ref, ...messages)` merges it with `--no-ff` and
 * says whether the merge was refused (the merge is then aborted) or made (main then goes back where it was).
 */
function repository(t, files) {
  const dir = scratch(t);
  const git = (...args) => {
    const done = gitIn(dir, args);
    if (done.status !== 0) throw new Error(`git ${args.join(" ")}: ${done.stderr}`);
    return done.stdout;
  };
  const write = (written) => {
    for (const [name, text] of Object.entries(written)) {
      mkdirSync(path.dirname(path.join(dir, name)), { recursive: true });
      writeFileSync(path.join(dir, name), text);
    }
  };
  git("init", "-q", "-b", "main");
  git("config", "core.hooksPath", HOOKS);
  write(files);
  git("add", "-A"); git("commit", "-q", "-m", "base");
  const branch = (name, written = {}, gone = []) => {
    git("checkout", "-q", "-b", name, "main");
    write(written);
    for (const file of gone) git("rm", "-q", file);
    git("add", "-A"); git("commit", "-q", "-m", name);
    git("checkout", "-q", "main");
  };
  const merge = (ref, ...messages) => {
    const done = gitIn(dir, ["merge", "--no-ff", ref, ...messages.flatMap((m) => ["-m", m])]);
    const refused = state(dir).inProgress;
    if (refused) git("merge", "--abort");
    else git("reset", "-q", "--hard", "ORIG_HEAD");
    return { refused, stderr: done.stderr };
  };
  return { dir, git, write, branch, merge };
}

// Claude Code's worktree launch writes the setting back as the absolute path of the main checkout's .githooks, which
// judges the merges as well: either form passes, so long as it names a .githooks holding the commit-msg hook.
test("this repository's merges are judged: its core.hooksPath is .githooks", () => {
  const set = gitIn(ROOT, ["config", "--get", "core.hooksPath"]).stdout.trim();
  const hooks = path.resolve(ROOT, set || ".");
  assert.ok(set && path.basename(hooks) === ".githooks" && existsSync(path.join(hooks, "commit-msg")),
            `core.hooksPath is ${JSON.stringify(set)}; set it once in the main checkout: git config core.hooksPath .githooks`);
});

/**
 * A clone of this repository's history, judged by this tree's hook, at `commit`; null (the test skipped) on GitHub's
 * runner when the commit is not in the public history: the three merges replayed here are the private repository's
 * (no branch of the public one holds them), so there the replays cannot run. On any other machine a commit that is gone
 * fails the test: it means the history was lost.
 */
/**
 * A copy of this tree's hooks judging at the budget of 1,200 the replayed merges were refused at (it was raised
 * to 2,000 on 2027-01-01): the replays prove how a merge is caught, whatever the number. The page rule (#5383) and the
 * test-file rule (#6307) are newer than those merges and are off in the copy: the replay is of the budget alone.
 */
function hooksAtTheReplaysBudget(t) {
  const root = scratch(t);
  mkdirSync(path.join(root, ".githooks"));
  mkdirSync(path.join(root, ".claude", "hooks"), { recursive: true });
  copyFileSync(path.join(HOOKS, "commit-msg"), path.join(root, ".githooks", "commit-msg"));
  for (const name of readdirSync(path.dirname(JUDGE)).filter((name) => name.endsWith(".mjs"))) {   // what the judge imports
    copyFileSync(path.join(path.dirname(JUDGE), name), path.join(root, ".claude", "hooks", name));
  }
  const judge = readFileSync(JUDGE, "utf8");
  let atTheirs = judge;
  for (const [line, theirs] of [[/^export const LIMIT = \d+;/m, "export const LIMIT = 1200;"],
                                [/pages\.push\(file\);/, ";"],
                                [/^const TEST_FILE = .*$/m, "const TEST_FILE = /(?!)/;"]]) {
    const replaced = atTheirs.replace(line, theirs);
    assert.notEqual(replaced, atTheirs, `the judge's line the copy sets for the replays: ${line}`);
    atTheirs = replaced;
  }
  writeFileSync(path.join(root, ".claude", "hooks", "merge-budget.mjs"), atTheirs);
  return path.join(root, ".githooks");
}

function cloneAt(t, commit) {
  if (process.env.GITHUB_ACTIONS && gitIn(ROOT, ["cat-file", "-e", `${commit}^{commit}`]).status !== 0) {
    t.skip(`${commit} is not in the public repository's history`);
    return null;
  }
  const dir = scratch(t);
  const cloned = spawnSync("git", ["clone", "-q", "--shared", "--no-checkout", ROOT, dir], { encoding: "utf8" });
  assert.equal(cloned.status, 0, cloned.stderr);
  for (const args of [["config", "core.hooksPath", hooksAtTheReplaysBudget(t)], ["config", "user.name", "t"],
                      ["config", "user.email", "t@example.com"], ["checkout", "-q", "--detach", commit],
                      // the trunk as it stood then: the merged branch is not in it, so it is judged
                      ["branch", "-f", "main", commit], ["update-ref", "refs/remotes/origin/main", commit]]) {
    const done = gitIn(dir, args);
    assert.equal(done.status, 0, `the replay needs this repository's history (git ${args.join(" ")}): ${done.stderr}`);
  }
  return dir;
}

const tree = (dir, commit) => gitIn(dir, ["rev-parse", `${commit}^{tree}`]).stdout.trim();

/** Commits, on the replay's first parent, a plan marking the replayed unit uncuttable; the merge's tree differs by it. */
function planTheReplay(dir) {
  mkdirSync(path.join(dir, "docs", "plans"), { recursive: true });
  writeFileSync(path.join(dir, "docs", "plans", "replay.md"), "# Replay\nUncuttable for R1: replayed as it merged\n");
  for (const args of [["add", "docs/plans/replay.md"], ["commit", "-q", "-m", "the replay's plan"]]) {
    assert.equal(gitIn(dir, args).status, 0);
  }
}
const REPLAY_CITED = ["Plan: docs/plans/replay.md", "Unit: R1"];
/** The files `dir`'s HEAD differs by from the merge it replays: only the replay's plan. */
const besidesThePlan = (dir, commit) => gitIn(dir, ["diff", "--name-only", commit, "HEAD"]).stdout.trim();

test("85aaa017 replayed: a merge stopped at its conflicts is refused at the git commit that finishes it", (t) => {
  const dir = cloneAt(t, "3ac69df1");
  if (!dir) return;
  planTheReplay(dir);
  const stopped = gitIn(dir, ["merge", "--no-ff", "31e75b1d", "-m", "Merge: Workbench cut 3c, Settings is a page"]);
  assert.equal(stopped.status, 1, "the merge stops at its conflicts");
  const conflicted = gitIn(dir, ["diff", "--name-only", "--diff-filter=U"]).stdout.split("\n").filter(Boolean);
  assert.equal(gitIn(dir, ["checkout", "85aaa017", "--", ...conflicted]).status, 0, "resolved as it was");

  const refused = gitIn(dir, ["commit", "--no-edit"]);
  assert.notEqual(refused.status, 0);
  assert.match(refused.stderr, /adds 1431 lines, over the budget of 1200.*git merge --abort/s);
  assert.deepEqual(state(dir), { inProgress: true, parents: 1 });
  const reasonOnly = gitIn(dir, ["commit", "-q", "-m", "Merge: Workbench cut 3c, Settings is a page",
                                 "-m", "Over budget: replayed"]);
  assert.match(reasonOnly.stderr, /adds 1431 lines and removes 1172.*not one a cited plan marks uncuttable/s);
  assert.deepEqual(state(dir), { inProgress: true, parents: 1 });

  const made = gitIn(dir, ["commit", "-q", "-m", "Merge: Workbench cut 3c, Settings is a page",
                           "-m", "Over budget: replayed", ...REPLAY_CITED.flatMap((line) => ["-m", line])]);
  assert.equal(made.status, 0, made.stderr);
  assert.deepEqual(state(dir), { inProgress: false, parents: 2 });
  assert.equal(besidesThePlan(dir, "85aaa017"), "docs/plans/replay.md");
});

/** Runs a typed command line in `dir` through the platform's shell, as the merges were typed. */
const shell = (dir, line) => spawnSync(line, { cwd: dir, shell: true, encoding: "utf8" });
const PIPE = '2>&1 | node -e "process.stdin.pipe(process.stdout)"';

// c533ade9 removed 98 lines: a reason line alone no longer merges it. cac143ea moved the oracle and removed 1,686: it
// still merges on its reason line.
for (const { merge, first, branch, subject, added, removesMore } of [
  { merge: "c533ade9", first: "f0db9da0", branch: "221f404e", added: 1249, removesMore: false,
    subject: "Merge: On This Day cut 6, Today on the phone (the phone opens on Today)" },
  { merge: "cac143ea", first: "5b083c2b", branch: "2ee37cf8", added: 1266, removesMore: true,
    subject: "Merge X5 piece 1: the oracle and ExifTool's session leave tagpup/ for tests/oracle.py" },
]) {
  test(`${merge} replayed: a merge whose output is piped is refused, though the pipe says it went well`, (t) => {
    const dir = cloneAt(t, first);
    if (!dir) return;
    planTheReplay(dir);
    const piped = shell(dir, `git merge --no-ff ${branch} -m "${subject}" ${PIPE}`);
    assert.equal(piped.status, 0, "the pipe's status is its last command's");
    assert.match(piped.stdout, new RegExp(`adds ${added} lines, over the budget of 1200`));
    assert.deepEqual(state(dir), { inProgress: true, parents: 1 });

    assert.equal(gitIn(dir, ["merge", "--abort"]).status, 0);
    shell(dir, `git merge --no-ff ${branch} -m "${subject}" -m "Over budget: replayed" ${PIPE}`);
    assert.deepEqual(state(dir), { inProgress: !removesMore, parents: removesMore ? 2 : 1 });
    if (!removesMore) {
      assert.equal(gitIn(dir, ["merge", "--abort"]).status, 0);
      shell(dir, `git merge --no-ff ${branch} -m "${subject}" -m "Over budget: replayed" ` +
                 `${REPLAY_CITED.map((line) => `-m "${line}"`).join(" ")} ${PIPE}`);
      assert.deepEqual(state(dir), { inProgress: false, parents: 2 });
    }
    assert.equal(besidesThePlan(dir, merge), "docs/plans/replay.md");
  });
}

test("a merge over the budget waits, in progress, for a commit with an Over budget line; at the budget it merges",
     (t) => {
  const { dir, branch, merge } = repository(t, { "old.txt": FILLER(3000), ...PLAN });
  branch("big", { "new.txt": FILLER(LIMIT + 1) });
  branch("at-budget", { "new.txt": FILLER(LIMIT) });
  branch("shrink", { "old.txt": "x\n" });
  assert.equal(merge("at-budget", "Merge: at the budget").refused, false);
  assert.equal(merge("shrink", "Merge: a deletion is never over budget").refused, false);
  assert.equal(merge("big", "Merge: big", "Over budget: a generated table", ...CITED).refused, false);

  const refused = gitIn(dir, ["merge", "--no-ff", "big", "-m", "Merge: big"]);
  assert.match(refused.stderr, new RegExp(`adds ${LIMIT + 1} lines.*Over budget: <reason>.*still in progress`, "s"));
  assert.deepEqual(state(dir), { inProgress: true, parents: 1 });
  assert.notEqual(gitIn(dir, ["commit", "--no-edit"]).status, 0, "the merge's own message has no reason either");
  assert.notEqual(gitIn(dir, ["merge", "--continue"]).status, 0);
  assert.equal(gitIn(dir, ["commit", "-q", "-m", "Merge: big", "-m", "Over budget: a generated table",
                           ...CITED.flatMap((line) => ["-m", line])]).status, 0);
  assert.deepEqual(state(dir), { inProgress: false, parents: 2 });

  const plain = gitIn(dir, ["commit", "-q", "--allow-empty", "-m", "Worktree: agent-1"]);
  assert.equal(plain.status, 0, "a commit that makes no merge is not looked at");
  assert.equal(plain.stderr, "");
});

test("a working branch far behind merges origin/main with no Over budget line; merged into the trunk it is judged " +
     "on its own lines; a ref in neither trunk is judged (#6828)", (t) => {
  const { git, write, branch, merge } = repository(t, { "old.txt": "x\n" });
  const base = git("rev-parse", "main").trim();
  branch("work", { "mine.txt": FILLER(OVER) });
  branch("others", { "theirs.txt": FILLER(OVER + 100), "scripts/fix_once.py": ONE_OFF });
  // the trunk moved on, fetched as origin/main; the local main lags behind it
  git("update-ref", "refs/remotes/origin/main", git("rev-parse", "others").trim());
  git("checkout", "-q", "work");
  assert.equal(merge("origin/main", "Merge origin/main").refused, false,
               "the trunk's lines and one-offs are not the branch's own");

  git("checkout", "-q", "main");
  git("merge", "-q", "--ff-only", "origin/main");
  const own = merge("work", "Merge: work");
  assert.equal(own.refused, true);
  assert.match(own.stderr, new RegExp(`adds ${OVER} lines`));

  // with no origin/main, and a local main that does not hold it, the same merge is judged
  git("reset", "-q", "--hard", base);
  git("update-ref", "-d", "refs/remotes/origin/main");
  git("checkout", "-q", "work");
  write({ "more.txt": "y\n" });
  git("add", "-A"); git("commit", "-q", "-m", "more");
  const unknown = merge("others", "Merge the others");
  assert.equal(unknown.refused, true);
  assert.match(unknown.stderr, new RegExp(`adds ${OVER + 100 + ONE_OFF.split("\n").length - 1} lines`));
});

test("a file a tool makes counts nothing, by the trunk's .gitattributes; a branch marking its own is still counted",
     (t) => {
  const MARK = { ".gitattributes": "locks/*.txt linguist-generated\n" };
  const { branch, merge } = repository(t, { "old.txt": "x\n", ...MARK });
  branch("locks", { "locks/linux.txt": FILLER(3000), "tool.txt": FILLER(70) });
  assert.equal(merge("locks", "Merge: a generated lock and 70 lines by hand").refused, false);
  branch("self-marked", { ".gitattributes": "*.txt linguist-generated\n", "code.txt": FILLER(OVER) });
  const marked = merge("self-marked", "Merge: marks its own file generated");
  assert.equal(marked.refused, true, "the mark is read from HEAD, not from the branch");
  assert.match(marked.stderr, new RegExp(`adds ${OVER + 1} lines`));
});

test("Over budget merges a branch that removes at least what it adds, or a unit its plan marks uncuttable; " +
     "a reason line alone does not", (t) => {
  const { branch, merge, write, git } = repository(t, { "old.txt": FILLER(3000), ...PLAN });
  branch("swap", { "new.txt": FILLER(OVER) }, ["old.txt"]);
  assert.match(merge("swap", "Merge: the table swapped").stderr, new RegExp(`adds ${OVER} lines.*Over budget: <reason>`, "s"),
               "the reason line is still asked for");
  assert.equal(merge("swap", "Merge: the table swapped", "Over budget: the old table goes as the new comes").refused,
               false, `removes 3000, adds ${OVER}`);

  branch("grow", { "new.txt": FILLER(OVER), "old.txt": FILLER(2000) });
  const reasonOnly = merge("grow", "Merge: grow", "Over budget: it is one table");
  assert.equal(reasonOnly.refused, true);
  assert.match(reasonOnly.stderr, new RegExp(`adds ${OVER} lines and removes 1000.*Uncuttable for <unit>: <reason>.*#5060`, "s"));
  assert.equal(merge("grow", "Merge: grow", "Over budget: it is one table", ...CITED).refused, false);
  assert.equal(merge("grow", "Merge: grow", "Over budget: one table", "Plan: docs/plans/table.md", "Unit: U2").refused,
               true, "a unit the plan does not mark");
  assert.equal(merge("grow", "Merge: grow", "Over budget: one table", "Plan: docs/plans/gone.md", "Unit: U1").refused,
               true, "a plan that is not there");
  assert.equal(merge("grow", "Merge: grow", "Over budget: one table", "Unit: U1").refused, true, "no plan cited");
  assert.equal(merge("grow", "Merge: grow", ...CITED).refused, true, "an uncuttable unit still says why on the line");

  write({ "docs/plans/table.md": "# A table\nUncuttable for U1:\nUncuttable for U3: a reason\n" });
  git("commit", "-q", "-am", "the reason is gone from the trunk's plan");
  branch("grow-again", { "new.txt": FILLER(OVER), "old.txt": FILLER(2000) });
  assert.equal(merge("grow-again", "Merge: grow", "Over budget: one table", ...CITED).refused, true,
               "an uncuttable line with no reason");
  branch("planned-on-the-branch", { "new.txt": FILLER(OVER), "docs/plans/branch.md": "Uncuttable for B1: one move\n" });
  assert.equal(merge("planned-on-the-branch", "Merge: b", "Over budget: one move", "Plan: docs/plans/branch.md",
                     "Unit: B1").refused, false, "a plan the branch brings is read at its tip");
  branch("marked-on-the-branch", { "new.txt": FILLER(OVER),
                                   "docs/plans/table.md": "# A table\nUncuttable for U1: one table after all\n" });
  assert.equal(merge("marked-on-the-branch", "Merge: grow", "Over budget: one table", ...CITED).refused, false,
               "the trunk's plan holds the unit's line without its reason; the branch's copy gives the reason");
  branch("unmarked-on-the-branch", { "new.txt": FILLER(OVER) });   // its plan says U1 with no reason
  git("checkout", "-q", "main");
  write({ "docs/plans/table.md": "# A table\nUncuttable for U1: marked on the trunk since\n" });
  git("commit", "-q", "-am", "the trunk marks the unit");
  assert.equal(merge("unmarked-on-the-branch", "Merge: grow", "Over budget: one table", ...CITED).refused, true,
               "the branch's copy of the plan is the one judged");
});

test("a subject that is only a Worktree line is refused, however small the branch", (t) => {
  const { branch, merge } = repository(t, { "README": "x\n" });
  branch("small", { "a.txt": "a\n" });
  assert.match(merge("small", "Worktree: agent-a2681305d6457fbea").stderr, /only a `Worktree:` line/);
  assert.equal(merge("small", "Merge: a thing", "Worktree: agent-a2681305d6457fbea").refused, false);
});

test("a --no-commit merge is judged at its git commit, and a merge in a worktree as in the main checkout", (t) => {
  const { dir, git, branch } = repository(t, { "README": "x\n", ...PLAN });
  branch("cut-a", { "docs/table.txt": FILLER(OVER) });
  assert.equal(gitIn(dir, ["merge", "--no-ff", "--no-commit", "cut-a"]).status, 0, "nothing is committed yet");
  const refused = gitIn(dir, ["commit", "-m", "Merge: x"]);
  assert.match(refused.stderr, new RegExp(`adds ${OVER} lines`));
  assert.deepEqual(state(dir), { inProgress: true, parents: 1 });
  git("merge", "--abort");

  const tree = path.join(scratch(t), "wt");
  git("worktree", "add", "-q", "-b", "trunk-copy", tree, "main");
  assert.equal(path.basename(gitIn(tree, ["rev-parse", "--git-dir"]).stdout.trim()), "wt", "its .git is a file");
  assert.match(gitIn(tree, ["merge", "--no-ff", "cut-a", "-m", "Merge: x"]).stderr, new RegExp(`adds ${OVER} lines`));
  assert.deepEqual(state(tree), { inProgress: true, parents: 1 });
  assert.deepEqual(state(dir), { inProgress: false, parents: 1 }, "the main checkout's own state is untouched");
  assert.equal(gitIn(tree, ["commit", "-q", "-m", "Merge: x", "-m", "Over budget: a table",
                            ...CITED.flatMap((line) => ["-m", line])]).status, 0);
  assert.deepEqual(state(tree), { inProgress: false, parents: 2 });
});

const PROGRAM = (body) => `${body}\n\ndef main():\n    pass\n\n\nif __name__ == "__main__":\n    main()\n`;
const ONE_OFF = PROGRAM('"""Fix the rows once: a dry run by default, --apply to write."""');

test("a one-time program and the service only it calls, over the budget: refused, an Over budget line or not", (t) => {
  const { branch, merge } = repository(t, { "tagpup/services/clips.py": "def panel():\n    pass\n", ...PLAN });
  branch("convert", {
    "scripts/convert_once.py": PROGRAM("from tagpup.services import convert_old\nfrom tagpup.services import clips"),
    "tagpup/services/convert_old.py": "from tagpup.services import clips\n",
    "tests/test_converted_once.py": "from tagpup.services import convert_old\n",
    "docs/table.txt": FILLER(OVER),
  });
  const refused = merge("convert", "Merge: convert once", "Over budget: a one-time script", ...CITED);
  assert.match(refused.stderr, /scripts\/convert_once\.py, tagpup\/services\/convert_old\.py/);
  assert.match(refused.stderr, /No `Over budget:` line/);

  branch("feature", {
    "tagpup/services/row_fill.py": "def fill():\n    pass\n",
    "tagpup/web/routes.py": "from tagpup.services import row_fill\n",
    "scripts/_shared.py": "ROOT = '.'\n",
    "docs/table.txt": FILLER(OVER),
  });
  assert.equal(merge("feature", "Merge: fill", "Over budget: a generated table", ...CITED).refused, false,
               "a service a page calls is the budget's alone");
  branch("small", {
    "scripts/date_once.py": PROGRAM("from tagpup.services import dating"),
    "tagpup/services/dating.py": "def date():\n    pass\n",
  });
  assert.equal(merge("small", "Merge: date once").refused, false, "a one-time program within the budget merges");
});

test("a one-off is deleted only with its dry run's 0 left in the merge message; a measuring script freely", (t) => {
  const { branch, merge } = repository(t, {
    "scripts/move_tags_once.py": ONE_OFF,
    "scripts/fill_rows.py": ONE_OFF,
    "scripts/measure_speed.py": PROGRAM('"""Time a page."""'),
  });
  branch("gone", {}, ["scripts/move_tags_once.py", "scripts/fill_rows.py"]);
  assert.match(merge("gone", "Merge: delete the finished one-offs, the owner ran them").stderr,
               /`fill_rows: dry run 0 left`, `move_tags_once: dry run 0 left`/);
  assert.equal(merge("gone", "Merge: delete two", "fill_rows: dry run 0 left on each library").refused, true);
  assert.equal(merge("gone", "Merge: delete two", "move_tags_once: dry run 10 left", "fill_rows: dry run 0 left")
    .refused, true);
  assert.equal(merge("gone", "Merge: delete two", "fill_rows: dry run 0 left",
                     "move_tags_once: dry run 0 left on all three libraries").refused, false);
  branch("measure", {}, ["scripts/measure_speed.py"]);
  assert.equal(merge("measure", "Merge: the measuring script goes").refused, false);
});

test("a change to a page merges into main only with a browser scenario test of it (#5383)", (t) => {
  const BROWSER = "tests/test_the_page_in_a_browser.py";
  const { dir, git, branch, merge } = repository(t, { "web/a.js": "a\n", "web/b.js": "b\n", "README": "x\n",
                                                     [BROWSER]: "as it was\n" });
  branch("page", { "web/a.js": "changed\n" });
  const refused = merge("page", "Merge: a page change");
  assert.equal(refused.refused, true);
  assert.match(refused.stderr, /web\/a\.js.*in_a_browser\.py.*#5383.*DECISIONS 2026-12-19/s);
  assert.equal(merge("page", "Merge: a page change", "Over budget: no", "Plan: x", "Unit: y").refused, true,
               "no line lets it through");
  branch("page-tested", { "web/a.js": "changed\n", [BROWSER]: "t\n" });
  assert.equal(merge("page-tested", "Merge: a page change with its browser test").refused, false);
  branch("moved", { "web/c.js": "b\n" }, ["web/b.js"]);
  assert.equal(merge("moved", "Merge: a page file renamed").refused, true, "a rename is a change");
  branch("gone", {}, ["web/b.js"]);
  assert.equal(merge("gone", "Merge: a page file deleted").refused, false, "a deletion alone is never refused");
  branch("no-page", { "README": "y\n" });
  assert.equal(merge("no-page", "Merge: no page").refused, false);

  // the stage workflow merges on a branch of its own, never main: the rule judges that merge
  git("checkout", "-q", "-b", "merge-1218", "main");
  branch("page-again", { "web/a.js": "again\n" });
  git("checkout", "-q", "merge-1218");
  assert.equal(merge("page-again", "Merge: a page change, on a stage's merge branch").refused, true);
  // main, carrying a web change, merged into a working branch brings others' pages, not its own
  git("checkout", "-q", "main");
  git("checkout", "-q", "-b", "work", "main");
  git("checkout", "-q", "main");
  git("checkout", "-q", "-b", "later", "main");
  writeFileSync(path.join(dir, "web/a.js"), "main moved on\n");
  git("commit", "-q", "-am", "main's page change");
  git("checkout", "-q", "main");
  git("merge", "-q", "--ff-only", "later");
  git("checkout", "-q", "work");
  writeFileSync(path.join(dir, "README"), "work\n");
  git("commit", "-q", "-am", "work");
  assert.equal(merge("main", "Merge main into a working branch").refused, false, "a ref already in main is not judged");
  git("checkout", "-q", "main");
  const plain = gitIn(path.resolve(git("rev-parse", "--show-toplevel").trim()),
                      ["commit", "-q", "--allow-empty", "-m", "a plain commit"]);
  assert.equal(plain.status, 0, "a commit that makes no merge is not looked at");
});

test("test files added net merge only with a `Tests added:` line, or a `Lifted:` naming a test file the branch " +
     "changed (#6307)", (t) => {
  const CHANGED = "tests/test_a_person_tags_a_folder.py";
  const UNTOUCHED = "tests/frontend/a-person-clicks-twice.test.mjs";
  const BODY = (name) => `${name}: a scenario\n`.repeat(20);
  const { dir, git, write, branch, merge } = repository(t, { [CHANGED]: BODY("tags"), [UNTOUCHED]: BODY("clicks") });
  const ADDED = "tests/frontend/a-person-switches-library.test.mjs";

  branch("one-more", { [ADDED]: "t\n", [CHANGED]: BODY("tags") + "lifted\n" });
  const refused = merge("one-more", "Merge: one more");
  assert.equal(refused.refused, true);
  assert.match(refused.stderr, /adds 1 test file net \(tests\/frontend\/a-person-switches-library\.test\.mjs\)/);
  assert.match(refused.stderr, /`Tests added: <reason>`.*`Lifted: <file>`.*#6307/s);
  assert.equal(merge("one-more", "Merge: one more", "Tests added: a new scenario, two libraries").refused, false);
  assert.equal(merge("one-more", "Merge: one more", `Lifted: ${CHANGED}`).refused, false);
  assert.equal(merge("one-more", "Merge: one more", `Lifted: ${UNTOUCHED}`).refused, true, "the branch never touched it");
  assert.equal(merge("one-more", "Merge: one more", `Lifted: ${ADDED}`).refused, true, "a new file lifts nothing");
  assert.equal(merge("one-more", "Merge: one more", "Tests added:").refused, true, "a line with no reason");

  branch("swapped", { "tests/deep/test_two_at_once.py": "t\n" }, [UNTOUCHED]);
  assert.equal(merge("swapped", "Merge: one for one").refused, false, "one added, one deleted");
  branch("renamed", { "tests/test_a_person_tags_two_folders.py": BODY("tags") }, [CHANGED]);
  assert.equal(merge("renamed", "Merge: renamed").refused, false, "a rename is no new test");
  branch("helpers", { "tests/clip_layouts.py": "h\n", "tests/fixtures/box.json": "{}\n",
                      "tests/frontend/harness.mjs": "h\n", "scripts/test_speed.py": "t\n" });
  assert.equal(merge("helpers", "Merge: helpers").refused, false, "helpers and fixtures are no test files");

  // main, gaining a test file, merged into a working branch: others' tests, not the branch's own
  git("checkout", "-q", "-b", "work", "main");
  write({ "README": "work\n" });
  git("add", "-A"); git("commit", "-q", "-m", "work");
  git("checkout", "-q", "main");
  write({ [ADDED]: "t\n" });
  git("add", "-A"); git("commit", "-q", "-m", "main's new test");
  git("checkout", "-q", "work");
  assert.equal(gitIn(dir, ["merge", "--no-ff", "main", "-m", "Merge main"]).status, 0);
  assert.equal(state(dir).parents, 2);
});

test("no commit's message keeps an absolute local path, merge or not, from -F with CRLF, with node or without", (t) => {
  const { dir, branch } = repository(t, { "README": "x\n" });
  const message = path.join(scratch(t), "message.txt");
  const commit = (text, env) => {
    writeFileSync(message, text.replace(/\n/g, "\r\n"));
    return gitIn(dir, ["commit", "-q", "--allow-empty", "-F", message], env ? { env } : {});
  };
  const refused = commit("Handoff: U1, green\n\nNext: run C:/Users/someone/scratch/patch.py\n");
  assert.notEqual(refused.status, 0);
  assert.match(refused.stderr, /cite a repository-relative path, or name a scratch file by its name alone/);
  assert.match(refused.stderr, /patch\.py/, "the line is shown");
  const bare = pathWithoutNode();
  if (bare !== null) {
    const env = Object.fromEntries(Object.entries(process.env).filter(([key]) => key.toUpperCase() !== "PATH"));
    assert.notEqual(commit("see /c/Users/someone/patch.py\n", { ...env, PATH: bare }).status, 0, "without node too");
  }
  assert.equal(commit("Handoff: U1, green\n\nThe D: drive, https://example.com, patch.py\n").status, 0);

  branch("small", { "a.txt": "a\n" });
  const merged = gitIn(dir, ["merge", "--no-ff", "small", "-m", "Merge: small", "-m", "Built in C:/Users/someone/wt"]);
  assert.match(merged.stderr, /absolute local path/);
  assert.deepEqual(state(dir), { inProgress: true, parents: 1 });
  assert.equal(gitIn(dir, ["commit", "-q", "-m", "Merge: small"]).status, 0);
});

/** A PATH holding git and its shell but no node, or null when node shares a folder with them. */
function pathWithoutNode() {
  const folders = (process.env.PATH ?? process.env.Path ?? "").split(path.delimiter).filter(Boolean);
  const holding = (names) => folders.find((folder) => names.some((name) => existsSync(path.join(folder, name))));
  const kept = [...new Set([holding(["git", "git.exe"]), holding(["sh", "sh.exe"])].filter(Boolean))];
  return kept.some((folder) => ["node", "node.exe"].some((name) => existsSync(path.join(folder, name))))
    ? null : kept.join(path.delimiter);
}

test("with no node on git's PATH a merge is refused, loudly, and a commit that makes no merge goes on", (t) => {
  const bare = pathWithoutNode();
  if (bare === null) return t.skip("node shares a folder with git here");
  const { dir, branch } = repository(t, { "README": "x\n" });
  branch("small", { "a.txt": "a\n" });
  const env = Object.fromEntries(Object.entries(process.env).filter(([key]) => key.toUpperCase() !== "PATH"));
  env.PATH = bare;
  const refused = gitIn(dir, ["merge", "--no-ff", "small", "-m", "Merge: small"], { env });
  assert.match(refused.stderr, /node is not on the PATH.*git merge --abort/s);
  assert.deepEqual(state(dir), { inProgress: true, parents: 1 });
  assert.equal(gitIn(dir, ["merge", "--abort"], { env }).status, 0);
  assert.equal(gitIn(dir, ["commit", "-q", "--allow-empty", "-m", "plain"], { env }).status, 0);
});

test("a judge that throws lets the commit through and says why; called without --commit-msg it allows", (t) => {
  const { dir, git, branch } = repository(t, { "README": "x\n" });
  branch("big", { "docs/table.txt": FILLER(OVER) });
  gitIn(dir, ["merge", "--no-ff", "big", "-m", "Merge: big"]);
  assert.equal(state(dir).inProgress, true);
  const broken = spawnSync(process.execPath, [JUDGE, "--commit-msg", "no-such-message-file"],
                           { cwd: dir, encoding: "utf8" });
  assert.equal(broken.status, 0);
  assert.match(broken.stderr, /could not judge this commit and lets it through.*no-such-message-file/);
  git("merge", "--abort");

  gitIn(dir, ["merge", "--no-ff", "big", "-m", "Merge: big"]);
  const alone = path.join(scratch(t), "merge-budget.mjs");   // plan-first.mjs is not beside it: the import fails
  copyFileSync(JUDGE, alone);
  writeFileSync(path.join(dir, "message.txt"), "Merge: big\n");
  const unloaded = spawnSync(process.execPath, [alone, "--commit-msg", "message.txt"], { cwd: dir, encoding: "utf8" });
  assert.equal(unloaded.status, 0);
  assert.match(unloaded.stderr, /could not judge this commit and lets it through.*plan-first\.mjs/);
  git("merge", "--abort");

  const payload = JSON.stringify({ tool_name: "Bash", cwd: dir, tool_input: { command: "git merge --no-ff big" } });
  const old = spawnSync(process.execPath, [JUDGE], { cwd: dir, input: payload, encoding: "utf8" });
  assert.deepEqual([old.status, old.stderr], [0, ""], "a session holding the old PreToolUse entry is not stopped");
});
