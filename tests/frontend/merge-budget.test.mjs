/**
 * The merge budget as git's `commit-msg` hook (`.githooks/commit-msg`; #1806, #4206): the commit that makes a merge is
 * refused when its branch adds more than 1,200 lines and its message has no `Over budget: <reason>` line, when its
 * subject is only a `Worktree:` line, or when it brings or deletes a one-off (#2923, #2871).
 *
 * The scenarios are the three merges the 2026-12-09 retro found over the budget with no reason, replayed from this
 * repository's own history in a clone whose `core.hooksPath` is this tree's `.githooks`: one finished by a later
 * `git commit` after its conflicts (85aaa017, #4202) and two typed with their output piped (c533ade9, cac143ea,
 * #4205); the Claude hook that read the typed command let all three through. Then the shapes a merge takes (at once,
 * `--no-commit`, in a worktree), the one-offs, and the hook failing: node missing, the judge throwing.
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { existsSync, mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { fileURLToPath } from "node:url";
import path from "node:path";

const ROOT = path.join(path.dirname(fileURLToPath(import.meta.url)), "..", "..");
const HOOKS = path.join(ROOT, ".githooks");
const JUDGE = path.join(ROOT, ".claude", "hooks", "merge-budget.mjs");
const FILLER = (lines) => "y\n".repeat(lines);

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
function cloneAt(t, commit) {
  if (process.env.GITHUB_ACTIONS && gitIn(ROOT, ["cat-file", "-e", `${commit}^{commit}`]).status !== 0) {
    t.skip(`${commit} is not in the public repository's history`);
    return null;
  }
  const dir = scratch(t);
  const cloned = spawnSync("git", ["clone", "-q", "--shared", "--no-checkout", ROOT, dir], { encoding: "utf8" });
  assert.equal(cloned.status, 0, cloned.stderr);
  for (const args of [["config", "core.hooksPath", HOOKS], ["config", "user.name", "t"],
                      ["config", "user.email", "t@example.com"], ["checkout", "-q", "--detach", commit]]) {
    const done = gitIn(dir, args);
    assert.equal(done.status, 0, `the replay needs this repository's history (git ${args.join(" ")}): ${done.stderr}`);
  }
  return dir;
}

const tree = (dir, commit) => gitIn(dir, ["rev-parse", `${commit}^{tree}`]).stdout.trim();

test("85aaa017 replayed: a merge stopped at its conflicts is refused at the git commit that finishes it", (t) => {
  const dir = cloneAt(t, "3ac69df1");
  if (!dir) return;
  const stopped = gitIn(dir, ["merge", "--no-ff", "31e75b1d", "-m", "Merge: Workbench cut 3c, Settings is a page"]);
  assert.equal(stopped.status, 1, "the merge stops at its conflicts");
  const conflicted = gitIn(dir, ["diff", "--name-only", "--diff-filter=U"]).stdout.split("\n").filter(Boolean);
  assert.equal(gitIn(dir, ["checkout", "85aaa017", "--", ...conflicted]).status, 0, "resolved as it was");

  const refused = gitIn(dir, ["commit", "--no-edit"]);
  assert.notEqual(refused.status, 0);
  assert.match(refused.stderr, /adds 1431 lines, over the budget of 1200.*git merge --abort/s);
  assert.deepEqual(state(dir), { inProgress: true, parents: 1 });

  const made = gitIn(dir, ["commit", "-q", "-m", "Merge: Workbench cut 3c, Settings is a page",
                           "-m", "Over budget: replayed"]);
  assert.equal(made.status, 0, made.stderr);
  assert.deepEqual(state(dir), { inProgress: false, parents: 2 });
  assert.equal(tree(dir, "HEAD"), tree(dir, "85aaa017"));
});

/** Runs a typed command line in `dir` through the platform's shell, as the merges were typed. */
const shell = (dir, line) => spawnSync(line, { cwd: dir, shell: true, encoding: "utf8" });
const PIPE = '2>&1 | node -e "process.stdin.pipe(process.stdout)"';

for (const { merge, first, branch, subject, added } of [
  { merge: "c533ade9", first: "f0db9da0", branch: "221f404e", added: 1249,
    subject: "Merge: On This Day cut 6, Today on the phone (the phone opens on Today)" },
  { merge: "cac143ea", first: "5b083c2b", branch: "2ee37cf8", added: 1266,
    subject: "Merge X5 piece 1: the oracle and ExifTool's session leave tagpup/ for tests/oracle.py" },
]) {
  test(`${merge} replayed: a merge whose output is piped is refused, though the pipe says it went well`, (t) => {
    const dir = cloneAt(t, first);
    if (!dir) return;
    const piped = shell(dir, `git merge --no-ff ${branch} -m "${subject}" ${PIPE}`);
    assert.equal(piped.status, 0, "the pipe's status is its last command's");
    assert.match(piped.stdout, new RegExp(`adds ${added} lines, over the budget of 1200`));
    assert.deepEqual(state(dir), { inProgress: true, parents: 1 });

    assert.equal(gitIn(dir, ["merge", "--abort"]).status, 0);
    shell(dir, `git merge --no-ff ${branch} -m "${subject}" -m "Over budget: replayed" ${PIPE}`);
    assert.deepEqual(state(dir), { inProgress: false, parents: 2 });
    assert.equal(tree(dir, "HEAD"), tree(dir, merge));
  });
}

test("a merge over the budget waits, in progress, for a commit with an Over budget line; at the budget it merges",
     (t) => {
  const { dir, branch, merge } = repository(t, { "old.txt": FILLER(3000) });
  branch("big", { "new.txt": FILLER(1201) });
  branch("at-budget", { "new.txt": FILLER(1200) });
  branch("shrink", { "old.txt": "x\n" });
  assert.equal(merge("at-budget", "Merge: at the budget").refused, false);
  assert.equal(merge("shrink", "Merge: a deletion is never over budget").refused, false);
  assert.equal(merge("big", "Merge: big", "Over budget: a generated table").refused, false);

  const refused = gitIn(dir, ["merge", "--no-ff", "big", "-m", "Merge: big"]);
  assert.match(refused.stderr, /adds 1201 lines.*Over budget: <reason>.*still in progress/s);
  assert.deepEqual(state(dir), { inProgress: true, parents: 1 });
  assert.notEqual(gitIn(dir, ["commit", "--no-edit"]).status, 0, "the merge's own message has no reason either");
  assert.notEqual(gitIn(dir, ["merge", "--continue"]).status, 0);
  assert.equal(gitIn(dir, ["commit", "-q", "-m", "Merge: big", "-m", "Over budget: a generated table"]).status, 0);
  assert.deepEqual(state(dir), { inProgress: false, parents: 2 });

  const plain = gitIn(dir, ["commit", "-q", "--allow-empty", "-m", "Worktree: agent-1"]);
  assert.equal(plain.status, 0, "a commit that makes no merge is not looked at");
  assert.equal(plain.stderr, "");
});

test("a subject that is only a Worktree line is refused, however small the branch", (t) => {
  const { branch, merge } = repository(t, { "README": "x\n" });
  branch("small", { "a.txt": "a\n" });
  assert.match(merge("small", "Worktree: agent-a2681305d6457fbea").stderr, /only a `Worktree:` line/);
  assert.equal(merge("small", "Merge: a thing", "Worktree: agent-a2681305d6457fbea").refused, false);
});

test("a --no-commit merge is judged at its git commit, and a merge in a worktree as in the main checkout", (t) => {
  const { dir, git, branch } = repository(t, { "README": "x\n" });
  branch("cut-a", { "docs/table.txt": FILLER(1500) });
  assert.equal(gitIn(dir, ["merge", "--no-ff", "--no-commit", "cut-a"]).status, 0, "nothing is committed yet");
  const refused = gitIn(dir, ["commit", "-m", "Merge: x"]);
  assert.match(refused.stderr, /adds 1500 lines/);
  assert.deepEqual(state(dir), { inProgress: true, parents: 1 });
  git("merge", "--abort");

  const tree = path.join(scratch(t), "wt");
  git("worktree", "add", "-q", "-b", "trunk-copy", tree, "main");
  assert.equal(path.basename(gitIn(tree, ["rev-parse", "--git-dir"]).stdout.trim()), "wt", "its .git is a file");
  assert.match(gitIn(tree, ["merge", "--no-ff", "cut-a", "-m", "Merge: x"]).stderr, /adds 1500 lines/);
  assert.deepEqual(state(tree), { inProgress: true, parents: 1 });
  assert.deepEqual(state(dir), { inProgress: false, parents: 1 }, "the main checkout's own state is untouched");
  assert.equal(gitIn(tree, ["commit", "-q", "-m", "Merge: x", "-m", "Over budget: a table"]).status, 0);
  assert.deepEqual(state(tree), { inProgress: false, parents: 2 });
});

const PROGRAM = (body) => `${body}\n\ndef main():\n    pass\n\n\nif __name__ == "__main__":\n    main()\n`;
const ONE_OFF = PROGRAM('"""Fix the rows once: a dry run by default, --apply to write."""');

test("a one-time program and the service only it calls, over the budget: refused, an Over budget line or not", (t) => {
  const { branch, merge } = repository(t, { "tagpup/services/clips.py": "def panel():\n    pass\n" });
  branch("convert", {
    "scripts/convert_once.py": PROGRAM("from tagpup.services import convert_old\nfrom tagpup.services import clips"),
    "tagpup/services/convert_old.py": "from tagpup.services import clips\n",
    "tests/test_converted_once.py": "from tagpup.services import convert_old\n",
    "docs/table.txt": FILLER(1500),
  });
  const refused = merge("convert", "Merge: convert once", "Over budget: a one-time script");
  assert.match(refused.stderr, /scripts\/convert_once\.py, tagpup\/services\/convert_old\.py/);
  assert.match(refused.stderr, /No `Over budget:` line/);

  branch("feature", {
    "tagpup/services/row_fill.py": "def fill():\n    pass\n",
    "tagpup/web/routes.py": "from tagpup.services import row_fill\n",
    "scripts/_shared.py": "ROOT = '.'\n",
    "docs/table.txt": FILLER(1500),
  });
  assert.equal(merge("feature", "Merge: fill", "Over budget: a generated table").refused, false,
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
  branch("big", { "docs/table.txt": FILLER(1500) });
  gitIn(dir, ["merge", "--no-ff", "big", "-m", "Merge: big"]);
  assert.equal(state(dir).inProgress, true);
  const broken = spawnSync(process.execPath, [JUDGE, "--commit-msg", "no-such-message-file"],
                           { cwd: dir, encoding: "utf8" });
  assert.equal(broken.status, 0);
  assert.match(broken.stderr, /could not judge this commit and lets it through.*no-such-message-file/);
  git("merge", "--abort");

  const payload = JSON.stringify({ tool_name: "Bash", cwd: dir, tool_input: { command: "git merge --no-ff big" } });
  const old = spawnSync(process.execPath, [JUDGE], { cwd: dir, input: payload, encoding: "utf8" });
  assert.deepEqual([old.status, old.stderr], [0, ""], "a session holding the old PreToolUse entry is not stopped");
});
