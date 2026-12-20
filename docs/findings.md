# Findings

This file records every review finding, bug report and known problem: what was found, and where it stands. A finding that exists only in a conversation gets lost, and a decision that is not written down gets made again.

**This file holds the open findings.** A closed row (status starting `fixed`, `built`, `decided`, `closed`,
`accepted`, ...) is moved, byte for byte and with its number, to
`history/findings_closed_0001-0250.md` and so on ([index](history/README.md)) -- one file per 250 numbers.
A reference such as "#726" is found by its number there. The owner's decisions are collected in
[DECISIONS.md](DECISIONS.md); the rules that came out of findings are in [INVARIANTS.md](INVARIANTS.md).

- **Add a row when something is found**, before fixing it.
- **Severity** *(owner, 2026-10-09; CLAUDE.md, "Keeping the project small")*: start the Finding with `data:` (can lose or
  corrupt data), `wrong:` (a wrong result the owner sees) or `low:`. Only `data` and `wrong` block a merge; `low` rows are
  batched. Older rows carry none.
- **Status** is one of:
  - `open`
  - `fixed`: give the commit, by its hash or, for a row added in the same commit, its subject.
  - `not reproduced`: say what was tried.
  - `left as is`: say why.
  - `tabled`: say until when.
  - `planned`: give the phase in [ARCHITECTURE.md](ARCHITECTURE.md).
  - `watching`: nothing to do until it is reported again or reproduced *(owner, 2026-11-02)*. The row is moved by
    `tools/add_findings.py --watch N "why"` to [watching.md](watching.md): not counted open, not brought up in a report;
    **read watching.md when an issue is reported**, to see whether it is one of those. A reproduced one goes back here by hand.
- **Queued work** *(owner, 2026-11-24)*: a row whose Finding starts `work:` is work to do or in flight, kept here instead
  of a prose handoff. It never blocks a merge and `--open` does not list it; `tools/add_findings.py --work` does. Its status
  is `queued`, `claimed: <branch> <date>` (`--claim N`, refused when already claimed, closed or blocked; a claim over a day
  old whose branch has no commit in the last day is shown STALE and may be claimed again) or `blocked: #NNNN` /
  `blocked: owner decides <question>`; it closes (`fixed:`, `decided:` ...) and is archived like any row.
  `--note N "text"` appends a dated line to `work/N.md` (never rewritten); closing the row moves the notes to
  `history/work/N.md`. A branch's `B-n` row has no notes: `--take` it first.
  **Who does what**: the main session claims, on the trunk, before it launches a worker (`--claim N --branch <the
  worker's branch>`, committed); a claim made inside a worktree edits this table and conflicts on merge. A worker only
  notes (`--note N`), which writes a file of its own and merges cleanly, and records in a note what did not work and any
  follow-up. When it finishes, its last note is `metrics: agent=<type> model=<m> effort=<e> turns=<n> review-rounds=<n>`,
  so a phase end can tell whether a worker's size and effort paid off (a convention, not parsed). `--work` lists the rows
  that can be started first (`queued`, then `claimed`, then `blocked`; a row blocked on a closed `#NNNN` is shown
  UNBLOCKED and listed with the queued). A session starts with `--work`, not a handoff memory; a handoff is written only
  when a session must stop right now, and says so.
- **Decisions the owner makes** are marked *(owner, date)*. Don't reopen them without a new fact.
- **Never put real names here.** The library is photographs of real people.
- **Numbering is the main session's.** A worker does not number rows into this file (two branches that both do collide on
  merge). It writes `| ? |` rows with `tools/add_findings.py rows.md --branch-file docs/findings_pending/<branch>.md`
  (provisional `B-1`, `B-2`; never write a `B-n` into code or a commit message) and the main session, merging the branch,
  runs `tools/add_findings.py --take docs/findings_pending/<branch>.md`, which numbers the rows after the highest number
  in this file **and the archives**, and removes the file. `tools/add_findings.py --status N "fixed: abc"` sets a status
  (in the archive if the row is there); `--archive` moves the rows whose status closed.
- **A merge carries its own rows** *(retro 2026-12-10, #4267)*: no findings-only commit after it. The main session runs
  `git merge --no-ff --no-commit <branch>`, then one `tools/add_findings.py --take docs/findings_pending/<branch>.md
  --status N "fixed: <the branch's commit>" ... --archive`, stages docs/findings.md, docs/history/ and the removed
  pending file, and commits the merge: its rows numbered, its rows closed and archived in the commit that brings the fix.
  A finding recorded before its fix (a review's, a bug the owner hit) is still a commit of its own.

Findings fixed before 2026-09-23 are in the git log (`git log --grep="^fix"`). This file starts with what was still open or decided on that day.

| # | Found | Finding | Status |
|---|---|---|---|
| 5383 | 2026-12-19 retro | work: the retro's action (DECISIONS 2026-12-19, "1: browser-look guard"): a merge into the trunk whose branch changes a page (`web/**`) is refused unless the same branch adds or changes a scenario test that opens the page in Chromium (`tests/*_in_a_browser.py`, as `tests/test_a_stranger_sees_the_shared_page_in_a_browser.py` does), so the worker's "looked at in a real browser" rule (`.claude/agents/tagpup-worker.md`, "Show it working") is enforced at the merge, not asked of the report. The single place: the `commit-msg` hook that already judges every merge commit (`.claude/hooks/merge-budget.mjs`, `.githooks/`), so the tagpup-stage workflow's merge and a hand merge meet the same rule; its test file covers a refused page merge, an accepted one, and a branch touching no page. Then the worker rule's prose shrinks to one line naming the guard. user action: the owner's walks of the installed gather page found 12 wrong rows (#5252-#5262, #5308-#5313) no review caught. | built: b762983a6 (merge-budget.mjs refuses a merge that changes web/ without a tests/*_in_a_browser.py; a trunk merged into a working branch skipped) |
| 5386 | 2026-12-19 owner question (views owner, read-only) | wrong: a folder's photos analysed once keep their saved people chips for ever: after the owner names faces, Start Photo Analysis again skips every photo already analysed (tagpup/jobs/suggestions.py:596-597 `_succeeded`), and no writer clears a `suggestions` row but the photo's deletion (tagpup/store/schema.py:290), so the newly named person is never offered on them. user action: name a face in a folder, then Start Photo Analysis again. | fixed: c3d041c28 (Start Photo Analysis re-analyses a photo whose saved people stamp is older than the gallery) |
| 5387 | 2026-12-19 owner question (views owner, read-only) | low: Auto-Apply AI Suggestions, the bulk accept of a selection, is off in every library view (web/tagpup/verbs.js:100-104, "works on a folder opened from the disk"), and a folder the library holds now always opens as a view, so the verb is reachable only for a folder the library does not hold. user action: open any held folder and select photos. | decided: owner 2026-12-19 chose #5386 + #5388 for folder suggestions; Auto-Apply in library views not chosen, not built |
| 5388 | 2026-12-19 owner question (views owner, read-only) | low: a photo never analysed shows no AI Suggestions box and no hint that Actions > Start Photo Analysis is the step (web/tagpup/suggestions.js:566-573); the owner looked for the folder's suggestions and did not find how to start them. user action: open a held folder's photo before any Suggest run. | fixed: 7e103ff9a (a never-analysed photo's AI Suggestions box says where to start, with a button) |
| 5389 | 2026-12-19 owner-views, #5388 review | low: after #761's refusal (status error) a never-analysed photo's box still says "No suggestions yet. Start them from Actions > Start Photo Analysis" beside the status line's refusal; a press is refused again with the same sentence. user action: Start Photo Analysis in one library while another library's run holds the card, then open a photo. | decided: the status line says why; nothing to change (views owner, 2026-12-19) |
| 5390 | 2026-12-19 review of #5383 | wrong: the page rule judged only a merge made on the branch `main`, but the tagpup-stage workflow merges on a branch of its own (claude/merge-1218) and pushes to origin main, so the rule never fired on it. user action: a stage merge of a web/ change with no browser test. | fixed: the rule skips only a merged ref already contained in main or origin/main (a trunk merged into a working branch), every other merge is judged; the test fails on the old hook (merge on a branch not named main was accepted) |
| 5391 | 2026-12-19 review of #5383 | low: the test "only a merge into main is judged" carried no page on its merged branch, so it passed with the exemption removed. user action: none (test only). | fixed: a web-only branch merged on a branch not named main is refused, main carrying a web change merged into a working branch is accepted |
| 5392 | 2026-12-19 owner request (Integration) | low: the sign-in page's Continue with Google button carried no Google mark, which Google's sign-in branding wants (web/signin/signin.js showProviders). user action: open the sign-in page with Google set. Fixed: the four-colour "G" (web/common/icons/google-g.svg) on a white chip left of the label; tests/test_the_google_button_carries_its_mark_in_a_browser.py fails on the old code first. | fixed: this branch |
| 5393 | 2026-12-19 worker, #5386 | low: the page keeps its own copy of when a folder has nothing to analyse (web/tagpup/suggestions.js:71-79 `somethingToSuggest`, "the server's _succeeded"), which no longer agrees with the server's rule (tagpup/jobs/suggestions.py `_done`: a photo analysed with other people than the library knows now is analysed again). In a library view the button is always on, so a held folder is unaffected; a folder the library does not hold (a look) whose photos are all analysed keeps Start Photo Analysis disabled, so a person named since is not offered on its photos. user action: open a folder the library does not hold, Start Photo Analysis, name a face of another folder on the Faces page, open Actions on the first folder again. | fixed: e96eb0331, the page asks no copy of the rule; tests/test_a_photo_never_analysed_says_where_to_start_in_a_browser.py failed on the old page (True is not false) |
| 5394 | 2026-12-19 worker, #5386 | low: decided in the fix: a suggestion saved before suggestions carried the people stamp (`people_known` in suggestions.raw) counts as made with other people, so each such photo is analysed once more at its folder's next Start Photo Analysis (never automatically), and while that run waits for the card its line still counts them done (start's count is of photos with a suggestion; the run's count drops to the photos left once the model is ready). live: 2,599 rows over the six libraries (583, 546, 0, 239, 67, 1,164), counted read-only 2026-12-19. | decided: pre-stamp rows are analysed once at their folder's next Start, never automatically; live 2,589 succeeded rows without people_known (owner count 2026-12-19) |
| 5395 | 2026-12-19 reviewer of #5386 | low: record_detected (tagpup/services/faces.py:909) names a newly detected face from the photo's person keyword (name_source 'keyword'), which faces.for_named_matrix includes, so a saving Suggest run could move the people stamp and have folders analysed once more. live: 0 (faces with name_source 'keyword' in all six libraries, reviewer count 2026-12-19). | decided: no live instance; a keyword-named face is a named face, by design |
| 5396 | 2026-12-19 reviewer of #5386 | low: the people stamp (tagpup/services/suggester.py _stamp_of_people) took the tag of every person the tree files (`_tags_by_id`), not only those with a named face in the gallery (photo_index 425 against 309), so adding a person with no face had every folder analysed again for nothing. Fixed: the tags only of the people the gallery's named faces name, from the read the stamp already has; tests/test_suggest_offers_a_person_named_since.py test_a_person_added_with_no_face_named_changes_nothing_to_analyse failed on the code before (`[] != ['a.jpg', 'b.jpg', 'c.jpg']`). live: 116 people with no named face in photo_index (reviewer's 425 - 309). | fixed: 0099d6986 |
