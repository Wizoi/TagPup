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
 * worktree is made from HEAD, so an uncommitted plan is absent where it reads). The plan is read at HEAD of the
 * project (CLAUDE_PROJECT_DIR) or of the session's working folder (findings #2927-#2929), for the rule below as well.
 *
 * It also refuses launching either worker whose prompt numbers more than three work items: lines starting `N.` or
 * `N)` at the first column, outside fenced code; nested or indented numbering and bullets are steps of an item, not
 * items (the 2026-12-09 retro, action 1; #4200: workers ran past their commit point on 65 of 109 runs).
 *
 * And it refuses launching either worker from a main session whose last call carried more than LAUNCH_LIMIT tokens of
 * context (DECISIONS 2026-12-18, the retro's action 1; #5058: 17 compactions of main sessions in a week, and a worker
 * briefed from a compacted context; the line moved from 250k to 200k by DECISIONS 2026-12-30, #6305): read
 * from the payload's `transcript_path` by context-budget.mjs's reader (usage only, never message text).
 * A session whose transcript records a compaction is refused the same way, whatever its
 * last call carried (context-budget.mjs's `compacted`). A transcript that is missing or cannot be read allows. A
 * launch from a subagent (the payload carries `agent_id`: an orchestrator) is judged by that subagent's own transcript,
 * not the main session's, and told to checkpoint and stop rather than /clear (#5348). It is held to the same
 * LAUNCH_LIMIT, so an orchestrator's launch line is 200k too.
 *
 * And a worker brief citing a plan is refused unless the plan cites the owner's decision for the unit the brief names
 * (DECISIONS 2026-12-18, the retro's action 2; #5059: the Takeout reader was built as a unit of an approved plan, with
 * no decision choosing it, and removed three days later). The brief names its unit in a line `Unit: <id>`; the plan
 * holds a line `Decision for <id>[, <id>...]: <evidence>` whose evidence carries a date (a DECISIONS row's, or the
 * owner's quoted words with theirs; docs/plans/README.md). It judges only a plan it read at HEAD: an uncommitted
 * decision line does not count, and a plan that cannot be read is left to the rule above. A brief with no `Plan:` line
 * is not looked at by this rule.
 *
 * Every other launch (one domain, no domain, an owner, a reviewer) is let through. Reads the hook payload on stdin;
 * exit 2 with a reason on stderr blocks the call. Anything that goes wrong in the hook itself allows the call: a
 * broken guard must not stop all delegation.
 */
import { spawnSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { compacted as recordsCompaction, lastContext, subagentTranscript } from "./context-budget.mjs";

export const WORKERS = new Set(["tagpup-worker", "tagpup-worker-small"]);
const CHARTER = /tagpup-owner-([a-z]+)/gi;
const TEMPLATE = "docs/plans/README.md";
export const MOST_ITEMS = 3;
/** A session past this context hands over before it delegates (DECISIONS 2026-12-18, 2026-12-30; #6305). */
export const LAUNCH_LIMIT = 200000;
const ITEM = /^\d+[.)](\s|$)/;
const FENCE = /^[ \t]*(```|~~~)/;

/**
 * A labelled line: the one rule for every label a brief, a merge message or a plan holds (`Domain:`, `Plan:`, `Unit:`,
 * `Decision for <units>:`, `Uncuttable for <units>:`). List and quote marks may come before it (`- `, `* `, `> `), the
 * label may be bold (`**Unit:**`, `**Unit**:`), and its value is the rest of the line. `label` is a regex source; a
 * group in it comes before the value's.
 */
const labelled = (label, flags = "") =>
  new RegExp(String.raw`^[ \t]*(?:[-*>][ \t]*)*(?:\*\*|__)?${label}(?:\*\*|__)?:(?:\*\*|__)?[ \t]*(.*?)[ \t]*$`, flags);
const DOMAIN = labelled("Domain", "i");
const PLAN = labelled("Plan");
const PLAN_PATH = /^(?:\.\/)?(docs\/plans\/[A-Za-z0-9_.-]+\.md)$/;
const UNIT = labelled("Unit");
/** A plan's units end at the label's first colon: a unit id holds none (`unitClean`). */
const DECISION = labelled("Decision for ([^:]+?)", "i");
const UNCUTTABLE = labelled("Uncuttable for ([^:]+?)", "i");
const DATE = /\b\d{4}-\d{2}-\d{2}\b/;
/** A decision's or a reason's text runs on over at most this many lines of its paragraph (prose wrapped at 120). */
const RUN_ON = 2;
/** A line that ends the paragraph: blank, a heading, a table row, a list item, or a label (`Status:`, `Decision (x):`). */
const PARAGRAPH_ENDS = /^[ \t]*(?:$|#|\||[-*>] |(?:\*\*|__)?[A-Z][A-Za-z ]*(?:\([^)]*\))?(?:\*\*|__)?:)/;

/** Each line of `text` that `pattern` matches: [the match, its index, the lines]. */
function* matches(text, pattern) {
  const lines = String(text ?? "").split(/\r?\n/);
  for (let i = 0; i < lines.length; i++) {
    const m = lines[i].match(pattern);
    if (m) yield [m, i, lines];
  }
}

/** `text` without its asides: each parenthetical, with those nested in it, becomes a space; an unclosed one runs to the end. */
function withoutAsides(text) {
  let depth = 0;
  let kept = "";
  for (const ch of String(text ?? "")) {
    if (ch === "(") {
      if (depth++ === 0) kept += " ";
    } else if (ch === ")") {
      depth = Math.max(0, depth - 1);
    } else if (depth === 0) {
      kept += ch;
    }
  }
  return kept;
}

/** The parts of a list: split on commas, `and`, `&` and `/`, its asides dropped (`Files and Media (both charters)`). */
const listParts = (value) => withoutAsides(value).split(/,|&|\/|\band\b/i);

/**
 * A unit as written: its asides dropped, cut at its first colon (a unit id holds none, in a brief as in a plan: `Cut 3:
 * the tabs` is `Cut 3`), bold marks and a trailing stop trimmed, spaces collapsed. Compared without case (`unitKey`).
 */
const unitClean = (unit) => withoutAsides(unit).split(":")[0].replace(/^[\s*_]+|[\s*_.,;]+$/g, "").replace(/\s+/g, " ");
const unitKey = (unit) => unitClean(unit).toLowerCase();

/** The owners a brief names: the first word of each part of a `Domain:` value (split on `and`, `&`, `/`, commas), and each charter. */
export function ownersNamed(prompt) {
  const text = String(prompt || "");
  const owners = new Set();
  for (const [m] of matches(text, DOMAIN)) {
    for (const part of listParts(m[1])) {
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

/** The plans a brief cites, as written: every `Plan: docs/plans/<name>.md` line (`./` or not) but the template. */
export function citedPlans(prompt) {
  const plans = [];
  for (const [m] of matches(prompt, PLAN)) {
    const plan = m[1].match(PLAN_PATH)?.[1];
    if (plan && plan.toLowerCase() !== TEMPLATE.toLowerCase()) plans.push(plan);
  }
  return plans;
}

/** The plan unit a brief or a merge message names in its first `Unit: <id>` line holding one, or null. */
export function unitNamed(text) {
  for (const [m] of matches(text, UNIT)) {
    const unit = unitClean(m[1]);
    if (unit) return unit;
  }
  return null;
}

/** The units a plan's lines matching `pattern` mark, each line kept only when its text (run on) `holds`. */
function unitsMarked(planText, pattern, holds) {
  const units = new Set();
  for (const [m, i, lines] of matches(planText, pattern)) {
    let said = m[2];
    for (const next of lines.slice(i + 1, i + 1 + RUN_ON)) {
      if (PARAGRAPH_ENDS.test(next) || DECISION.test(next) || UNCUTTABLE.test(next)) break;
      said += " " + next.trim();
    }
    if (!holds(said)) continue;
    for (const part of listParts(m[1])) if (unitKey(part)) units.add(unitKey(part));
  }
  return units;
}

/** Whether the plan's text cites the owner's decision for `unit`: a `Decision for <units>:` line with a date. */
export function decides(planText, unit) {
  return Boolean(unit) && unitsMarked(planText, DECISION, (said) => DATE.test(said)).has(unitKey(unit));
}

/** Whether the plan's text marks `unit` uncuttable with a reason: an `Uncuttable for <units>: <reason>` line. */
export function uncuttable(planText, unit) {
  return Boolean(unit) && unitsMarked(planText, UNCUTTABLE, (why) => /\w/.test(why)).has(unitKey(unit));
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
 * `context` is the context of the session's last call (null when unknown), `compacted` whether the session has
 * compacted, `readPlan(rel)` a cited plan's text or null when it cannot be read.
 */
export function reasonToBlock(agentType, prompt, exists, { context = null, compacted = false, readPlan = () => null, subagent = false } = {}) {
  if (!WORKERS.has(agentType)) return null;
  const handOver = subagent
    ? "(DECISIONS 2026-12-18, 2026-12-30; #5058, #6305): a worker is not launched from here. " +
      "Checkpoint its state file and stop; the main session relaunches it."
    : "(DECISIONS 2026-12-18, 2026-12-30; #5058, #6305): a worker is not launched from here. " +
      "Write the handoff memory; the owner clears (/clear), and the next session launches the worker.";
  if (typeof context === "number" && context > LAUNCH_LIMIT) {
    return `This session's last call carried ${Math.round(context / 1000)}k tokens of context, over ` +
      `${LAUNCH_LIMIT / 1000}k ${handOver}`;
  }
  if (compacted === true) return `This session has compacted its context ${handOver}`;
  const items = workItems(prompt);
  if (items > MOST_ITEMS) {
    return `This brief has ${items} numbered work items; a brief is at most three numbered items, cut the rest into ` +
      "another brief (DECISIONS 2026-12-09; #4200: a worker given more runs past its commit point). Launch this one " +
      "with the first three and say in it what remains.";
  }
  const plans = citedPlans(prompt);
  if (crossesDomains(prompt) && !plans.some((p) => exists(p))) {
    const named = plans.length ? ` (${plans.join(", ")} is not there, or not committed)` : "";
    return `This brief names two domains, and cites no plan that is committed${named} (DECISIONS 2026-11-13; ` +
      "#2925). Write the plan first, by docs/plans/README.md: the mechanisms, the one place each lives and its owner, " +
      "the steady-state writer, what is a one-off and which service it calls. Then put a line " +
      "`Plan: docs/plans/<name>.md` in the brief of every worker for the feature.";
  }
  return undecided(prompt, plans, readPlan);
}

/** The reason to refuse a brief whose cited plans, of those read, cite no owner's decision for its unit, or null. */
function undecided(prompt, plans, readPlan) {
  const read = plans.map((rel) => [rel, readPlan(rel)]).filter(([, text]) => typeof text === "string");
  if (!read.length) return null;
  const unit = unitNamed(prompt);
  if (read.some(([, text]) => decides(text, unit))) return null;
  const names = read.map(([rel]) => rel).join(", ");
  const record = "Ask the owner; record the decision (a DECISIONS row's date, or the owner's words quoted with their " +
    `date) in the plan as a line \`Decision for ${unit ?? "<unit>"}: <the evidence>\`, commit it, then launch ` +
    "(DECISIONS 2026-12-18; #5059: the Takeout reader was built with no decision choosing it, then removed).";
  if (!unit) {
    return `This brief cites ${names} and names no unit of it: put a line \`Unit: <id>\` in the brief (an id holds no ` +
      `colon). ${record}`;
  }
  return `${names} cites no owner's decision for the unit \`${unit}\` this brief names. ${record}`;
}

/**
 * The session's state in the transcript at `file`: `context`, its last call's (null when it cannot be read), and
 * `compacted`, whether it records a compaction (false when it cannot be read).
 */
export function sessionState(file, sidechain = false) {
  const state = { context: null, compacted: false };
  if (typeof file !== "string" || !file) return state;
  try {
    state.context = lastContext(file, sidechain);
  } catch {
    // unread: says nothing
  }
  try {
    state.compacted = recordsCompaction(file);
  } catch {
    // unread: says nothing
  }
  return state;
}

/** `rel`'s text at HEAD of the repository at `root`; null when HEAD holds no such file, undefined when git cannot run. */
export function showAtHead(root, rel) {
  const r = spawnSync("git", ["show", "HEAD:" + rel], { cwd: root, encoding: "utf8" });
  return r.error ? undefined : r.status === 0 ? r.stdout : null;
}

/**
 * The cited plans as committed, at HEAD of the first of `roots` holding them: `exists(rel)` whether one is (a git that
 * cannot run says yes: a broken guard allows), and `read(rel)` its text, null when it was not read. Each plan is
 * shown once.
 */
export function plansAtHead(roots, show = showAtHead) {
  const seen = new Map();
  const at = (rel) => {
    if (!seen.has(rel)) {
      let text = null;
      for (const root of roots.filter(Boolean)) {
        const shown = show(root, rel);
        if (typeof shown === "string") { text = shown; break; }
        if (shown === undefined) text = undefined;
      }
      seen.set(rel, text);
    }
    return seen.get(rel);
  };
  return { exists: (rel) => at(rel) !== null, read: (rel) => (typeof at(rel) === "string" ? at(rel) : null) };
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
    const plans = plansAtHead([process.env.CLAUDE_PROJECT_DIR, payload.cwd]);
    const subagent = Boolean(payload.agent_id);
    const file = subagent ? subagentTranscript(payload.transcript_path, payload.agent_id) : payload.transcript_path;
    const { context, compacted } = sessionState(file, subagent);
    const reason = reasonToBlock(input.subagent_type, input.prompt, plans.exists,
                                 { context, compacted, readPlan: plans.read, subagent });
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
