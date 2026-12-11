# Retro 2026-12-10: the lows closed, and feature work's cost

Written for the owner and the next session. Numbers are from `reports/retro-2026-12-10-data.md` (made by
`tools/retro_metrics.py --since 2026-12-09 --until 2026-12-10`, untracked), cited by its section (§n), unless marked as a
ledger grep. The timeline is `reports/retro-2026-12-10-timeline.md` (untracked). The insights were drafted by a fresh Opus
agent that read only those two files, the ledger, DECISIONS, RETRO.md and the last retro's sections 5 and 6; it read no
code and no git. Figures marked "derived" apply an average to an episode; nothing counted them for it. No real names.

## 1. Scope and trigger

Window 2026-12-09 to 2026-12-10 (trunk dd15a192..89b9b9d7; it overlaps the last retro's last day). Question, the owner's:
further optimize quality and efficiency for feature work, with local models (Ollama) available if they help. Trigger:
the batch that closed every open finding ended (0 open, `add_findings.py --open`).

## 2. Counted numbers

- 348 commits, 59 merges into the trunk, 0 reverts; 0 merges over 1,200 added (largest 573, p90 454) (§1, §6).
- 90 findings opened (79 low, 7 wrong, 4 none), 204 closed (145 fixed, 58 decided, 1 closed), 0 open at the end (§2).
- 85 of 348 commits touched only findings files (§1).
- Cost 487..1,391 USD priced; 74% of tokens in subagents; 8..24 USD per trunk merge (13..36 at the last retro) (§4, §6).
- Tokens: workers 67.6% (worker 57.2%, small worker 10.4%), main session 26.2%, review 8% of review plus workers (§5).
- 25 of 59 worker runs past the commit point (42%); 29 past 150k, 345.8M tokens (§5).
- Worker tokens not tied to a merge: "nothing to merge" 32.2%, "tied to no branch" 13.3%, "no merge found" 1.9% (§5).
- 10 main sessions, average context 175k a call, 4 peaking above 300k, 0 compactions (§5).

## 3. Timeline

- 12-09 00:00-07:20: the Workbench's last cuts (2b-4, 2c, 5b-2a..d, 5d-2..7), then #4196/#4197.
- 12-09 09:04-09:32: the last retro's guards (#4200, #4201, #4202), the budget moved to a git hook (#4206).
- 12-09 09:35-17:50: 29 merges closing lows; migration 40 (camera and lens columns).
- 12-09 23:20: 8 docs-only merges, the docs made true of the trunk.
- 12-10: test runs bounded (7f7e567c), #4249, #4247, the runner lows; trunk = main = 89b9b9d7, installed.
- Decisions: migration 40's fill rule, #4229's undo refusal, advanced filtering shelved, no VRAM cap. No escape to the
  owner and no stash run in the ledger (grep #4180-#4265).

## 4. The three most expensive episodes (as drafted)

1. **Worker tokens not tied to a merge** (47.4%, 247..694 USD, §5). The data cannot say which run made which merge: 0
   merges name a `worktree-agent-*` branch and 59 name another. A measurement gap first, possibly waste. Earliest signal:
   the 2026-12-07 retro's 22.3% "tied to no branch". Cheaper path: the script ties a run to the branch it committed on
   (RETRO.md: a wrong number is a bug in the script). The main session's note: the draft's "59 runs made 59 merges" is a
   coincidence of counts, not a join.
2. **Lows recorded during the cuts, closed in a batch.** 29 of 59 merges, about 230..700 USD (derived); 85 findings-only
   commits. What it bought: 4 of the window's 7 `wrong` rows (#4216, #4222, #4229, #4238) surfaced fixing lows, and fixes
   spawned lows (#4179 -> #4191 -> #4194; #4202 -> #4205 -> #4206 -> #4207-#4210; #4247 -> #4255-#4258). A steady quarter of
   closes are `decided` (26%, 40%, 27%, 28% over four retros). Cheaper path: keep the recording, drop the bookkeeping
   commits.
3. **Long main sessions** (26.2% of tokens, 122..367 USD, §5). The `/clear` rule is prose; the context hook covers only
   workers. Clearing near 200k would save about a third of main-session tokens (40..120 USD, derived).

## 5. Did the last retro's actions work

| Action (2026-12-09) | Metric then | Now | Verdict |
|---|---|---|---|
| #4200: a brief of at most three items | 60% of worker runs past the commit point; target 1 in 4 | 25 of 59 (42%) | not met, down 18 points; kept |
| #4201: no `git stash` | 2 runs; target 0 | 0 (ledger grep; the script does not count it) | met; kept |
| #4202/#4206: the merge budget a git hook | 3 merges over 1,200 with no reason; target 0 | 0 of 59 (largest 573) | met, untested by any merge near the budget; kept |

## 6. Actions (the owner chose 1 and 2 of three proposed)

1. **Guard, in the tool** (#4266): `tools/retro_metrics.py` ties a worker run to the branch its commits landed on.
   Metric: worker tokens not tied to a merge, 47.4% now, target under 10%.
2. **Delete** (#4267): the findings-only commit after a merge goes; its rows land in the merge commit. Metric: commits
   touching only findings files, 85 of 348 (24%) now, target 1 in 10 or fewer.

Not chosen: a guard in `plan-first.mjs` refusing a worker launch from a main session above 250k of context (metric would
have been 4 of 10 sessions above 300k, target 0).

**Local models: no action** (owner: "No trial"). The card holds TagPup's peak of 4.95 GB (DECISIONS 2026-12-10), so a
6.6 GB model does not fit beside an index, and running one breaks the one-model-on-the-card rule; the cheap tiers
(small worker 35 USD, quick reviewer 10..29 USD) are already cheap; the costly tier, worker runs past 150k, needs long
context and multi-file tool use a 7-12B model lacks; the mechanical checks are already hooks and regexes.

## 7. The instruction diff

- CLAUDE.md: the stale "(about 5 minutes)" of the full suite goes (the page tier alone was 320 s at 8 processes; runs
  take at most four since 2026-12-10). 0 lines net, 18 bytes fewer.
- MEMORY.md: 4 handoff pointers (three superseded, one older) become one: 47 -> 44 lines.
- Agent definitions: unchanged; #4267 changes the worker's findings step only when it is built.
- Net: -3 lines of instructions loaded every session.

## 8. What to carry to other projects

- A cost metric that cannot join a run to its outcome reads as waste; fix the join before acting on the share.
- A refusal at launch moved its metric (60% -> 42%) where a warning hook had not (61% -> 60%).
- Bookkeeping commits beside each merge were a quarter of all commits; let the merge carry its own ledger rows.
- Before adding a local model, ask which tier it replaces and what that tier costs now; here the cheap tiers were
  already a few percent of the spend.
