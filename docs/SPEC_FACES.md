# The Faces page: specification

---
[◀ Back to README](../README.md) | [📖 Tutorial](TUTORIAL.md) | [💡 CLI Examples](EXAMPLE.md) | [🖥️ TagPup GUI Spec](SPEC_TAGPUP_GUI.md) | [🎯 Faces page Spec](SPEC_FACES.md) | [🐶 CLI Engine Spec](SPEC_TAGPUP_CLI.md) | [🗄️ Database Spec](DATABASE.md)
---

This document records the design, specifications, prerequisites, and instructions for TagPup's Faces page, at `/<library>/faces/`, and its matching mechanics. It was an app of its own, TagTuner, on port 8080, until it became a page of TagPup's, served by the one server on its one port (DECISIONS 2026-12-11, FACES IS A PAGE OF TAGPUP).

## Design and Visual Aesthetics
- **Core Principle**: graphite with one amber accent, IBM Plex Sans and Mono served by the page's own server, 2 px corners; dark by default, Light chosen per browser in Settings' "This browser" row (`web/common/theme.css`, `web/common/theme-early.js`, the fonts at `/common/fonts/<name>.woff2`).
- **Layout**: Two-pane split view. Left sidebar lists photos with unmatched faces (or resolved people in Face Matching mode). Right details panel shows the main image, interactive face cards, and photo metadata tags.
- **Interactive States**: 
  - Face cards transition smoothly when selected (expanding to vertical layout with custom options).
  - Validation styling displays inline errors for duplicate or empty names.

## Features and Mechanics

### The rail

The rail at the left of the header (`web/common/rail.js`, every desktop page's; docs/SPEC_TAGPUP_GUI.md) is the one way
to what is not tuning; the Faces page has no menu of its own (DECISIONS 2026-12-08, THE GEAR IS DELETED). **Tags** goes to the
library's Tags page (`/<library>/workbench/#tags`, on the same server): the tag tree's editor
(`web/common/tag-editor.js`), over the same routes; its tags are in alphabetical order, and a
rename, new tag, flag or delete changes the tree in place, without rebuilding it (docs/SPEC_TAGPUP_GUI.md, "Tag Taxonomy
Tree Manager"); its header holds **Name faces from tags** for the whole library (below). Looked at again after an edit
made there (a tab, a window given the focus; `web/common/changed-elsewhere.js`), the Faces page reads again the people a typed
name is and, in Face Matching or Unmatched Faces, the list of people, quietly; never the photos listed or the open
photo, so a name half typed into a face card stays. Looked at with no edit made, it reads nothing. **Settings** goes to
the library's Settings page (below). **Browse** opens
the library's Browse page on the same server; **Status** the Activity page (below); **History** the
library's History page (below). Ctrl, Shift or the middle button opens an entry in a new tab. While a launch or an
install moves the server onto a new version, a request turned away (503, `X-TagPup-Updating`) is sent again until the
new version answers, for up to two minutes (`web/common/api.js`); a page left open while its server was replaced by
another version says so in the banner at the top, asking to reload (`X-TagPup-Version`, as TagPup's).

### History

The rail's **History** goes to the library's History page, TagPup's too
(`/<library>/workbench/#history`, `web/workbench/history.js`, over `/api/history`): its last
changes and **Undo** beside each that can be undone, rehearsed first and confirmed. A photo
file changed since is refused, named by photo id, never overwritten. After an undo that
changed something the list beside the photo is read again when this page is next shown.

### Name faces from tags

**Name faces from tags** is on no page (owner, DECISIONS 2026-12-11; it was a button with Folder Matches and on the Tags page). What follows is its job, whose routes stay with no page calling them.

**Name faces from tags** -- a button in the header beside **Show Matched Photos**, shown with
the **Folder Matches** target, and the same button in the Tags page's header, for the whole library -- names the faces that the person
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
folder holding no indexed photo on its own: it lists it to review. **Folders to review...**,
a button in the header beside a notice saying how many there are (as the library's last
sync counted them, `/api/sync`), and the notice, open a dialog (`web/faces/review.js`, over
`/api/sync/review`) listing each -- the topmost such folder below a root, with its photo
count -- with **Include**, which queues it for indexing with its subfolders (the indexing
bar follows it), and **Ignore**, which adds it to the library's ignored folders (a
journaled change of its settings, which History can undo). Either takes it off the list.
The page opened with `?review=1` opens the dialog as it starts: the Activity page's link.

### Activity


**The workbench page**, at `/<library>/workbench/`, is the library's Admin (`#admin`, whose Settings is `#admin/settings/library`), History and Tags, each a view its address's hash names (`#admin`, `#history`, `#tags`; the old `#settings`, `#users`, `#links`, `#usage` still reach their tab), so Back, reload and a bookmark reach it; (`web/workbench/, `tagpup/web/workbench_routes.py`), its files never cached, under the header every desktop page wears. A hash that names no view says so; an address that names no library goes to `/`. `workbench` is a route, so no library may take the name. (Its views come with the cuts of docs/plans/workbench-cut-3-the-rail.md.)

The rail's **Admin**, at its foot, holds Status, which goes to the Activity page, at `/activity/`: one page for the background work of every library, as docs/SPEC_TAGPUP_GUI.md ("Activity") describes it.

### Library settings

Admin's **Settings** is the Settings page of the library the page is on
(`/<library>/workbench/#admin/settings/library`, `web/workbench/settings.js`, over `/api/settings`, every group of the library): the photo model its vectors are
made with, the face model, the write audit's cap (GB, a whole number from 1 to 10000, default 50), and the library's folders, shown there and changed by Change folders... and Manage folders... alone -- its root
folders, which sync walks, and the folders it ignores, one full path a line, none a whole
drive and none holding `"`, `<`, `>`, `|`, `?` or `*` (the validator's `folders`); not locked. A library has no roots until the owner
sets them, in Change folders...; until then nothing is
offered for review and the review notice shows nothing. When a library's roots are set, every folder under a new root that holds photos and no indexed photo at that moment is added to the ignored folders in the same journaled change (`settings.excluded_under`; owner, 2026-09-26: "any folders not added assume excluded"): only a folder that appears later is offered for review. Suggest's candidate words and the
rename format are TagPup's features, on the same page. They are the library's own, kept in it (`tagpup.services.settings`), not the
machine's. The page is made from each setting's one declaration
(`tagpup.core.validation.SETTINGS`): its label, its type (a checkbox for true or false,
a box of text otherwise), its value, and an info button (i) that shows what it changes
and when. Each value is checked as it is typed against the rules `/api/rules` publishes,
the message shown under it and Save disabled while one is refused; the server checks it
again before it writes.

The photo model (model, weights, keep the full frame, widest aspect ratio, image size)
and the face model are
**locked**: shown, not editable. Each group opens only through its **Change...**, which
lists what changing it does, each with a box to tick -- a change of the CLIP model is
refused, with the counts, while too many photos hold no vector under it; the face
model is the one there is, `scrfd-adaface` (a switch to `mtcnn-facenet` is refused).
Save is enabled only when something changed, every value may be
set, and every box of every group opened is ticked. After a locked setting is saved the
page reloads. Candidate words and the rename format are edited directly, and apply from
the next Suggest or rename.

Save sends only what changed, as one change of the library's journal: it is in the
library's history and can be undone (`tagpup_cli.py history`, `undo`). A library
holding no settings is stamped once with the defaults, as a new library is made; a
`config.ini` in the home is not read. Escape, Cancel or the close button close it without saving.

### 0. Managing the Index

The Faces page can bring folders into the current database and take them out again, through
**Manage folders...** in the Settings page's folders (the dialog the Browse page opens too, `web/common/folder-manager.js`;
docs/plans/manage-folders.md). This follows the division of labour between the two pages:
the Faces page is where identities are established and confidence is raised, so it needs to be able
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
deliberately when it is wanted: **Name faces from tags** (this header, the Tags page's, and TagPup's folder
view).

Removing a folder deletes index rows only — the photo files are untouched — but the face
rows go with the photos, so any assigned names and exclusions on them are discarded. The
confirmation says so, and the result reports how many of each were lost.

### 0.1 Tune Targets

Four tabs in the header choose what is being worked on, one per job (`web/faces/tabs.js`; docs/plans/faces-four-tabs.md):
**Suggestions**, **Unknown faces**, **People**, **Folders**. Each is a link to its view as the address names it -- the
three targets' values, `folder-match`, `unmatched-faces`, `face-matching`, are what the address and saved links read
(`?mode=`), and are kept; **Unknown faces** is the `Unknown Faces` bucket of Identify Faces (`?mode=unmatched-faces&person=Unknown Faces`),
and the rest of Identify Faces is **Suggestions**. The server builds each library's Unknown Faces grid before anyone
asks for it, one library at a time: after it starts, when that library's index queue has nothing left waiting (once
for twenty folders added, never while they wait), when its migration at start ends, and after the server's own writes of
its faces (an Undo, an Unmatch, a Restore from Excluded, Name faces from tags), asks made while it waits counting once (the background task
"Unknown Faces built ahead", tagpup.jobs.identify.BuildAhead, through the route's own call, with no turn on the graphics
card); the idle release keeps it. A click while it is built waits for that build and is answered with it, never a
second build of the grid; a face named meanwhile is not on what it keeps. The grid is drawn a screenful at a time,
whole groups, the next as the owner scrolls near the end; the cards not drawn yet are the grid's all the same: the
heading counts them, Select All selects them, a naming takes them out. An address naming
no mode opens Folders, as it did. Which tab is chosen
follows the mode and the person chosen: a row of the Identify Faces list chosen marks Suggestions or Unknown faces. The tabs
are a tablist: Tab reaches the chosen one, the arrows (and Home, End) step the others, Enter or Space opens the one with the
focus; Ctrl-click or the middle button opens a tab's view in a new window. A tab chosen takes the last view's grid down at once and cancels its requests, so tabs clicked in a
row show the last one's; a person chosen is kept from People to Suggestions and back, as the old selector kept them,
when the new list holds them, and asked for anew in it; leaving Unknown faces leaves nobody chosen.

Each tab carries its count, as the list it opens last said: Suggestions the people with faces that may be them, Unknown
faces the faces in the bucket, People the people with named faces (the number a people list's heading says too: its rows
less the buckets), Folders the photos with a face left to name. The people lists the open view does not list are read once,
after its own list has answered, and a tab clicked while one is on its way takes that read rather than building the queue
again. Folders' list is every such photo, megabytes on a large library, so its count shows once Folders has been opened.
Another tab's count is not read again after a write (the queue is built again after every naming, seconds on a large
library): it is brought up to date when that tab's list is read, opening it.

The three targets are deliberately disjoint; this document calls them by their old names:

| Target (tab) | Sidebar lists | Tabs | Answers |
| :--- | :--- | :--- | :--- |
| **Folder Matches** ("Folders") | Photos containing at least one unmatched face | — | *Who is in this picture?* |
| **Identify Faces** ("Suggestions", and its bucket "Unknown faces") | Names with unmatched candidates, plus `Unknown Faces` and `Ungrouped` | **Likely them** / **Maybe them** / **Unlikely** against a person with named faces; **Close groups** / **Loose groups** / **Unclustered** with nobody to rank against | *Who are these nameless faces?* |
| **Review People** ("People") | Named people, by face count | **Named** / **May not be them** | *Are this person's faces correct?* |

**Suggestions, one decision at a time** (`web/faces/decide.js`; docs/plans/faces-four-tabs.md, cut 3). A person chosen in
Suggestions opens on one decision in place of the grid. A decision is the faces its card shows and no other: a group of their
grid within one of its band tabs, as the grid groups them (faces alike each other), at most 12 faces, the most alike first, no
two of one photo (the server names no two faces of a photo one person), the rest of the group the next decisions; or a face in
no group. The most like the person comes first (by its most alike face), with the person's face most like them beside it
(`/api/people-faces`) and the likeness of its least alike face, or the range: "Is this Rowan Thackeray? 84-95%". Its buttons are **Yes** (Y: the faces
named the person, `/api/faces/match-bulk` by their id), **Someone else** (S: the assign picker Assign Cluster asks with, filled
with whom the named faces say it is when that is somebody else; a name no tag has is asked about first), **Not a person** (N:
excluded with no reason given, which the server records as its default, `not a person`; no question) and **Skip** (Space or
Right: nothing written, offered again when the person is finished). The card says what each answer writes: a person's
Suggestions are unnamed faces on photos already tagged with them (the queue is keyword-driven), so Yes names the faces and
writes no file ("their photos already carry <person>'s tag"); Someone else writes that person's keyword into the photos; Not a
person changes no file. It counts down "N left for <person>". One write at a time: the decision's buttons and keys are held while its
write is on its way (a key held down is one decision), and the next is drawn when it ends, its crops asked for ahead; a write
that fails shows the decision again with what failed; another person chosen meanwhile gets their own decisions. **Z** is the
Undo bar's undo (History's undo of the change), and the faces it puts back are the next decision; with nothing offered it says
so. A person finished keeps the card even when the list lets them go: their skipped faces to go through again, more of
theirs when the grid held only its first 500 ungrouped, and **Next**, the person not finished on this visit with the most
waiting. **One at a time** / **Show all** in the grid card's header switch to the grid and back, remembered per browser for
the mode (`tagtuner.faceViews`); they are offered only in Suggestions with a person chosen, not for a bucket or in People.

The tab names are spelled once (`web/faces/grid-parts.js` `tabNames`). In a grid ranked against the person, a face that
formed no group is banded by how like the person it is, so a Likely tab can hold some: their section is headed "On their own --
N faces in no group with the others", never "resembled nothing else", which is said only where nobody is ranked against. While
a person's grid loads, placeholder cards stand in its place (taken away when it is drawn, when it fails, or when the load is
given up with nothing after it; another person chosen meanwhile keeps theirs, and the first person's late answer draws
nothing). The face details pane is folded until a face is selected.

The tab pairs are distinct on purpose. In **Review People** they split faces that already
carry a name by how well each matches that person's visual centroid, so *Needs Review*
means "named, but probably wrong": less like the person's closest face than a name would
be offered at (`tagpup.core.clustering.Cuts.looks_wrong`, below 0.310 for AdaFace, the face model's own cut). In **Identify Faces** they split
faces that carry no name at all by how confident the suggestion is. Nameless faces are
reached through **Identify Faces**, which groups them, never through Review People.

**The selection's actions say what they write** (`web/faces/selection.js`). The bar above a person's grid shows only while a
face is selected, and only what applies: Assign (and New person) always; Unmatch only in Review People (Identify Faces' faces
carry no name); Restore in place of Exclude in the Excluded bucket. Unmatch and Exclude sit under one **More** menu, so two red
buttons never stand together; it closes on a press elsewhere, on Escape, and when the selection is cleared, and stays open
while the question one of its items asked is answered. A standing line under the bar, and under a face card's Match in Folder
Matches, says that naming writes the person's tag into the photo file and that taking the name off removes it unless another
face of the photo is that person, undone from History (`shared.js` `NAMING_WRITES_THE_FILE`); in a person's Suggestions grid,
whose faces are on photos already tagged with them, it says instead that their photos already carry the person's tag, so naming
a face as them writes nothing and naming someone else writes that person's tag (`NAMING_IN_THEIR_PHOTOS`, `namingNote`). The
Exclude question says the same of a named face. A face card keeps its id and box behind a closed **details**.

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
face somebody may recognise): a name whose candidates all failed to cluster -- the
common case for a face seen once or twice -- shows them there.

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
  ridge-track library, 5,464 are in photos naming nobody.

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

Each list has its own order, remembered per browser (`tagtuner.peopleSorts`, by mode, `web/faces/people.js`). **Suggestions**
starts on **Needs attention first**: the people with the most unnamed faces that may be them first (the count its list
carries; docs/plans/faces-four-tabs.md). **People** starts on **Name (A-Z)** (#793): its list carries only each person's
named faces, no count of the faces that may not be them, so it cannot be ordered by the attention it wants; **Most faces
first** is its other order. **Name (A-Z)** is offered in both, because finding one person among hundreds
ordered by count means reading all of them, and you usually already know the name. Folders lists photos, and offers no order of people. The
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

## Backend APIs

The routes below are the Faces page's own (`tagpup/web/faces_page_routes.py`). Every other route it asks -- a photo's file (`/api/photo-file?...&stored=1`, the stored pixels its face boxes are drawn over), a face's crop, the people, the writes of one face, the folders, the tag tree, the library's settings, history and sync, the Activity page's -- is TagPup's, in SPEC_TAGPUP_GUI.md, with the same rules at the remote door (`tagpup.web.auth.NEEDS`; the page's own files are a contributor's).

**Who can reach it.** The server listens on this PC only: 127.0.0.1 and ::1, one socket each, so `localhost` answers at once whichever address the browser tries first (`tagpup.web.app.bind`) *(owner, 2026-09-26)*. `tagpup_web.py --listen lan` binds every interface instead; it is for phase 10, when the app has logins, and off by default. Every request must also name this machine in its Host header and, when it has one, its Origin (`tagpup.web.security`), else 403. What is this PC's alone -- the library views, Name faces from tags, the Activity page, the roots and a drain -- is refused to any other address whatever the server listens on, `403` with the JSON error and its sentence, before any route runs (`tagpup.web.security.THIS_PC_ONLY`, one list; every other route is listed with why in `tests/test_every_route_answers_this_pc_or_says_why.py`).

### `GET` Endpoints
- `/api/photos?mode=<mode>`: Returns JSON array of photo records with unmatched face counts, file metadata, and folder paths. Only photos having at least one unmatched face are returned, unless `show_matched=true`, which returns every photo with a face (see *Matched Photos Toggle*).
- `/api/photo-details?path=<photo_path>`: Returns metadata details (`id`, path, filename, caption, people, tags, faces list with `max_similarity` scores). `id` is the photo's row's, by which the page asks for its file (`/api/photo-file?id=`: at the remote door a path is refused, #4293), or null for a file the library has no row for, which this PC's own browser asks for by its path. `size` is `[width, height]` of the pixels the boxes are in (the full file as stored; null when the file cannot be read, and the pane then draws no box, #787). Each face carries `id`, `box`, `name`, `max_similarity` and `excluded`; the page counts a photo's unmatched faces as those with no name that are not excluded, as Folder Matches' list does.
- `/api/people-with-counts`: Returns unique names with their respective face counts, each with its `person`.
- `/api/person-faces?person_id=<id>` (or `name=<name>`: a name two people have is refused with `400` naming their paths; `404` for an id that is nobody's): Returns matched/outlier faces for a person (an outlier is a face `possibly_wrong`:
  `tagpup.core.clustering.looks_wrong` against the person's closest face in the years around the photo). Each face's `similarity` is that likeness, or `null` for a face not scored: one with no other face to compare with. Each face carries `photo_id`, its photo's row's id, by which the page asks for the photo (as `/api/photo-details`' `id`); the same holds for the faces of `/api/unmatched-faces/person-matches` and `/api/faces/excluded`.
- `/api/face-matches-unmatched?id=<face_id>`: Returns other unmatched faces with cosine similarity $\ge 0.8$ for bulk profile creation.
- `/api/unmatched-faces/people`: Returns the **Identify Faces** queue as `[{"name", "count", "person_id", "person"}]` (`person_id` the person's node id or null, `person` as everywhere: two people called alike are two rows, each opened by its id) — each name that has two or more unmatched candidates library-wide, plus two catch-all buckets: `Unknown Faces` (unmatched faces whose photo names nobody new) first, and `Ungrouped` last (faces whose every unmatched tag has only a single candidate, so no group can form). Counts are face counts (`"unit": "face"`), with the photo count beside each. The result is cached per database against a fingerprint of the `faces` table and recomputed when a face is added or named.
- `/api/unmatched-faces/person-matches?person_id=<id>` (or `name=<person_name>`: a name two people have is refused with `400` naming their paths; a stale id `404`): Returns the unmatched faces that are candidates for the given name, as `{"faces", "total_count", "unclustered_total", "unclustered_shown", "has_more"}`. Candidates are clustered with DBSCAN and ordered by similarity to their cluster centroid. Faces DBSCAN treats as noise are still returned, reported with `cluster_id: -1` and ranked last, capped at 500 per request so a person with tens of thousands of unclustered candidates does not lock up the browser. Accepts the two bucket names `Unknown Faces` and `Ungrouped` in place of a person. Cached like the queue above.
- `/api/unmatched-faces/build-status?person_id=<id>` (or `name=<person_name>`, whichever the grid was asked for by): Returns `{"name", "active", "percent", "stage", "message", "step", "steps", "seconds"}` for a grid that is
being built right now (`step` of `steps` the stage's number, `seconds` since the build began -- one the server began
before the click, too -- which the building card shows as "step 2 of 5, 2 min 05 s so far"), or `{"active": false}` when none is. Building a person's grid on a large library is the better part of a minute, nearly all of it grouping the candidates, so the request that does the work publishes how far it has got and the page polls this alongside its own in-flight `person-matches` request. Touches no database; the threaded server answers it while the slow request is still running. Stages are `reading`, `grouping`, `suggesting`, `ranking` and `building`, weighted so `percent` only moves forward. A cached grid never reports progress, because it never builds one.
- **A folder refused** (`/api/folder/scan`, `/add`, `/index-start`, `/suggest-start`, `/auto-apply`, `/rename-photos`, `/api/sync/review/include`, `/api/folder/subfolders`, and `tagpup_cli.py index`) is refused with one sentence from one place (`tagpup.files.shares.folder_refusal`, #2129): a folder on a network share that did not answer within its moment is `503` "The network share `\\server\share` is not answering just now. Try again when it is back.", naming the share and never the folder; a folder that is not there, or not a folder, is `400` "Path is not a valid directory: <path>", except on the `/index-start` routes, whose queue says `400` "No valid folder path: <path>" (up to three paths). A share is named by its server and share, or by its drive letter (`Z:`) when it is a mapped drive. `POST /api/photos/write` names no folder: for a `set` of one photo it refuses the file the same way (`responses.file_refused`): `503` with the share's sentence when the photo's share did not answer, `400` when no file is there and the photo is named by its path alone; a folder's Time Shift is that route's `shift`, and a photo it cannot reach is in its `skipped`, not a refusal.
- `/api/faces/excluded`: Returns `{"faces": list, "total_count": int}` for every face marked as not-a-person, each carrying its `reason` and its `photo_id`, so exclusions can be reviewed and undone.



### `POST` Endpoints

**What may be set.** A tag or a person's name being set is refused with `400` and a message saying why if it holds `|` or `\` (which other programs read as a break between levels), a control character such as a tab or a line break, or nothing at all. A tag also may not have an empty level (`A//B`, `A/`); a person's name is one level, so it may not hold `/`. The rules are the `tag` and `name` kinds of `tagpup/core/validation.py`, the same as TagPup's, which `/api/rules` publishes and the page asks before sending. A name is not one of the Faces page's lists (`Unknown Faces`, `Ungrouped`, `Excluded`, `Unmatched`), whatever the case.

- `/api/faces/match-bulk`: Expects JSON body `{"face_ids": list, "person_id": int (preferred), "person_name": string}`. **The person** is named by `person_id` (their node's id, `person.id`): what a page that has the person sends, and the only way to name one of two people called alike. `person_name` is still read when no `person_id` is sent (the CLI, the MCP, a page not reloaded since the update) and is refused with `400` naming the candidates (their tag paths) when two people have it, and when it is a group; a `person_id` that is nobody's (merged or deleted in another window) is `404` and makes no one. Matches face IDs in bulk. Implements duplicate-tagging protection. Excluded faces are skipped, never named. Naming also puts the person on each photo: decided and refused as a whole up front (two faces in a photo, the person already on another face of one, a name two people have, or a branch of the tree), then written as ONE batch of photo files (`tagpup.services.face_assignment`: claimed and queued with the others, stopped by Cancel on the Activity page, the strip showing how far it is; the request waits for the end) whose photos' faces are written in the transaction that marks each file done, so a photo and its faces never disagree; a photo whose file cannot be written keeps its face unnamed, and a face somebody named or ruled out since the click is left as it is and said. More than 5,000 photos to write is `400`, nothing changed; `409` when too many batches wait ahead. Returns `{"success", "matched", "matched_ids", "skipped_excluded", "tags_written", "not_named", "change" (the journal's change: History's undo of it puts the faces and the files back), "warning" (when it did not all happen)}` — `matched` is the faces actually named, `not_named` the faces asked about and left unnamed, and the page offers Undo for `matched_ids` only. `person_name` must be a name that may be set (above).
- `/api/faces/unmatch-bulk`: Expects JSON body `{"face_ids": list}`. Unmatches face IDs in bulk, marking each as a person's decision that it is nobody (`name_source = 'manual'`). The people the faces were named are taken off their photos unless another face of the photo is them, in the same batch as `match-bulk`'s (the photo's faces are written with its file); faces that carry no name write no photo and are marked after it. Returns `{"success", "changed", "tags_removed", "change" (None when no photo was written), "warning" (when it did not all happen)}`. An assignment is taken back by History's undo of its `change`, not by unmatching.
- `/api/faces/restore`: Expects JSON body `{"face_ids": list}`. Reverses an exclusion, returning the faces unnamed and unclaimed so they can be identified again. Only faces that are excluded are touched; returns `restored` as the rows actually changed.
- `/api/tags/merge`: Expects JSON body `{"from": string, "into": string, "apply": bool, "retire": bool}`. Renames a tag, and every tag under it, or merges it into another, across the photo files, `photos.tags`, `tag_taxonomy` and `tag_embeddings` (`tagpup.services.tags.merge`). In the tree, the tag's branch moves under the target and joins any nodes already there. `retire` drops the tag without a target and takes its branch out. **Defaults to a dry run** — without `apply` nothing is written and the plan comes back, reporting how many photos carry the tag or one under it, how many already carry the target, and how many embedding and taxonomy rows would go (the taxonomy count is the tag's branch). Taking the tag out of the tree is what stops it being suggested, because zero-shot candidates are the configured words and the tree's leaves. Its cached CLIP embedding is dropped too. A photo that could not be rewritten still carries the tag, so the tree keeps it and the reply carries `error`. TagPup's in-memory `suggest_status` lives in another process and is not refreshed by this. `into` must be a tag that may be set (above), may not be `from` or under it, and is written in its one spelling, each level trimmed; `from` is not checked, so a bad tag can always be merged away.
- `/api/person/rename`: Expects JSON body `{"person_id": int (preferred), "old_name": string, "new_name": string}`. Renames the ONE person picked (`tagpup.services.tags.rename_person`): their node's name changes, and the faces and the photos' lists of people follow in the same transaction, by the id they hold; the photos carrying the person's tag are rewritten after. It never joins two people of the same name and never merges into a person who is there (`new_name` already a node of that group is refused, "merge them instead"; merging is `/api/tags/merge`). An `old_name` no person tag has is refused with `400` ("create the person first"); one two people have is refused with `400` naming the candidates; a stale `person_id` is `404`. A photo whose file could not be rewritten is reported (it still holds the old path until the change is resumed). `new_name` must be a name that may be set (above).
- `/api/photo/unmatch-all`: Expects JSON body `{"photo_path": string, "page_writes_tags": bool (optional)}`. Takes the names off every face of the photo and the keywords of the people they named off the photo, typed by hand or not (#861; as `/api/face/unmatch`).
- `/api/photo/automatch`: Expects JSON body `{"photo_path": string}`. For each unmatched face in the photo, finds the closest *decided* face in the DB (below). If similarity is the face model's naming cut or more -- the value for naming a face with no one looking (AdaFace's 0.520, `tagpup.core.clustering.Cuts.name_without_asking`, read by the library's `faces.model`) -- assigns the name and appends it to the photo's `people` array, and writes each person it named into the photo's keywords (#861, one journaled change; a tag that cannot be written takes the names back and the answer is `500` with the reason). Returns `matched_count` and `tags_written`.
- `/api/folder/automatch`: Expects JSON body `{"folder_path": string, "dry_run": bool (optional)}`. Automatches unmatched faces across all photos in the folder recursively, as `/api/photo/automatch` does a photo, comparing only with decided faces: a face named by hand (`name_source` `manual`), or on a photo whose keywords name the same person (`photo_people` source `keyword`, names compared case-insensitively). A name automatch or clustering gave that no keyword bears out is never a reference, so a second Re-examine names nothing more from the first's guesses (docs/findings.md, #640). The other screens' suggestions still compare with every named face. The decided faces are cached against the faces fingerprint and the photos generation (`tagpup.jobs.identify.decided_faces`): Re-examine this folder (`tagpup.services.faces.automatch_folder`). An excluded face is never named. A name already on a face of the photo, or proposed for two of its faces, is not given; nor is a name no face carries any longer when the write begins -- its person was renamed, or unnamed everywhere, after the named faces were read -- since writing it would bring back somebody who no longer exists. With a `dry_run` that is true as JSON values go -- anything but false, null, 0, "" or an empty list or object; "false" as text is a dry run -- nothing is written and the answer says what would be. Returns `dry_run`, `matched_count` (the faces named; 0 for a dry run), `faces` (named, or that would be), `photos` (the photos they are in), `people` (`{name: faces}`) and `renamed` (faces left because their person's name had gone); applied, also `remaining_counts` (`{photo path: unnamed faces}` for the photos under the folder still holding one) and `photos_named` (the photos a face was named in). The apply decides again rather than replaying the dry run: a face named or excluded in between is not named, a name renamed in between is written as it is now, and faces named since may make others match, so its counts can differ from the dry run's. Applied, it is one batch of photo files (`tagpup.services.face_assignment`) that the request waits for: each person is written into the photo's keywords and the photo's guessed faces are named in the transaction that marks the file done (one change in History, whose Undo takes the tags off and unnames the faces); a photo whose tag cannot be written gets no guess. The answer adds `tags_written`, `change` and a `warning` when it did not all happen. A dry run reads only.

The Faces page's Folder Matches list shows each photo on one line, its name and its faces left to name over its faces ("2 / 3";
an excluded face is neither), and each folder's header its faces left to name as a pill ("125 left": no total, which would move with Show matched) (`shared.js` `paintPhotoCount`,
`paintFolderCount`, the one painter for the list, a face named in the strip and Re-examine). It puts a Re-examine button on each
folder holding a face still unnamed (`web/faces/reexamine.js`), shown only while the folder's row is hovered or holds the focus (the
Tab from the folder's toggle reaches it), so the folder's name is not cut short. It asks for a dry run, asks "Name N faces in M photos in this folder and the folders under it (Name n, ...)?", and applies only on Yes; it then updates the photos the apply named faces in, under whichever year and folder the list shows them, and says so when the apply differs from what it asked about, in number or in whose faces, with the faces left for a renamed person as their own share. One re-examination runs at a time on the page: a press while one is being asked or written does nothing. An index's closing sentence that offers Re-examine (its status's `reexamine`: some new faces with a likely name, or their matching failed) offers it for the index's folder, whether a group of the list or not: on the index line, whose sentence stays once the index ends until the next index runs (the same folder's, run again for files that arrived meanwhile, too), and by the address `?mode=folder-match&reexamine=<folder>` (TagPup's status line links to it), which asks as the button does, once (the address loses it). Once it named faces the list is read again.

Photo actions -- rotate, delete, open in Explorer, save metadata, bulk tags, time shift and
Smart Rename -- are TagPup's (`SPEC_TAGPUP_GUI.md`); the Faces page has no route of its own for them.


## Database Schema (SQLite)

The library's tables, `photos`, `faces`, `face_embeddings` and the rest, are docs/DATABASE.md's, which a test holds to
the schema a new library is made with.

---
[◀ Back to README](../README.md) | [📖 Tutorial](TUTORIAL.md) | [💡 CLI Examples](EXAMPLE.md) | [🖥️ TagPup GUI Spec](SPEC_TAGPUP_GUI.md) | [🎯 Faces page Spec](SPEC_FACES.md) | [🐶 CLI Engine Spec](SPEC_TAGPUP_CLI.md) | [🗄️ Database Spec](DATABASE.md)
