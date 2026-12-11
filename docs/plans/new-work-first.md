# New work first: what is new in a folder is indexed before what is only re-checked or caught up
Status: BUILT 2026-12-05: cut 1 merged (96060c5d), cut 2 merged (17a5ffe6)
Live count: counted 2026-12-05 from each library's last sync (`sync_state`): photos with no row 0 in all six; stale 19
(photo_index); owed a fingerprint 4 (youth-orchestra); no vector, never examined 0. The order matters when a share arrives or a
folder is added (hundreds of new photos beside a few re-checks), which is a user action, not a standing count.
Domains: Files (the indexer's order, sync's hand-off); Data (the one tier function beside `owed`); Integration (the
queue's pick); integration reviews the seams. Owner, 2026-12-05: new folders and files first, in the queue and inside a
run; three tiers.

The tiers (owner, 2026-12-05), first to last: 1. a photo with no row (new, a new folder's files too); 2. a photo whose
file changed (`owed` reason STALE); 3. background catch-up (NO_VECTOR, UNEXAMINED, NO_FINGERPRINT). Within a tier the
walk's order, so nothing is shuffled that did not need to be.

| Mechanism | The ONE place it lives (module, function) | Its owner | New or existing |
| a photo's tier, from its `owed` reasons (None: no row) | `tagpup/store/photo_fingerprints.py` `work_tier(reasons)`, beside `owed`, the one answer of what the index owes | Data | new, small |
| the order a run works its photos | `tagpup_cli.py` `index`: `images_to_process` stable-sorted by `work_tier` (no row = tier 1), once, before the read-ahead; clips as now, after the photos | Files | existing list, one sort |
| the order the queue runs its jobs | `tagpup/jobs/indexing.py` `IndexQueue.start(..., new=False)`: a job holding files with no row waits ahead of the jobs that do not, FIFO inside each; a run under way is never stopped; `_missed` re-queues keep their flag | Integration | existing queue, one field |
| who says a job is new | the callers: `library_actions.add` (a folder added is new by definition) and `Runtime.sync` (`new_folders` > 0, the count sync already makes) | Integration / Files | existing counts, reused |

Not built: a tier for folders in sync's list (the indexer sorts every folder's photos of a batch together, so a folder's
position in `new_folders` changes nothing); no new setting; nothing stored.

Steady-state writer: a photo added or changed afterwards: the watcher's sync (`Runtime.sync`) queues its folder with
`new` set from its own count, and the run sorts by tier. No command run, nothing to backfill.
One-offs: none.
How it fails: a run stopped half way leaves the same photos owed as before (the sort changes only the order, never what
is owed); two syncs at once de-duplicate as now; a folder asked for while it runs is `_missed` and queued after, new
or not by what asked; a share that does not answer is refused before it queues, as now. A tier-1 stream cannot starve
the rest for long: a batch is finite and the queue holds only what was asked.
Cuts: (1) Files worker, with the Data owner reading: `work_tier` + the sort in the run + a scenario test (new, changed
and caught-up photos in one folder come out new, changed, caught-up; clips after photos; the same photos done as
before). About 150 lines. (2) Integration worker: the queue's `new` flag, the two callers, a scenario test (a re-check
waiting, a folder added: the added one runs next; a running job is not stopped; two new jobs run in the order asked).
About 150 lines. Each one concern, each far inside the branch budget.
