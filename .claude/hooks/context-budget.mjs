#!/usr/bin/env node
/**
 * UserPromptSubmit hook: a context budget for the main session (DECISIONS 2026-10-16, the first retro's action 2).
 *
 * The retro counted the main session's average context at about 500k tokens a call and 55% of all calls above 150k:
 * every turn re-read a context most of which the work no longer needed. When the last call of this session carried
 * more than LIMIT tokens of context (input + cache read + cache write), this adds one line to the prompt's context
 * telling the main session to write the memory handoff and suggest `/clear` to the owner.
 *
 * Reads the hook payload on stdin; its `transcript_path` (a field of every hook's input in Claude Code's hook
 * reference) is the session's .jsonl. Only the tail is read, backwards, until the last assistant record with usage;
 * of that record only `type`, `isSidechain` and `message.usage` are looked at, never message text. A payload without
 * the path, a file that cannot be read, or anything else that goes wrong is a no-op: exit 0, nothing said. A broken
 * guard must never stop a prompt.
 *
 * The main session is told at LIMIT after a tool call as well as on a prompt (retro 2026-10-20, action 3).
 *
 * A subagent has the same budget at a lower limit (retro 2026-10-18, action 3): the same hook, run after a tool call
 * (PostToolUse) with the subagent's `agent_id`, reads the subagent's own transcript (`<session>/subagents/agent-<id>.jsonl`,
 * or `<session>/subagents/workflows/<run>/agent-<id>.jsonl` for an agent a workflow launched; its records are sidechain)
 * and the agent's type from the record beside it (`agent-<id>.meta.json`, its `agentType`).
 *
 * A worker's commit point is a stop (retro 2026-12-30, #6303: 67 of 395 worker runs went past it while it was advice):
 * at its HANDOFF point a `tagpup-worker` or `tagpup-worker-small` is told to commit what it has with its handoff as the
 * commit's message and end HANDED_OFF, an orchestrator to write its state file and hand off; past the stop a little
 * later, the same hook run before a tool call (PreToolUse) refuses every call but the handoff's (`handoffCall`). The
 * workflow relaunches a HANDED_OFF worker fresh from its handoff (tagpup-stage.js). A design agent is held only to
 * DESIGN_LIMIT, and any other subagent (a reviewer, an owner) only to WORKER_LIMIT, told and never stopped.
 *
 * LIMIT is 200k, the context at which plan-first.mjs refuses the main session a worker launch (DECISIONS 2026-12-18,
 * the retro's action 1; moved from 250k by DECISIONS 2026-12-30, #6305): the main session is
 * told to hand over at the point it can no longer delegate. `compacted` says whether a session's transcript records a
 * compaction, which plan-first.mjs refuses a launch after as well.
 */
import { closeSync, existsSync, fstatSync, openSync, readdirSync, readFileSync, readSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";

export const LIMIT = 200000;
export const WORKER_LIMIT = 250000;
export const COMMIT_POINT = 175000;
/** The stop, 15k past the hand-off point: room to finish the step a worker is in when told (near the commit point a
 * worker's call adds about 1.5k of context on average, 7.7k at the 99th percentile: 13,615 calls of tagpup-worker runs
 * between 150k and 250k, counted 2026-12-30), about ten calls, then only the handoff's own calls are let through. */
export const STOP_MARGIN = 15000;
export const ORCHESTRATOR_POINT = 150000;
/** The agents held to a hand-off point, by type, and the stop STOP_MARGIN past it. */
export const HANDOFF = {
  "tagpup-worker": COMMIT_POINT, "tagpup-worker-small": COMMIT_POINT, "tagpup-orchestrator": ORCHESTRATOR_POINT,
};
export const HANDED_OFF = "HANDED_OFF";
/** A design agent (its brief carries DESIGN_MARK) writes a whole plan from many reads: a design must be complete,
 * where code is kept concise (owner, 2026-11-26: the #3376 design agent ran out of context and left gaps). */
export const DESIGN_LIMIT = 450000;
export const DESIGN_MARK = "Context budget: design";
const CHUNK = 256 * 1024;
const MOST = 8 * 1024 * 1024;
/** A compaction's records: the boundary Claude Code writes, and the summary that opens the compacted context. */
const COMPACTION = ['"subtype":"compact_boundary"', '"isCompactSummary":true'].map((marker) => Buffer.from(marker));

/** The context of one transcript line if it is a main-session assistant call with usage, else null. An API error's
 * record carries a usage of zeros (20 records in the transcripts on 2026-10-16, 14 of them API errors): it is not
 * a call, so it is skipped. */
export function contextOf(line, sidechain = false) {
  if (!line.includes('"assistant"') || !line.includes('"usage"')) return null;
  let record;
  try {
    record = JSON.parse(line);
  } catch {
    return null;
  }
  const usage = record?.message?.usage;
  if (record?.type !== "assistant" || Boolean(record.isSidechain) !== sidechain || !usage || typeof usage !== "object") return null;
  const context = (usage.input_tokens || 0) + (usage.cache_read_input_tokens || 0) +
    (usage.cache_creation_input_tokens || 0);
  return context > 0 || usage.output_tokens > 0 ? context : null;
}

/** The context of the last assistant call in the transcript at `path`, read from its end, or null. */
export function lastContext(file, sidechain = false) {
  const fd = openSync(file, "r");
  try {
    const size = fstatSync(fd).size;
    let end = size;
    let carry = Buffer.alloc(0);
    while (end > 0 && size - end < MOST) {
      const start = Math.max(0, end - CHUNK);
      const chunk = Buffer.alloc(end - start);
      readSync(fd, chunk, 0, chunk.length, start);
      const data = Buffer.concat([chunk, carry]);
      let stop = data.length;
      for (let i = data.length - 1; i >= -1; i--) {
        if (i >= 0 ? data[i] !== 10 : start > 0) continue;
        const found = stop > i + 1 ? contextOf(data.subarray(i + 1, stop).toString("utf8"), sidechain) : null;
        if (found !== null) return found;
        stop = i;
      }
      carry = data.subarray(0, Math.max(0, stop));   // the line the chunk began inside: finished by the next
      end = start;
    }
    return null;
  } finally {
    closeSync(fd);
  }
}

/**
 * Whether the transcript at `file` records a compaction of its session: every byte is read, in chunks, since a session
 * compacted early stays compacted (the largest transcript on 2026-12-18 was 22 MB, read in tens of milliseconds, once a
 * worker launch). A marker with its quotes as written is only ever a record's own key: inside a message's text JSON
 * escapes the quotes (`\"subtype\"`), so a transcript that quotes one does not count.
 */
export function compacted(file) {
  const fd = openSync(file, "r");
  try {
    const keep = Math.max(...COMPACTION.map((marker) => marker.length)) - 1;
    const chunk = Buffer.alloc(1024 * 1024);
    let tail = Buffer.alloc(0);
    for (;;) {
      const read = readSync(fd, chunk, 0, chunk.length, null);
      if (read <= 0) return false;
      const data = Buffer.concat([tail, chunk.subarray(0, read)]);
      if (COMPACTION.some((marker) => data.includes(marker))) return true;
      tail = data.subarray(Math.max(0, data.length - keep));   // a marker split across two chunks
    }
  } finally {
    closeSync(fd);
  }
}

/** The line to add to the prompt's context, or null under the budget. */
export function advice(context) {
  if (context === null || context <= LIMIT) return null;
  return `Context budget: the last call carried ${Math.round(context / 1000)}k tokens of context, over ` +
    `${LIMIT / 1000}k (DECISIONS 2026-10-16, the first retro; 2026-12-30, #6305). ` +
    "Before more work, write the memory handoff and " +
    "suggest /clear to the owner.";
}

/** The line for a subagent held to `limit` (a design, or an agent with no hand-off point) whose last call carried more
 * than it, or null. */
export function workerAdvice(context, limit = WORKER_LIMIT) {
  if (context === null || context <= limit) return null;
  return `Context budget: your last call carried ${Math.round(context / 1000)}k tokens of context, over ` +
    `${limit / 1000}k (DECISIONS 2026-10-18, the second retro). Commit what you have now and report: ` +
    "a fresh worker does the rest.";
}

const HANDOFF_SHAPE = "the handoff is that commit's message, never a file in the tree: a first line `Handoff: " +
  "<the unit>, green` (or `, failing: <the test>`), then what is done, what remains of the brief's items, the next " +
  "step, and the decisions not yet in the repo (write it in your scratch folder and `git commit -F` it; with nothing " +
  "left to stage, `git commit --allow-empty -F`)";

/** The line for an agent of `type` past its HANDOFF point, or null (no point for the type, or not past it). */
export function handoffAdvice(type, context) {
  const point = HANDOFF[type];
  if (!point || context === null || context <= point) return null;
  const stop = (point + STOP_MARGIN) / 1000;
  const told = `Context budget: your last call carried ${Math.round(context / 1000)}k tokens of context, past ` +
    `${point / 1000}k (DECISIONS 2026-12-30, the retro; #6303). Stop here. `;
  if (type === "tagpup-orchestrator") {
    return told + "Write the state file and a hand-off beside it (what is in flight, what each branch needs next, " +
      'decisions not yet in the repo), tell the main session "checkpoint at <file>", and end. ' +
      `Past ${stop}k every call but git, a file in your scratch folder and your report is refused.`;
  }
  return told + `Commit what you have, staged by path, as it is (work in progress too); ${HANDOFF_SHAPE}. Then ` +
    `report with the status ${HANDED_OFF} (if your report's statuses have none, BLOCKED: handed off at the commit ` +
    `point); a fresh worker carries on from the handoff. Past ${stop}k every call but those is refused.`;
}

/** The commands of a shell line, each its words, split on the unquoted `&&`, `||`, `;`, `|`, `&` and newlines; null
 * when the line runs a command inside another (`$(` or a backquote outside single quotes), which is not read on. */
export function commandsOf(line) {
  const commands = [];
  let words = [];
  let word = "";
  let quote = null;
  const endWord = () => { if (word) words.push(word); word = ""; };
  const endCommand = () => { endWord(); if (words.length) commands.push(words); words = []; };
  for (let i = 0; i < line.length; i++) {
    const c = line[i];
    if (quote === "'") {
      if (c === "'") quote = null; else word += c;
    } else if (c === "`" || (c === "$" && line[i + 1] === "(")) {
      return null;
    } else if (quote === '"') {
      if (c === '"') quote = null; else if (c === "\\" && i + 1 < line.length) word += line[++i]; else word += c;
    } else if (c === "'" || c === '"') {
      quote = c;
    } else if (c === "\\" && i + 1 < line.length) {
      word += line[++i];
    } else if (c === "&" && line[i - 1] === ">") {
      word += c;                                   // `2>&1` is a redirect, not a command's end
    } else if (c === ";" || c === "|" || c === "&" || c === "\n") {
      endCommand();
    } else if (c === " " || c === "\t" || c === "\r") {
      endWord();
    } else {
      word += c;
    }
  }
  endCommand();
  return commands;
}

/** What a stopped agent may still run: git to see, stage and commit its work, the time for its report, `cd` to its
 * worktree and `tail`/`head` to trim an output. */
const HANDOFF_GIT = new Set(["add", "commit", "status", "log", "diff", "show", "rev-parse"]);
const HANDOFF_PROGRAMS = new Set(["date", "cd", "tail", "head"]);

function handoffCommand(words) {
  if (HANDOFF_PROGRAMS.has(words[0])) return true;
  if (words[0] !== "git") return false;
  for (let i = 1; i < words.length; i++) {
    if (words[i] === "-C" || words[i] === "-c") i++;
    else if (!words[i].startsWith("-")) return HANDOFF_GIT.has(words[i]);
  }
  return false;
}

/** The spelling of a path compared case-blind with forward slashes, as Windows names a file. */
const spelled = (p) => path.resolve(p).replace(/\\/g, "/").toLowerCase();

/** Whether a stopped agent's call is its handoff's: the report (StructuredOutput), a shell line of HANDOFF commands
 * only, or a Write or Edit of a file under `scratch` (the system's temporary folder, which holds the session's
 * scratchpad: the handoff message, an orchestrator's state file). */
export function handoffCall(tool, input, scratch = tmpdir()) {
  if (tool === "StructuredOutput") return true;
  if (tool === "Bash") {
    const commands = typeof input?.command === "string" ? commandsOf(input.command) : null;
    return Boolean(commands && commands.length && commands.every(handoffCommand));
  }
  if (tool === "Write" || tool === "Edit") {
    if (typeof input?.file_path !== "string") return false;
    const root = spelled(scratch).replace(/\/$/, "") + "/";
    return spelled(input.file_path).startsWith(root);
  }
  return false;
}

/** The reason to refuse an agent of `type` the call, or null: past its stop only the handoff's calls go through. */
export function refusal(type, context, tool, input, scratch = tmpdir()) {
  const point = HANDOFF[type];
  if (!point || context === null || context <= point + STOP_MARGIN || handoffCall(tool, input, scratch)) return null;
  return `Context budget: your last call carried ${Math.round(context / 1000)}k tokens of context, past the ` +
    `${(point + STOP_MARGIN) / 1000}k stop (DECISIONS 2026-12-30; #6303): only the handoff is left. ` +
    (type === "tagpup-orchestrator"
      ? "Write the state file and its hand-off in your scratch folder, and end with \"checkpoint at <file>\"."
      : `Commit what you have; ${HANDOFF_SHAPE}. Then report with the status ${HANDED_OFF}.`) +
    " Let through: git add/commit/status/log/diff/show, date, a Write or Edit in your scratch folder, the report.";
}

/** The agent's type from the record Claude Code keeps beside its transcript (`agentType`), or null. */
export function agentType(file) {
  try {
    const type = JSON.parse(readFileSync(file.replace(/\.jsonl$/, ".meta.json"), "utf8"))?.agentType;
    return typeof type === "string" ? type : null;
  } catch {
    return null;
  }
}

/** Whether the subagent's brief (the head of its transcript) opens a design: it carries DESIGN_MARK. */
export function isDesign(file) {
  const fd = openSync(file, "r");
  try {
    const head = Buffer.alloc(32 * 1024);
    return head.subarray(0, readSync(fd, head, 0, head.length, 0)).toString("utf8").includes(DESIGN_MARK);
  } finally {
    closeSync(fd);
  }
}

/** The subagent's own transcript, or null: the session's file `<id>.jsonl` has its subagents in `<id>/subagents/`, and
 * the agents a workflow launched one level further, in `<id>/subagents/workflows/<run>/` (each run of a workflow on
 * 2026-12-30 kept its agents there, where the hook did not look until #6303). */
export function subagentTranscript(sessionFile, agentId) {
  if (typeof sessionFile !== "string" || typeof agentId !== "string" || !/^[0-9a-z]+$/i.test(agentId)) return null;
  const subagents = path.join(path.dirname(sessionFile), path.basename(sessionFile, ".jsonl"), "subagents");
  const name = `agent-${agentId}.jsonl`;
  if (existsSync(path.join(subagents, name))) return path.join(subagents, name);
  const runs = path.join(subagents, "workflows");
  if (!existsSync(runs)) return null;
  for (const run of readdirSync(runs)) {
    if (existsSync(path.join(runs, run, name))) return path.join(runs, run, name);
  }
  return null;
}

/** The hook's answer to `payload`: a line of context to add (`line`, for `event`), a reason to refuse the call
 * (`refuse`, before a tool call), or nothing. */
export function answer(payload) {
  if (typeof payload?.transcript_path !== "string") return {};
  const before = payload.hook_event_name === "PreToolUse";
  if (payload.agent_id) {
    const own = subagentTranscript(payload.transcript_path, payload.agent_id);
    if (!own) return {};
    const design = isDesign(own);
    const type = design ? null : agentType(own);
    if (before) {
      if (!HANDOFF[type]) return {};
      const reason = refusal(type, lastContext(own, true), payload.tool_name, payload.tool_input);
      return reason ? { refuse: reason } : {};
    }
    const context = lastContext(own, true);
    const line = design ? workerAdvice(context, DESIGN_LIMIT)
      : HANDOFF[type] ? handoffAdvice(type, context) : workerAdvice(context);
    return line ? { event: "PostToolUse", line } : {};
  }
  if (before) return {};   // the main session is told, never stopped
  // The main session too is asked after a tool call (retro 2026-10-20, action 3): a session that runs many
  // calls under one prompt reached 335k and never met a prompt.
  const line = advice(lastContext(payload.transcript_path));
  const event = payload.hook_event_name === "PostToolUse" ? "PostToolUse" : "UserPromptSubmit";
  return line ? { event, line } : {};
}

function main() {
  try {
    const said = answer(JSON.parse(readFileSync(0, "utf8") || "{}"));
    if (said.refuse) {
      process.stderr.write(said.refuse + "\n");
      return 2;
    }
    if (said.line) {
      process.stdout.write(JSON.stringify({ hookSpecificOutput: { hookEventName: said.event, additionalContext: said.line } })
        + "\n");
    }
  } catch {
    // a broken guard says nothing and lets the prompt through
  }
  return 0;
}

if (process.argv[1] && import.meta.url.endsWith(process.argv[1].replace(/\\/g, "/").split("/").pop())) {
  process.exit(main());
}
