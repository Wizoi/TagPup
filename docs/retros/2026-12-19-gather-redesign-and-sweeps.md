# Retro 2026-12-19: the gather redesign and the owner's two sweeps

## 1. Scope and trigger

Window 2026-12-18 16:06 .. 2026-12-19 16:44 (the trunk after the last retro, aaa69d85a, to 7286e0f32): the gather
redesign (plan gather-redesign, S1-S6 and V1-V4), the owner's two walks of the installed page and their cuts (W1a-W4b,
X1, Y1-Y11), add to collections (#5066) and the last retro's three guards. Trigger: defects the owner hit, 12 `wrong`
results found walking the installed page after review. The question: what cost the most, and what would have been
cheaper? Gathered by a fresh session; the insights drafted by a fresh-context agent given only the data file, the
timeline, the ledger, DECISIONS.md and RETRO.md.

## 2. Counted numbers

From `reports/retro-2026-12-19-data.md` (`tools/retro_metrics.py --since 2026-12-18 --until 2026-12-19`, untracked) and
`reports/retro-2026-12-19-timeline.md`. The script counts whole days, so its totals also hold the last 16 merges of the
previous retro's window (2026-12-18 before 16:06); the merges after it are counted from `git log --first-parent`.

| | this window | last retro (2026-12-18) |
|---|---|---|
| merges into the trunk | 35 after aaa69d85a (51 over the two days), 1 revert | 98, 0 reverts |
| cost (API list prices; the Fable model unpriced) | 882..2,598 USD over two days; 17..51 USD a merge | 22..66 USD a merge |
| findings opened / closed / open at the end (two days) | 381 (1 data, 51 wrong, 323 low) / 385 / 1 | 749 / 759 / 1 |
| `wrong` rows found by the owner | 17: 5 in the backfill (#5061-#5065), 6 in sweep 1 (#5252-#5262), 6 in sweep 2 (#5308-#5313) | 10 |
| review share of review plus worker tokens | 21% | 8% |
| merges adding over 1,200 lines | 0 of 51 (largest 1,093) | 20 of 98 |
| main sessions | 8, 0 compactions, 14.2% of tokens, average context a call 176k | 17 compactions, 49.1%, 219k |
| worker runs past the commit point | 33 of 120 | 75 of 147 |
| installs | 5 | |

All eight main sessions ran in the VS Code extension. Recorded by an agent, not counted here (a claim:
docs/history/orchestration-research-2026-12-19.md): 40% of the redesign's and sweeps' unit-minutes were waiting (a
stage waited for its slowest unit; merges queued one at a time with tests each), and the owner's walk found 12 `wrong`
rows on the gather units against 5 for the full reviewer and 3 for the quick reviewer.

## 3. Timeline

`reports/retro-2026-12-19-timeline.md` has it by the hour. In short: 2026-12-18 17:11 the owner's backfill on the event
gathering found 5 `wrong` results; 17:32 the redesign decided on the owner's canvas, 17:37 planned; 18:24-05:28 sixteen
merges (S1-S6, V1-V4, #5066), one revert; 05:29 installed. 05:29-06:37 owner sweep 1 (11 rows, five decisions); 08:30-09:56
seven merges; 09:59 installed. 10:45-11:23 owner sweep 2 recorded (6 `wrong`, plus #5314, an extended-XMP part named in
lowercase refused, 31 live photos read empty); 12:55 Y9 merged and installed alone; 13:40 the owner's rule: merges
without per-merge tests, one run at the end; 14:47-14:53 the orchestration research applied (the tagpup-stage workflow;
a worker's page change looked at in Chromium before it reports; fix rounds run affected tests only); 15:39-15:55 Y8, Y10,
Y11 merged and installed; 16:44 the last install. Four orchestrator runs; one /clear killed run 3's foreground workers.

## 4. The three most expensive episodes (as drafted; the owner did not correct them)

1. **The redesign was finished before the owner saw it in a browser.** The owner's walks of the installed page found 12
   `wrong` and 5 `low` rows; five pieces were merged and then taken out (the navigator in the gathering view, "+ Add
   more", the Selection details panel, the OneDrive source's folder browser, the event gathering's suggested folders);
   18 merges and four installs followed the 05:29 install. Earliest signal: the owner's backfill at 17:11 had just found 5
   `wrong` results by using the page, and the decision the plan cited said "no right rail" and listed no navigator, both
   of which the page shipped. Review read the code; nothing compared the built page with the decision. Cheaper path:
   look at V1's page in a browser, against the decision, before launching V2.
2. **One symptom fixed three times: "sent before, brought in 0"** (#5061, #5083, #5153, #5257). Earliest signal: #5083 at
   S1's review, the predicate spelled in two places. Nobody listed every reader of "held" until #5257. No action: W3a
   added the guard (one owner, `gather_duplicates.seen`, in `tests/test_rules_have_one_owner.py`).
3. **Extended-XMP parts named in lowercase were refused** (#5314): 31 live photos read empty, the owner's Save wrote 34 of
   65, an install of its own. Earliest signal: the server's log had named 97 files since 2026-11-12, but only a log line.
   Cheaper path: a refused read counted where the owner sees it (a doctor check). Not chosen this retro.

## 5. Did the last retro's actions work

- **#5058, no worker launch above 250k** (guard): compactions 17 then, 0 now, target 0, met; main sessions' share of
  tokens 49.1% then, 14.2% now, target under 30%, met. Kept. It misfired once (judged an orchestrator's launch by the
  main session's transcript, #5348, fixed in the window). Six of eight main sessions still peaked above 250k.
- **#5059, a plan unit only on the owner's decision** (guard): features merged then removed, 3 then, 5 pieces now,
  target 0, not met. Every unit cited the owner's decision; the pieces taken out sat inside units, which the guard cannot
  see. Kept as built; its metric is carried by this retro's action.
- **#5060, Over budget narrowed** (guard): merges adding over 1,200 lines, 20 of 98 then, 0 of 51 now, target under 5,
  met. Kept. It refused W4 once; W4 was split.

## 6. Actions (the owner chose 1 of four; DECISIONS 2026-12-19)

1. **Guard** (#5383): a merge into the trunk whose branch changes `web/**` is refused unless the branch adds or changes a
   scenario test that opens the page in Chromium (`tests/*_in_a_browser.py`), in the `commit-msg` hook that judges every
   merge. Metric: `wrong` rows the owner finds per walk of the installed app, 12 this window (6 and 6), target 3 or fewer.

Not chosen: a plan's "shows / hides" list per page unit (metric: pieces taken out after a walk, 5); a doctor check
counting refused file reads (31); `affected_tests.py` naming the theme guard for a CSS change (one `--fast` red after
the merges). Also raised and not drafted: the scenario-id bookkeeping (`tests/owners.py`, a charter's Scenario ids line)
conflicts on every same-domain pair of units.

## 7. The instruction diff

- CLAUDE.md: 203 -> 197 lines (17 removed, 11 added). Stale: what a worker runs (since #5350 a fix round runs only
  affected tests; now named in `.claude/agents/tagpup-worker.md`), "Ask before installing" (the owner's standing go-ahead
  of 2026-12-11 had to override it from memory), "one session per phase: /clear" (the stage runs in a workflow; the
  memory handoff carries the state). Folded to one line naming the guard: findings rows (`tools/add_findings.py
  --branch-file`, `--take`), imports and `scripts/` (`tests/test_layers.py`), a write reports what it changed
  (`tools/add_findings.py`'s wrote-N; the incident is in INVARIANTS.md).
- MEMORY.md: 60 -> 55 lines. Deleted: the /clear-after-each-cut prompt (superseded by workflow-run stages), the 2026-11-08
  retro note (in retros/README.md), session-per-phase and counted numbers (in CLAUDE.md), and two orchestrator memories
  folded into one pointer at `.claude/agents/tagpup-orchestrator.md` and the tagpup-stage workflow, which now hold them.
- Agent definitions: unchanged until #5383 lands; then the worker's "Show it working" paragraph shrinks to one line
  naming the hook.
- Net: -11 lines of instructions loaded every session.

## 8. What to carry to other projects

- Code review does not see a page. When the owner's first look at an installed page finds more wrong results than every
  reviewer together, the check belongs before review, in a browser, against the decision the page was built from.
- A guard on the plan unit (the owner decided it) cannot see what sits inside the unit; a feature taken back after a
  walk is a look that came too late, not a unit nobody decided.
- A metrics script that counts whole days overlaps a retro window that ended mid-day; state the overlap and count the
  merges after the boundary from git.
