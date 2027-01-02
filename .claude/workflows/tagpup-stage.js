export const meta = {
  name: 'tagpup-stage',
  description: 'Run a planned TagPup stage: each unit builds, is reviewed, fixed and merged on its own; one test run at the end',
  whenToUse: 'The main session launches it with the args file a tagpup-orchestrator planning run wrote (.claude/agents/tagpup-orchestrator.md, "How a stage runs"): pass that file\'s JSON object as args, not its path.',
  phases: [
    { title: 'Units', detail: 'per unit, no barrier: build, reviews, fix, quick review, merge as it passes' },
    { title: 'Stage end', detail: 'the owners\' picked tests on the merged trunk (the whole suite and the release at a feature\'s end), bisect a red run' },
  ],
}

// Why a script: an orchestrator's parallel Agent calls come back only when the slowest does, so every unit waited for
// the slowest of its batch at each stage (about 600 unit-minutes over 2026-12-18..19), and a subagent cannot run a
// Workflow or hear from a background child (#5349). pipeline() moves each unit on its own; merges are serialized
// through one promise chain, each as its unit passes; a unit waits only for the units it depends on (R2, R7).
//
// args: { stage, plan, repo, mergeWorktree, stateDir, units: [{ id, branch, worktree, brief, agentType, reviewers,
//         dependsOn }], endTests, featureEnd } -- written by the planning run; `brief` is a file path; `reviewers` are
//         agent types beside tagpup-reviewer (the owners of the domains the unit touches); `dependsOn` lists unit ids,
//         overlapping files included; `endTests` the test files (tests/*.py, tests/frontend/*.test.mjs) the owners named
//         at planning as the ones the stage's units can affect; `featureEnd` true when the stage merges its feature's last
//         unit: only then does its end run the whole suite and start the release (owner, 2026-12-31); `linuxRun`
//         true when the stage merges Linux-only code: its end starts GitHub's `linux` tier on the merged trunk and
//         waits on it, and a release starts only once that run is green too (DECISIONS 2027-01-01).

// A path given as args failed at `A.units.map` with nothing said (2026-12-29): the script cannot read a file.
if (typeof args === 'string') throw new Error('tagpup-stage: args must be the JSON object in the args file, not its path: ' + args)
const A = args
const PICKED = A.endTests === undefined ? [] : A.endTests
// A string, or a module name the runner reads as a file, failed only at the stage end, after every merge (B-2).
if (!Array.isArray(PICKED) || PICKED.some(f => typeof f !== 'string' || !(f.endsWith('.py') || f.endsWith('.test.mjs')))) {
  throw new Error('tagpup-stage: endTests is a list of test files, each tests/<x>.py or tests/frontend/<x>.test.mjs: ' + JSON.stringify(A.endTests))
}
if (!A.featureEnd && !PICKED.length) {
  throw new Error('tagpup-stage: a stage that does not end its feature needs endTests, the test files its owners named at planning (owner, 2026-12-31)')
}
if (A.linuxRun !== undefined && typeof A.linuxRun !== 'boolean') {
  throw new Error('tagpup-stage: linuxRun is true or false: ' + JSON.stringify(A.linuxRun))
}
const REPO = A.repo
const TIMES = 'Run `date +%T` when you start and when you finish; give them as started and ended.'

const STATUS = { type: 'string', enum: ['DONE', 'DONE_WITH_CONCERNS', 'NEEDS_CONTEXT', 'BLOCKED', 'HANDED_OFF'] }
const TIMED = { started: { type: 'string' }, ended: { type: 'string' } }
const BUILD = {
  type: 'object',
  properties: {
    status: STATUS, base_sha: { type: 'string' }, head_sha: { type: 'string' },
    files: { type: 'array', items: { type: 'string' } },
    proof: { type: 'string', description: 'what you ran and what it printed (tests, screenshots read), not a claim' },
    merge_lines: { type: 'string', description: 'the merge message lines .claude/hooks/merge-budget.mjs asks of your branch, one a line: `Tests added: <why no test file there could hold it>` when it adds a test file net, or `Lifted: <file>` for a test file it had and changed instead; empty when it adds none' },
    notes: { type: 'string' }, ...TIMED,
  },
  required: ['status', 'base_sha', 'head_sha', 'proof', 'started', 'ended'],
}
const ROW = {
  type: 'object',
  properties: { severity: { type: 'string', enum: ['data', 'wrong', 'low'] }, row: { type: 'string' } },
  required: ['severity', 'row'],
}
const REVIEW = {
  type: 'object',
  properties: { rows: { type: 'array', items: ROW }, sound: { type: 'string' }, ...TIMED },
  required: ['rows', 'started', 'ended'],
}
const FIX = {
  type: 'object',
  properties: {
    status: STATUS, head_sha: { type: 'string' }, proof: { type: 'string' },
    merge_lines: { type: 'string', description: 'the merge message lines .claude/hooks/merge-budget.mjs asks of your branch, one a line: `Tests added: <why no test file there could hold it>` when it adds a test file net, or `Lifted: <file>` for a test file it had and changed instead; empty when it adds none' },
    notes: { type: 'string' }, ...TIMED,
  },
  required: ['status', 'head_sha', 'proof', 'started', 'ended'],
}
const MERGE = {
  type: 'object',
  properties: { merged: { type: 'boolean' }, sha: { type: 'string' }, findings: { type: 'string' }, notes: { type: 'string' }, ...TIMED },
  required: ['merged', 'started', 'ended'],
}
const END = {
  type: 'object',
  properties: {
    trunk_sha: { type: 'string' }, suite: { type: 'string' },
    github_run: { type: 'string' }, broke: { type: 'string' }, open: { type: 'string' }, ...TIMED,
  },
  required: ['trunk_sha', 'suite', 'open'],
}

const serious = rows => rows.filter(r => r.severity !== 'low')
const rowsText = rows => rows.map(r => r.row).join('\n')

// A worker past its commit point is stopped by .claude/hooks/context-budget.mjs and ends HANDED_OFF, its handoff the
// message of its branch's last commit (#6303). It is relaunched fresh in the same worktree and branch, at most
// RELAUNCHES times; a run that hands off after them ends the unit BLOCKED. Its work in progress never merges as it is:
// review and fix follow only a run that ends otherwise.
const RELAUNCHES = 2
const carryOn = u => `

Carry on from the handoff: you are a fresh worker on unit ${u.id}'s task above, and its worktree ${u.worktree} and branch
${u.branch} hold an earlier worker's commits. Read the handoff first, \`git -C ${u.worktree} log --format=%B origin/main..HEAD\`
(the newest commit whose message begins \`Handoff:\`), then the brief ${u.brief}; start from the handoff's next step. A
commit it calls failing is work in progress to finish, never a result. Your base_sha is the commit the branch began from,
\`git -C ${u.worktree} merge-base origin/main HEAD\`.`

async function untilNotHandedOff(u, prompt, opts) {
  let r = await agent(prompt, opts)
  if (!r) return r
  const first = r
  const runs = [[r.started, r.ended, r.status]]
  while (r.status === 'HANDED_OFF' && runs.length <= RELAUNCHES) {
    r = await agent(prompt + carryOn(u), { ...opts, label: `${opts.label}:relaunch${runs.length}` })
    if (!r) return r
    runs.push([r.started, r.ended, r.status])
  }
  return { ...r, base_sha: first.base_sha || r.base_sha, started: first.started, runs }
}
const handedOff = (what, r) => `BLOCKED: the ${what} handed off at its commit point ${r.runs.length} times (relaunched ` +
  `${RELAUNCHES}); the last handoff is its branch's newest commit message`

function buildPrompt(u) {
  return `Build unit ${u.id} of ${A.stage}. Your brief is ${u.brief}: read it and do what it says.
Worktree: run \`git -C ${REPO} fetch -q origin\`, then \`git -C ${REPO} worktree add ${u.worktree} -b ${u.branch} origin/main\`
and work only there. If that worktree already exists (an earlier run), carry on from its commits instead.
base_sha is the origin/main commit you branched from. ${TIMES}
End with a status: DONE, DONE_WITH_CONCERNS (say which), NEEDS_CONTEXT (the question, for the owner) or BLOCKED (why).`
}

function reviewPrompt(u, b, who) {
  return `Review unit ${u.id} of ${A.stage} as ${who}: the plan ${A.plan}, its Unit ${u.id}, and the diff
\`git -C ${u.worktree} diff ${b.base_sha}..${b.head_sha}\`. You are not shown the builder's report: judge the change, not
its description. Correctness, data and what the owner sees; not style. Return each finding as a row in docs/findings.md's
format, \`| ? | <today> ${who} on ${u.id} | <data:/wrong:/low:> ... | open |\`, a low only with \`live: N\` above 0 or an action in the unit's scenarios (retro 2026-12-30).
${TIMES}`
}

function fixPrompt(u, rows, agentType) {
  return `Fix round for unit ${u.id} of ${A.stage}, in ${u.worktree} (branch ${u.branch}). First put these review rows into
docs/findings_pending/${u.branch}.md with tools/add_findings.py --branch-file, then fix every data and wrong row (each fix
with a test that fails on the old code) and fix or decide each low, closing each row in that file:
${rowsText(rows)}
Run only the tests your change touches and tools/affected_tests.py, not --fast: the stage ends with one run. ${TIMES}`
}

function quickPrompt(u, before, after) {
  return `Quick review of unit ${u.id}'s fix commits \`git -C ${u.worktree} log ${before}..${after}\`: is each data or wrong row
in docs/findings_pending/${u.branch}.md fixed, with a test that fails without it, and did the fix break anything next to it?
Rows as in a review, Found column \`<today> tagpup-quick-reviewer on ${u.id}\`. ${TIMES}`
}

// The merge takes the unit's reviewed head by its sha, never the branch's name: four fix rounds committed on a detached
// head in their worktrees were left off the branch and never merged (DN6, DV8, DV4 twice; 2026-12-31).
const mergeLines = s => [s.b, s.f, s.r, s.l].filter(Boolean).map(x => (x.merge_lines || '').trim()).filter(Boolean).join('\n')
function mergePrompt(u, s) {
  const lines = mergeLines(s)
  return `Merge unit ${u.id} of ${A.stage} (plan ${A.plan}, branch ${u.branch}) in the merge worktree ${A.mergeWorktree}, never
the main checkout. Its reviewed head is ${s.head}: merge that commit, not the branch's name, which may not hold the last fix
round. \`git fetch -q origin && git merge --ff-only origin/main\`, then \`git merge --no-ff --no-commit ${s.head}\`:
resolve conflicts by keeping both units' intent and read the result. Number and close the branch's findings in the merge
commit itself (tools/add_findings.py --take docs/findings_pending/${u.branch}.md, then --archive). The message's first line
is \`Merge ${u.branch}: <what it does>\`; it names the plan, \`Unit: ${u.id}\` and the findings closed, and carries these
lines the unit's workers gave for .claude/hooks/merge-budget.mjs, as given:
${lines || '(none given)'}
Never write such a line yourself: if the hook refuses the merge for one the workers did not give, abort the merge and
answer merged false with the refusal in notes. After the commit, \`git merge-base --is-ancestor ${s.head} HEAD\` must
succeed, else answer merged false. Stage by path. No test run: the stage ends with one. Push origin main;
then, if \`git -C ${REPO} status --porcelain\` shows no tracked change, \`git -C ${REPO} merge --ff-only origin/main\`.
If the push is refused because main moved, fetch, merge again, push again. ${TIMES}`
}

const merged = {}           // unit id -> promise of its merge result (null when it never merged)
let chain = Promise.resolve()
function mergeInTurn(u, s) {
  const turn = chain.then(() => agent(mergePrompt(u, s), {
    label: `merge:${u.id}`, phase: 'Units', schema: MERGE, agentType: 'tagpup-worker-small',
  }))
  chain = turn.catch(() => null)
  return turn
}

const byId = Object.fromEntries(A.units.map(u => [u.id, u]))
const order = []
const visit = (u, seen = new Set()) => {
  if (order.includes(u) || seen.has(u.id)) return
  seen.add(u.id)
  for (const d of u.dependsOn || []) if (byId[d]) visit(byId[d], seen)
  order.push(u)
}
A.units.forEach(u => visit(u))

let settle = {}
for (const u of order) merged[u.id] = new Promise(resolve => { settle[u.id] = resolve })

// A stage that throws would drop its unit and leave the units depending on it waiting for ever: catch it as a state.
const safe = fn => async (s, u) => {
  try { return await fn(s, u) } catch (e) {
    const unit = s && s.u ? s.u : u
    settle[unit.id](null)
    return { ...(s && s.u ? s : { u: unit }), state: `error: ${e && e.message}` }
  }
}

phase('Units')
const results = await pipeline(order,
  safe(async (u) => {
    const deps = await Promise.all((u.dependsOn || []).map(d => merged[d]))
    if (deps.some(m => !m || !m.merged)) return { u, state: 'blocked: a unit it depends on did not merge' }
    const b = await untilNotHandedOff(u, buildPrompt(u), { label: `build:${u.id}`, phase: 'Units', schema: BUILD, agentType: u.agentType })
    if (b && b.status === 'HANDED_OFF') return { u, b, state: handedOff('build', b) }
    if (!b || b.status === 'NEEDS_CONTEXT' || b.status === 'BLOCKED') return { u, b, state: b ? b.status : 'build died' }
    return { u, b }
  }),
  safe(async (s) => {
    if (s.state) return s
    const { u, b } = s
    const who = ['tagpup-reviewer', ...(u.reviewers || [])]
    const reviews = await parallel(who.map(w => () => agent(reviewPrompt(u, b, w), {
      label: `review:${u.id}:${w.replace('tagpup-', '')}`, phase: 'Units', schema: REVIEW, agentType: w,
    })))
    const rows = reviews.filter(Boolean).flatMap(r => r.rows)
    return { ...s, reviews, rows }
  }),
  safe(async (s) => {
    if (s.state) return s
    const { u, b, rows } = s
    if (!rows.length) return { ...s, head: b.head_sha }
    const fixType = serious(rows).length ? u.agentType : 'tagpup-worker-small'
    const f = await untilNotHandedOff(u, fixPrompt(u, rows, fixType), { label: `fix:${u.id}`, phase: 'Units', schema: FIX, agentType: fixType })
    if (f && f.status === 'HANDED_OFF') return { ...s, f, state: handedOff('fix', f) }
    if (!f || f.status === 'BLOCKED' || f.status === 'NEEDS_CONTEXT') return { ...s, f, state: f ? f.status : 'fix died' }
    if (!serious(rows).length) return { ...s, f, head: f.head_sha }      // lows only: no quick review (owner, 2026-12-19)
    let q = await agent(quickPrompt(u, b.head_sha, f.head_sha), {
      label: `qr:${u.id}`, phase: 'Units', schema: REVIEW, agentType: 'tagpup-quick-reviewer',
    })
    let head = f.head_sha
    let r, l
    if (q && serious(q.rows).length) {
      // A third repair does worse than a fresh start: a new worker on a stronger model, briefed from the plan and rows.
      r = await untilNotHandedOff(u, fixPrompt(u, q.rows, 'tagpup-worker') +
        `\nYou are a fresh worker: read the plan ${A.plan} Unit ${u.id}, the brief ${u.brief} and the rows; the earlier fix did not hold.`,
        { label: `restart:${u.id}`, phase: 'Units', schema: FIX, agentType: 'tagpup-worker', model: 'fable' })
      if (r && r.status === 'HANDED_OFF') return { ...s, f, q, r, state: handedOff('fresh fix worker', r) }
      if (!r || r.status === 'BLOCKED' || r.status === 'NEEDS_CONTEXT')
        return { ...s, f, q, r, state: `blocked: the fresh worker said ${r ? r.status : 'nothing'}` }
      const q2 = await agent(quickPrompt(u, head, r.head_sha), {
        label: `qr2:${u.id}`, phase: 'Units', schema: REVIEW, agentType: 'tagpup-quick-reviewer',
      })
      if (q2 && serious(q2.rows).length) return { ...s, f, q, r, q2, state: 'blocked: data/wrong after two rounds' }
      head = r.head_sha
      q = q2
    } else if (q && q.rows.length) {
      l = await untilNotHandedOff(u, fixPrompt(u, q.rows, 'tagpup-worker-small'), {
        label: `lows:${u.id}`, phase: 'Units', schema: FIX, agentType: 'tagpup-worker-small',
      })
      // A lows round that committed and said concerns is still the head to merge: dropping it lost a round (2026-12-31).
      if (l && (l.status === 'DONE' || l.status === 'DONE_WITH_CONCERNS')) head = l.head_sha
    }
    return { ...s, f, q, r, l, head }
  }),
  safe(async (s) => {
    if (s.state) { settle[s.u.id](null); return s }
    if (!s.head) { settle[s.u.id](null); return { ...s, state: 'not merged: no reviewed head sha' } }
    const m = await mergeInTurn(s.u, s)
    settle[s.u.id](m)
    return { ...s, m, state: m && m.merged ? `merged ${m.sha}` : 'merge failed' }
  }),
)

phase('Stage end')
const mergedShas = results.filter(Boolean).filter(s => s.m && s.m.merged).map(s => `${s.u.id} ${s.m.sha}`)
// The merge worktree has no .venv of its own: the interpreter is the repository's, the runner the worktree's (B-1).
const PY = `${REPO}/.venv/Scripts/python.exe`
const RUN = A.featureEnd
  ? `This stage ends its feature: run the whole suite ONCE, \`${PY} tools/run_tests.py\` (every tier, the page
tests' \`node --test\` files with it), and give its summary line and its time (the target: 15 minutes or less).`
  : `This stage does not end its feature: run ONCE only the test files its owners named at planning, with the guards that
read the tree's text (owner, 2026-12-31: the whole suite runs at a feature's end). The pick, as planned: ${PICKED.join(' ')}.
Before running, bring it up to date and say what changed: add each test file (tests/test_*.py, tests/frontend/*.test.mjs)
the stage's merges added or changed (\`git diff --name-only --diff-filter=AMR <the oldest merge above>^1 HEAD -- tests/\`, a renamed file by its new name),
and drop each named file that no longer exists. Then, as one line:
\`${PY} tools/run_tests.py --with-guards <the pick>\` (the runner takes the page tests' names too). Give its summary line
and its time. After a fix, this command again, not only the file that failed.`
// The Linux-only tests run on GitHub alone (no session runs Linux): a stage that merged Linux code waits on that one
// short run, after its local run is green (owner, 2027-01-01, DECISIONS "THE LINUX-ONLY TESTS GATE A FEATURE'S RELEASE").
const LINUX = A.linuxRun
  ? `Once that local run is green on main's tip, start GitHub's Linux-only tests on the same sha: \`gh workflow run
tests.yml --ref main -f tier=linux\`, find its run id (\`gh run list --workflow tests.yml --limit 5 --json
databaseId,headSha,event,status\`, the workflow_dispatch run on that sha), and wait for it to finish (\`gh run watch <id>
--exit-status\` in the background, or a loop with a deadline, each call under 10 minutes). Give its run id and conclusion.
A red Linux run is fixed like a red local file: name the merge, fix it as a commit with its test, push, then the local
run again and this Linux run again, both on the new sha. `
  : ''
const RELEASE = A.featureEnd
  ? `Last, once a whole run is green on main's tip${A.linuxRun ? ' AND the Linux run above is green on that same sha' : ''}
(a fix commit means a new whole run first: the release is of the sha a
whole run passed on, never of a fix it did not run on): \`gh workflow run release.yml --ref main -f commit=<that full
sha>\` (a green whole run here is what lets a release be made; ${A.linuxRun ? 'the Linux-only run is the one GitHub run that gates it' : 'no GitHub run of the suite gates it'}; the workflow refuses a main whose tip has moved past that sha). Give its run id; do not wait for it: the closing run reads its conclusion.`
  : `Start no release: one is made only after the whole run at a feature's end.`
let end = null
if (mergedShas.length) {
  end = await agent(`Stage ${A.stage} has merged: ${mergedShas.join(', ')}. Another stage may be running beside this one: first wait, up
to 60 minutes and checking every minute, until no other \`tools/run_tests.py\` or \`node --test\` process is running on
this PC (a loop with that deadline, never an open one; past it, say so and run anyway). If ${A.mergeWorktree} has no
node_modules, copy ${A.repo}/node_modules into it first, a real copy (never a junction or a link: a worktree's removal
deletes through one), so the frontend files do not fail on a missing jsdom. Then in ${A.mergeWorktree}
(fetched, on origin/main): ${RUN} A foreground
command is cut at 10 minutes, less than a whole run takes: start a long one in the background, its output to a log in your scratch
folder followed by \`echo "exit $?"\` into the same log, and wait for that \`exit\` line with a loop that has a deadline, each
call under 10 minutes; a wait that runs out is followed by another wait, never by a second run. A file it
fails is run again alone by the runner; if it still fails, \`git bisect\` it over the stage's merge commits above to name the
merge that broke it, fix it as a commit of its own (a test with it), push, and run again what failed (a picked stage end: its whole command). A file that fails
only for a count it remembers (tests removed on purpose by a merged unit) is re-run once with --accept-fewer, saying so.
${LINUX}${RELEASE}
Quote \`tools/add_findings.py --open\`. ${TIMES}`,
    { label: 'stage-end tests', phase: 'Stage end', schema: END, agentType: 'tagpup-worker' })
}

return {
  stage: A.stage,
  units: results.map((s, i) => s ? {
    id: s.u.id, state: s.state, build: s.b && [s.b.started, s.b.ended, s.b.status],
    findings: s.rows ? `${serious(s.rows).length} data/wrong, ${s.rows.length - serious(s.rows).length} low` : null,
    reviews: s.reviews ? s.reviews.map(r => r && [r.started, r.ended]) : null,
    fix: s.f && [s.f.started, s.f.ended], qr: s.q && [s.q.started, s.q.ended],
    handoffs: [s.b, s.f, s.r].filter(x => x && x.runs && x.runs.length > 1).map(x => x.runs),
    merge: s.m && [s.m.started, s.m.ended, s.m.sha],
    notes: [s.b && s.b.notes, s.f && s.f.notes, s.m && s.m.notes].filter(Boolean).join(' | '),
  } : { id: order[i].id, state: 'died' }),
  end,
}
