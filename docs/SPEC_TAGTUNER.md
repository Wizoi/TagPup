# TagTuner UI Specification

---
[◀ Back to README](../README.md) | [📖 Tutorial](TUTORIAL.md) | [💡 CLI Examples](EXAMPLE.md) | [🖥️ TagPup GUI Spec](SPEC_TAGPUP_GUI.md) | [🎯 TagTuner UI Spec](SPEC_TAGTUNER.md) | [🐶 CLI Engine Spec](SPEC_TAGPUP_CLI.md) | [🗄️ Database Spec](DATABASE.md)
---

This document records the design, specifications, prerequisites, and instructions for the TagTuner User Interface and its matching mechanics.

## Design and Visual Aesthetics
- **Core Principle**: Dark mode, premium styling with Outfit (headings) and Plus Jakarta Sans (body) typography.
- **Glassmorphism**: Backdrop blur headers (`backdrop-filter: blur(12px)`) with subtle gradient borders.
- **Layout**: Two-pane split view. Left sidebar lists photos with unmatched faces (or resolved people in Face Matching mode). Right details panel shows the main image, interactive face cards, and photo metadata tags.
- **Interactive States**: 
  - Face cards transition smoothly when selected (expanding to vertical layout with custom options).
  - Validation styling displays inline errors for duplicate or empty names.

## Features and Mechanics

### The gear

A gear at the right of the header holds what is not tuning: **Tag editor** opens the tag
tree's editor -- the same module TagPup's gear opens (`web/common/tag-editor.js`), over the
same routes, which both apps serve; its tags are in alphabetical order, and a rename,
new tag, flag or delete changes the tree in place, without rebuilding it
(docs/SPEC_TAGPUP_GUI.md, "Tag Taxonomy Tree Manager"). **Library settings** opens the library's settings
(below). **Name faces from tags...** names the library's faces from the
photos' tags (below). **Open in TagPup**
opens TagPup on the same library in a new tab, its address from `/api/apps`. **Activity...**
opens the Activity page in a new tab (below). The menu
opens on click, Enter or Space; the arrow keys move through it, Escape closes it and puts
the focus back on the gear, and a click anywhere else closes it. Below its items it says
which version of TagPup answers (`/api/server`). While a launch or an install moves the server onto
a new version, a request turned away (503, `X-TagPup-Updating`) is sent again until the
new version answers, for up to two minutes (`web/common/api.js`); a page left open while its
server was replaced by another version says so in the banner at the top, asking to reload
(`X-TagPup-Version`, as TagPup's). An edit made in the
editor refreshes the names offered while typing, and one that rewrote photos refreshes
the list.

### History

**History...** in the gear lists the library's last changes and offers **Undo** beside
each that can be undone, rehearsed first and confirmed (`web/common/history-dialog.js`,
over `/api/history`; the same dialog as TagPup's). A photo file changed since is
refused, named by photo id, never overwritten. After an undo that changed something the
list beside the photo is refreshed.

### Name faces from tags

**Name faces from tags** -- a button in the header beside **Show Matched Photos**, shown with
the **Folder Matches** target, and the same item in the gear -- names the faces that the person
tags of their photos name (docs/ARCHITECTURE.md, "Name faces from tags"; the dialog is
`web/common/name-faces.js`, the same as TagPup's folder view's). It **works on the whole
library, or only the folder of the selected photo**: when a photo is selected in the list a first step asks which
(**only this folder and its subfolders**, the default, with its photos and unnamed faces counted; or the whole library,
with its unnamed faces counted), and the question says which. With none selected it is the whole library, as before. Pressing it reads the plan of
the naming (`tagpup.services.faces_from_tags.plan`) as a job, with a progress bar and **Cancel** (about 14 s on
photo_index), and asks:

> Name N faces in M photos (X by their tag, Y by looking like the person's confirmed faces)? Z photos are left for you.

A folder's plan is the whole-library plan restricted to the folder's photos (a face is still compared with the person's
confirmed faces wherever in the library they are).

Nothing is written until **Yes**, which makes one change of the library's History (**Undo**
takes it back). When it was done before, the question says **Applied before** and why a second
time can name more (the faces it named are references now); Yes is then the CLI's `--again`. **No**
changes nothing. Cancel before the write
changes nothing; a write begun finishes whole. Closing the dialog leaves the job running; the button shows it
again. While the names are written, assignments here are refused
(409, "Names are being given from tags"). It is refused while the library is indexed, synced, verified,
worked on by Suggest or edited in bulk. When names were written the list beside the photo is
read again.

### Folders to review

Sync walks the library's root folders (Library settings, below) and never indexes a
folder holding no indexed photo on its own: it lists it to review. **Folders to review...**
in the gear, and a notice in the header saying how many there are (as the library's last
sync counted them, `/api/sync`), open a dialog (`web/tuner/review.js`, over
`/api/sync/review`) listing each -- the topmost such folder below a root, with its photo
count -- with **Include**, which queues it for indexing with its subfolders (the indexing
bar follows it), and **Ignore**, which adds it to the library's ignored folders (a
journaled change of its settings, which History can undo). Either takes it off the list.
The page opened with `?review=1` opens the dialog as it starts: the Activity page's link.

### Activity


**Activity...** in the gear opens the Activity page in a new tab, at `/activity/` -- one page for the background work of every library in the data folder, served by both apps alike, and to this PC only (`web/activity/`, over `/api/activity/`). Its sections:

- **Now**, asked again every three seconds while the tab is in view and not while it is hidden: a card for each library, its runs as a tree -- an index under the run that queued it (its `parent`; this process's own index under the run its row's `parent` names) -- each with its phase in the server's words (`said`), how far, the percent in words beside the bar, how long it has run and since it last moved; the folder watcher's whole sync is one line with the library's running sync, at the folder its walk is at. A run whose last progress is more than five minutes old is **stuck** ("no progress for 12 min; the share may be away"), as the server's `state` says (the page holds no copy of the rule); one that has said nothing yet is not. A library with nothing running says so, and what finished last ("Nothing is running. The last, sync, finished 2 h ago."); one whose jobs cannot be read says why on its card. Beside the runs, the folders waiting, its Suggest runs and its batches of photo files; and the server, draining while it moves onto a new version. One line above them, read aloud as it changes (`aria-live`), says what runs and how far in tens of percent, so a poll that changes only seconds says nothing.
- **Needs you**: each failure that asks the owner to act (`needs_you` of `/api/activity/jobs`), a block each: what happened (the run's sentence), what it means (its kind's), what to do (the next step) and how often (once, or how many times since when); **Run it now**, asked first, only where the server says the job has it (`run_now`), its answer shown there and not in Scheduled jobs; "Nothing needs you." when nothing does. Drawn again only when what it shows changes.
- **Scheduled jobs**: each job with why it is scheduled (`safety`, `catch-up`) and, for each library, its last run -- when, how long, how it ended, what it changed as counts, why it failed -- and when it is due; **Run now**, asked first; its last runs, unfolded; a failed last run flagged until a later one is done. **Logs for this run** shows the lines the run logged.
- **Sync & watcher**: each library's root folders (on disk or missing, watched), when a change was last noticed, its last sync of one folder and of the whole library ("last in step"), and the folders to review, opening TagTuner's dialog.
- **Snapshots**: each library's, with kind, age and size, and the disk they take.
- **Server**: the version answering, running since and the background tasks.
- **Recent activity**: one timeline of what was done -- changes of the journal, job runs, syncs, runs of the indexer, updates -- newest first, with their counts; **More** reads further back.
- **Logs**: a tab for each log in `data/logs`, newest lines first, each as time, level, logger and message, filtered by level (warnings and worse unless asked) and by text; **Follow** asks for new lines every three seconds; **Raw** shows the end of the file as written, **Download** saves it.

Scheduled jobs, Snapshots, Server and Logs are folded until opened, each showing one line while folded: the next run due and how many failed last time; the last snapshot and the disk they take; the version and how long it has run; how many logs. The browser remembers which are open (where it may: otherwise each opens folded), and a link of the page's top line, or **Logs for this run**, opens the section it goes to. A poll that is not answered (or answered `success: false`) asks half as often each time, down to once a minute; Now's says so in the top line ("The server did not answer; asking again at 15:31:08."), each other section's under its own heading ("Snapshots could not be refreshed; asking again at 15:31:08."), and each poll's next answer clears its own line and puts it back on time, whatever the others still wait for. An error drawing an answer is not the server's: it is logged and the section asked again on time. Follow reads nothing while Logs is folded. Run now's read of the jobs after its answer is the jobs' own poll, at once or once the read in flight is answered.

### Library settings

**Library settings** in the gear opens the settings of the library the page is on
(`web/common/settings-dialog.js`, over `/api/settings`): the photo model its vectors are
made with, the face model, the ExifTool program, the write audit's cap (GB, a whole number from 1 to 10000, default 50), and the library's folders -- its root
folders, which sync walks, and the folders it ignores, one full path a line, none a whole
drive and none holding `"`, `<`, `>`, `|`, `?` or `*` (the validator's `folders`); not locked. A library has no roots until the owner
sets them, here; until then nothing is
offered for review and the review notice shows nothing. When a library's roots are set, every folder under a new root that holds photos and no indexed photo at that moment is added to the ignored folders in the same journaled change (`settings.excluded_under`; owner, 2026-09-26: "any folders not added assume excluded"): only a folder that appears later is offered for review. Suggest's candidate words and the
rename format are TagPup's features, and are in TagPup's gear. They are the library's own, kept in it (`tagpup.services.settings`), not the
machine's. The dialog is made from each setting's one declaration
(`tagpup.core.validation.SETTINGS`): its label, its type (a checkbox for true or false,
a box of text otherwise), its value, and an info button (i) that shows what it changes
and when. Each value is checked as it is typed against the rules `/api/rules` publishes,
the message shown under it and Save disabled while one is refused; the server checks it
again before it writes.

The photo model (model, weights, keep the full frame, widest aspect ratio, image size),
the face model and the ExifTool program are
**locked**: shown, not editable. Each group opens only through its **Change...**, which
lists what changing it does, each with a box to tick -- a change of the CLIP model is
refused, with the counts, while too many photos hold no vector under it; the face
model is the one there is, `scrfd-adaface` (a switch to `mtcnn-facenet` is refused); every read and write of a photo file
goes through ExifTool. Save is enabled only when something changed, every value may be
set, and every box of every group opened is ticked. After a locked setting is saved the
page reloads. Candidate words and the rename format are edited directly, and apply from
the next Suggest or rename.

Save sends only what changed, as one change of the library's journal: it is in the
library's history and can be undone (`tagpup_cli.py history`, `undo`). A library
holding no settings is stamped once with the defaults, as a new library is made; a
`config.ini` in the home is not read. Escape, Cancel or the close button close it without saving.

### 0. Managing the Index

TagTuner can bring folders into the current database and take them out again, through
**Manage folders...** in the gear (the same dialog as TagPup's gear, `web/common/folder-manager.js`;
docs/plans/manage-folders.md). This follows the division of labour between the two interfaces:
TagTuner is where identities are established and confidence is raised, so it needs to be able
to pull in new material directly rather than requiring the folder to be added in TagPup first.

**Add folders**, the dialog's first half, browses rather than opening the native folder dialog
once per folder. That dialog returns a single path and cannot multi-select, so adding a season
of shoots meant opening it once per folder. The dialog browses to a parent, lists its
subfolders with a recursive image count and how many of those images this database already
holds, and queues every ticked folder in one request. Folders already fully indexed are
listed unticked and can be hidden. A folder that holds images directly is offered as a row
of its own ("this folder itself"), which is also what a leaf folder with no subfolders
shows.

**Remove a folder**, its second half, lists the folders the library holds photos in
(`/api/folder/indexed`), and the folders above them, not the folders on disk, with a filter
box. Each shows every photo under it -- what removing it takes -- a folder above says its
photos are "in folders under it", and one gone from disk is marked "not on disk" (asked of
the rows shown, `/api/folder/on-disk`): that is the usual reason to remove a folder, and the
native dialog, which lists the disk, could not pick it (findings.md, #47). Choosing one and
confirming removes its rows; the files are never touched. The server refuses to remove a
folder being indexed, and the dialog shows its sentence.

Queued folders are indexed **one at a time** — that constraint has not changed, because
indexing is GPU-bound — but the queue is drained without further asking. The header shows
what is running and what is waiting behind it, and **Cancel queue** forgets everything that
has not started. A folder that fails is reported and the rest of the queue carries on: one
unreadable folder should not cost the other nine. Folders can be added while another indexes:
they queue rather than collide.

Indexing runs in the background with a progress bar, and **does not re-cluster**: that
would re-derive every name in the database, discarding corrections made here. Name the faces
deliberately when it is wanted: **Name faces from tags** (this header and gear, and TagPup's folder
view).

Removing a folder deletes index rows only — the photo files are untouched — but the face
rows go with the photos, so any assigned names and exclusions on them are discarded. The
confirmation says so, and the result reports how many of each were lost.

### 0.1 Tune Targets

The **Tune target** selector chooses what is being worked on. The three targets are
deliberately disjoint:

| Target | Sidebar lists | Tabs | Answers |
| :--- | :--- | :--- | :--- |
| **Folder Matches** | Photos containing at least one unmatched face | — | *Who is in this picture?* |
| **Identify Faces** | Names with unmatched candidates, plus `Unknown Faces` and `Ungrouped` | **Likely** / **Possible** | *Who are these nameless faces?* |
| **Review People** | Named people, by face count | **Confirmed** / **Needs Review** | *Are this person's faces correct?* |

The tab pairs are distinct on purpose. In **Review People** they split faces that already
carry a name by how well each matches that person's visual centroid, so *Needs Review*
means "named, but probably wrong": less like the person's closest face than a name would
be offered at (`tagpup.core.clustering.Cuts.looks_wrong`, below 0.310 for AdaFace, the face model's own cut). In **Identify Faces** they split
faces that carry no name at all by how confident the suggestion is. Earlier versions
labelled these *Matches/Outliers* and *High/Lower Confidence* and additionally offered an
`Unmatched` pseudo-person inside Review People, which dropped a flat, unordered list of
every nameless face into a mode meant for auditing named people. That entry has been
removed; nameless faces are reached through **Identify Faces**, which groups them.

**Two people called alike (identity by id).** A person is the whole tag path, held as the id of their node; the name is its leaf, shown and never the identity (owner, 2026-10-10: two people called alike are two people with two ids, and the doctor does not flag it; 2026-10-11). Every list, chip and question shows the name, with the full tag as the hover. Review People and Identify Faces list the two as two rows, open each one's faces by `person_id`, and keep the address's `person_id` so a reload is the same person. Every request that names a person sends their `person_id` (`web/common/vocabulary.js` `personFields`); a name goes only for a person no tag has. A name TYPED where two people have it (the Assign box, the Assign Cluster popup, a face card's Match box) asks WHICH, offering both with their paths (`web/common/person-choice.js`), and never takes the first; a tag path typed (the picker's list offers each person's tag) asks nothing.

**A name or a keyword with no tag (every tag has an id).** There is no list of names to settle (owner, 2026-10-10): a face
named with a name no tag has is given a tag when it is first seen, directly under the tree's
root and marked as a person; a file keyword with no tag is given its own path. They show in the tag view of the library, where the
owner merges them into the right branch with the existing tag merge (which moves faces and photo lists by id). A name two people
have, or a group's leaf, is another path and is given a tag of its own under the root; the name of a group at the top is given none and
is not listed as a person. A bare file keyword is a tag of its own and names nobody.

### 0.2 Identify Faces: what the panel shows

**Every candidate the server returns is reachable.** Candidates are split across three
tabs: **Likely** (similarity >= 0.9), **Possible** (0.8 to 0.9) and **Ungrouped**
(everything else, which is what DBSCAN could not group -- returned deliberately with
`cluster_id: -1` and `similarity: 0.0`, because a face that forms no cluster is still a
face somebody may recognise). Earlier versions bucketed only the first two and let the
rest fall off the end of the chain, so a name whose candidates all failed to cluster --
the common case for a face seen once or twice -- showed a count in the sidebar and an
empty panel.

The **Ungrouped** tab appears only when it has something in it, and the panel opens on
whichever tab has faces rather than always on the most confident one: opening on an
empty tab is indistinguishable from the person having no candidates at all.

**Ignore Cluster** sits beside **Assign Cluster** and is the decision it is the
counterpart to -- this group is somebody, or this group is nobody we will ever name. It
excludes every face in the group in one action, states how many faces and photos that
covers, and makes clear that nothing is deleted: the faces move to the **Excluded**
bucket and can be restored. Reaching the same outcome by ticking each face meant thirty
clicks to say one thing, so it did not get said.

**Face Crop Details** shows both the crop being matched and the photo it came from, with
the crop's bounding box drawn over that photo. The two answer different questions: who is
this, and is the box even on a face. The crop's pixel size is shown, and flagged when its
shorter side is under 40px, because a suggestion made from a crop that small deserves
more doubt. The box overlay carries a large spread shadow to dim everything outside it,
so it is positioned directly when the preview image is already cached rather than only
from its load event -- otherwise the whole preview sat dimmed behind a zero-sized box.

**Zoom.** Clicking the photo in Face Crop Details (Enter or Space when it has focus), or the
Original Image, opens the full-window zoom TagPup uses (`web/common/image-zoom.js`): the
original file from `/api/photo-file` without `size`, as stored, the pane's copy as its first
frame. For a face the box is drawn over the original in the stored pixels, placed by the same
fit as the picture, so letterboxing does not move it. It is not drawn over the smaller copy the
zoom falls back to when the original cannot be drawn, and the overlay says so. Click or
`Escape` closes it and the focus returns to the photo. Sideways photos (EXIF orientation 5-8)
are as the pane draws them: the box stays in the stored pixels.

### 0.3 Why a face appears where it does

The queue is **keyword-driven**. A face is offered under a name when its photo's
keywords mention that name and no face in that photo is linked to it yet. Two
consequences are worth stating, because both have been reported as bugs and neither
is one:

- The candidate list for one person can be very large. Somebody named in eight photos,
  two of them crowd shots, offers every unnamed face in all eight: 105 candidates, of
  which perhaps three are them. That is the honest consequence of keyword-driven
  matching, not a fault -- but it is only workable if the list is **ordered**. Where the
  person already has faces named, every candidate carries `person_similarity`, the
  resemblance to those faces -- to the person's closest face of the years around the
  candidate's own, never a face of its own photo, as the boxes and the strip read it (the
  one gallery, `clustering.FaceRows.likeness`); 0 when none of theirs is left to compare,
  and the card then shows no number --
  and the list is sorted by it, as are the unclustered faces before the cap of 500 chooses
  which are shown; the **Likely** (>= 0.75) and
  **Possible** (0.60 to 0.75) tabs use it too. Each face shows the number. Candidates are
  ranked, never filtered: two can both genuinely be this person in different photos --
  measured here at 0.826 and 0.822 -- so a cutoff would throw a real match away. Where
  the person has no named faces yet, there is nothing to rank against and the bands fall
  back to cluster similarity.
- A photo naming two people who both still lack a face offers **both** its faces under
  **both** names.The tool cannot know which is which -- that is the question being
  asked. Assigning one removes it from the other's list. Candidates now carry the other
  names their photo is missing, and the group header says "also names Miko Zellweg".
- **Unknown Faces** holds unnamed faces whose photo leaves no name unaccounted for --
  either it names nobody, or every name it carries already has a face. In practice most
  of these are photos with no people keywords at all: of 6,393 such faces in the
  kr-track library, 5,464 are in photos naming nobody.

That second case is why a plainly recognisable person can sit in Unknown Faces: the
keyword mechanism has no name to file them under, however obvious they are. So each
cluster is additionally compared against the **faces already named**.

- In the **likely** band (`tagpup.core.clustering.band`: alike enough to be named unasked,
  0.80 and above) the pill reads "Looks like Emory Kade (93%)".
- In the **possible** band (alike enough to be offered, 0.70 to 0.80) it reads
  "Possibly Emory Kade (72%)", styled down and
  saying to check the faces first. The floor sits at 0.70 rather than higher because
  a weak guess is still a shortlist of one, and confirming or rejecting it costs a
  glance -- which beats reading a nameless grid.

The similarity is always shown, so the judgement stays with the person. The pill's
label fills the name box without committing; its **Assign** button commits the whole
cluster immediately, with no confirmation, because a prompt on every cluster is the
friction the button exists to remove. What makes that fair is the undo offered
straight afterwards.

**Every face carries its own suggestion, and the bucket is ordered by it.** A cluster
cannot hold a suggestion on behalf of faces that resemble nothing, but each of those
faces can hold its own -- and Unknown Faces is full of exactly that. Each card shows
the name and score where one clears 0.70, clicking the badge selects the face and fills
the name box (assigning still takes **Assign Selected**), and faces are ordered by their
best match to anyone already named -- *including* the ones below the floor, whose score
the server reports even while withholding the name. Ordering only the named ones left
470 of 500 in arrival order, which is no order at all.

Suggestions are scored against the **best single named face**, which is exactly what the
diagnostics panel under a selected face reports. They were briefly scored against the
average of a person's faces instead, which put two different numbers for one comparison
on one screen -- and averaging is the more cautious of the two, dragging down when
somebody's named faces vary in light and angle, as they always do at a meet. That
caution was costing real matches.

The selection controls -- **Select All**, **Assign Selected**, **Exclude** -- are shown for
every view including Unknown Faces. They were once hidden there, on the assumption that
each cluster's own **Assign Cluster** button was enough; once the Unclustered section
correctly lost its cluster-wide buttons, that left the bucket with no way to act on
anything. The count line also says when the list is a window rather than a total
("first 500 of 800, more appear as you clear these"), because a cap presented as a total
makes the remainder look lost; the total follows the faces that leave the window and come
back by Undo ("first 497 of 797" after three are excluded).

The **banner** -- the person's name and count, the selection controls, and the **Undo** bar
of the last assign or ignore -- floats at the top of the panel while the grid scrolls under
it: a person can have thousands of faces, and the owner selects and removes them far down the
list without going back up for the buttons. A removal (assign, ignore, exclude, unmatch,
restore) takes the cards that left out of the grid in place and rebuilds nothing, so the
scroll position, the cards that stay and the rest of the selection are kept, and the owner
carries on down the list; the counts in the banner and the tabs are recounted from the cards.

The **third tab is named for what it holds**,which depends on whether there is
anybody to rank against. Where the person has reference faces it is **Unlikely** --
candidates in photos naming them that do not resemble the faces already named as them
(under 0.60). Most of a crowd photo lands there, and that is the point: it is what is
left once the likely ones are lifted out. Where the person has no named faces it is
**Unclustered** -- the faces grouping could not place. One tab, two meanings, so it
carries two names rather than one misleading one.

The **Unclustered** section is not a cluster:it holds the faces grouping could not
place, which resemble each other no more than they resemble anything. It is therefore
denied every cluster-wide action -- no **Assign Cluster**, no **Ignore Cluster**, and no
cluster-level name suggestion, since one member's guess says nothing about the rest. It
briefly had all three, which offered "Possibly Mira Wexford -- Assign 105" over 105
unrelated faces in one click. The faces stay listed and selectable, because per-face
assignment is the reason to show them at all. The tab is called **Unclustered** rather
than Ungrouped, because the sidebar's **Ungrouped** bucket means something else entirely.

**Clusters are ordered by confidence**, then by size.Sorting by size alone put the
biggest puzzles at the top and scattered the easy wins, so the page opened on the
hardest thing on it. Within a confidence band size still decides, because a bigger
cluster is more work resolved by the same click.

**Ignoring a cluster** asks once, through a real dialog rather than `confirm()` --
a native one cannot carry the "don't ask again" checkbox that somebody clicking
through hundreds of clusters needs. The preference is remembered across sessions.
With the question off it acts immediately, and either way the result is offered back:
an assignment is undone by the journal's undo of its change (the same as History's), which puts back the faces and the photo files
it wrote; the faces of an ignored cluster that carried no name had no photo to write, and are restored.

### 0.4 Ordering the people list

The sidebar starts on **Name (A-Z)** the first time and then on whichever order was last chosen (#793); **Most photos first** puts the most work
first and is offered alongside, because finding one person among twenty-two
ordered by count means reading all of them, and you usually already know the name. The
comparison is the shared one for tags and people -- alphabetical, case and accents ignored, numbers in order ("Trip 3" before "Trip 10"), a path one level at a time (`compareTagNames` / `sortedTags`, `web/common/vocabulary.js`; the server's `tag_sort_key`, `tagpup.core.vocabulary`, is the same order, and `tests/fixtures/tag_order.json` holds the two to one table) -- so a lower-case name does not sort after every capitalised one. By count, people with the same count are in that order too.
The choice is remembered across sessions.

The buckets -- `Unknown Faces`, `Ungrouped`, `Excluded` -- stay pinned to the top in
either order. They are not people, and sorting them into the alphabet would bury them
between two names.

### 0.4.1 Counting, ranking and assigning in Identify Faces

**The sidebar counts faces.** A face is the unit of work here: one photo of a start line
holds thirty, and clearing it is thirty decisions. It previously used three units in one
list — photos for people and Ungrouped, faces for Excluded, photos for Unknown Faces —
so "710 photos" sat beside "4,739 faces" in the panel. The photo count is on hover.

**The strongest candidates are shown, not the first ones found.** Unclustered faces are
capped at 500 because a person in many group photos can have tens of thousands and a
card for each locks up the browser. The cap used to be applied *before* ranking, so with
4,739 candidates the 500 on screen were an arbitrary sample that happened to be sorted,
and the best matches in the other 4,239 were unreachable — clearing the queue sliced the
same way next time. Every candidate is now scored, then the top 500 are built, by the likeness the card shows: to the
person sought, or with nobody sought to the person it most resembles (the years around its own, never its own photo).

**Selection behaves like a file list.** A plain click selects only the face it lands
on, and clicking the only selected face clears it. `Ctrl` (or `Cmd`) adds and removes
one at a time. `Shift` takes everything between that face and the last one clicked on
its own, measured in render order; a second `Shift`-click re-measures from the same
anchor rather than growing, so overshooting a range costs one click to fix.
`Ctrl`+`Shift` adds a range to what is already chosen. The grid disables text selection,
because `Shift`-clicking it is a selection gesture and highlighted labels between two
cards look like a broken page.

Every click used to toggle. That is fine for two faces and unusable for two hundred:
picking a run meant two hundred clicks, and one stray click in the middle silently took
a face back out of a selection about to be assigned.

**A mixed selection is assigned by its badges.** Selecting several faces that each
resemble a different person left one box asking for one name. Where the selected faces
disagree and nothing is typed, the button reads *Assign N to their matches* and sends
each face to the person its own badge names, after stating the split. Typing a name
still overrides them, because sometimes the machine is wrong about all of them.

### 0.4.2 Excluding a face

Excluding keeps the row and the crop but takes the face out of identity work entirely,
and is reversible from the **Excluded** bucket.

**The reason is picked, not typed.** Four buttons — *not a person*, *stranger*, *bad
crop*, *duplicate* — cover every exclusion in this library. It was a free-text prompt,
which produced "fuzzy" and "wrong person" beside "bad crop" (three ways of recording two
things) and cost a typed answer on the fastest action in the app. Cancelling excludes
nothing.

**The reason is shown on the face** in the Excluded bucket. It had been recorded since
exclusions existed and never displayed, so the one place it could be useful — reviewing
what you ruled out and why — did not have it. It takes no part in matching; only the
`excluded` flag does.

### 0.5 Review Tags

A third mode beside Folder Matches and Identify Faces, for the word tags face curation
could not reach. A tagged photo is what the suggester learns the next photo from, so a
misspelling spreads exactly as a wrong name does — and until this view there was nowhere
to ask *where is this tag, and what does it touch*.

The sidebar lists every tag with its photo count, ordered and searched by the same
controls the people list uses (by name in the shared alphabetical order, by count with the alphabet breaking a tie). Four buckets sit pinned above the alphabet, because a
flat list of 881 tags hides the handful worth looking at: **No hierarchy** (a tag with
no path), **Used once** (where typos hide, never confirmed by a second photo), **On no
photo** (in the vocabulary, describing nothing, still offerable), and **People missing a
path** (a person written as a bare leaf, which the keyword convention forbids). An empty
bucket is not shown. A tag carries a short note where something is wrong with it.

Opening a tag shows its photos and says what it is — how many carry it, whether it has a
hierarchy, whether the suggester has it cached. **Rename**, **Merge into…** and
**Retire** change it everywhere it lives: the photo files, `photos.tags`,
`tag_taxonomy` and `tag_embeddings`. Each asks the server for a plan first and states
what it would touch before writing; a tag can sit on hundreds of photo files and the
plan is the last point at which that costs nothing. Dropping the cached embedding is not
bookkeeping — a tag cleaned out of every file goes on being suggested while zero-shot
matching can still read its name.

### 1. Interactive Face Tuning
- Clicking on a face card in the "Detected Faces" grid selects it and expands it to show the editing panel.
- **Deselection/Cancel**: Clicking "Cancel" or selecting another face card deselects the current face and hides the editing panel.
- **Suggestions (Top 5 matches)**: Dynamically fetches and displays the top 5 names of people whose faces are most similar to the selected face embedding (calculated via cosine similarity/dot-product of 512-dimensional embeddings).
- **Match Selection**:
  - Input field with standard HTML5 autocomplete linked to a global `<datalist>` of all known people, alphabetical.
  - Appends the name to the photo's `people` array in the database upon matching.
- **New Person Profile Creator**:
  - Clicking the `👤+` button (available in both unmatched face panel and face matching actions) opens the **Create New Person Profile** modal dialog.
  - Validates in real-time that the entered name is non-empty and allowed. A **Group** box (the face roots and the groups under them, "The usual place" first) files the new person: with a group, the person's tag is made there first (`/api/taxonomy/create`, the tag editor's create) and the faces are named by the id it answers with, so a name another person has is NOT a duplicate -- the dialog says "Another person is called Sam (Friends/Sam)" and the two are shown with their groups afterwards. With no group a name another person has is refused (the server would take the name as that person's), saying who.
  - Fetches similar unmatched faces from `/api/face-matches-unmatched?id=<face_id>` (similarity $\ge 0.8$).
  - Allows bulk-tagging the seed face and all selected similar faces under the new name.
- **Unmatching**:
  - Displays an "Unmatch Face" button for resolved faces.
  - Clears the name from the face record (`SET name = NULL`).
  - Removes the person from the photo's `people` array if no other face in the same photo is matched to them.

### 2. Photo List Sorting and Grouping
- **Grouping & Nesting**: Photos are grouped under collapsible Year and physical parent folder headers.
- **Folder Sort**: Folders are sorted by the latest `mtime` of the photos contained within them.
- **Default State**: Folders start collapsed by default on initial page load.
- **Photo Sorting**: Inside each folder group, photos are sorted alphabetically ascending by filename.
- **Arrow Key Navigation**: Users can navigate up/down through visible sidebar entries using the arrow keys.
- **Matched Photos Toggle**: A toggle checkbox in `folder-match` mode controls whether photos whose faces are all named are listed. Off (the default), only photos with an unnamed face are listed, and a photo leaves the list when its last face is named. On, `/api/photos?show_matched=true` lists every photo with a face; a finished photo stays listed, dimmed (`all-matched`), so the folder can be stepped through in order.

### 3. Detected Faces Grid Sorting
- The photo's tag and people pills in the details panel are alphabetical, in the shared order.
- Inside the details panel, the detected faces grid is sorted with **already matched faces at the top**, followed by unmatched faces.
- Within both groups, faces are sorted descending by their computed maximum similarity/correlation to known identities in the database.

### 4. Folder View and Thumbnail Selection Actions
- **Thumbnail Grid Selections**:
  - Supports standard checkbox check toggles and select all/none actions.
  - **Contiguous Range Selection (Shift-Click)**: Holding `Shift` while clicking a card or checkbox selects a continuous range of photos between the current target and the last-clicked path.
- **Date Taken Range**:
  - Displays the Date Taken range for multiple selections in the sidebar, showing the chronological minimum and maximum timestamps. Smart Date-Time formatting simplifies display.
- **Smart Renaming & Cycle Eviction**:
  - Automatically renames selected photos sequentially based on a `[Grouping] - [Index] - [Caption].[Ext]` pattern.
  - Pads sequence indices dynamically based on the selection size: 1 digit for <10 items, 2 for <100, up to 4 for 1000+ items.
  - If a renaming destination is occupied by an external file (not in the selection), it is automatically evicted to a unique conflict filename (`{Name}_conflict_{Counter}.ext`).
  - Utilizes a cycle-safe two-pass renaming sequence (using temp paths) to avoid self-overwrite overlaps.
  - Stamps the original filename in `XMP-xmpMM:PreservedFileName` metadata.
  - Auto-renames files on disk when their Title is edited if they contain a preserved original filename.
- **Inline Title Renaming**:
  - Allows renaming photo captions directly inside the grid by clicking on the filename (marked by dotted underlines). Pressing `Enter` or blurring saves the title, and `Escape` cancels editing.
- **Thumbnail Sizes**:
  - Segment buttons toggle grid sizes between **Small**, **Medium** (Default), and **Large** (preferences are saved in `localStorage`).
- **Camera Time Shift Highlights**:
  - Toggles a clock panel (`⏰`) to shift timestamps on camera models recursively. Toggles visual dashed highlights on cards matching the selected model.

## Backend APIs

**Who can reach it.** The server listens on this PC only: 127.0.0.1 and ::1, one socket each, so `localhost` answers at once whichever address the browser tries first (`tagpup.web.app.bind`) *(owner, 2026-09-26)*. `tagpup_web.py --listen lan` binds every interface instead; it is for phase 10, when the apps have logins, and off by default. Every request must also name this machine in its Host header and, when it has one, its Origin (`tagpup.web.security`), else 403. What is this PC's alone -- the library views, Name faces from tags, the Activity page, the roots and a drain -- is refused to any other address whatever the server listens on, `403` with the JSON error and its sentence, before any route runs (`tagpup.web.security.THIS_PC_ONLY`, one list; every other route is listed with why in `tests/test_every_route_answers_this_pc_or_says_why.py`).

### `GET` Endpoints
- `/api/databases`: Returns `{"databases": list}` — the selectable database names (without the `.db` suffix). Which one was opened last is the browser's to remember.
- `/api/photos?mode=<mode>`: Returns JSON array of photo records with unmatched face counts, file metadata, and folder paths. Only photos having at least one unmatched face are returned, unless `show_matched=true`, which returns every photo with a face (see *Matched Photos Toggle*).
- `/api/photo-details?path=<photo_path>`: Returns metadata details (path, filename, caption, people, tags, faces list with `max_similarity` scores). `size` is `[width, height]` of the pixels the boxes are in (the full file as stored; null when the file cannot be read, and the pane then draws no box, #787). Each face carries `id`, `box`, `name`, `max_similarity` and `excluded`; the page counts a photo's unmatched faces as those with no name that are not excluded, as Folder Matches' list does.
- `/api/photo-file?path=<photo_path>&size=<int>&upright=1`: Serves the original image file, or with `size` a JPEG copy no larger than that on a side. The copy is as stored -- the face views draw boxes over it in the stored pixels' coordinates -- unless `upright=1`, which turns it by its Orientation as a person sees it; the Tags view's cards, which draw no boxes, ask that way.
- `/api/face-crop?id=<face_id>`: Dynamically crops the face from the original photo and returns it as a JPEG (caches the JPEG crop binary in the database).
- `/api/people-with-counts`: Returns unique names with their respective face counts, each with its `person`.
- `/api/people` (both apps): the people with a person tag, each `{id, name, tag}`, by name then tag, leaving out those hidden from autocomplete unless `include_hidden=1` (`tagpup.services.people.records`): each page reads both, everyone to say who a name is and whether a person exists, the rest for the lists offered while typing. The names a photo's chips and a face's name hold are looked up in it by the page. `person` on every answer that names someone (identity by id, stage 2, part A; the pages read it since part C): `{id, name, tag}` (`tagpup.store.person_ids.Directory`). It is the person of the row's `person_id`, and `null` for a row with no id: a name alone is nobody (the leaf is never identity), whether no person tag has it, one does or two do; a group tag and a bucket are `null` too. The fields an answer had are unchanged. Carried by: `/api/people-with-counts`, `/api/face-matches`, `/api/photo-details` (each face), `/api/unmatched-faces/people` (read after the cache, so it is the tree as it is now), `/api/faces/match-bulk` (the person named) and, in TagPup, `/api/photo-faces`, `/api/library/navigator?section=people`, `/api/library/selection/tally` and `/api/folder/suggest-status` (each person offered). A photo's `people` list of names carries none (a name two people have cannot say which); `/api/people-faces` and `/api/people-face-samples` are keyed by `id:<person_id>` alone (a name with no person node is nobody's and is left out).
- `/api/people-face-samples`: Returns `{key: [face_id, ...]}` (keyed as `/api/people-faces` is: by `id:<person_id>`): up to four faces of each person, for the popup that shows who a suggested person is. Hovering or focusing a suggested person -- a suggestion pill on a face card, the "Looks like" button of a cluster, a resemblance in the details pane, a Suggest chip -- shows a small popup of up to four of their faces (`web/common/person-faces.js`, #790). The faces a person decided first (named by hand, or borne out by the photo's keyword: #640), the one nearest the mean of the person's decided faces first, then their other named faces to fill the places; an excluded face is never shown; a person with no readable face is absent and the popup says "no face named yet". One pass over the cached decided and named matrices, cached with the decided matrix's stamp; the page keeps the answer for 15 seconds. The crops are `/api/face-crop`. Served by both apps.
- `/api/people-faces`: (Both apps.) Returns `{"id:<person_id>": face_id}`, keyed by the id of the person's node alone (a name with no node is left out), the face most like each person, for Review People's "By face" list. The decided face (named by hand, or borne out by its photo's keyword: #640) nearest the mean of the person's decided faces; a person with none decided gets the face nearest the mean of their named ones; one with no readable face is absent and the page draws a placeholder. Excluded faces are never chosen. Computed in one pass over the cached decided and named matrices and cached with the decided matrix's stamp. The crop is `/api/face-crop`.
- `/api/person-faces?person_id=<id>` (or `name=<name>`: a name two people have is refused with `400` naming their paths; `404` for an id that is nobody's): Returns matched/outlier faces for a person (an outlier is a face `possibly_wrong`:
  `tagpup.core.clustering.looks_wrong` against the person's closest face in the years around the photo). Each face's `similarity` is that likeness, or `null` for a face not scored: one with no other face to compare with.
- `/api/face-matches?id=<face_id>`: Evaluates face similarity and returns the top 5 closest matched people. Served by both apps (`tagpup.web.face_routes`), from one cache of named faces: TagPup's Organize shows the same suggestions and percentages.
- `/api/face-matches-unmatched?id=<face_id>`: Returns other unmatched faces with cosine similarity $\ge 0.8$ for bulk profile creation.
- `/api/unmatched-faces/people`: Returns the **Identify Faces** queue as `[{"name", "count", "person_id", "person"}]` (`person_id` the person's node id or null, `person` as everywhere: two people called alike are two rows, each opened by its id) — each name that has two or more unmatched candidates library-wide, plus two catch-all buckets: `Unknown Faces` (unmatched faces whose photo names nobody new) first, and `Ungrouped` last (faces whose every unmatched tag has only a single candidate, so no group can form). Counts are face counts (`"unit": "face"`), with the photo count beside each. The result is cached per database against a fingerprint of the `faces` table and recomputed when a face is added or named.
- `/api/unmatched-faces/person-matches?person_id=<id>` (or `name=<person_name>`: a name two people have is refused with `400` naming their paths; a stale id `404`): Returns the unmatched faces that are candidates for the given name, as `{"faces", "total_count", "unclustered_total", "unclustered_shown", "has_more"}`. Candidates are clustered with DBSCAN and ordered by similarity to their cluster centroid. Faces DBSCAN treats as noise are still returned, reported with `cluster_id: -1` and ranked last, capped at 500 per request so a person with tens of thousands of unclustered candidates does not lock up the browser. Accepts the two bucket names `Unknown Faces` and `Ungrouped` in place of a person. Cached like the queue above.
- `/api/unmatched-faces/build-status?person_id=<id>` (or `name=<person_name>`, whichever the grid was asked for by): Returns `{"name", "active", "percent", "stage", "message"}` for a grid that is being built right now, or `{"active": false}` when none is. Building a person's grid on a large library is the better part of a minute, nearly all of it grouping the candidates, so the request that does the work publishes how far it has got and the page polls this alongside its own in-flight `person-matches` request. Touches no database; the threaded server answers it while the slow request is still running. Stages are `reading`, `grouping`, `suggesting`, `ranking` and `building`, weighted so `percent` only moves forward. A cached grid never reports progress, because it never builds one.
- `/api/folder/index-active`: Both apps' (`tagpup.web.folder_routes`); SPEC_TAGPUP_GUI.md says what it takes and answers.
- **A folder refused** (`/api/folder/scan`, `/add`, `/index-start`, `/suggest-start`, `/auto-apply`, `/rename-photos`, `/api/sync/review/include`, `/api/folder/subfolders`, and `tagpup_cli.py index`) is refused with one sentence from one place (`tagpup.files.shares.folder_refusal`, #2129): a folder on a network share that did not answer within its moment is `503` "The network share `\\server\share` is not answering just now. Try again when it is back.", naming the share and never the folder; a folder that is not there, or not a folder, is `400` "Path is not a valid directory: <path>", except on the `/index-start` routes, whose queue says `400` "No valid folder path: <path>" (up to three paths). A share is named by its server and share, or by its drive letter (`Z:`) when it is a mapped drive. `POST /api/photos/write` names no folder: for a `set` of one photo it refuses the file the same way (`responses.file_refused`): `503` with the share's sentence when the photo's share did not answer, `400` when no file is there and the photo is named by its path alone; a folder's Time Shift is that route's `shift`, and a photo it cannot reach is in its `skipped`, not a refusal.
- `/api/folder/subfolders?path=<folder_path>`: Both apps' (`tagpup.web.folder_routes`); SPEC_TAGPUP_GUI.md says what it takes and answers.
- `/api/folder/indexed`: Both apps' (`tagpup.web.folder_routes`); SPEC_TAGPUP_GUI.md says what it takes and answers.
- `/api/folder/on-disk?path=<folder_path>`: Both apps' (`tagpup.web.folder_routes`); SPEC_TAGPUP_GUI.md says what it takes and answers.
- `/api/folder/index-status?path=<folder_path>`: Both apps' (`tagpup.web.folder_routes`); SPEC_TAGPUP_GUI.md says what it takes and answers.
- `/api/faces/excluded`: Returns `{"faces": list, "total_count": int}` for every face marked as not-a-person, each carrying its `reason`, so exclusions can be reviewed and undone.
- `/api/browse-folder`: Invokes native folder dialog and returns selected path.

- `/api/tags/list`: Every word tag the library knows, with `count` (photos carrying it), `flat`, `in_taxonomy`, `has_embedding` and `is_person`. People are excluded unless `?people=1`, since the point of this view is the tags face curation could not reach. Also returns `buckets`: `flat`, `used_once` (where typos hide), `unused` (in the vocabulary, on no photo, yet still feeding zero-shot matching) and `people_without_a_path` (a person written as a bare leaf, which the keyword convention forbids).
- `/api/tags/photos?tag=`: The photos carrying one tag, newest first. Matches the whole tag, never a prefix.
- `/api/taxonomy/tree`: The tag tree's nodes, with each node's photo count and its `has_face` and `hidden_from_autocomplete`. The tree's six routes are TagPup's too, the same routes on both apps (`tagpup.web.taxonomy_routes`); the tag editor, which both pages open, is what calls them. docs/SPEC_TAGPUP_GUI.md says what each does.
- `/api/apps`: Returns `{"this": "tagpup" | "tuner", "apps": {"tagpup": url, "tuner": url}}` -- each app's page for the library the request names, on the host the page was reached by and the port the process serves that app on. The gear's link to the other app is read from it, so a page never spells a port. Both apps serve it alike.
- `/api/name-faces/status?job=<n>`: How the job behind **Name faces from tags** is getting on (`tagpup.jobs.naming_faces.status`): `{"success", "status": {"job", "library", "state": "planning" | "asking" | "applying" | "done" | "cancelled" | "failed" | "expired" | "abandoned", "phase", "stage", "label": the step in words or null, "percent": 0 to 100 or null, "done", "total", "elapsed": seconds, "cancelling": bool, "can_cancel": bool, "message": a sentence or null, "plan": null or {"faces", "photos", "by_tag", "by_comparison", "left", "earlier_apply": bool, "again": the sentence about applying twice or null}, "applied": null or {"changed", "change": the journal's change id}, "in_folder": null or {"before": {"named", "unnamed"} or null, "after": {...} or null}, "only_folder": bool (the plan and the apply are limited to the folder named at the start), "ask_seconds": how long the plan is kept, or null}}`. From memory if this process runs or ran the job, else from the library's `job_runs` (a restart says so: `abandoned`). Counts and sentences only, never a name or a path. Without `job`, the library's latest. Answers this PC only (`403`); `404` for a job the library has no record of. Both apps serve it alike (`tagpup.web.name_faces_routes`).
- `/api/name-faces/scope?folder=<path>`: What the dialog's choice between **only this folder** and the whole library shows (`tagpup.jobs.naming_faces.scope`), counts only and read-only: `{"success": true, "library": {"named", "unnamed"}, "folder": {"named", "unnamed", "photos"} or null, "why": a sentence when `folder` is null (none was given, or the library holds no photo under it), "job": the job a page opening the dialog should pick up, as `current`, or null}`. Answers this PC only. Both apps serve it alike (`tagpup.web.name_faces_routes`).
- `/api/name-faces/current`: The job a page opening the library should pick up: one planning, waiting for its answer or writing in this process, as `status` above; `{"success": true, "status": null}` when there is none. Answers this PC only.
- `/api/history?limit=<n>`: Returns the last `n` (default 20, at most 100) changes of the library the URL names, newest first, as the gear's History dialog lists them (`web/common/history-dialog.js`): `{"library": name, "changes": [{"id", "operation", "status", "created", "applied", "undone", "summary", "rows": {table: {action: count}}, "files": {state: count}, "undoable": bool, "why_not": text or null}]}`. Counts only, never a change's values, which can name people (`tagpup_cli.py history --reveal` shows them). `why_not` is why the undo would be refused out of hand, or null: `tagpup.services.journal.why_not` over `UNDO_CHECKS` (every kind of change the code makes, by its operation's name), the one account the rehearsal and the undo refuse by too. In order: a stamp of the library's first settings or a migration's record, never undone (the kind's sentence); the journal's account (`tagpup.store.journal.refusal`): not applied (its status), made at another schema version, or a newer change not undone of the same rows or photo files; then the kind's own check -- a change of the settings whose undo would put back what a switch may not (FaceNet, `tagpup.services.settings.NOT_FACENET`; a photo model too few of whose photos hold its vector) (`tagpup.services.settings.undo_check`, the switch's own check and sentence), a retiring of a model's vectors, whose vectors are gone (`tagpup.services.retire_photo_vectors.vectors_check`), and the retiring of the old detector's faces the live journals hold (`tagpup.services.journal.RETIRED`). The dialog shows it instead of Undo. A change of files is still offered when its files changed since; its rehearsal reads them. The writes of one action sent in chunks, each a change whose summary holds one `group` token (`/api/photos/write`, op `tags`), are ONE line (`tagpup.services.journal.lines`): the id of its newest change not undone, a top-level `group` (the token), `summary` `{"group", "photos"}` (`photos`: the photo files WRITTEN, the sum of `files`, not the photos its chunks planned) and `rows` and `files` summed over what is left of it, `writes` how many changes, and `members` `[{"id", "why_not"}]` those not undone, newest first, which the dialog's Undo posts one at a time through `/api/history/<id>/undo` ("Tags on 50 photos (3 writes)"); a token on one change alone is an ordinary line, and `limit` counts lines. Both apps serve it alike (`tagpup.web.history_routes`).
- `/api/sync`: Returns when the library the URL names was last in step with its folders, and its last applied sync (`tagpup.services.sync.last`, over the syncs among `job_runs`): `{"library": name, "last_in_step": time or null, "last_run": null or {"id", "started", "finished", "whole", "in_step", "found": {what: count}, "changed": {"rows", "from_files", "relinked", "queued_folders"}, "change_id"}}`. `last_in_step` is when the newest sync of the whole library that left it in step finished. `syncing` (phase 9c) is whether this process's folder watcher is syncing the library at this moment (false when it runs no watcher); TagPup's library view says so beside "last in step". Counts and times only, never a path. Both apps serve it alike (`tagpup.web.sync_routes`).
- `/api/sync/review`: Returns the folders to review in the library the URL names (`tagpup.runtime.review`, over `tagpup.services.sync.review`): each folder under the library's root folders that holds photos and no indexed photo at any depth, and is not under an ignored folder, as the topmost such folder below a root, with how many photos it holds, and `ignore_refused`, the sentence its Ignore would be refused with (it would hide a folder the library holds: `tagpup.services.settings.ignore_refusal`) or null, the page then offering no Ignore: `{"library": name, "count": int, "photos": int, "folders": [{"path", "photos", "ignore_refused"}]}`. Paths, for the page that asks, as Remove Folder's list gives them. One walk of the roots and no file read. Both apps serve it alike (`tagpup.web.sync_routes`).
- `/api/server`: Returns `{"version": name or null, "supervised": bool, "taking_work": bool, "requests": int, "busy": [what]}` -- which version of TagPup answers (the installed version's name, `YYYYMMDD-HHMMSS-<commit>`, or null for one run from its code folder), whether it takes new work (false while it drains for an update), how many requests are in flight, and what runs beside them (Suggest runs, indexing, the background tasks). The gear shows the version below its items. Answered while the server drains, with a library in the URL or none. Both apps serve it alike (`tagpup.web.lifecycle`). Every response of both apps, this one and a 503 among them, names the version answering in `X-TagPup-Version` (`checkout` for one run from its code folder): a page shows a banner, "TagPup was updated while this page was open", at the first response naming another version than its first did, and is not reloaded for the owner (`web/common/api.js`).
- `/api/server/drain`: Expects JSON body `{"seconds": number, "quiet": number, "lease": number}`. A launch's or an install's on this machine: the `X-TagPup-Launcher` header carrying the token in the server's own record of where it answers (`tagpup.launcher`, in the user's own folder), from 127.0.0.1 or ::1 only. Else 403, whatever another machine sends. Refused at once, `{"success": true, "drained": false, "waiting_for": [what]}`, while a Suggest run, an index, a bulk edit, the startup migrations or a recurring job is under way, or a request came in the last `quiet` seconds (default 0), nothing turned away. Otherwise the server takes no new work -- every other request is answered 503 with `Retry-After` and `X-TagPup-Updating: 1`, having done nothing, which the pages wait out and send again (`web/common/api.js`) -- stops its background tasks, and waits up to `seconds` (default 120, more than 0 and at most 1800; else 400) for the requests in flight to finish, a write among them: `{"success": true, "drained": true}`, after which the launch ends it; or, the time run out, it takes work again and answers `{"success": true, "drained": false, "waiting_for": [what]}`. A drained server not stopped within `lease` seconds (required: more than 0 and at most 180, else 400) takes work again: a launch asks for 20, so a launcher window closed between its drain and the end leaves no server turning requests away.
- `/api/settings`: Returns the settings of the library the URL names, as the settings dialog is made from them: `{"library": name, "stamped": bool, "exiftool_found": path, "groups": [{"name", "title", "locked", "consequences": [text], "settings": [{"key", "kind", "label", "type", "default", "info", "locked", "consequences", "value"}]}]}`. Each setting's declaration is `tagpup.core.validation.SETTINGS`'; `kind` is what `/api/rules` checks its value as; `exiftool_found` is the ExifTool the machine has, which an empty `paths.exiftool` runs. A library holding no settings is stamped first, with the defaults (a config.ini in the home is not read). Both apps serve it alike (`tagpup.web.settings_routes`).
- `/api/rules`: Returns `{"version": string, "kinds": {kind: {"rules": list}}}` -- what may be set, as data: every kind of input (`tag`, `name`, `caption`, `library name`, `grouping`, `folder`, `time shift`, `exclusion reason`, `rotate direction`, and `setting <section>.<key>` for each setting), each with its rules in order (patterns, forbidden text, lengths, ranges, choices) and the message each gives. The rules are `tagpup.core.validation`'s, which every service checks before it writes; `web/common/validate.js` fetches them once and the page checks against them before sending (docs/SPEC_TAGPUP_GUI.md). `version` changes whenever a rule does. The same for every library, so both apps serve it alike, and a page open on no library may ask it.

- `/api/activity/now`: The Activity page's "Now", which it asks every three seconds while it is in view: `{"at": time, "libraries": [{"name", "indexing": {"running": null or {"run", "run_id", "parent", "said", "state", "parents", "started", "folders", "name", "percent", "message", "progressed"}, "queued": [{"name", "folders"}]}, "suggesting": [{"library", "folder", "status", "completed", "total"}], "jobs": [{"job", "run_id", "started", "run", "parent", "progress", "library", "state", "source"}], "batches": [the rows of `/api/activity/batches` of the library]}], "syncing": null or {"library", "folder", "started", "state", "progress": null or {"phase", "folders", "files", "folder", "progressed"}}, "watching": bool, "server": {"version", "taking_work", "requests", "busy"}}` -- for every library in the data folder, its index queue (the run under way with when it last reported, `progressed`: the page says how long it has run and how long since it moved; `run_id`, `parent` and `said` those of its own row in `job_runs`, which the page nests it by (`parent`) and words its phase from (`said`; `run_id` and `said` null while the row is not read or was never claimed, `parent` then the id the innermost job tag of the library among the tags it was queued under names, `tagpup.core.runs.parent_of`, the rule its claim records its parent by); `parents`, the tags of the runs it was queued for, stays in the reply for an older page) and Suggest runs in this process, and the runs a process is running for it now (its `running` rows in `job_runs`, whichever process runs them: a recurring job's, and an index another process runs -- a CLI's `sync --apply` -- by its own tag, this process's own index being its queue's above and not listed again, except one whose end could not be written, which stays `running` and is listed by its own tag until the queue's next claim of that library; `parent` the id of the run it is part of, or null; `progress` null or what it last said, `{"phase", "said", "counts", "progressed"}`, `said` the phase in the words the page shows, worded by the server alone -- `tagpup.services.activity.PHASE_SAID`, a sync's from `sync.PHASE_SAID`, an index's from `indexing.PHASE_SAID` -- or null for a phase a newer version wrote); the folder watcher's sync under way, with how far it has got: for a sync of the whole library, a run of the `sync` job, its phase -- walking the folders, walking them again before a removal, reading what changed -- the folders walked and photo files found so far (`folders`, `files`), or, reading what changed, the files read so far of those to read (`done`, `of`), and when it last said so, from that run's row (`tagpup.services.sync.walked`), and the folder its walk is at, by its whole path, from this process's memory (`sync.walking_at_into`; null when another process walks it), which shows before the row has said anything -- the counts trail the live folder by up to 10 s; `progress` is null when the walk has no folder yet and the run has said nothing, when the library's runs cannot be read, and for a sync of one folder, which records no run while it runs; whether the server takes work (false while it drains for an update). All of it is one read model, `tagpup.services.activity.runs_now`: the `running` rows are the truth and this process's memory only adds what no row says; each run's `state` is `running`, or `stuck` once its last progress (`progressed`) is more than 5 minutes old (`activity.STUCK_AFTER`, the one statement of the rule; a run that has said nothing is not stuck); a row's `source` is `row`, or `watcher` for the row of the watcher's whole sync; a library whose runs could not be read is listed all the same, the other libraries said, and why is said by `/api/activity/jobs`' `error`, not here. A folder is named by its last part. The Activity routes answer this PC only: a request from any other address is refused `403` (`tagpup.web.activity_routes`). Neither this nor the page's other reads count as somebody using the app: an update's quiet moment is not held back by an open Activity page. Both apps serve the Activity routes alike, under no library's address.
- `/api/activity/batches`: The batches of photo files running or waiting in every library, in this process or another (tagpup.services.batches): `{"batches": [{"ticket" (this server's number to cancel by; null for another process's), "id" (the journal's change, null until planned), "operation", "library", "photos", "done", "conflict", "planned", "started", "state": "running"|"queued"|"stopping", "position" (0 is the one running), "here"}]}`. A batch is a change of more than 25 photo files; its files' states are its counts. A change whose process has ended is not listed (the next open settles it); a batch waiting here is lost if the server restarts, before anything is written. This PC only.
- `/api/activity/batches/cancel` (POST): Expects JSON body `{"library": string, "ticket": int}`. Stops a batch of this server: a running one after its chunk of 25 files, with what it wrote applied and in History; a waiting one never starts. `404` for a library or a ticket this server does not have (finished, or another process's), `400` for a ticket that is not a whole number. This PC only.
- `/api/activity/jobs?runs=<n>`: Each recurring job for each library: `{"runs_jobs": bool, "check_every": seconds, "libraries": [{"name", "error"?: why the library could not be read, "last_finished": null or {"what", "kind", "outcome", "finished"}, "jobs": [{"name", "period", "reason", "per_library", "about", "last", "running", "next_due", "failing": bool, "runs": [{"id", "started", "finished", "seconds", "outcome", "changed": {count: int, "failure": kind}, "error": text or null, "failure": kind or null, "run": tag}]}]}], "needs_you": [{"kind", "means", "items": [{"library", "job", "sentence", "count", "since", "last", "run", "run_now": bool, "next_step"}]}]}` -- each as `last`, `running` and `next_due` say it (the outcome of a run is `running`, `done`, `failed` or `abandoned`; `next_due` is local time, `YYYY-MM-DD HH:MM:SS`, now for a job never run), with its last `n` runs (default 10, at most 50), newest first, and `failing` while it is one of Needs you. `changed` is the run's counts, and the text `failure` beside them for a failed run (its kind); `error` is the note a failed or abandoned run left, which can name a folder; `failure` is a failed run's kind: `share` (a network share did not answer), `locked` (another program held the library), `waited` (TagPup's own work was in the way; the next run settles it), `refused` or `error` (also every run that failed before kinds were written). `needs_you` is each job of each library whose last run that ended failed with a kind other than `waited` (an abandoned run neither adds nor settles), grouped by kind: what the kind means and the next step, the newest failure's sentence (which can name a folder) and run tag, how many runs failed since its last done one, when the first started (`since`) and the newest finished (`last`), and, for each item, `run_now` when it is a recurring job the POST below starts and `next_step`, the next step naming how that job is run again; a library that cannot be read is left out. `run` is the run's tag (`job:<library>:<id>`), which the lines it logged carry. `runs_jobs` says whether this server runs the recurring jobs (the server does; one a test started or with `TAGPUP_NO_JOBS` does not).
- `/api/activity/sync`: Each library's syncs and watched folders: `{"watching": bool, "libraries": [{"name", "last_in_step", "last_whole", "last_folder", "review_folders", "review_url", "roots": [{"path", "there", "answering", "away_since" (a root not answering only), "watched"}], "watches": [path], "watcher": null or {"last_event", "pending_folders", "whole_pending", "last_sync", "not_watched"}}]}` -- when it was last in step, its newest sync of the whole library and of one folder (`{"id", "started", "finished", "seconds", "whole", "in_step", "found", "changed", "change", "run"}`, counts), how many folders under its roots wait to be reviewed (as its newest whole sync counted them) with TagTuner's page on the library opening Folders to review (`?review=1`), its root folders -- each on disk or not (`answering` false for one on a network share that does not answer, looked at through a bounded wait: not answering, never missing, and `away_since` the local time, `YYYY-MM-DD HH:MM:SS`, its share stopped answering), watched or not -- the folders the watcher watches for it, when a change in them was last noticed, and the watcher's last sync of it.
- `/api/activity/snapshots`: Each library's snapshots, read-only: `{"libraries": [{"name", "snapshots": [{"name", "kind", "taken", "age_seconds", "bytes"}], "bytes"}], "bytes"}` -- kind (daily, weekly, monthly, before-restore), when taken, age and size, and the disk they take, each library's and all together. Restoring one is the CLI's (`snapshots restore`).
- `/api/activity/server`: The server: `{"version", "taking_work", "busy", "running_since", "pid", "background": [task]}` -- the version answering, since when this server runs, and the background tasks it runs.
- `/api/activity/timeline?limit=<n>`: One timeline of what was done, newest first, at most `n` entries (default 50, at most 500): `{"limit", "more": bool, "entries": [{"kind": "change" | "job" | "sync" | "index" | "update", "library", "time", "finished", "seconds", "what", "outcome", "counts": {what: int}, "id", "run", "error"}], "unreadable": [{"library", "error"}]}` (`unreadable`: each library whose timeline could not be read, said rather than left out) -- each library's journal changes (a sync's own change is its sync's entry), recurring job runs and syncs (the run of the `sync` job that ran a sync whose record is read is that sync's one entry: kind `sync`, its record's `what` and counts, the run's `id`, `run`, times, `parent` and `progress`, and, when the run did not end done, its `outcome` and `error`), and its runs of the indexer: each its `index` row of `job_runs`, whichever process ran it, kept across a restart (`what` "index of N folder(s)", never a path; `outcome` completed, cancelled, failed, abandoned or running; `error` its note when it failed or was abandoned). A job's and an index's entry also carry `parent` and `progress`, as in Now; an index's also `syncs`, the tags of the syncs it is part of (a folder sync's index, which has no `parent` row while its sync runs). Every run the Activity routes list -- here, in Now, a job's runs, a library's last syncs -- carries `logs`: the logs its lines are in, its own first (a run of the indexer's own file, then the server's; a sync or a job run, the server's, then the own file of each run of the indexer it queued, whose lines carry its tag too), named by `tagpup.logs` alone; the page reads a run's lines from the names it is sent and never spells one.
- `/api/activity/logs`: The logs in `data/logs`: `{"folder", "server": the web server's own log, "levels": [level], "groups": ["system", "run"], "keep_runs": int, "sections": [{"section", "words", "aside"}], "logs": [{"name", "program", "source", "group", "kind", "library", "section", "bytes", "modified", "rotated": [{"name", "bytes"}]}]}`, the most recently written first, in two groups (`group`): `system`, a program's own log -- the web server's (`tagpup_web.log`), its console output (`tagpup_web.console.log`), the MCP server's, and any other TagPup wrote -- and `run`, a run's own log with its `kind` and `library` (each run of an indexer, `indexer-<library>-<run>.log`, one file a run; a one-off script's, named the same way by its own kind, as `scripts/mint_identities.py` names its; a failed test run's, kind `run_tests`, with no library; `kind` and `library` are null for a system log); `source`, the log in a few words (a program's: "Web server"; a run's: what ran, its library and when it started, to the minute, "Indexer, photo_index, 11-25 15:23"; "Test run, 09-21 15:05"); `section`, the one of `sections` the Activity page lists it in (`tagpup.logs.section_of`): `system`, `indexer`, `scripts` (every other kind of run: a one-off script's) or `run_tests`; `sections`, in the page's order, each in words ("The programs' own logs", "Indexer runs", "One-off scripts", "Test runs") and whether it is set aside -- folded until opened -- at first (one-off scripts and test runs). Each rotates at 5 MB, keeping five (`<name>.1` ... `.5`); the console output is rotated when the server starts. The run logs of each library and kind are kept to the last `keep_runs` (5), the older ones removed with their rotated copies when the server starts; never the log of a run any library's rows say is running, and never any of a library whose runs cannot be read at that start (it is said in the server's log); a test run's are tools/run_tests.py's own.
- `/api/activity/logs/<name>?limit=<n>&level=<level>&text=<text>&run=<tag>&before=<offset>&after=<offset>`: The newest `n` records (default 200, at most 1000) of the log `name` (a file in `data/logs`; `404` `{"success": false, "error": sentence, "removed": bool}` for any other name: `removed` true, with the sentence saying the run's log was removed and the last runs' logs are kept, for a run's log whose library and kind keep that many others last written after the run started (the order the server's start removes by); false for one not written (yet) or no log at all), newest first, each `{"time", "ms", "level", "thread", "logger", "runs": [tag], "message", "offset"}` -- a line and the lines under it (a traceback) are one record; a line the log's format did not write (the console's) is a record of its own, with `level` null -- at `level` or above (`DEBUG` ... `CRITICAL`; a line without a level always is), holding `text` in any case, and carrying the run's tag `run`. Read from the end, never more than 2 MB of it: `before`, the `start` a read answered, reads the records before it; `after`, the `end` a read answered, only those written since -- a file smaller than that has rotated, and is read from its end again (`rotated`). Returns `{"name", "bytes", "records", "start", "end", "looked_at", "complete", "rotated"}`; `400` for an unknown level or a `run` that is no run's tag. A sync writes its own end line, its one closing line (what it looked at, found and changed, the rows it removed with their faces and how many of those were named, how it ended; a failed one in the words of its failure), and a sync of the whole library its start line too, to the server's log under its run tag, so they are among the lines `run` reads: INFO for a sync of the whole library, a failed one, and a folder's that found, changed or queued something (worth a record, whether or not the record could be written), DEBUG for a folder's that found nothing worth a record.
- `/api/activity/logs/<name>/raw`: The end of the log `name` as written, at most 1 MB, from a line's start, as plain text.
- `/api/activity/logs/<name>/download`: The whole log `name` as a file to save, streamed from the disk.

### `POST` Endpoints

**What may be set.** A tag or a person's name being set is refused with `400` and a message saying why if it holds `|` or `\` (which other programs read as a break between levels), a control character such as a tab or a line break, or nothing at all. A tag also may not have an empty level (`A//B`, `A/`); a person's name is one level, so it may not hold `/`. The rules are the `tag` and `name` kinds of `tagpup/core/validation.py`, the same as TagPup's, which `/api/rules` publishes and the page asks before sending. A name is not one of TagTuner's lists (`Unknown Faces`, `Ungrouped`, `Excluded`, `Unmatched`), whatever the case.

- `/api/databases/create`: Expects JSON body `{"db_name": string, "root": {name, folder}}`, `root` optional: the root's name and its folder of this PC. Creates a new empty database file, seeded with the default taxonomy categories; with `root`, this machine's map places the root at the folder and the library is made holding it, one change of its History (`tagpup.services.libraries.create`, docs/plans/set-roots-for-a-library.md). Returns `{"success": true, "db_name"}` and, with a root, its `root` and `folder` as stored. The same create again (a second tab, a retry after a lost reply) is answered `200` as made, the root set once, when this machine's map places the root at that folder; a library holding the root where the map places it nowhere is refused, `400`, the map untouched (moving a root is Roots' Change location). `400` with the sentence, nothing made, for a name or root refused (a root's name or folder that is not one, a map keeping the name at another folder or another root at the folder (one inside or over another's is kept: the deeper root wins), a library of that name holding photos under it); `400` "The library was made, but not its root: ..." when the library was made and the root's change refused; `503` for a share that did not answer. This PC only.
- `/api/name-faces/start` (POST): Expects JSON body `{"folder": path, "only_folder": bool}`. Begins **Name faces from tags** as a job on a thread of this process (`tagpup.jobs.naming_faces.start`): the plan of the naming (`tagpup.services.faces_from_tags.plan`) is read -- nothing is written -- and the job then waits for its answer. `folder` is the folder the page has open (optional), whose named and unnamed faces are counted before and after. With `only_folder` exactly `true` the plan, and so the apply, are limited to `folder` and its subfolders (`tagpup.services.folder_scope`: the folder spelled by its root's first place, its photos one range of the path index): the plan is the whole-library plan restricted to those photos, `status.only_folder` is true, and the request is `400` with a sentence when no `folder` is given or the library holds no photo under it, nothing begun. Returns `{"success": true, "status": {...}}` as `status` above; a plan already waiting for its answer is returned as it is when it is for the same scope, else `409` with that plan in `job` (a question for the whole library is not handed back as the answer to "only this folder", nor the reverse; for two folders it says "ANOTHER folder", the status naming none). `409` (`success` false, `error` a sentence) when the library is being indexed, synced, verified, worked on by Suggest or edited in bulk (here or in another process), or when the job is planning or writing already -- then `job` is that job's status, for a page that clicked again. Answers this PC only.
- `/api/name-faces/confirm` (POST): Expects JSON body `{"job": int}`. The answer Yes to the job's plan: writes the faces it named as one journaled change of the library (`tagpup.services.faces_from_tags.faces_from_tags`, of the plan the job asked about; History undoes it). A library it was applied to before says **Applied before** in the plan. All or nothing: a face named or ruled out since the plan was read refuses the whole change (`failed`, nothing written). Returns `{"success": true, "status": {...}}`. `404` for a plan this process no longer holds (a restart), `400` for a plan let go after `ask_seconds`, with nothing to write, `409` when the job is not waiting for an answer or the library is busy. Answers this PC only.
- `/api/name-faces/cancel` (POST): Expects JSON body `{"job": int}`. No to the question, or Cancel while it works: a plan or a question is let go (nothing changed); a write not begun is not made; a write begun finishes whole. Returns `{"success": true, "status": {...}}`, `cancelling` true while it stops; a job that has ended is no error. Answers this PC only.
- `/api/history/<int:change_id>/undo`: Expects JSON body `{"apply": bool}`. Without `apply`, rehearses undoing the change (`tagpup.services.journal.undo`): nothing is written, and the answer says what would be put back and what refused. With `apply`, undoes it: a change of rows only where the rehearsal restores every row exactly, a change of photo files file by file, each file no longer holding what the change left refused and named by photo id. Returns `{"success", "dry_run", "change", "attempted", "changed", "refused", "errors": [{"what", "why"}], "differences": [text], "would_put_back": int}` (`would_put_back`, of a rehearsal: the rows or files the undo would put back; `differences`: what it would not), with `error` when it is not a success; a refusal, with nothing written, is `400` -- among them an undo of a change of the settings that would put back on the ignored folders one hiding a folder the library holds (an Add's taking off, once its folder is recorded: Remove takes it out of the library instead). After an undo that changed something, TagPup's cached folder scans are let go. Both apps serve it alike (`tagpup.web.history_routes`).
- `/api/sync` (POST): Expects JSON body `{"apply": bool, "folder": path}`. Syncs the library the URL names with its folders -- its root folders (`library.roots`) and every folder it holds photos in -- or with `folder` (`tagpup.runtime.Runtime.sync`, over `tagpup.services.sync`): each file compared with its row by path, size and modified time. Without `apply`, a dry run: what it found, and a rehearsal of the rows it would write; nothing is written, neither a row nor a file. A library behind this version's migrations is not migrated by a dry run: `behind` counts the migrations it lacks, and the rehearsal waits until an app has opened it. With `apply`, rows of files changed outside are read again from the files and rows of files that moved follow them (by name, size and modified time -- or, a file renamed in its own folder, by its folder, size and modified time -- where that match is one-to-one, else by DocumentID; a match that is not one-to-one is counted as ambiguous, and the folders of its files are not queued), as one change of the journal (`sync`), undoable; the folders the library holds that hold new files go on this process's index queue, each without its subfolders (TagTuner's indexing panel shows them); a folder under a root holding no indexed photo is counted to review (`/api/sync/review`), never indexed on its own, and one under an ignored folder is passed over; the row of a missing file is removed with its faces, in the same change (`to_remove`, and the faces and named faces it takes, `to_remove_faces`, `to_remove_named`; `changed_by_kind` `removed`, `removed_faces`, `removed_named`; owner, DECISIONS 2026-10-28), only by a sync of the whole library that looked at every folder, when it was not paired as a move or held back as a possible copy and its root is confirmed there (the root's first place is a folder and a file of that root was found), and a second walk of the whole library, made only when there is a row to remove, finds the same (a file moved while the first walk ran is in neither of its listings; a second walk that cannot look at every folder removes nothing): an unplugged drive, a root gone or repointed at an empty folder, and a sync of one `folder` remove nothing, and a row another sync or Remove Folder took meanwhile is skipped; the other missing files are counted and kept; the rows under a folder it could not look at -- a root on a share not answering, a folder whose listing failed -- are counted as not looked at, neither missing nor moved, and leave the library not in step; and the run is recorded (`GET /api/sync`) -- unless it was refused or its write failed, when nothing is queued or recorded; a record that could not be written is a `warnings` entry, not a failure of the write. Returns `{"success", "dry_run", "refused", "attempted", "changed", "changed_by_kind": {"from_files", "relinked", "removed", "removed_faces", "removed_named"}, "queued", "in_step", "change", "counts": {"rows", "files", "folders_walked", "new", "new_folders", "review_folders", "review_photos", "ignored_files", "outside_roots_files", "changed", "never_stamped", "to_write", "fields", "unreadable", "moved", "moved_faces", "moved_named", "moved_changed", "occupied", "ambiguous_rows", "ambiguous_files", "held_back_folders", "unreadable_files", "missing", "missing_folders", "to_remove", "to_remove_faces", "to_remove_named", "folders_gone", "roots_gone", "not_looked_at", "folders_not_looked_at"}, "behind": int, "skipped": int, "warnings": [text], "errors": int}`, with `error` when it is not a success; counts only, never a path. A refusal, with nothing written, is `400`: for a `folder` that is not a full path (`tagpup.core.validation`'s `folder`), and for one the library holds no photo under that is under none of its root folders. After an apply that changed rows, TagPup's cached folder scans are let go. An applied sync of a `folder` is a folder's Refresh (`tagpup.jobs.recurring.refresh_folder`): it takes the library's walk in this process, as the folder watcher's sync of a folder does, and while a run of the `sync` job (or another folder's sync) holds it answers `{"success": false, "dry_run": false, "folder": "running", "whole": null, "whole_run_id": null, "whole_why": null}`, nothing synced; else its answer above gains `"folder": "synced"` (or `"not synced"`, when it is not a success) and `whole`, what became of the whole sync it starts on this server's recurring runner when it found a file gone (`counts.missing` above 0), since a sync of one folder removes nothing: `null` when the folder was not synced (a refusal, a failure: the whole sync was not assessed), `"not needed"`, `"started"` (with `whole_run_id`, the run of the `sync` job), `"running"` (a run of it holds the claim, in this process or another), `"no runner"` (a server that runs no recurring jobs), `"not yet"` (not started within ten seconds) or the claim's other `why`; `whole_why` says why it was not started, in the words `/api/activity/jobs/run` says it (`recurring.said`), else null. Both apps serve it alike (`tagpup.web.sync_routes`).
- `/api/sync/review/include` (POST): Expects JSON body `{"folder": path}`. Include: queues the folder, with its subfolders, on this process's index queue (`tagpup.runtime.Runtime.include`); sync keeps it in step from then on. Returns `{"success": true, "queued": int}`; `400` for a folder that is not a full path, not on disk, or under none of the library's root folders; `503` when the folder's network share did not answer. Both apps serve it alike.
- `/api/sync/review/ignore` (POST): Expects JSON body `{"folder": path}`. Ignore: adds the folder to the library's ignored folders (`library.ignored`, `tagpup.services.settings.ignore_folder`), a journaled change of its settings that History can undo; sync never offers it, or a folder under it, again. Returns `{"success": true, "changed": 0 or 1, "change": id or null}` (`changed` 0 when it was ignored already); `400` for a folder that is not a full path, and, nothing written, for one that is a folder the library holds (rows, or added) or above one, which the Ignore would hide: the sentence names it and says to remove it first. Both apps serve it alike.
- `/api/settings` (POST): Expects JSON body `{"values": {key: value}, "acknowledged": [group]}`. Changes those settings as one journaled change (`change settings`), so it is in the library's history and can be undone (`tagpup_cli.py undo`). Refused with `400` and the validator's message, and nothing written, for a key that is no setting or a value that may not be set, or for a switch of the face model to `mtcnn-facenet`, which no library is put on (`tagpup.services.settings.NOT_FACENET`), or for ignored folders (`library.ignored`) one of which, not on the list before, is or is above a folder the library holds (rows, or added), which it would hide: the sentence names it and says to remove it from the library first, asked at the write (`tagpup.services.settings.ignores_refusal`) -- and for a change to a locked setting whose group (`clip`, `face-model`, `exiftool`) `acknowledged` does not name, the message listing each such group and what changing it means (the lock is `tagpup.services.settings.change`'s, so it holds for every caller; the dialog names each group whose consequences were ticked). After a change the process lets go of the models and photo index the library no longer uses (`tagpup.runtime.Runtime.settings_changed`). Returns `{"success": true, "changed": int, "settings": [key], "locked": bool, "change": id, "photo_vectors": {"key", "holds", "without", "said"} or null}`: `changed` counts the settings whose value changed; `locked` says one of them was a locked one (the photo model, the face model, the ExifTool program), after which the page reloads; `photo_vectors`, for a change of the photo model (`model.name`, `model.pretrained`, `model.preserve_full_frame`, `model.max_aspect_ratio`, `model.force_image_size`), is the model key switched to, how many photos hold a vector under it and how many none, and its sentence (`said`), shown to the owner before the reload. A switch of the face model counts nothing (`tagpup.services.settings.change`).
- `/api/taxonomy/create`: Expects JSON body `{"name": string, "parent_id": int, "has_face": int}`. Adds a tag to the tree (docs/SPEC_TAGPUP_GUI.md).
- `/api/taxonomy/update`: Expects JSON body `{"id": int, "has_face": int, "hidden_from_autocomplete": int}`. Sets a node's flags, and its descendants'.
- `/api/taxonomy/delete-check`: Expects JSON body `{"tag_id": int}`. How many photos carry the tag or one under it.
- `/api/taxonomy/delete-confirm`: Expects JSON body `{"tag_id": int, "action": string, "target_tag": string, "force": bool (optional)}`. Takes the tag off its photos, or moves them to `target_tag`, then out of the tree. **A person a face names is not deleted** (`400`, "N face(s) are named ...: unname them first, or delete with force"); `force` unnames those faces in the same transaction (they become faces to review, not decided as nobody) and then deletes; the database also refuses on any connection (migration 29). A `move` of a person onto another repoints their faces to the target first. Clears TagPup's cached scans of the library whichever app served it.
- `/api/taxonomy/rename`: Expects JSON body `{"tag_id": int, "new_name": string}`. Renames a node, its descendants and the photos carrying them. Clears TagPup's cached scans of the library whichever app served it.
- `/api/face/match`: (Both apps.) Expects JSON body `{"face_id": int, "person_id": int (preferred), "person_name": string}`. **The person** is named by `person_id` (their node's id, `person.id`): what a page that has the person sends, and the only way to name one of two people called alike. `person_name` is still read when no `person_id` is sent (the CLI, the MCP, a page not reloaded since the update) and is refused with `400` naming the candidates (their tag paths) when two people have it, and when it is a group; a `person_id` that is nobody's (merged or deleted in another window) is `404` and makes no one. Returns `changed`, 1 when the name or its being the person's decision changed, 0 when the face was this person's already by hand; a face carrying the name as an automatic one (clustering's, or its photo's tag's, #788) becomes the person's decision. An excluded face is refused with `409`: it must be restored before it can be named. `person_name` must be a name that may be set (above). **The person is also put on the photo, the tag first** (#861; `tagpup.services.face_people`): the person's keyword is written into the photo's file as one journaled change of photo files unless the photo's keywords name the person already; a tag that cannot be written (the file cannot be read, a person the tree files in two places) is refused with `400` and the face stays unnamed. A face that carried another person's name is renamed: that person's keywords come off the photo unless another face is them (`tags_removed`). Returns `tags_written`, the files written (0 when the photo had the person). TagPup's page writes the tags itself and says `page_writes_tags` (see SPEC_TAGPUP_GUI.md).
- `/api/face/unmatch`: (Both apps.) Expects JSON body `{"face_id": int, "page_writes_tags": bool (optional)}`. Takes the name off as the person's decision "nobody", and the person's keywords off the photo unless another face of it still carries them (#861); the face changes first, so a tag that could not be taken off is said (`warning`) and the face stays unnamed. Returns `changed`, `tags_removed` (the files written). `page_writes_tags` is TagPup's page, which takes the tags off through its own save: the answer's `untag` says which, and no file is written here.
- `/api/faces/match-bulk`: Expects JSON body `{"face_ids": list, "person_id": int (preferred), "person_name": string}`. **The person** is named by `person_id` (their node's id, `person.id`): what a page that has the person sends, and the only way to name one of two people called alike. `person_name` is still read when no `person_id` is sent (the CLI, the MCP, a page not reloaded since the update) and is refused with `400` naming the candidates (their tag paths) when two people have it, and when it is a group; a `person_id` that is nobody's (merged or deleted in another window) is `404` and makes no one. Matches face IDs in bulk. Implements duplicate-tagging protection. Excluded faces are skipped, never named. Naming also puts the person on each photo: decided and refused as a whole up front (two faces in a photo, the person already on another face of one, a name two people have, or a branch of the tree), then written as ONE batch of photo files (`tagpup.services.face_assignment`: claimed and queued with the others, stopped by Cancel on the Activity page, the strip showing how far it is; the request waits for the end) whose photos' faces are written in the transaction that marks each file done, so a photo and its faces never disagree; a photo whose file cannot be written keeps its face unnamed, and a face somebody named or ruled out since the click is left as it is and said. More than 5,000 photos to write is `400`, nothing changed; `409` when too many batches wait ahead. Returns `{"success", "matched", "matched_ids", "skipped_excluded", "tags_written", "not_named", "change" (the journal's change: History's undo of it puts the faces and the files back), "warning" (when it did not all happen)}` — `matched` is the faces actually named, `not_named` the faces asked about and left unnamed, and the page offers Undo for `matched_ids` only. `person_name` must be a name that may be set (above).
- `/api/faces/unmatch-bulk`: Expects JSON body `{"face_ids": list}`. Unmatches face IDs in bulk, marking each as a person's decision that it is nobody (`name_source = 'manual'`). The people the faces were named are taken off their photos unless another face of the photo is them, in the same batch as `match-bulk`'s (the photo's faces are written with its file); faces that carry no name write no photo and are marked after it. Returns `{"success", "changed", "tags_removed", "change" (None when no photo was written), "warning" (when it did not all happen)}`. An assignment is taken back by History's undo of its `change`, not by unmatching.
- `/api/roots`: The Roots dialog of both pages (`web/common/roots-dialog.js`, `tagpup.web.roots_routes`, over `tagpup.services.roots_location`; docs/ARCHITECTURE.md, "Roots and machines"). Returns each root of the library the URL names and where this machine keeps it: `{"library", "map": path of machine_roots.json, "problem": null or a sentence (the map cannot be read), "busy": [what runs or is queued for the library], "roots": [{"name", "address", "added", "places": [native folder], "active": the first place or null, "previous": the second or null, "writes_to": "Tags and renames are written to files at <active>." or null, "writes_to_place": the folder files are written to (the first place) or null; the page compares it with `active` as paths and folds the sentence away while they are one, "mapped": bool, "rows": photos under it or null, "shared_with": [names of the other libraries of the data folder that hold a root of this name: the machine's map is one for them all]}]}`. The first place is where files are read and written; the others are where the root was, kept so every path is still recognised. A library with no roots answers `"roots": []`. Answers this PC only (`403` from any other address); never writes.
- `/api/roots/change-location` (POST): Expects JSON body `{"root": name, "location": folder, "dry_run": bool, "override": bool, "from": folder}`. Moves the root to `location` on this machine (`tagpup.services.roots_location.change_location`, `tagpup.config.set_location`): the map's edit alone, never a row -- the new place first, the old kept after it, written whole and renamed over under the map's edit lock. A dry run unless `dry_run` is false: the same answer with `verify` (a sample of the new place: `{"root", "location", "reachable", "state": "ok" | "away" | "no_drive" | "no_folder" | "unreadable", "message", "rows", "checked", "matches", "differs", "unread", "missing", "unreadable", "outside", "outside_rows", "native_inside", "stopped": null | "unreachable" | "time", "poor", "poor_why", "summary"}`: 200 rows spread evenly over the rows in path order, each file looked at once, `matches` has the size and modified time the row recorded, `differs` is there and changed since, `missing` is not there; a place that cannot be reached is `reachable: false` and nothing is counted as missing; a network share that does not answer, or says it is not there (a server asleep), is `away`, and `no_drive` is a local drive letter that is not there (#2889); the look at the location waits 15 seconds at most, a share that stops answering half-way ends the sample) and nothing written. Refused, nothing written, `400`, with `error` a sentence: a location that is not an absolute folder here, whose local drive or folder is not there, over or inside another root of the library, or a poor result (more than 5% of the rows looked at missing, or the place cannot be reached) unless `override` is true; `409` while anything of the library is running or queued (an index run, Suggest, a sync, named in `error`; `busy` lists them), while another change of the root is under way, and when the map has changed since the page looked (`from` is the place it saw: another tab, a hand edit). Returns `{"success", "dry_run", "changed": 1 when the map was written and 0 when the root was at that place already (`unchanged`), "error", "root", "current", "places", "location", "writes_to", "verify", "message"}`. Each change is a run in `job_runs` ("moved root pictures to ... (was ...)"), which the Activity page lists. A running server finds the new map by itself (a connection within a second) and rebuilds the caches of this machine's paths.
- `/api/roots/add` (POST): Expects JSON body `{"root": name, "location": folder, "address": string, "dry_run": bool}`. Sets root `root` on the library at `location`, a folder of this PC (`tagpup.services.roots.set_root`, docs/plans/set-roots-for-a-library.md): every row under the place becomes the root's row, its place is added to the folders sync walks and each folder under it holding photos and no indexed photo is ignored, in ONE journaled change (`set root: <name>`, undone from History); the machine's map is written first, only once the dry run passes. A dry run unless `dry_run` is false: the same answer, nothing written. Returns `{"success", "dry_run", "changed": photo rows converted, "error", "root", "location", "ignored": folders it would ignore, "converted": {"table.column": rows}, "rows": {table: rows}, "settings": [keys], "change": its id once applied}`. Refused, nothing written, with `error` the service's sentence: `400` for a name or folder that is not one, a map that keeps the name elsewhere or another root at the folder (a root inside or over another's place is kept: the deeper wins), a root of that name already, and the store's refusals as counts (rows that would not round-trip or would become one, none of the library's photos under the place, rows another root holds inside it); `503` when the folder's network share does not answer; `409` while anything of the library, or of another library holding a root of that name, runs or is queued (named in `error`). Answers this PC only.
- `/api/roots/remove` (POST): Expects JSON body `{"root": name, "dry_run": bool}`. Removes root `root` from the library (`tagpup.services.roots.remove_root`): its rows made this PC's paths again, its row deleted, in ONE journaled change (`remove root: <name>`); the machine's map keeps the root (another library may hold it, an undo needs it). A dry run unless `dry_run` is false. Returns the same shape as `/api/roots/add`. Refused, nothing written: `400` for a root the library has not, a row that would still name it (an inner root's set to undo first is named); `409` while anything of the library runs. Answers this PC only.
- `/api/folder/index-start`: Both apps' (`tagpup.web.folder_routes`); SPEC_TAGPUP_GUI.md says what it takes and answers.
- `/api/folder/index-cancel`: Both apps' (`tagpup.web.folder_routes`); SPEC_TAGPUP_GUI.md says what it takes and answers.
- `/api/folder/remove`: Both apps' (`tagpup.web.folder_routes`); SPEC_TAGPUP_GUI.md says what it takes and answers.
- `/api/faces/exclude`: (Both apps.) Expects JSON body `{"face_ids": list, "reason": string (optional), "bulk": bool (optional)}` (a single `face_id` is also accepted). The reason is one of `not a person` (the default), `stranger`, `bad crop`, `duplicate` or `ignored cluster`, in any case; any other is refused with 400 and nothing is excluded. Marks faces as not-a-person. Any name they carried is cleared, and the person is dropped from the photo when no other face of theirs remains in it -- from its keywords too, written into the file (#861; `page_writes_tags` and `tags_removed` as `/api/face/unmatch`'s); the tag goes even when it was typed by hand (a face that is not them is not a person of the photo). A selection ruled out in bulk (Exclude selected, Ignore cluster) sends `bulk`: the same rule for many photos, as one batch of photo files (`tagpup.services.face_assignment`) that the request waits for -- the people taken off the photos no face of theirs remains in, each photo's faces written with its file; faces that carried no name touch no photo and are not in the change. Returns `excluded`, `tags_removed`, `change` (the journal's change, which History's undo puts back with the names, their deciders and the tags) and, when it did not all happen (a photo that could not be written, the batch stopped), a `warning`; `400` over 5,000 photos to write, `409` when too many batches wait ahead. Excluded faces take no part in clustering, match suggestions, automatch, or the Identify Faces queue. Returns `excluded` as the rows actually changed.
- `/api/faces/restore`: Expects JSON body `{"face_ids": list}`. Reverses an exclusion, returning the faces unnamed and unclaimed so they can be identified again. Only faces that are excluded are touched; returns `restored` as the rows actually changed.
- `/api/tags/merge`: Expects JSON body `{"from": string, "into": string, "apply": bool, "retire": bool}`. Renames a tag, and every tag under it, or merges it into another, across the photo files, `photos.tags`, `tag_taxonomy` and `tag_embeddings` (`tagpup.services.tags.merge`). In the tree, the tag's branch moves under the target and joins any nodes already there. `retire` drops the tag without a target and takes its branch out. **Defaults to a dry run** — without `apply` nothing is written and the plan comes back, reporting how many photos carry the tag or one under it, how many already carry the target, and how many embedding and taxonomy rows would go (the taxonomy count is the tag's branch). Taking the tag out of the tree is what stops it being suggested, because zero-shot candidates are the configured words and the tree's leaves. Its cached CLIP embedding is dropped too. A photo that could not be rewritten still carries the tag, so the tree keeps it and the reply carries `error`. TagPup's in-memory `suggest_status` lives in another process and is not refreshed by this. `into` must be a tag that may be set (above), may not be `from` or under it, and is written in its one spelling, each level trimmed; `from` is not checked, so a bad tag can always be merged away.
- `/api/person/rename`: Expects JSON body `{"person_id": int (preferred), "old_name": string, "new_name": string}`. Renames the ONE person picked (`tagpup.services.tags.rename_person`): their node's name changes, and the faces and the photos' lists of people follow in the same transaction, by the id they hold; the photos carrying the person's tag are rewritten after. It never joins two people of the same name and never merges into a person who is there (`new_name` already a node of that group is refused, "merge them instead"; merging is `/api/tags/merge`). An `old_name` no person tag has is refused with `400` ("create the person first"); one two people have is refused with `400` naming the candidates; a stale `person_id` is `404`. A photo whose file could not be rewritten is reported (it still holds the old path until the change is resumed). `new_name` must be a name that may be set (above).
- `/api/photo/unmatch-all`: Expects JSON body `{"photo_path": string, "page_writes_tags": bool (optional)}`. Takes the names off every face of the photo and the keywords of the people they named off the photo, typed by hand or not (#861; as `/api/face/unmatch`).
- `/api/photo/automatch`: Expects JSON body `{"photo_path": string}`. For each unmatched face in the photo, finds the closest *decided* face in the DB (below). If similarity is the face model's naming cut or more -- the value for naming a face with no one looking (AdaFace's 0.520, `tagpup.core.clustering.Cuts.name_without_asking`, read by the library's `faces.model`) -- assigns the name and appends it to the photo's `people` array, and writes each person it named into the photo's keywords (#861, one journaled change; a tag that cannot be written takes the names back and the answer is `500` with the reason). Returns `matched_count` and `tags_written`.
- `/api/folder/automatch`: Expects JSON body `{"folder_path": string, "dry_run": bool (optional)}`. Automatches unmatched faces across all photos in the folder recursively, as `/api/photo/automatch` does a photo, comparing only with decided faces: a face named by hand (`name_source` `manual`), or on a photo whose keywords name the same person (`photo_people` source `keyword`, names compared case-insensitively). A name automatch or clustering gave that no keyword bears out is never a reference, so a second Re-examine names nothing more from the first's guesses (docs/findings.md, #640). The other screens' suggestions still compare with every named face. The decided faces are cached against the faces fingerprint and the photos generation (`tagpup.jobs.identify.decided_faces`): Re-examine this folder (`tagpup.services.faces.automatch_folder`). An excluded face is never named. A name already on a face of the photo, or proposed for two of its faces, is not given; nor is a name no face carries any longer when the write begins -- its person was renamed, or unnamed everywhere, after the named faces were read -- since writing it would bring back somebody who no longer exists. With a `dry_run` that is true as JSON values go -- anything but false, null, 0, "" or an empty list or object; "false" as text is a dry run -- nothing is written and the answer says what would be. Returns `dry_run`, `matched_count` (the faces named; 0 for a dry run), `faces` (named, or that would be), `photos` (the photos they are in), `people` (`{name: faces}`) and `renamed` (faces left because their person's name had gone); applied, also `remaining_counts` (`{photo path: unnamed faces}` for the photos under the folder still holding one) and `photos_named` (the photos a face was named in). The apply decides again rather than replaying the dry run: a face named or excluded in between is not named, a name renamed in between is written as it is now, and faces named since may make others match, so its counts can differ from the dry run's. Applied, it is one batch of photo files (`tagpup.services.face_assignment`) that the request waits for: each person is written into the photo's keywords and the photo's guessed faces are named in the transaction that marks the file done (one change in History, whose Undo takes the tags off and unnames the faces); a photo whose tag cannot be written gets no guess. The answer adds `tags_written`, `change` and a `warning` when it did not all happen. A dry run reads only.

TagTuner's Folder Matches list puts a Re-examine button on each folder holding a face still unnamed (`web/tuner/reexamine.js`). It asks for a dry run, asks "Name N faces in M photos in this folder and the folders under it (Name n, ...)?", and applies only on Yes; it then updates the photos the apply named faces in, under whichever year and folder the list shows them, and says so when the apply differs from what it asked about, in number or in whose faces, with the faces left for a renamed person as their own share. One re-examination runs at a time on the page: a press while one is being asked or written does nothing. An index's closing sentence that offers Re-examine (its status's `reexamine`: some new faces with a likely name, or their matching failed) offers it for the index's folder, whether a group of the list or not: on the index line, whose sentence stays once the index ends until the next index runs (the same folder's, run again for files that arrived meanwhile, too), and by the address `?mode=folder-match&reexamine=<folder>` (TagPup's status line links to it), which asks as the button does, once (the address loses it). Once it named faces the list is read again.

Photo actions -- rotate, delete, open in Explorer, save metadata, bulk tags, time shift and
Smart Rename -- are TagPup's (`SPEC_TAGPUP_GUI.md`). TagTuner kept copies of their routes
that its page never called; they were removed in phase 2.

- `/api/activity/models/unload` (POST): as in SPEC_TAGPUP_GUI.md (served by both apps alike): lets every model go and gives the graphics card up at once; `409` with a sentence and nothing touched while a Suggest run holds one; this PC only.
- `/api/activity/jobs/run`: Expects JSON body `{"job": string, "library": string}`. Runs the recurring job now for the library (`library` is ignored for a job not run per library), on this server's runner, on a thread of its own, forced whether or not it is due. Answered once the run is claimed or refused: `{"success": true, "started": true, "run_id", "run"}`; `{"success": false, "started": false, "why", "error"}` when a run of it is under way already, or the library is behind this version's migrations; `{"success": true, "started": null, "why"}` when it has not started within ten seconds. `404` for a job or library there is not, `409` from a server that runs no recurring jobs. The page asks first.

## Database Schema (SQLite)

### Table: `photos`
- `path` (TEXT PRIMARY KEY)
- `mtime` (REAL)
- `size` (INTEGER)
- `tags` (TEXT - JSON Array)
- `people` (TEXT - JSON Array)
- `captions` (TEXT - JSON Array)
- `raw_metadata` (TEXT - JSON)
- `embedding` (BLOB - 1024 floats)

### Table: `faces`
- `id` (INTEGER PRIMARY KEY AUTOINCREMENT)
- `photo_path` (TEXT, FOREIGN KEY)
- `box` (TEXT - JSON coordinates)
- `embedding` (BLOB - 512 floats)
- `name` (TEXT)
- `crop_image` (BLOB - JPEG thumbnail cache)
- `prob` (REAL - the detector's confidence score, SCRFD's)

---
[◀ Back to README](../README.md) | [📖 Tutorial](TUTORIAL.md) | [💡 CLI Examples](EXAMPLE.md) | [🖥️ TagPup GUI Spec](SPEC_TAGPUP_GUI.md) | [🎯 TagTuner UI Spec](SPEC_TAGTUNER.md) | [🐶 CLI Engine Spec](SPEC_TAGPUP_CLI.md) | [🗄️ Database Spec](DATABASE.md)
