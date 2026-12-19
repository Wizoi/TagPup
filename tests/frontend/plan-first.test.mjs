/**
 * The PreToolUse hook that refuses a worker launch for a feature across two domains citing no plan (finding #2925,
 * DECISIONS 2026-11-13). The scenario is the one the retro found: Convert briefed as two worker halves the same
 * morning, a Files half and a Media half, with no plan naming the one place of each mechanism. And a brief of more than
 * three numbered work items (#4200): the 2026-12-09 retro found workers run past their commit point on 65 of 109 runs.
 * And a worker launched from a main session past 250k of context, or one that has compacted (#5058): the 2026-12-18
 * retro counted 17 compactions of main sessions in a week. And a brief for a plan unit the owner never chose (#5059): the Google Takeout reader, built
 * as a unit of the approved event gathering plan on 2026-12-15 with no decision choosing it, removed 2026-12-18.
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { existsSync, mkdirSync, mkdtempSync, readFileSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { fileURLToPath } from "node:url";
import path from "node:path";
import { LAUNCH_LIMIT, WORKERS, citedPlans, crossesDomains, decides, plansAtHead, reasonToBlock, sessionState,
  uncuttable, unitNamed, workItems } from "../../.claude/hooks/plan-first.mjs";

const ROOT = path.join(path.dirname(fileURLToPath(import.meta.url)), "..", "..");
const HOOK = path.join(ROOT, ".claude", "hooks", "plan-first.mjs");

const HALF = "Domain: Files (load .claude/agents/tagpup-owner-files.md).\nDomain: Media.\nBuild the convert service.";
const ONE = "Domain: People (load .claude/agents/tagpup-owner-people.md).\nFix the face count on the Name page.";

test("a brief across two domains, or naming the integration owner, crosses; one domain or none does not", () => {
  assert.equal(crossesDomains(HALF), true);
  assert.equal(crossesDomains("Domain: Integration (its charter).\nDomain: Files.\nA hook and a route."), true);
  assert.equal(crossesDomains("Read .claude/agents/tagpup-owner-integration.md first.\nDomain: Media."), true);
  assert.equal(crossesDomains("Domain: Integration shell (one hook).\nA hook."), false);
  assert.equal(crossesDomains("Read .claude/agents/tagpup-owner-integration.md first."), false);
  assert.equal(crossesDomains("Domain: Files and Media."), true);
  assert.equal(crossesDomains("Domain: Files, Media (load the charters)."), true);
  assert.equal(crossesDomains("Domain: Files / Media."), true);
  assert.equal(crossesDomains("Domain: Files & Media."), true);
  assert.equal(crossesDomains("Domain: Files/Media."), true);
  assert.equal(crossesDomains("Domain: Files & Files."), false);
  assert.equal(crossesDomains("Domain: Files.\nDomain: Files (again)."), false);
  assert.equal(crossesDomains(ONE), false);
  assert.equal(crossesDomains("Rename a test file."), false);
  assert.equal(crossesDomains("Domain: Data.\nThe brief says two `Domain:` lines need a plan."), false);
});

test("the plans a brief cites: one per Plan line, the template is not a plan", () => {
  assert.deepEqual(citedPlans("Plan: docs/plans/convert.md\nPlan: docs/plans/clip-saves.md"),
                   ["docs/plans/convert.md", "docs/plans/clip-saves.md"]);
  assert.deepEqual(citedPlans("- Plan: docs/plans/a.md\r\n* **Plan:** ./docs/plans/b.md\n> **Plan**: docs/plans/c.md  "),
                   ["docs/plans/a.md", "docs/plans/b.md", "docs/plans/c.md"], "list marks, bold, ./, CRLF");
  assert.deepEqual(citedPlans("Plan: docs/plans/README.md"), []);
  assert.deepEqual(citedPlans("See the plan: docs/plans/convert.md, and Plan: docs/plans/../x.md"), []);
});

test("a worker half with no plan is refused; with a plan that is there it starts; a missing plan is named", () => {
  const there = (rel) => rel === "docs/plans/convert.md";
  assert.match(reasonToBlock("tagpup-worker", HALF, there), /cites no plan/);
  assert.match(reasonToBlock("tagpup-worker-small", HALF, there), /Plan: docs\/plans\/<name>\.md/);
  assert.equal(reasonToBlock("tagpup-worker", HALF + "\nPlan: docs/plans/convert.md", there), null);
  assert.match(reasonToBlock("tagpup-worker", HALF + "\nPlan: docs/plans/convrt.md", there), /convrt\.md is not there/);
  assert.match(reasonToBlock("tagpup-worker", HALF + "\nPlan: docs/plans/README.md", () => true), /cites no plan/);
});

test("one domain, an owner, a reviewer or another agent are let through", () => {
  const none = () => false;
  assert.equal(reasonToBlock("tagpup-worker", ONE, none), null);
  assert.equal(reasonToBlock("tagpup-owner-files", HALF, none), null);
  assert.equal(reasonToBlock("tagpup-reviewer", HALF, none), null);
  assert.equal(reasonToBlock(undefined, HALF, none), null);
});

/** A brief of `n` numbered work items, each with what a real brief holds under it. */
const itemized = (n) => "Worktree: C:/x/wt (branch b). Domain: Integration (the hooks).\n\n" +
  Array.from({ length: n }, (_, i) => `${i + 1}. Item ${i + 1}: change the hook.\n   1. a nested step\n` +
    "   - a bullet\n   2) another nested step").join("\n") +
  "\n\nHow it fails: a hook that throws must not block every call.";

test("a worker brief of more than three numbered work items is refused, whoever it is for", () => {
  const none = () => false;
  assert.equal(reasonToBlock("tagpup-worker", itemized(3), none), null);
  const refused = reasonToBlock("tagpup-worker", itemized(4), none);
  assert.match(refused, /4 numbered work items/);
  assert.match(refused, /at most three numbered items, cut the rest into another brief/);
  assert.match(reasonToBlock("tagpup-worker-small", itemized(5), none), /5 numbered work items/);
  assert.equal(reasonToBlock("tagpup-reviewer", itemized(7), none), null);
  assert.equal(reasonToBlock("tagpup-owner-integration", itemized(7), none), null);
});

test("work items are top-level numbered lines outside fenced code; nested numbers, bullets and numbers in prose are not", () => {
  assert.equal(workItems(itemized(3)), 3);
  assert.equal(workItems("1) one\n2) two\n3. three\n4. four"), 4);
  assert.equal(workItems("- 1. a bullet\n * 2. another\n  3. indented\n\t4. tabbed"), 0);
  assert.equal(workItems("1. one\n```\n2. in a fence\n3. still\n4. still\n```\n~~~\n5. tilde fence\n~~~\n2. two"), 2);
  assert.equal(workItems("2026-12-09: a date\n3.5 seconds a run\n1.2.3 a version\n12 photos"), 0);
  assert.equal(workItems(""), 0);
  assert.equal(workItems(undefined), 0);
});

test("as a hook: refused with exit 2 until the plan is written, and a broken payload allows", () => {
  const project = mkdtempSync(path.join(tmpdir(), "plan-first-"));
  const git = (...args) => spawnSync("git", ["-c", "user.name=t", "-c", "user.email=t@example.com", ...args],
                                     { cwd: project, encoding: "utf8" });
  git("init", "-q");
  const env = { ...process.env };
  delete env.CLAUDE_PROJECT_DIR;
  const run = (toolInput, input) => spawnSync(process.execPath, [HOOK], {
    input: input ?? JSON.stringify({ tool_name: "Agent", cwd: project, tool_input: toolInput }), encoding: "utf8", env,
  });
  const launch = { subagent_type: "tagpup-worker", description: "Convert, the Files half",
                   prompt: HALF + "\nPlan: docs/plans/convert.md" };
  const refused = run(launch);
  assert.equal(refused.status, 2);
  assert.match(refused.stderr, /docs\/plans\/convert\.md is not there/);

  mkdirSync(path.join(project, "docs", "plans"), { recursive: true });
  writeFileSync(path.join(project, "docs", "plans", "convert.md"), "# Convert\n");
  const uncommitted = run(launch);
  assert.equal(uncommitted.status, 2);
  assert.match(uncommitted.stderr, /not committed/);
  git("add", "docs/plans/convert.md");
  git("commit", "-q", "-m", "plan");
  const undecided = run(launch);
  assert.equal(undecided.status, 2, "a plan read that cites no decision for the brief's unit");
  assert.match(undecided.stderr, /names no unit of it/);
  writeFileSync(path.join(project, "docs", "plans", "convert.md"),
                "# Convert\nDecision for C1: DECISIONS 2026-11-12, the owner chose one convert service\n");
  const notCommitted = run({ ...launch, prompt: launch.prompt + "\nUnit: C1" });
  assert.equal(notCommitted.status, 2, "a decision line on disk only is not the plan the worker reads");
  assert.match(notCommitted.stderr, /no owner's decision for the unit `C1`.*commit it/s);
  git("commit", "-q", "-am", "the owner's decision");
  assert.equal(run({ ...launch, prompt: launch.prompt + "\nUnit: C1" }).status, 0);
  assert.equal(run({ ...launch, prompt: launch.prompt + "\nUnit: C2" }).status, 2);
  launch.prompt += "\nUnit: C1";
  assert.equal(run({ ...launch, prompt: HALF }).status, 2);
  assert.equal(run({ subagent_type: "tagpup-worker", prompt: ONE }).status, 0);
  const tooMany = run({ subagent_type: "tagpup-worker", prompt: itemized(4) });
  assert.equal(tooMany.status, 2);
  assert.match(tooMany.stderr, /cut the rest into another brief/);
  assert.equal(run({ subagent_type: "tagpup-worker", prompt: itemized(3) }).status, 0);
  assert.equal(run({ subagent_type: "tagpup-worker", prompt: 42 }).status, 0);
  assert.equal(run(null).status, 0);
  assert.equal(run(undefined, "not json").status, 0);
});

/** The event gathering plan's shape: the plan approved as a whole, and a decision line per unit chosen. */
const GATHER_PLAN = [
  "# Event gathering",
  "Status: approved by the owner 2026-12-15 (design walkthrough).",
  "Decision for F1, F2 (the gather file, holding): DECISIONS 2026-12-15",
  "- Decision for cut 3: owner, 2026-12-16: \"yes, the phone queue too\"",
  "Decision for G9: the owner liked it",
  "Decision (owner, 2026-11-16): Refresh syncs the folder.",
  "Uncuttable for F2: the hold and its release are one transaction",
  "Uncuttable for F3:",
  "| T1 | Takeout reader (JSON pairing, Exif wins) | Files | ~400 | F1 | 2 |",
].join("\n");

/** The ways a plan's author writes the line: lists, bold, nested asides, a date wrapped onto the next lines. */
const WRITTEN_PLAN = [
  "Decision for F4 and F5, F6 & F7, F8/F9: DECISIONS 2026-12-15",
  "* **Decision for F10 (the queue (phone)):** owner, 2026-12-16: \"yes\"",
  "**Decision for F11**: DECISIONS 2026-12-17",
  "Decision for W1, W2: the owner chose both in the walkthrough, when the questions were",
  "answered (DECISIONS 2026-12-15).",
  "Decision for W3: the owner chose it in the walkthrough, which ran long,",
  "and the notes say so in more than one place,",
  "and the date of that walkthrough is",
  "2026-12-15.",
  "Decision for W6: the owner liked it",
  "Decision for W7: DECISIONS 2026-12-15",
  "Decision for W4: the owner liked it",
  "Status: approved 2026-12-15",
  "Uncuttable for W5:",
  "  one migration and its readers, in one transaction",
].join("\r\n");

test("a plan cites the owner's decision for a unit in a dated Decision line; the brief names its unit", () => {
  assert.equal(unitNamed("Worktree: x\nUnit: F2\nUnit: F3"), "F2");
  assert.equal(unitNamed("Unit:  Cut 3 (the phone queue)."), "Cut 3");
  assert.equal(unitNamed("A unit: F2, in prose\nUnit:"), null);
  assert.equal(unitNamed(undefined), null);
  assert.equal(unitNamed("- **Unit:** F2"), "F2");
  assert.equal(unitNamed("> **Unit**: Cut 3: the tabs"), "Cut 3", "a unit id ends at its colon, as in the plan");
  assert.equal(unitNamed("Unit: F10 (the queue (phone)) first"), "F10 first", "nested asides dropped whole");
  for (const unit of ["F1", "f2", "Cut 3", "cut  3"]) assert.equal(decides(GATHER_PLAN, unit), true, unit);
  for (const unit of ["T1", "G9", "owner", "F3", "", null]) assert.equal(decides(GATHER_PLAN, unit), false, unit);
  for (const unit of ["F4", "F5", "F6", "F7", "F8", "F9", "F10", "F11", "W1", "W2", "W7"]) {
    assert.equal(decides(WRITTEN_PLAN, unit), true, unit);
  }
  for (const unit of ["W3", "W4", "W6", "phone", "the queue"]) assert.equal(decides(WRITTEN_PLAN, unit), false, unit);
  assert.equal(uncuttable(WRITTEN_PLAN, "W5"), true, "a reason wrapped to the next line");
  assert.equal(uncuttable(GATHER_PLAN, "F2"), true);
  assert.equal(uncuttable(GATHER_PLAN, "F3"), false, "an uncuttable line with no reason");
  assert.equal(uncuttable(GATHER_PLAN, "F1"), false);
});

test("a worker for a unit the plan cites no owner's decision for is refused: the Takeout reader again", () => {
  const read = (rel) => (rel === "docs/plans/event-gathering.md" ? GATHER_PLAN : null);
  const there = () => true;
  const brief = (unit) => `${ONE}\nPlan: docs/plans/event-gathering.md\n${unit === undefined ? "" : `Unit: ${unit}`}`;
  const takeout = reasonToBlock("tagpup-worker", brief("T1"), there, { readPlan: read });
  assert.match(takeout, /event-gathering\.md cites no owner's decision for the unit `T1`/);
  assert.match(takeout, /`Decision for T1: <the evidence>`/);
  assert.match(reasonToBlock("tagpup-worker-small", brief("G9"), there, { readPlan: read }), /`G9`/, "no date");
  assert.match(reasonToBlock("tagpup-worker", brief(), there, { readPlan: read }), /names no unit of it/);
  assert.equal(reasonToBlock("tagpup-worker", brief("F2"), there, { readPlan: read }), null);
  assert.equal(reasonToBlock("tagpup-worker", brief("cut 3"), there, { readPlan: read }), null);
  assert.equal(reasonToBlock("tagpup-reviewer", brief("T1"), there, { readPlan: read }), null);

  const unread = () => null;
  assert.equal(reasonToBlock("tagpup-worker", brief("T1"), there, { readPlan: unread }), null, "judged only on a plan read");
  assert.equal(reasonToBlock("tagpup-worker", ONE + "\nUnit: T1", there, { readPlan: read }), null, "no Plan line");
  const two = `${brief("F1")}\nPlan: docs/plans/other.md`;
  assert.equal(reasonToBlock("tagpup-worker", two, there, { readPlan: (rel) => read(rel) ?? "# Other\n" }), null,
               "one cited plan deciding the unit is enough");
  assert.match(reasonToBlock("tagpup-worker", HALF + "\nPlan: docs/plans/event-gathering.md\nUnit: F1", () => false,
                             { readPlan: read }), /cites no plan that is committed/);
});

/** One assistant call of `tokens` context, as Claude Code writes it. */
const call = (tokens, sidechain = false, text = "x") => JSON.stringify({
  type: "assistant", isSidechain: sidechain, message: { role: "assistant", content: [{ type: "text", text }],
    usage: { input_tokens: 10, cache_read_input_tokens: tokens - 110, cache_creation_input_tokens: 100, output_tokens: 5 } },
});
/** A compaction as Claude Code records it (the keys of a real boundary record and summary, 2026-12-18; no text). */
const BOUNDARY = JSON.stringify({ parentUuid: null, logicalParentUuid: "u1", isSidechain: false, type: "system",
                                  subtype: "compact_boundary", content: "Conversation compacted", level: "info",
                                  compactMetadata: { trigger: "auto", preTokens: 310000 }, uuid: "u2" });
const SUMMARY = JSON.stringify({ parentUuid: "u2", isSidechain: false, type: "user", isCompactSummary: true,
                                 message: { role: "user", content: "This session is being continued" }, uuid: "u3" });

/** A main session's transcript whose last call carried `context` tokens, after an earlier small one and a worker's. */
function transcript(dir, context, before = []) {
  const file = path.join(dir, `session-${context}-${before.length}.jsonl`);
  writeFileSync(file, [...before, call(1000), JSON.stringify({ type: "user", message: { content: "go" } }), call(context),
                       call(400000, true)].join("\n") + "\n");
  return file;
}

test("a main session past 250k of context launches no worker: it writes its handoff and the owner clears", () => {
  const none = () => false;
  const refused = reasonToBlock("tagpup-worker", ONE, none, { context: LAUNCH_LIMIT + 1 });
  assert.match(refused, /250k tokens of context, over 250k/);
  assert.match(refused, /Write the handoff memory; the owner clears/);
  assert.match(reasonToBlock("tagpup-worker-small", ONE, none, { context: 400000 }), /400k tokens/);
  assert.equal(reasonToBlock("tagpup-worker", ONE, none, { context: LAUNCH_LIMIT }), null);
  assert.equal(reasonToBlock("tagpup-worker", ONE, none, { context: null }), null);
  assert.equal(reasonToBlock("tagpup-reviewer", ONE, none, { context: 400000 }), null, "a reviewer is not a worker");
  assert.equal(reasonToBlock("tagpup-owner-files", ONE, none, { context: 400000 }), null);

  const dir = mkdtempSync(path.join(tmpdir(), "plan-first-context-"));
  assert.deepEqual(sessionState(transcript(dir, 260000)), { context: 260000, compacted: false },
                   "the main session's last call, not the worker's");
  assert.deepEqual(sessionState(path.join(dir, "gone.jsonl")), { context: null, compacted: false });
  assert.deepEqual(sessionState(undefined), { context: null, compacted: false });
});

test("a session that has compacted launches no worker, however small its context since", () => {
  const none = () => false;
  const refused = reasonToBlock("tagpup-worker", ONE, none, { context: 40000, compacted: true });
  assert.match(refused, /has compacted its context.*Write the handoff memory; the owner clears/s);
  assert.equal(reasonToBlock("tagpup-reviewer", ONE, none, { compacted: true }), null);

  const dir = mkdtempSync(path.join(tmpdir(), "plan-first-compacted-"));
  assert.deepEqual(sessionState(transcript(dir, 40000, [BOUNDARY, SUMMARY])), { context: 40000, compacted: true });
  assert.equal(sessionState(transcript(dir, 40000, [BOUNDARY])).compacted, true, "the boundary alone");
  assert.equal(sessionState(transcript(dir, 40000, [SUMMARY])).compacted, true, "the summary alone");
  const early = [BOUNDARY, ...Array.from({ length: 3000 }, () => call(5000, false, "y".repeat(4000)))];
  assert.equal(sessionState(transcript(dir, 40000, early)).compacted, true, "a compaction 12 MB before the end");
  const quoted = call(3000, false, `the record ${BOUNDARY} and ${SUMMARY}, quoted in a message`);
  assert.equal(sessionState(transcript(dir, 40000, [quoted])).compacted, false, "a message quoting the records");
});

test("as a hook: refused with exit 2 from a session past 250k; a transcript that cannot be read allows", () => {
  const dir = mkdtempSync(path.join(tmpdir(), "plan-first-context-"));
  const env = { ...process.env };
  delete env.CLAUDE_PROJECT_DIR;
  const run = (transcriptPath) => spawnSync(process.execPath, [HOOK], {
    input: JSON.stringify({ tool_name: "Agent", cwd: dir, transcript_path: transcriptPath,
                            tool_input: { subagent_type: "tagpup-worker", prompt: ONE } }), encoding: "utf8", env,
  });
  const refused = run(transcript(dir, 312000));
  assert.equal(refused.status, 2);
  assert.match(refused.stderr, /312k tokens of context, over 250k.*the owner clears/s);
  assert.equal(run(transcript(dir, 249000)).status, 0);
  const afterCompaction = run(transcript(dir, 30000, [BOUNDARY, SUMMARY]));
  assert.equal(afterCompaction.status, 2);
  assert.match(afterCompaction.stderr, /has compacted its context.*the owner clears/s);
  assert.equal(run(path.join(dir, "gone.jsonl")).status, 0);
  writeFileSync(path.join(dir, "broken.jsonl"), "{not json\n\u0000\n");
  assert.equal(run(path.join(dir, "broken.jsonl")).status, 0);
  assert.equal(run(42).status, 0);
});

test("a launch from a subagent is judged by its own transcript, not the main session's (#5348)", () => {
  const dir = mkdtempSync(path.join(tmpdir(), "plan-first-subagent-"));
  const env = { ...process.env };
  delete env.CLAUDE_PROJECT_DIR;
  const main = transcript(dir, 312000);                       // the main session is past the limit
  const subs = path.join(dir, path.basename(main, ".jsonl"), "subagents");
  mkdirSync(subs, { recursive: true });
  const own = (id, context, before = []) => writeFileSync(path.join(subs, `agent-${id}.jsonl`),
    [...before, call(1000, true), call(context, true)].join("\n") + "\n");
  const run = (agentId) => spawnSync(process.execPath, [HOOK], {
    input: JSON.stringify({ tool_name: "Agent", cwd: dir, transcript_path: main, agent_id: agentId,
                            tool_input: { subagent_type: "tagpup-worker", prompt: ONE } }), encoding: "utf8", env,
  });
  own("small1", 90000);
  assert.equal(run("small1").status, 0, "an orchestrator with a small context launches");
  own("big1", 300000);
  const refused = run("big1");
  assert.equal(refused.status, 2);
  assert.match(refused.stderr, /300k tokens of context, over 250k.*Checkpoint its state file and stop.*relaunches/s);
  assert.doesNotMatch(refused.stderr, /\/clear/);
  own("comp1", 40000, [BOUNDARY, SUMMARY]);
  assert.match(run("comp1").stderr, /has compacted its context.*Checkpoint its state file/s);
  assert.equal(run("nofile").status, 0, "a subagent transcript that is missing allows");
  assert.equal(run(undefined).status, 2, "a launch from the main session is still judged by its own");
});

test("a plan is read at HEAD of the first root holding it; a git that cannot run allows", () => {
  const shown = [];
  const show = (root, rel) => {
    shown.push(`${root}:${rel}`);
    const at = { "project:docs/plans/a.md": null, "cwd:docs/plans/a.md": "# A\n", "project:docs/plans/b.md": undefined,
                 "cwd:docs/plans/b.md": null };
    return `${root}:${rel}` in at ? at[`${root}:${rel}`] : null;
  };
  const plans = plansAtHead(["project", undefined, "cwd"], show);
  assert.equal(plans.read("docs/plans/a.md"), "# A\n");
  assert.equal(plans.exists("docs/plans/a.md"), true);
  assert.equal(plans.exists("docs/plans/b.md"), true, "git could not run under one root: allowed");
  assert.equal(plans.read("docs/plans/b.md"), null, "and nothing read to judge");
  assert.equal(plans.exists("docs/plans/c.md"), false);
  assert.deepEqual(shown.filter((s) => s.endsWith("a.md")), ["project:docs/plans/a.md", "cwd:docs/plans/a.md"],
                   "each plan shown once per root");
});

test("the hook is registered on the Agent tool, and the agents it names are the project's", () => {
  for (const name of [...WORKERS, "tagpup-owner-integration"]) {
    assert.ok(existsSync(path.join(ROOT, ".claude", "agents", name + ".md")), `${name} is not an agent: the hook guards nothing`);
  }
  const settings = JSON.parse(readFileSync(path.join(ROOT, ".claude", "settings.json"), "utf8"));
  const entry = settings.hooks.PreToolUse.find((e) => e.hooks.some((h) => h.command.includes("plan-first.mjs")));
  assert.ok(entry, "plan-first.mjs is not a PreToolUse hook");
  assert.match("Agent", new RegExp(`^(?:${entry.matcher})$`));
});
