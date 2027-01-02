# Plans for features across two domains

A feature that touches two domains has a short plan here before any worker starts (DECISIONS 2026-11-13, the retro
amended; #2925). Convert was briefed as two halves the same morning, and a script and a service were built for one
mechanism. Each worker launched for the feature cites the plan as a line `Plan: docs/plans/<name>.md`;
`.claude/hooks/plan-first.mjs` refuses a `tagpup-worker` launch naming two `Domain:` lines, or the integration owner,
without one. The plan is written by the main session with the owners of the domains it touches, and committed before
the first launch. It is a page, not a design log: what it decides, not how it was argued.

A unit is built only on the owner's decision (DECISIONS 2026-12-18; #5059: the Takeout reader was a unit of an approved
plan that no decision chose, removed three days after it was built). The plan says it in one line a unit, or one line for
several: `Decision for <unit>[, <unit>...]: <evidence>`, the evidence holding a date: a DECISIONS row's (`DECISIONS
2026-12-15`) or the owner's words quoted with theirs (`owner, 2026-12-16: "yes, the phone queue too"`). A worker's brief
names its unit in a line `Unit: <id>` beside its `Plan:` line, and `plan-first.mjs` refuses the launch when the plan it
reads has no dated `Decision for` line naming that unit (a brief with no `Unit:` line is refused too). Approving the plan
as a whole is not a unit's decision: write each unit the owner chose. A unit id holds no colon: in a `Unit:` line as in
a plan's, the text after one is a note (`Unit: Cut 3: the tabs` is `Cut 3`). A plan's line may list units with commas,
`and`, `&` or `/`, may be a list item or bold (`- **Decision for F1:** ...`), and its date may wrap onto the next two
lines of the paragraph.

A unit is cut to merges of about 2,000 added lines; the merge budget (`.claude/hooks/merge-budget.mjs`) accepts an
`Over budget:` line only for a branch that removes at least as many lines as it adds, or for a unit the plan marks
`Uncuttable for <unit>: <reason>`, cited in the merge message by its `Plan:` and `Unit:` lines (DECISIONS 2026-12-18;
#5060).

Copy this outline into `docs/plans/<feature>.md`:

```
# <Feature>: <one sentence: what the owner can do afterwards>
Live count: <rows or cases in the three libraries, counted read-only, with the date>
Domains: <the owners it touches>; integration reviews the seams

| Mechanism | The ONE place it lives (module, function) | Its owner | New or existing |
| <e.g. write a clip's tags> | <tagpup/services/...> | <Files> | <existing: reuse> |

Decision for <unit>, <unit>: <DECISIONS yyyy-mm-dd, or owner, yyyy-mm-dd: "their words">  (one line a decision)
Uncuttable for <unit>: <why no cut into merges within the budget leaves the trunk whole>  (only where it is so)

Steady-state writer: a photo or clip added or changed afterwards: which writer keeps it right, with no command run.
One-offs: each script (or CLI command) run once, the service it calls (never its own copy of the mechanism), its dry
  run, and the count at which it is deleted (its dry run says 0 left).
Cuts: the merges in order, each worker's brief (one domain each), each within the branch budget.
```

A row with two places for one mechanism, or a one-off that does the work itself, is the plan's defect: fix the plan
before any worker starts.

## The plans and where they stand

Checked against the trunk on 2026-12-09: a cut is called built only with a merge or commit hash seen in `git log`,
named in the plan's own status line. This table is the one place to read what is left.

| Plan | Status | What remains |
|---|---|---|
| [albums.md](albums.md) | approved 2026-12-13, building | cuts 1-4 |
| [advanced-filtering.md](advanced-filtering.md) | shelved after cut 1 (owner, 2026-12-09) | nothing, unless the owner asks again |
| [bulk-write-connections.md](bulk-write-connections.md) | built | nothing |
| [camera-column.md](camera-column.md) | built | nothing |
| [clip-by-path.md](clip-by-path.md) | built; cut 3 optional | cut 3 posters by path (optional, not asked) |
| [clip-date-from-name.md](clip-date-from-name.md) | built; one-off ran and deleted | nothing |
| [clip-date-in-quicktime-headers.md](clip-date-in-quicktime-headers.md) | built; one-off ran and deleted | nothing |
| [clip-identity.md](clip-identity.md) | built; the K1 one-off ran and was deleted (dry run 0 left, 2026-12-10) | nothing |
| [date-undated-by-folder.md](date-undated-by-folder.md) | closed | nothing |
| [dialogs-keyboard.md](dialogs-keyboard.md) | built | nothing |
| [faces-four-tabs.md](faces-four-tabs.md) | planned 2026-12-12 | cuts 1-3 |
| [faces-strip-follows-the-reply.md](faces-strip-follows-the-reply.md) | built | nothing |
| [family-read-only-access-over-tailscale.md](family-read-only-access-over-tailscale.md) | superseded by logins-roles-and-public-access.md (2026-12-11) | nothing |
| [logins-roles-and-public-access.md](logins-roles-and-public-access.md) | design, nothing built, owner's questions open | phase one cuts 1-5, phase two; the owner has not chosen to build |
| [admin-redesign.md](admin-redesign.md) | built 2026-12-25 (AR1-AR14, AR6b) | nothing |
| [after-admin.md](after-admin.md) | built 2026-12-25 | nothing |
| [review-folders.md](review-folders.md) | built 2026-12-25 | nothing |
| [retro-2026-12-30-actions.md](retro-2026-12-30-actions.md) | built 2026-12-31 (fa80608a8) | nothing |
| [tailnet-admin.md](tailnet-admin.md) | built (TA1 430d26b54) | nothing; #5576 (a Status link on the phone) the owner's |
| [phone-account-tab.md](phone-account-tab.md) | planned 2026-12-20 (owner's decision) | P1 |
| [add-a-phone-passkey.md](add-a-phone-passkey.md) | planned 2026-12-20 (owner's decision; security-reviewed) | PP1 |
| [confirm-in-place.md](confirm-in-place.md) | planned 2026-12-20 (owner's decision; security-reviewed) | CIP1, CIP2 |
| [video-help.md](video-help.md) | planned 2026-12-20 (owner's decision; Integration- and security-reviewed) | VH1 |
| [passkey-help.md](passkey-help.md) | planned 2026-12-21 (owner's decision) | PH1 |
| [storage-view.md](storage-view.md) | done 2026-12-30 (SV1-SV4 merged, 1423ab9a7; fix c4592f6f7) | nothing |
| [door-hardening.md](door-hardening.md) | built 2026-12-31 (33 units, stages H0-H8, 35-121 min each; whole suite green and released at 8ad1d65bc; DN6/DV8 fix rounds af2d9f0fb) | DV4's review fixes (d8a1882c9, 8 wrong), never merged |
| [icloud-shared-album-link.md](icloud-shared-album-link.md) | decided 2026-12-22 (DECISIONS 2026-12-22; Integration- and security-reviewed; the owner answered the 4 questions) | SA1, then SA2 |
| [fast-trustworthy-test-suite.md](fast-trustworthy-test-suite.md) | partly built | cut 4 (split what bounds the wall), cut 6 (charters and the map), cut 7 except 7b |
| [folder-refresh-syncs-the-folder.md](folder-refresh-syncs-the-folder.md) | built | nothing |
| [hevc-playable-copy.md](hevc-playable-copy.md) | built (H1 965407d78, H2a aa06759b7, H2b a1a9e7362, H3 98b7c2bd6 + cb6645e23) | nothing |
| [conversion-keeps-camera-metadata.md](conversion-keeps-camera-metadata.md) | built (CK1 5010d4256; #5708 fixed) | nothing |
| [installer-hand-over-never-hangs.md](installer-hand-over-never-hangs.md) | built | nothing |
| [manage-folders.md](manage-folders.md) | built; cut 3 optional | cut 3 (optional) |
| [metadata-step-x.md](metadata-step-x.md) | built | nothing |
| [mirror-beside-rotate.md](mirror-beside-rotate.md) | built | nothing |
| [new-work-first.md](new-work-first.md) | built | nothing |
| [on-this-day.md](on-this-day.md) | built | nothing |
| [one-queue-for-tag-changes.md](one-queue-for-tag-changes.md) | built, then superseded by Workbench cut 4 | nothing |
| [one-root-map-per-run.md](one-root-map-per-run.md) | built | nothing |
| [one-write-path-and-durable-queue.md](one-write-path-and-durable-queue.md) | closed | nothing (cuts 4 and 5 decided not to build) |
| [one-write-path.md](one-write-path.md) | built | nothing |
| [organize-deletes-the-selected-photos.md](organize-deletes-the-selected-photos.md) | built; cut 3 optional | cut 3 (optional) |
| [own-metadata-library.md](own-metadata-library.md) | built; the B1 and K1 one-offs ran and were deleted (dry run 0 left, 2026-12-10) | nothing |
| [own-metadata-t1.md](own-metadata-t1.md) | built | nothing |
| [own-writer-flip.md](own-writer-flip.md) | built | nothing |
| [ask-to-join-with-google.md](ask-to-join-with-google.md) | design, owner approved 2026-12-12 | one cut |
| [passkeys-and-google-sign-in.md](passkeys-and-google-sign-in.md) | built (82a4ab46) | nothing |
| [public-share-links.md](public-share-links.md) | proposal, waiting on the owner's five answers (2026-12-12) | cuts 1-3 after collections merge |
| [phone-redesign.md](phone-redesign.md) | built; cut 5 optional | cut 5 (optional, the owner's call) |
| [phone-viewer.md](phone-viewer.md) | built; cut 4 optional | cut 4 (optional) |
| [photo-caption-field.md](photo-caption-field.md) | built | nothing |
| [photos-written.md](photos-written.md) | built (2026-11-22) | nothing |
| [security-page.md](security-page.md) | planned 2026-12-31, reconciled with the trunk 2027-01-01; started after the door-hardening release; owner Q1-Q4 answered, Q5 (the louder mark) open | SP1-SP4c |
| [server-side-queue-review.md](server-side-queue-review.md) | review, decided | nothing |
| [set-roots-for-a-library.md](set-roots-for-a-library.md) | built (cuts A-C merged 2026-12-04, D the docs) | nothing |
| [stopped-change-follows-faces.md](stopped-change-follows-faces.md) | built | nothing |
| [suggest-for-clips.md](suggest-for-clips.md) | built | nothing |
| [usage-statistics-and-edit-audit.md](usage-statistics-and-edit-audit.md) | done 2026-12-12 (7ab75544) | cuts 1-3 |
| [collections.md](collections.md) | done 2026-12-12 (cut 3 on claude/project-thread-c1klec) | cuts 1-3 |
| [favorites.md](favorites.md) | cuts 1-3 built 2026-12-13 | cut 4 when asked |
| [shared-collections.md](shared-collections.md) | built 2026-12-13 | cuts 1-2 |
| [event-gathering.md](event-gathering.md) | approved 2026-12-15, building | all units |
| [gather-redesign.md](gather-redesign.md) | approved 2026-12-18, building | S1-S6, V1-V4 |
| [apple-id-source.md](apple-id-source.md) | proposal 2026-12-19, waiting on the owner's units and eight answers | A0-A4 |
| [connections-per-admin.md](connections-per-admin.md) | proposal 2026-12-19, waiting on the owner's units and six answers; C1 fixes #5402 | C1, C2 |
| [resource-health.md](resource-health.md) | built (RH1-RH9, last RH9 5daf43235) | the main session's three hooks |
| [six-lows-2026-12-22.md](six-lows-2026-12-22.md) | approved 2026-12-22, building | L1-L4 |
| [workbench-cut-1-tree-lists-the-disk.md](workbench-cut-1-tree-lists-the-disk.md) | built | nothing |
| [linux-install.md](linux-install.md) | built 2027-01-01 (all merged, last c41c030c7) | W1, P1, J1, W2, L8w, L1, L2, L4-L11, M1, S1, B1-B3 |
| [model-files-read-only.md](model-files-read-only.md) | built 2027-01-02 (MF 50b918476, ML 0e46c1203, MM 4f130fa47; #6858 fixed) | the owner's WSL2 harness checks; Windows with #6848; a torch past 2.15 (the detector made by torch.export) |
| [linux-install-lows.md](linux-install-lows.md) | built 2027-01-02 (NB 192a138b1 NR 996162a66 NW b6d3ae591 NS c0a78088b NH 32273c1d0 NA 8554a4454 NU 3cc1bdc5b; #6963 from NH open, in windows-start-check) | NB NR NW NS NU NH NA; #6848 planned apart |
| [windows-start-check.md](windows-start-check.md) | planned 2027-01-02, go (owner) | WA RB WH WB WE WM; #6848 #6963 |
| [server-install-and-updates.md](server-install-and-updates.md) | prep decided 2026-12-27 (owner), building on the desktop; nothing moves | D1, U1-U6; at the move: U7, U8, the MCP on its port |
| [workbench-cut-2-every-verb.md](workbench-cut-2-every-verb.md) | built | nothing |
| [workbench-cut-3-the-rail.md](workbench-cut-3-the-rail.md) | built | nothing |
| [workbench-cut-4-one-bulk-edit-path.md](workbench-cut-4-one-bulk-edit-path.md) | built | nothing |
| [workbench-cut-5-inspector-and-dialogs.md](workbench-cut-5-inspector-and-dialogs.md) | built | nothing |
| [workbench-first-slice.md](workbench-first-slice.md) | built | nothing |
| [working-on-a-new-folder.md](working-on-a-new-folder.md) | built (cuts A-G, 2026-11-26) | nothing |
| [write-audit-and-picture-scrub.md](write-audit-and-picture-scrub.md) | partly built | cut 3 the one-off (no script or merge found) |
| [PHASE6_DESIGN.md](../PHASE6_DESIGN.md) | built, superseded | nothing |
| [PLAN_ACTIVITY.md](../PLAN_ACTIVITY.md) | built; B6 decided | nothing |
| [PLAN_KEEP_IN_STEP.md](../PLAN_KEEP_IN_STEP.md) | built | nothing |
| [PLAN_OWN_METADATA.md](../PLAN_OWN_METADATA.md) | built, superseded | nothing |
