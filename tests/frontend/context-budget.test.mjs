/**
 * The hook that tells a long main session to hand over and /clear: the owner types a prompt in a session whose last
 * call carried over 200k of context and the main session is told; under it, or with anything wrong with the payload or
 * the file, nothing is said and the prompt goes through. No text of the transcript reaches its output. And the stop
 * (#6303): a worker past its commit point is told to hand off, and past the stop is refused every call but its
 * handoff's; an orchestrator the same at 150k; a reviewer, an owner or a design never stopped.
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { fileURLToPath } from "node:url";
import path from "node:path";
import { COMMIT_POINT, DESIGN_LIMIT, DESIGN_MARK, ORCHESTRATOR_POINT, STOP_MARGIN, WORKER_LIMIT, commandsOf, lastContext }
  from "../../.claude/hooks/context-budget.mjs";

const HOOK = path.join(path.dirname(fileURLToPath(import.meta.url)),
                       "..", "..", ".claude", "hooks", "context-budget.mjs");
const CANARY = "CANARY-Odile-Brannagh-4410";

const call = (input, read, write, extra = {}) => ({
  type: "assistant", isSidechain: false, sessionId: "s-1",
  message: { role: "assistant", model: "claude-test", content: [{ type: "text", text: CANARY }],
             usage: { input_tokens: input, output_tokens: 50, cache_read_input_tokens: read,
                      cache_creation_input_tokens: write } },
  ...extra,
});
const said = { type: "user", message: { role: "user", content: CANARY + " ünïcode" } };
const apiError = { type: "assistant", isApiErrorMessage: true,
                   message: { model: "<synthetic>", content: [{ type: "text", text: CANARY }],
                              usage: { input_tokens: 0, output_tokens: 0, cache_read_input_tokens: 0,
                                       cache_creation_input_tokens: 0 } } };

function inAHome(records, check) {
  const home = mkdtempSync(path.join(tmpdir(), "context-budget-"));
  try {
    const file = path.join(home, "s-1.jsonl");
    writeFileSync(file, records.map((r) => (typeof r === "string" ? r : JSON.stringify(r))).join("\n") + "\n");
    return check(file);
  } finally {
    rmSync(home, { recursive: true, force: true });
  }
}

const hook = (payload) => spawnSync(process.execPath, [HOOK], {
  input: typeof payload === "string" ? payload : JSON.stringify(payload), encoding: "utf8",
});

test("a prompt after a call over the budget tells the main session to hand over and /clear", () => {
  inAHome([said, call(2, 310000, 1000), said], (file) => {
    const done = hook({ hook_event_name: "UserPromptSubmit", transcript_path: file, prompt: CANARY });
    assert.equal(done.status, 0);
    const out = JSON.parse(done.stdout);
    assert.equal(out.hookSpecificOutput.hookEventName, "UserPromptSubmit");
    assert.match(out.hookSpecificOutput.additionalContext, /311k.*memory handoff.*\/clear/);
    assert.ok(!done.stdout.includes(CANARY) && !done.stderr.includes(CANARY));
  });
});

test("the last call counts: a session back under the budget, or never over it, is told nothing", () => {
  inAHome([call(2, 900000, 0), said, call(2, 120000, 5000), said], (file) => {
    assert.equal(hook({ transcript_path: file }).stdout, "");
  });
  inAHome([call(200000, 0, 0)], (file) => assert.equal(hook({ transcript_path: file }).stdout, ""));
  inAHome([call(200001, 0, 0)], (file) => assert.match(hook({ transcript_path: file }).stdout, /over 200k/));
});

test("an API error's record of zeros is not a call: the one before it counts", () => {
  inAHome([call(2, 400000, 0), apiError], (file) => assert.equal(lastContext(file), 400002));
});

test("a subagent's record is not the main session's", () => {
  inAHome([call(2, 100000, 0), call(2, 500000, 0, { isSidechain: true })],
          (file) => assert.equal(lastContext(file), 100002));
});

test("the last call is found behind a megabyte of tool output, read from the end", () => {
  const output = { type: "user", message: { content: CANARY.repeat(40000) } };   // about 1 MB, over four chunks
  inAHome([call(2, 350000, 0), output, "not json " + CANARY], (file) => assert.equal(lastContext(file), 350002));
  inAHome([said], (file) => assert.equal(lastContext(file), null));
});

test("anything wrong is a no-op: exit 0 and nothing said", () => {
  for (const payload of ["not json", "", { prompt: "no transcript_path" }, { transcript_path: 7 },
                         { transcript_path: path.join(tmpdir(), "no-such-transcript.jsonl") }]) {
    const done = hook(payload);
    assert.equal(done.status, 0, JSON.stringify(payload));
    assert.equal(done.stdout, "", JSON.stringify(payload));
  }
});

/** A session with one subagent of `type` (null: no record of its type), in `where` ("workflow": a workflow's agent,
 * kept one level further), whose last call carried `context`; `brief` heads its transcript. */
function aSession(check) {
  const home = mkdtempSync(path.join(tmpdir(), "context-budget-"));
  try {
    const session = path.join(home, "s-1.jsonl");
    writeFileSync(session, JSON.stringify(call(2, 900000, 0)) + "\n");   // the main session is far over
    const agent = (type, context, { where = "plain", brief = null, id = "abc123" } = {}) => {
      const dir = where === "workflow" ? path.join(home, "s-1", "subagents", "workflows", "wf_1-2")
        : path.join(home, "s-1", "subagents");
      mkdirSync(dir, { recursive: true });
      const own = path.join(dir, `agent-${id}.jsonl`);
      const head = brief ? JSON.stringify({ type: "user", isSidechain: true, message: { role: "user", content: brief } }) + "\n" : "";
      writeFileSync(own, head + JSON.stringify(call(2, context - 2, 0, { isSidechain: true })) + "\n");
      if (type) writeFileSync(own.replace(/\.jsonl$/, ".meta.json"), JSON.stringify({ agentType: type, inWorkflowRun: where === "workflow" }));
      const after = () => hook({ hook_event_name: "PostToolUse", transcript_path: session, agent_id: id, tool_name: "Bash" });
      const before = (tool_name, tool_input) => hook({ hook_event_name: "PreToolUse", transcript_path: session, agent_id: id,
                                                       tool_name, tool_input });
      return { told: () => { const out = after().stdout; return out ? JSON.parse(out).hookSpecificOutput.additionalContext : ""; },
               before, session };
    };
    return check({ home, session, agent });
  } finally {
    rmSync(home, { recursive: true, force: true });
  }
}

const refused = (done) => done.status === 2 ? done.stderr : null;

test("a worker past its commit point is told to hand off, and past the stop only the handoff's calls go through", () => {
  aSession(({ home, agent }) => {
    for (const type of ["tagpup-worker", "tagpup-worker-small"]) {
      assert.equal(agent(type, COMMIT_POINT, { where: "workflow" }).told(), "", `${type}: exactly the commit point, not yet`);
      const told = agent(type, COMMIT_POINT + 5000, { where: "workflow" });
      assert.match(told.told(), /180k.*Stop here.*Commit what you have.*Handoff: .*what remains.*HANDED_OFF.*Past 190k/);
      assert.equal(refused(told.before("Read", { file_path: path.join(home, "a.py") })), null, "told, not yet stopped");
      const stopped = agent(type, COMMIT_POINT + STOP_MARGIN + 1000, { where: "workflow" });
      assert.match(refused(stopped.before("Read", { file_path: path.join(home, "a.py") })), /191k.*190k stop.*only the handoff/);
      // a worktree is a checkout's folder, never under the temporary folder the scratchpad is in (never written here)
      const worktree = path.join(path.parse(tmpdir()).root, "src", "TagPup", ".claude", "worktrees", "ra-x");
      const handoff = path.join(tmpdir(), "scratchpad-x", "ra-x", "handoff.txt");
      for (const command of [`cd ${worktree} && git add tagpup/a.py tests/test_a.py && git commit -F "${handoff}"`,
                             `git -C ${worktree} log --oneline origin/main..HEAD | tail -n 5`,
                             'git commit --allow-empty -m "Handoff: R9, failing: test_a; b && c remain"',
                             "git status --short 2>&1 | head -n 40", "date +%T"]) {
        assert.equal(refused(stopped.before("Bash", { command })), null, command);
      }
      for (const command of [".venv/Scripts/python.exe tools/run_tests.py", "git push origin ra-x", 'git commit -m "$(rm x)"',
                             "git status; node tools/x.mjs", "git log & python -c 1"]) {
        assert.ok(refused(stopped.before("Bash", { command })), command);
      }
      assert.equal(refused(stopped.before("Write", { file_path: handoff, content: "Handoff: R9" })), null);
      assert.ok(refused(stopped.before("Write", { file_path: path.join(worktree, "HANDOFF.md"), content: "" })),
                "a handoff file in the tree is refused: it would reach the trunk");
      assert.ok(refused(stopped.before("Edit", { file_path: path.join(worktree, "tagpup", "a.py") })));
      assert.ok(refused(stopped.before("Agent", { prompt: "carry on" })));
      assert.equal(refused(stopped.before("StructuredOutput", { status: "HANDED_OFF" })), null, "the report");
    }
  });
});

test("an orchestrator hands off at 150k and is stopped 15k later, with its state file still writable", () => {
  aSession(({ home, agent }) => {
    assert.equal(agent("tagpup-orchestrator", ORCHESTRATOR_POINT).told(), "");
    assert.match(agent("tagpup-orchestrator", ORCHESTRATOR_POINT + 2000).told(),
                 /152k.*past 150k.*state file.*checkpoint at <file>.*Past 165k/);
    const stopped = agent("tagpup-orchestrator", ORCHESTRATOR_POINT + STOP_MARGIN + 1000);
    assert.match(refused(stopped.before("Agent", { subagent_type: "tagpup-worker" })), /166k.*165k stop.*state file/);
    assert.equal(refused(stopped.before("Write", { file_path: path.join(tmpdir(), "s", "stage", "state.md") })), null);
    assert.ok(refused(stopped.before("Read", { file_path: path.join(home, "plan.md") })));
  });
});

test("a reviewer, an owner or an agent of no known type is never stopped, and told only past 250k", () => {
  aSession(({ home, agent }) => {
    for (const [type, where] of [["tagpup-reviewer", "workflow"], ["tagpup-owner-files", "plain"], [null, "plain"]]) {
      const full = agent(type, WORKER_LIMIT + 50000, { where });
      assert.equal(refused(full.before("Read", { file_path: path.join(home, "a.py") })), null, `${type} is not stopped`);
      assert.match(full.told(), /300k.*over 250k.*report/);
      assert.equal(agent(type, COMMIT_POINT + 40000, { where }).told(), "", `${type}: no commit point`);
    }
  });
});

test("a design agent is held to the design limit and never stopped: its brief carries the mark", () => {
  aSession(({ home, agent }) => {
    const brief = DESIGN_MARK + ". Write the plan.";
    const design = agent("tagpup-worker", WORKER_LIMIT + 100000, { brief });
    assert.equal(design.told(), "", "over the worker's limits, under the design's");
    assert.equal(refused(design.before("Read", { file_path: path.join(home, "a.md") })), null);
    assert.match(agent("tagpup-worker", DESIGN_LIMIT + 1000, { brief }).told(), /451k.*Commit what you have/);
    assert.match(agent("tagpup-worker", COMMIT_POINT + 5000, { brief: "Write the code." }).told(), /HANDED_OFF/,
                 "no mark: a worker");
  });
});

test("the main session is told after a tool call too, and never stopped; an agent id the hook cannot place says nothing", () => {
  aSession(({ home, session, agent }) => {
    const main = hook({ hook_event_name: "PostToolUse", transcript_path: session });   // retro 2026-10-20
    assert.equal(JSON.parse(main.stdout).hookSpecificOutput.hookEventName, "PostToolUse");
    assert.match(JSON.parse(main.stdout).hookSpecificOutput.additionalContext, /900k.*memory handoff/);
    const before = hook({ hook_event_name: "PreToolUse", transcript_path: session, tool_name: "Read",
                          tool_input: { file_path: path.join(home, "a.py") } });
    assert.equal(before.status, 0);
    assert.equal(before.stdout + before.stderr, "");
    writeFileSync(session, JSON.stringify(call(2, 100000, 0)) + "\n");
    assert.equal(hook({ hook_event_name: "PostToolUse", transcript_path: session }).stdout, "");
    agent("tagpup-worker", WORKER_LIMIT + 50000);
    for (const agent_id of ["../x", "nosuch"]) {
      for (const hook_event_name of ["PostToolUse", "PreToolUse"]) {
        const done = hook({ hook_event_name, transcript_path: session, agent_id, tool_name: "Read", tool_input: {} });
        assert.equal(done.status, 0);
        assert.equal(done.stdout + done.stderr, "", `${agent_id} ${hook_event_name}`);
      }
    }
  });
});

test("a shell line is read as its commands: quoted separators are text, a command inside another is not read on", () => {
  assert.deepEqual(commandsOf('cd /w && git commit -m "a; b && c" -m \'d | e\' 2>&1 | tail -n 3'),
                   [["cd", "/w"], ["git", "commit", "-m", "a; b && c", "-m", "d | e", "2>&1"], ["tail", "-n", "3"]]);
  assert.equal(commandsOf("git commit -m `x`"), null);
  assert.equal(commandsOf('git commit -m "$(x)"'), null);
  assert.deepEqual(commandsOf("git commit -m '$(x)'"), [["git", "commit", "-m", "$(x)"]]);
});

test("the hook runs on a prompt, after every tool call, and before every one (the stop)", () => {
  const settings = JSON.parse(readFileSync(path.join(path.dirname(HOOK), "..", "settings.json"), "utf8"));
  for (const event of ["UserPromptSubmit", "PostToolUse", "PreToolUse"]) {
    const entry = settings.hooks[event].find((e) => e.hooks.some((h) => h.command.includes("context-budget.mjs")));
    assert.ok(entry, `context-budget.mjs is not a ${event} hook`);
    assert.ok(entry.matcher === undefined || entry.matcher === "*", `${event} reaches every tool`);
  }
});
