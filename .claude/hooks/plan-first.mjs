#!/usr/bin/env node
/**
 * PreToolUse hook (Agent): refuse a worker launch for a feature across two domains that cites no plan
 * (DECISIONS 2026-11-13, the retro amended: "the root is the plan and the owner, not the merge"; finding #2925).
 *
 * Convert (2026-11-12) was started as two worker halves the same morning, one building a script and one a service
 * for the same mechanism; the merge-budget guard caught it only at the merge. A feature that touches two domains now
 * has a short plan first (docs/plans/README.md says what it holds), and each worker launched for it cites the plan.
 *
 * Refuses launching a `tagpup-worker` or `tagpup-worker-small` whose prompt names two or more distinct owners (each
 * `Domain:` line's value split on `and`, `&`, `/` and commas, plus each charter `tagpup-owner-<name>` named; the integration
 * owner counts like any other, so a brief for its own shell alone passes), unless the prompt has a line
 * `Plan: docs/plans/<name>.md` naming a plan that is committed (the template README.md is not a plan; a worker's
 * worktree is made from HEAD, so an uncommitted plan is absent where it reads). The plan is looked for under the
 * project (CLAUDE_PROJECT_DIR) and under the session's working folder (findings #2927-#2929).
 *
 * It also refuses launching either worker whose prompt numbers more than three work items: lines starting `N.` or
 * `N)` at the first column, outside fenced code; nested or indented numbering and bullets are steps of an item, not
 * items (the 2026-12-09 retro, action 1; #4200: workers ran past their commit point on 65 of 109 runs).
 *
 * And it refuses launching either worker from a main session whose last call carried more than LAUNCH_LIMIT tokens of
 * context (DECISIONS 2026-12-18, the retro's action 1; #5058: 17 compactions of main sessions in a week, and a worker
 * briefed from a compacted context): read from the payload's `transcript_path` by context-budget.mjs's reader (usage
 * only, never message text). A transcript that is missing or cannot be read says nothing and allows.
 *
 * Every other launch (one domain, no domain, an owner, a reviewer) is let through. Reads the hook payload on stdin;
 * exit 2 with a reason on stderr blocks the call. Anything that goes wrong in the hook itself allows the call: a
 * broken guard must not stop all delegation.
 */
import { spawnSync } from "node:child_process";
import { existsSync, readFileSync } from "node:fs";
import path from "node:path";
import { lastContext } from "./context-budget.mjs";

export const WORKERS = new Set(["tagpup-worker", "tagpup-worker-small"]);
const DOMAIN_VALUE = /^[ \t>*-]*Domain:(.*)$/gim;
const CHARTER = /tagpup-owner-([a-z]+)/gi;
const PLAN_LINE = /^[ \t]*Plan:[ \t]*(docs\/plans\/[A-Za-z0-9_.-]+\.md)[ \t]*$/gm;
const TEMPLATE = "docs/plans/README.md";
export const MOST_ITEMS = 3;
/** A main session past this context hands over before it delegates (DECISIONS 2026-12-18). */
export const LAUNCH_LIMIT = 250000;
const ITEM = /^\d+[.)](\s|$)/;
const FENCE = /^[ \t]*(```|~~~)/;

/** The owners a brief names: the first word of each part of a `Domain:` value (split on `and`, `&`, `/`, commas), and each charter. */
export function ownersNamed(prompt) {
  const text = prompt || "";
  const owners = new Set();
  for (const m of text.matchAll(DOMAIN_VALUE)) {
    const value = m[1].replace(/\([^)]*\)/g, " ");
    for (const part of value.split(/,|&|\/|\band\b/i)) {
      const word = part.trim().match(/^[A-Za-z]+/);
      if (word) owners.add(word[0].toLowerCase());
    }
  }
  for (const m of text.matchAll(CHARTER)) owners.add(m[1].toLowerCase());
  return owners;
}

/** Whether a brief is for a feature across two domains: two distinct owners named. */
export function crossesDomains(prompt) {
  return ownersNamed(prompt).size >= 2;
}

/** The plans a brief cites, as written: every `Plan: docs/plans/<name>.md` line but the template. */
export function citedPlans(prompt) {
  return [...(prompt || "").matchAll(PLAN_LINE)].map((m) => m[1]).filter((p) => p.toLowerCase() !== TEMPLATE.toLowerCase());
}

/** The work items a brief numbers: its top-level lines `N.` or `N)`, outside fenced code. */
export function workItems(prompt) {
  let fenced = false;
  let items = 0;
  for (const line of String(prompt ?? "").split(/\r?\n/)) {
    if (FENCE.test(line)) fenced = !fenced;
    else if (!fenced && ITEM.test(line)) items++;
  }
  return items;
}

/**
 * The reason to refuse launching `agentType` with `prompt`, or null; `exists(rel)` says whether a cited plan is there,
 * `context` is the context of the session's last call (null when unknown).
 */
export function reasonToBlock(agentType, prompt, exists, { context = null } = {}) {
  if (!WORKERS.has(agentType)) return null;
  if (typeof context === "number" && context > LAUNCH_LIMIT) {
    return `This session's last call carried ${Math.round(context / 1000)}k tokens of context, over ` +
      `${LAUNCH_LIMIT / 1000}k (DECISIONS 2026-12-18; #5058): a worker is not launched from here. Write the handoff ` +
      "memory; the owner clears (/clear), and the next session launches the worker.";
  }
  const items = workItems(prompt);
  if (items > MOST_ITEMS) {
    return `This brief has ${items} numbered work items; a brief is at most three numbered items, cut the rest into ` +
      "another brief (DECISIONS 2026-12-09; #4200: a worker given more runs past its commit point). Launch this one " +
      "with the first three and say in it what remains.";
  }
  if (!crossesDomains(prompt)) return null;
  const plans = citedPlans(prompt);
  if (plans.some((p) => exists(p))) return null;
  const named = plans.length ? ` (${plans.join(", ")} is not there, or not committed)` : "";
  return `This brief names two domains, and cites no plan that is committed${named} (DECISIONS 2026-11-13; ` +
    "#2925). Write the plan first, by docs/plans/README.md: the mechanisms, the one place each lives and its owner, the " +
    "steady-state writer, what is a one-off and which service it calls. Then put a line `Plan: docs/plans/<name>.md` " +
    "in the brief of every worker for the feature.";
}

/** Whether HEAD in `root` holds `rel`; a git that cannot run says yes (a broken guard allows). */
export function tracked(root, rel) {
  const r = spawnSync("git", ["cat-file", "-e", "HEAD:" + rel], { cwd: root, encoding: "utf8" });
  return r.error ? true : r.status === 0;
}

/** The context of the session's last call in the transcript at `file`, or null when it cannot be read. */
export function sessionContext(file) {
  if (typeof file !== "string" || !file) return null;
  try {
    return lastContext(file);
  } catch {
    return null;
  }
}

/** A check that a plan (a path relative to the project) is a committed file under one of `roots`. */
export function existsUnder(roots, isTracked = tracked) {
  return (rel) => roots.filter(Boolean).some((root) => existsSync(path.join(root, ...rel.split("/"))) && isTracked(root, rel));
}

function main() {
  let payload;
  try {
    payload = JSON.parse(readFileSync(0, "utf8") || "{}");
  } catch {
    process.exit(0);
  }
  try {
    const input = payload?.tool_input || {};
    const exists = existsUnder([process.env.CLAUDE_PROJECT_DIR, payload.cwd]);
    const context = sessionContext(payload.transcript_path);
    const reason = reasonToBlock(input.subagent_type, input.prompt, exists, { context });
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
