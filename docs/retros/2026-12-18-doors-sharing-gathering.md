# Retro 2026-12-18: the doors, sharing, albums, Faces and event gathering

## 1. Scope and trigger

Window 2026-12-11 .. 2026-12-18 (the trunk from its re-rooting at the first public release, 7794376cb, to aaa69d85a).
Phase end: the logins and the doors, collections and public sharing, albums, the Faces page, event gathering and its
follow-up, all merged and installed (20261218-160649-aaa69d85a). The question: what cost the most, and what would have
been cheaper? The owner's own question: much of this work was run from the desktop app's Code tab and some from the
VS Code chat; how did it go overall? Gathered by the session that merged the last batch; the insights were drafted by
a fresh-context agent given only the data file, the timeline, the ledger, DECISIONS.md and RETRO.md.

## 2. Counted numbers

From `reports/retro-2026-12-18-data.md` (`tools/retro_metrics.py --since 2026-12-11 --until 2026-12-18`, untracked) and
`reports/retro-2026-12-18-timeline.md`. Two script fixes were made first, each with its test: the app that ran a
session (the transcripts' `entrypoint`), and a trunk whose history begins in the window counted from its first commit
(it had counted from the empty tree: 5,025 findings "closed" instead of 759).

| | this window | last retro (2026-12-10) |
|---|---|---|
| merges into the trunk | 98, 0 reverts | 59 |
| cost (API list prices) | 2,179..6,475 USD; 22..66 USD a merge | 8..24 USD a merge |
| findings opened / closed / open at the end | 749 (24 data, 188 wrong, 533 low) / 759 / 1 | |
| escapes to the owner (rows whose Found names the owner) | 10, all wrong | |
| review share of review plus worker tokens | 8% | 8% |
| merges adding over 1,200 lines | 20 of 98, each with a reason line | 0 of 59 |
| main sessions' share of all tokens | 49.1%; average context a call 219k | 26.2%; 175k |
| main-session compactions | 17, all auto, in 15 of 52 sessions, nearly all at about 367k | |
| worker runs past the commit point | 75 of 147 (51%) | 42% |

By app (data file, BY APP): the desktop app's Code tab ran 50 main sessions and 229 subagent runs, 92% of tokens,
1,978..5,887 USD; the VS Code extension ran 2 sessions and 38 subagent runs, 8%, 202..587 USD, both on 2026-12-18, one of
them this retro. The VS Code work is in effect one session (the last batch: 6 merges, one review each and a quick
follow-up on two, 0 compactions, peak context 348k, one merge pushed with its own `wrong` row still open). The record
cannot compare the apps: the desktop sessions built a week of features, the VS Code session ran one day of follow-up and
removals; task, day and a sample of one are confounded, and both apps load the same CLAUDE.md, hooks and agents.

## 3. Timeline

`reports/retro-2026-12-18-timeline.md` has it by day. In short: 2026-12-11 re-rooted public repository, the whole suite
moved to GitHub nightly, the doors (16 merges); 2026-12-12 usage, collections, share links, Faces tabs (28); 2026-12-13
UX review, Favorites, shared collections, albums cuts 1-4 (10); 2026-12-15 event gathering F1-F8, G1, G4, D1, T1, albums
hidden (15); 2026-12-16 G2, O1, D2, N1 and small features (13); 2026-12-18 T2, R1, then the settle, the folder window,
door-bound, Takeout and By month removed, Create folder, the pages' open flag (16). Escapes: #4366-#4370 (2026-12-11, the
remote door), #4735-#4737 (2026-12-14, collections and the slideshow), #5038 and #5048 (2026-12-18). 24 DECISIONS rows.

## 4. The three most expensive episodes (as drafted; the owner did not correct them)

1. **The event gathering wave, 2026-12-15/16.** 28 merges, 11 over budget; 278 event-gathering rows, 9 data and 64 wrong.
   Earliest signal: the same data defect (a held file let go while still needed) recorded four times across parallel
   cuts on 2026-12-15 (#4894, #4895, #4905, #4910), RETRO.md's "rule broken twice" trigger mid-wave. Cheaper path: at the
   second row, one owner and a guard for the held file's release before the next cut merged; units cut to the budget,
   where the `Over budget:` line had become routine.
2. **Features built, then taken back.** The Google Takeout reader (+1,293 lines, 19 rows) and By month (8 rows), removed
   2026-12-18 (-2,140 lines); albums cuts 1-4 hidden two days after. Signals: Takeout's review recorded `live: 0` (#4805,
   #4806) and no DECISIONS row chose Takeout before the row removing it; By month's #5006 counted 39 months in one event
   gathering and closed `decided`, reversed by the owner the same day (#5048). Albums: mostly the cost of learning.
   Cause: the live-count rule is prose, and a new capability's live count is 0 before it exists.
3. **#5038, 644 off-date files pulled into a live gathering.** Earliest signal: the same #5006, hours earlier, whose text
   says a OneDrive folder chosen whole "spans many months"; a live count contradicting the plan's premise (an event is
   around one date) was closed `decided` rather than raised. The same shape on 2026-12-11: a sibling fenced out of
   #4368's brief came back as the owner's #4370.

## 5. Did the last retro's actions work

- **#4266, worker tokens tied to a merge** (guard in the tool): not tied 47.4% then, 21.3% now (297.7M of 1,399.8M);
  target under 10%: not met. Kept.
- **#4267, a merge carries its own findings rows** (delete): findings-only commits 24% then, 20.4% now (204 of 999);
  target 1 in 10: not met. The count does not split a branch's own findings commits from one after a merge; kept, and
  the script should split them.

## 6. Actions (the owner chose 1, 2 and 3 of four; DECISIONS 2026-12-18)

1. **Guard** (#5058): `plan-first.mjs` refuses a worker launch from a main session above 250k of context. Metric:
   main-session compactions 17, target 0; main sessions' share of tokens 49.1%, target under 30%.
2. **Guard** (#5059): a worker launch for a plan unit is refused unless the plan cites the owner's decision for that
   unit. Metric: features merged then removed or hidden, 3, target 0.
3. **Guard** (#5060): the `commit-msg` hook accepts `Over budget:` only for a branch removing at least what it adds, or a
   unit its plan marks uncuttable. Metric: merges adding over 1,200 lines, 20 of 98, target under 5.

Not chosen (the cap of three), for the next retro: a `decided` close of a finding whose live count contradicts its
plan's premise goes to the owner first (episode 3).

## 7. The instruction diff

- CLAUDE.md: 200 -> 198 lines. The live-count line and the migration line each fold to one line; the stale "three live
  libraries" goes (there are six); the feature brief now names the owner's decision of its plan unit (#5059, until its
  guard lands and the line names it).
- MEMORY.md: 82 -> 55 lines. 28 per-feature handoff pointers of 2026-12-10..16 fold into one memory
  (`phase-2026-12-11-16-features-shipped`), their files kept.
- Agent definitions: unchanged until the guards land.
- Net: -29 lines of instructions loaded every session.

## 8. What to carry to other projects

- A metrics script that assumes the history starts before the window miscounts a re-rooted repository by orders of
  magnitude; check the window's base before reading any total.
- "Which app ran the session" is in the transcripts (`entrypoint`); a comparison of apps needs the same kind of work in
  each, or it compares the work.
- A gate on live counts cannot stop a new capability (its count is 0 before it exists); the gate is the owner's decision.
- An escape hatch with only a reason line (`Over budget:`) becomes routine under a deadline wave; narrow it to the cases
  that cannot be cut.
