# Retro 2026-12-30: the server installer, the admin redesign, and the cost of the work

## 1. Scope and trigger

Window 2026-12-19 16:44 .. 2026-12-30 (the trunk after the last retro, 7286e0f32, to 1f30a2359): connections per admin,
resource health, the HEVC playable copy, the phone's account and passkey link, confirm in place, six lows, the iCloud
shared albums, ffmpeg on the graphics card, the admin redesign (AR1-AR14) and after-admin, the server prework (U1-U6),
host tools, the service that installs itself (SI1-SI6), the storage view (SV1-SV4) and the first door-hardening units.
Trigger: phase end, before the hardening and Linux work resume; the owner asked for it. The question: what cost the most,
and what would have been cheaper? Then, at the owner's request, where the work's cost can be cut. Gathered by a fresh
session; the insights drafted by a fresh-context agent given only the data file, the timeline, the ledger, DECISIONS.md,
RETRO.md and the last retro.

## 2. Counted numbers

From `reports/retro-2026-12-30-data.md` (`tools/retro_metrics.py --since 2026-12-19 --until 2026-12-30`, untracked),
`reports/retro-2026-12-30-timeline.md`, and read-only counts of the ledger and the subagent transcripts this session.
The script counts whole days, so its totals also hold the 2026-12-19 merges before 16:44.

| | this window | last retro (2026-12-19) |
|---|---|---|
| merges into the trunk | 120 after 7286e0f32 (148 by whole days), 0 reverts | 51, 1 revert |
| cost (API list prices; the Fable models unpriced) | 2,192..6,363 USD; 15..44 USD a merge | 17..51 USD a merge |
| findings opened / closed / open at the end | 1,106 (4 data, 167 wrong, 932 low) / 1,132 / 2 | 381 / 385 / 1 |
| `wrong` + `data` rows whose Found names the owner using the app | 14 (13 + #5708) | 17 |
| merges adding over 1,200 lines | 3 of 144, each with its reason (largest 4,728, U1's locks) | 0 of 51 |
| main sessions | 28, 9 compactions; 23 peaked above 150k, 19 above 250k | 8, 0 |
| worker runs past 150k / past the commit point | 101 / 67 of 395; 1,165M / 970M tokens | 33 of 120 past the commit point |
| review share of review plus worker tokens | 22% | 21% |
| test files | 652 -> 745 (113 added, 9 deleted) | |
| commits touching only the findings files | 256 of 1,192 | |

By agent type (subagent transcripts, this session): worker 193 runs, 7.39M tokens a run, 102 past 150k; small worker 202,
0.75M, 0; orchestrator 39, 4.46M, 27; integration owner 112, 1.32M; reviewer 107, 1.06M; quick reviewer 67, 1.29M;
security reviewer 74, 0.83M. `wrong` rows each found (ledger, Found column): reviewer 33, integration owner 27, security
reviewer 26 (and 1 `data`), quick reviewer 8, media owner 8, views owner 7, files owner 5, data owner 3.

## 3. Timeline

`reports/retro-2026-12-30-timeline.md` has it by day. In short: 12-19 eve the browser-look guard (#5383) and two plans;
12-20 29 merges (resource health, connections, HEVC, the phone, confirm in place); 12-22..23 six lows, iCloud albums,
ffmpeg on the card, #5708; 12-24..25 the admin redesign in 29 merges, then the owner's walk (#5846-#5848, #5880);
12-27..28 the server prework, 15 merges; 12-29..30 host tools and SI1-SI6, then the storage view, the first hardening units
and #6187 in three merges. 47 DECISIONS rows dated in the window.

## 4. The three most expensive episodes (as drafted; the owner did not correct them)

1. **The server installer and host trust, one rule fixed again and again** (12-27..30): 21 merges, 404..1,179 USD and 265
   rows on 12-27..29; 8 rows say "second fix of #6047"; across the chain five places were each named the single owner of
   "no program from a folder the service's account may write"; #6187 took three merges. Earliest signal: #6047 (12-28) was
   already a second fix; #6156 had said GitHub's runner is an elevated administrator; #6185 measured its file growing from
   24 s to 292 s. The 8.3 short temp path had no earlier signal. Cheaper path: at #6047, stop until the plan names one owner
   of "may only administrators write this path". The third-fix check counts each parent row on its own, so a chain of
   second fixes never reaches it.
2. **The admin redesign, then the owner's walk of 12-25**: 29 merges, 222..629 USD, 152 rows; four `wrong` rows the owner
   found; Review folders alone 6 rows. Earliest signal: #5773 (AR5's review) named the two sources, a stored count and a
   live walk, and called the walk "too costly a page load"; its fix moved only the count. Cheaper path: fix both readers when
   the row closes.
3. **Convert and Make smaller dropped a clip's camera boxes** (#5708, `data`): two clips lost them for good; 15 plan and
   review rows. Earliest signal: #2856 (2026-11-12) and #3879 (2026-12-07) had measured ffmpeg's copy dropping those fields.
   Cheaper path: a write that replaces a file's bytes compares the reader's fields before and after.

## 5. Did the last retro's actions work

- **#5383, a page change merges only with a browser scenario test** (guard): `wrong` rows per owner walk, 12 (6 and 6)
  then; the one walk labelled in the ledger (12-25) found 4; target 3 or fewer, not met. Two of the four were server-side.
  Walks that found nothing leave no row, so "per walk" cannot be counted: kept, its metric rewritten (R3).

## 6. Actions (the owner took all thirteen; DECISIONS 2026-12-30)

The cap of three was lifted by the owner for this retro.

| | kind | change | metric this window -> target |
|---|---|---|---|
| R1 | guard | `add_findings` refuses a chain of second fixes (#6301) | rows citing an already-cited second fix: 7 -> 0 |
| R2 | guard | Convert and Make smaller keep the original when a field is missing from the copy (#6302) | `data` rows the owner finds: 1 -> 0 |
| R3 | no action | #5383 kept; metric: `wrong` + `data` rows whose Found names the owner | 14 -> 7 |
| R4 | guard | a worker stops at the commit point and is relaunched fresh; an orchestrator at 150k (#6303) | 970M tokens -> under 400M; 27 of 39 -> 5 |
| R5 | delete | the integration owner's charter under 25,000 bytes (#6304) | 108,072 bytes -> under 25,000 |
| R6 | brief change | a review files a `low` only with a live count above 0; integration reviews only a branch across two domains | lows 938 -> under 400; integration runs 112 -> under 50 |
| R7 | guard | the main session's no-launch line 250k -> 200k (#6305) | sessions above 250k: 19 of 28 -> 5 |
| R8 | decision + change | the whole suite runs here at each stage end; GitHub nightly only, the release after a green nightly; MAX_JOBS raised (#6306) | end check 65-85 min -> 15 min |
| R9 | guard | a merge adding test files net says `Tests added:` or `Lifted:` (#6307) | +93 -> +20 |
| R10 | brief change | a findings row is committed with its fix or by `--take`, never alone | 256 commits -> under 80 |
| R11 | script | `retro_metrics.py` names every agent type and its yield (#6308) | "other" 11.0% -> 0 |
| R12 | brief change | the quick reviewer runs only on a `wrong`/`data` fix round | 67 runs -> under 25 |
| R13 | guard | `affected_tests.py` always names the text-scanning guards (#6309) | 5 after-merge fixes -> 0 |

## 7. The instruction diff

- CLAUDE.md: 205 -> 199 lines. Changed for R6, R8, R10, R12. Removed: the retro-skill pointer (the skill's own description
  says when), the memory-handoff sentence (the handoff is loaded every session), and four rules rewrapped from their
  narrow first draft.
- `.claude/agents/tagpup-quick-reviewer.md`: when it runs (R12), one line.
- MEMORY.md: the two 2026-12-30 handoffs folded into this retro's handoff.
- The guards' own lines (R1, R4, R7, R9, R13) and the charter cut (R5) land with their units.

## 8. What to carry to other projects

- A check that counts "the third fix of one place" by parent row misses a chain of second fixes; count by the chain's root.
- The cost of agent work sits in the long runs: every call past a context line re-reads all of it. A hard stop with a
  handoff note at that line is cheaper than a warning.
- A review's yield is countable from a findings ledger that names its finder; count it per reviewer type before adding one.
- A charter loaded by every run of an agent is paid on every call; keep it the size of the others and put reference tables
  in a document the agent opens when it needs them.
