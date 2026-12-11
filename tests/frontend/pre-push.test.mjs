/**
 * git's pre-push hook (.githooks/pre-push): a push runs the program TAGPUP_PRE_PUSH names, or with the variable
 * unset the one the checkout's git config `tagpup.prePush` names, which refuses it by exiting non-zero; with the
 * variable set empty the push goes. The scenario: the owner pushes the public repository and a private
 * check, kept outside it, finds a real name in what is pushed.
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { fileURLToPath } from "node:url";
import path from "node:path";

const ROOT = path.join(path.dirname(fileURLToPath(import.meta.url)), "..", "..");
const HOOKS = path.join(ROOT, ".githooks");

test("a push runs the private check TAGPUP_PRE_PUSH names, which refuses it; with none named it goes", () => {
  const home = mkdtempSync(path.join(tmpdir(), "pre-push-"));
  const remote = path.join(home, "remote.git");
  const clone = path.join(home, "clone");
  const git = (cwd, env, ...args) => spawnSync("git", ["-c", "user.name=t", "-c", "user.email=t@example.com", ...args],
                                               { cwd, encoding: "utf8", env: { ...process.env, ...env } });
  git(home, {}, "init", "-q", "--bare", remote);
  git(home, {}, "init", "-q", clone);
  git(clone, {}, "config", "core.hooksPath", HOOKS);
  writeFileSync(path.join(clone, "a.txt"), "a\n");
  git(clone, {}, "add", "a.txt");
  git(clone, {}, "commit", "-q", "-m", "one");
  const check = path.join(home, "check.sh");
  writeFileSync(check, "#!/bin/sh\nread refs\necho \"refused $1: $refs\" >&2\nexit 1\n", { mode: 0o755 });

  const refused = git(clone, { TAGPUP_PRE_PUSH: check }, "push", "-q", remote, "HEAD:refs/heads/main");
  assert.notEqual(refused.status, 0);
  assert.match(refused.stderr, /refused .*remote\.git: HEAD \w+ refs\/heads\/main/);
  assert.notEqual(git(remote, {}, "rev-parse", "--verify", "-q", "refs/heads/main").status, 0, "nothing was pushed");

  // A shell started before the variable was set does not have it: the checkout's own config names the check.
  git(clone, {}, "config", "tagpup.prePush", check);
  const unset = { ...process.env };
  delete unset.TAGPUP_PRE_PUSH;
  const byConfig = spawnSync("git", ["push", "-q", remote, "HEAD:refs/heads/main"], { cwd: clone, encoding: "utf8", env: unset });
  assert.notEqual(byConfig.status, 0, "the check the config names ran");
  assert.match(byConfig.stderr, /refused /);

  const env = { TAGPUP_PRE_PUSH: "" };
  assert.equal(git(clone, env, "push", "-q", remote, "HEAD:refs/heads/main").status, 0);
  assert.equal(git(remote, {}, "rev-parse", "--verify", "-q", "refs/heads/main").status, 0);
});
