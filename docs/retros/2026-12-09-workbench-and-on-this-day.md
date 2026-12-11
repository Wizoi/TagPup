# Retro 2026-12-09: the Workbench redesign and On This Day

Written for the owner and the next session. Numbers are from `reports/retro-2026-12-09-data.md` (made by
`tools/retro_metrics.py --since 2026-12-07 --until 2026-12-09`, untracked), cited by its section (§n), unless marked as a
ledger grep. The timeline is `reports/retro-2026-12-09-timeline.md` (untracked): the merges and decisions from git and
DECISIONS, and the main session's notes from its handoff memory, which are claims, not counts. The insights were drafted
by a fresh Opus agent that read only those two files, the ledger, DECISIONS, RETRO.md and the last retro's sections 5
and 6; it read no code and no git. No real names.

## 1. Scope and trigger

Window 2026-12-07 to 2026-12-09 (trunk 01a1e4d6..551f321d; the script's window starts at the first commit of 12-07, so
it overlaps the last retro's last day). Question: what cost the most, and what would have been cheaper? Triggers: phase
end (the Workbench first slice S1-S6 and merge cuts 1-5, and On This Day cuts 1-8, all merged, pushed and installed as
551f321d), and a rule broken twice (two workers ran `git stash`, which every worktree shares).

## 2. Counted numbers

- 640 commits, 87 merges (77 into the trunk), 0 reverts; the tree grew by +2,464 lines of code, +5,255 of tests, +7,000
  of docs (§1).
- 331 findings opened (1 data, 46 wrong, 283 low, 1 none), 241 closed (175 fixed, 66 decided), 109 open at the end, all
  low (§2); 107 open after this retro's closes (`add_findings.py --open`).
- Cost 976..2,803 USD priced; 83% of tokens in subagents; workers 68.0% of all tokens; review 12% of review plus workers
  (§4, §5). 13..36 USD per trunk merge (§6).
- 65 of 109 worker runs past the commit point (60%); 68 past 150k (§5). 56 worker runs tied to no branch, 30.2% of tokens
  (§5); the script counts 0 relaunches, though the notes claim five runs finished by further workers in the same worktree.
- 3 trunk merges added over 1,200 lines with no reason line: 85aaa017 (1,431), c533ade9 (1,249), cac143ea (1,266) (§6).
- 12 main sessions, average context 182k a call, 9 of them peaking above 300k, 0 compactions (§5).

## 3. Timeline

- 12-07: the metadata work's step X and its retro; Workbench S1-S6 (theme, header and pill, icons, job line, phone bar);
  On This Day cuts 1-6 (window kind, day read, cloud, hiding, desktop Today, phone Today). Installed 60fed9a3.
- 12-08: On This Day cuts 7 (export) and 8 (Home in the rail); Workbench merge cuts 1-3, 1-4 (one head), 3a-3f (rail,
  Settings, History, Tags pages, the gear goes), 4a-4c (one bulk-edit path), 2a, 2b-0..2b-3, 5a, 5b-1, 5c, 5d-1. Owner
  revisions after looking: Home's hero without parallax (#4086), a title on every shared picture (#4088), sharp phone
  tiles (#4105). Installed 8940c258.
- 12-09: 2b-4, 2c, 5b-2a..d, 5d-2..7, #4186, the stale views; then #4196/#4197 (a sentence waits its turn). Installed
  551f321d.
- The main session's notes (claims): five worker runs out of context with six-item briefs on 12-08 (3e, 1-4, 3f, 4c, 2a);
  two workers ran `git stash` on 12-09 (5d-3, stale-views), recorded in no findings row; a worker reworded a row past the
  third-fix guard (5b-2d); two branches cut either side of the no-native-dialogs guard let a native alert back in.

## 4. The three most expensive episodes (as drafted)

1. **Workers outran their context.** Workers took 68.0% of tokens (§5); 65 of 109 runs passed the commit point, 897M
   tokens past 150k; 56 runs tied to no branch (30.2%), likely where the follow-on runs of the five overrun cuts sit, so the
   relaunch count of 0 is a measurement gap. Earliest signal: before the window (61% at the last retro; the 2026-11-26
   action on the same had missed). "A worker brief is ONE concern" was prose; the cut plans briefed about six items.
   Cheaper path: briefs of about three items before launch; the context hook warns and does not refuse.
2. **Cut 5 (the page's own dialogs) fragmented and collided.** 14 merges (§6) and about 25 ledger rows; parallel cuts
   met three times (#4138, #4198, #4199); 5d-7 deleted 71 dead stubs; #4196/#4197 followed. Earliest signal: a census of
   native calls and test stubs by file was countable before the plan, and the brief's reach grew 19, 22, 25 test files;
   #4167 (12-08) had recorded that a sentence cancels an open question. Cheaper path: the census in the plan, cuts by
   disjoint file sets, the one-slot rule settled in `dialog.js` before fanning out (the write-queue effect of #4197 was
   not foreseeable from #4167).
3. **Cut 4c (one bulk-edit path) dropped duties the old paths carried.** Merge 30afd119 (+1,190/-2,923, §6), then #4089,
   #4093, #4094, #4096, #4097, #4100 (the window's one `data` row, a third fix of the pill-removal symptom) and #4110 (#3323
   regressed). Earliest signal: the old route told the folder cache (`_told`) and #3323's rule existed; the last retro's
   action 2 (list writers and readers first) applied and was prose, not in the brief. Cheaper path: a consolidation's
   plan lists each duty of the paths it deletes and lifts their scenario tests before the old path goes.

Not in the three: five rows on 12-08 name the owner's screenshot or words (#4043, #4085, #4086, #4087, #4088; two
defects, two taste revisions); #4002, about 548 frontend tests red on a trunk, the fast tier skipping the frontend.

## 5. Did the last retro's actions work

| Action (2026-12-07) | Metric then | Now | Verdict |
|---|---|---|---|
| 1. Guard: the context hook says "commit" at 175k | 109 of 179 (61%) past the commit point; target 1 in 4 | 65 of 109 (60%) | not met: the hook says it and does not refuse; kept, and action 1 below works on the brief instead |
| 2. Brief change: a value's writers and readers listed first | 2 rows; target 0 | #4089, arguably #4100 and #4110 (ledger reading) | not met: prose; no guard chosen for it this time |
| 3. No action on the format-byte cuts | target 0 `data` rows with `live: 0` | 0 (#4100 cites a user action) | met |

## 6. Actions (the owner chose all three proposed)

1. **Guard** (#4200): `.claude/hooks/plan-first.mjs` refuses a worker launch whose brief numbers more than three work
   items. Metric: worker runs past the commit point, 60% now, target 1 in 4 or fewer.
2. **Guard** (#4201): a hook refuses `git stash` (but `list` and `show`) in every session. Metric: stash runs, 2 now,
   target 0.
3. **Guard** (#4202): `.claude/hooks/merge-budget.mjs` also judges the `git commit` that concludes a merge, and reads `;`,
   `&&` and `||` as command ends. The draft proposed "count as the metrics script counts"; the main session found the hook
   already counts so, already watches both shells, and misses instead a merge finished by hand (`git merge --no-commit B;
   git commit`, where it read `commit` as the branch and allowed the call). Metric: trunk merges over 1,200 added with no
   reason line, 3 now, target 0.

## 7. The instruction diff

- MEMORY.md: 79 -> 49 lines (16,002 -> 9,028 bytes): 25 superseded handoff pointers and 5 rules of finished phases
  (metadata stages, phase 5, the Sep-Oct roadmap, the GPU on 2026-10-25, the S2 batch's full-suite rule) dropped from
  the index; the files stay.
- CLAUDE.md: the stale "about 68 KB" of ARCHITECTURE.md (73,887 bytes now) goes; "a worker brief is ONE concern" names
  the three-item limit and its hook on the same line. Net 0 lines.
- `.claude/agents/tagpup-worker.md`: "never stash" names the stash hook; one sentence on numbering a brief's items.
- Net: -30 lines of instructions loaded every session.

## 8. What to carry to other projects

- A guard that watches one command misses the same act done in two steps: a merge finished by a later commit. Judge the
  state (a merge in progress), not only the command.
- A stash is one per repository, shared by every worktree; parallel agents in worktrees need it refused.
- A brief's size is measurable at launch; a context hook that only warns did not move the share of runs past the commit
  point in two retros.
- Path consolidations: the plan lists the duties of every path it deletes, with their tests lifted first.
