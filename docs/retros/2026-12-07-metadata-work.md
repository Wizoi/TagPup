# Retro 2026-12-07: the own-metadata work, through step X

Written for the owner and the next session. Numbers are from `reports/retro-2026-12-07-data.md` (made by
`tools/retro_metrics.py --since 2026-11-26 --until 2026-12-07`, untracked), cited by its section (§n), unless marked as a
ledger grep (a count by hand from `docs/findings.md` and its archives). The insights were drafted by a fresh Opus agent
that read only that file, `reports/retro-2026-12-07-timeline.md` (untracked), the ledger, DECISIONS and RETRO.md; it read
no code and no git. No real names.

## 1. Scope and trigger

Window 2026-11-26 to 2026-12-07 (trunk 77a05ce2..cf0a7ff3), since the 2026-11-26 retro. Question: what cost the most,
and what would have been cheaper? Trigger: phase end (step X of the metadata work done and pushed). The window also holds
set-roots, the caption field, clip by path, new-work-first and Workbench S1, which ran beside the metadata stages.

## 2. Counted numbers

- 1005 commits, 77 merges, 0 reverts; the tree grew by +7,388 lines of code, +16,930 of tests, +4,504 of docs (§1).
- 514 findings opened (3 data, 75 wrong, 436 low), 497 closed (296 fixed, 201 decided), 20 open, all low (§2;
  `add_findings.py --open`).
- Cost 1,960..5,481 USD priced; 86% of tokens in subagents; workers 66.2% of all tokens (§4, §5).
- 109 of 179 worker runs past the commit point (175k from 2026-11-26); 125 runs past 150k (§5).
- 6 trunk merges added over 1,200 lines; five carry a reason, X5 piece 1 (cac143ea, 1,266 added) does not (§6).
- 23 main sessions, 14 of them peaking above 300k of context, 0 compactions (§5; counted by the agent from the table).

## 3. Timeline

- 11-26 to 11-27: the metadata library's L0 cuts, the T1 conformance suite, stages M and R (identity, reads that
  never empty a row). 11-28: K and K1 (a clip's identity). 11-29: stage G, write audit, B2, J1.
- 11-30: J2 (the JPEG reader) and J3a (the JPEG rewrite); the busiest day by merges (10). 12-01: J3c cut 1.
- 12-03 to 12-05: set-roots A to D (12-03, 12-04), the caption cuts 1 to 4 and clip-by-path cuts 1 and 2 (12-04),
  new-work-first and the log lines (12-05).
- 12-06: J3c cut 2a and 2b, P1 cuts 1, 2a and 2b (PNG, TIFF), the C1 census; 93 findings opened.
- 12-07: C1 cuts 1 and 2, On This Day cut 1, Workbench S1, then X1 to X5 (ExifTool leaves the product's reads and writes
  and its oracle moves to `tests/`).
- Decisions: 11-26 the 250k worker limit and the metadata library; 12-04 the caption field; 12-06 and 12-07 dark by
  default and the bundled fonts, old clip formats not read.
- No revert, no worker stopped by the owner (§5), no compaction.

## 4. The three most expensive episodes

1. **Workers past the commit point.** 109 of 179 worker runs (61%) went past it: 1,612M tokens, 1,208..3,624 USD, nearly
   all worker spend (§5). Earliest signal: the 2026-11-26 retro counted 25 of 48 (52%) and answered with a brief line;
   the same day the hook was raised to 250k. The cheaper path: make the commit point something the hook says, when the
   limit was raised. The count existed then.
2. **The format-byte cuts of 12-06.** The most expensive day (Opus 372..1,117 USD, §4), 93 findings opened, four of the
   six over-budget merges (J3c cut 2a, P1 cut 1, P1 cut 2b, the C1 census). P1 cut 2b has 17 rows including data #3833, a
   multi-page TIFF write that shifted bytes; its row says `live: 0`. Earliest signal: J2's decision (2026-11-29) to refuse
   what live files do not hold, which covered reads. The cheaper path: refuse a later-page TIFF with its sentence on the
   write too. Whether the census was in the brief before the build is not readable from these files (inference).
3. **A rule asked by one writer of several (12-04).** #3711 (set-roots, second round: the rule asked only by
   `settings.ignore_folder`) and #3745 (the title-under-caption rule refused by the PC page, not by the phone page or the
   server). Set-roots cut C was the largest merge of the window (1,731 added). Both fixes moved the rule into the write.
   Earliest signal: #3732 had put the caption rule in `save_photo` for one direction. The cheaper path: the brief lists
   every writer of the value (a grep), and the rule lives in the write they all go through.

## 5. Did the last retro's actions work

| Action | Target | This window | Kept |
|---|---|---|---|
| #3449, a frontend test on the write queue's one writer | second-round regressions 2, target 0 | not counted by the script; 0 by a ledger grep | kept |
| Commit at the first green test (brief line) | worker runs past the commit point, 25 of 48 (52%), target 1 in 4 | 109 of 179 (61%) | rewritten: the hook says it (action 1) |
| No action; #3450 ties a rebased branch | "no merge found" 45.1%, target under 10% | 5.3% (§5); 64 worker runs tied to no branch hold 22.3% | kept |

## 6. Actions

The owner chose all three proposed ("All three"); in DECISIONS 2026-12-07.

1. **Guard** (`.claude/hooks/context-budget.mjs`, `COMMIT_POINT` = 175k; `tests/frontend/context-budget.test.mjs`): the
   hook tells a coding worker after a tool call, from 175k of context, to commit what is green if its branch holds no
   commit of its own, then to finish or report. It says it and does not refuse a call. Metric: worker runs past the
   commit point, 61%, target 1 in 4 or fewer.
2. **Brief change** (CLAUDE.md, net zero): a decision on where a value is written lists its writers and readers first,
   and a rule on the value is asked in the one write every writer goes through. Metric: `wrong`/`data` rows where one
   writer of several asks the rule, 2 (a ledger grep), target 0.
3. **No action** on the format-byte cuts: the metadata phase is over. Metric: `data` rows in a branch whose defect has
   `live: 0`, 1, target 0. #3910 records that X5 piece 1 merged over budget with no reason line.

## 7. The instruction diff

- CLAUDE.md, 198 -> 198 lines: the readers rule becomes the writers-and-readers rule (one line); "about 53 KB" for
  ARCHITECTURE.md (68,360 bytes now) is corrected to about 68 KB.
- `tagpup-worker.md`, 128 -> 128: the 175k line now names the hook ("the context hook says so again at 175k").
- Net: 0 removed, 0 added in lines. The agent's proposed "delete A2's prose line" was not done: the line is kept, shortened,
  because the worker should still commit at its first green test before the hook speaks.
- The guard each relies on: the 175k commit point on `context-budget.mjs` and its test.

## 8. What to carry to other projects

A limit that is advisory in a brief and a hard number in a hook will be read as the hook's: when a ceiling is raised,
make the point that matters (the commit) a line the hook says at, or the brief's number goes unused. A rule asked in one
of several writers of a value is the same defect each time; the single place is the write all of them go through. A
size-budget hook must be checked against the merges the metrics script flags, or they drift apart unseen.
