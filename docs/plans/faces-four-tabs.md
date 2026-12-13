# Faces in four tabs: the owner names faces from one place per job, with the next decision in front of them

Status: built 2026-12-12 (cuts 1-3 merged, 8fbf2e28); planned 2026-12-12 (owner's go-ahead through the project thread; designer review and mockups in the artifact
"Faces page redesign"). Nothing built yet.

Live count (photo_index, counted 2026-12-12 through the running server): 319 people in the people list, 69,563 faces in
Unknown Faces in 14,005 photos; the Unknown Faces grid's first build ran past 180 s and answered 6,805 cards in 4 MB; a
person with 27,802 candidates opens in 4.5 s the first time (after 6c6cce8c), 0.1-0.2 s for most people.

Domains: People (the Faces page, web/faces/; the Identify grid, tagpup/services/identify.py); Integration (a job that
builds a grid ahead of the click). Integration reviews the seam in cut 2.

| Mechanism | The ONE place it lives | Its owner | New or existing |
|---|---|---|---|
| Which job the page shows (Suggestions, Unknown faces, People, Folders) | web/faces/ tabs, over the existing `mode` values (`unmatched-faces`, `face-matching`, `folder-match`) and the Unknown Faces bucket; the URL keeps `?mode=` | People | new markup over existing modes |
| Who needs attention first in the people list | web/faces/people.js, from counts the list already has (`/api/unmatched-faces/people`: candidates; Check people: outliers) | People | existing data, new default sort |
| A person's or a bucket's grid | tagpup/services/identify.grid, cached by tagpup/jobs/identify (GridCache, forget_faces) | People | existing |
| Building the Unknown Faces grid before anyone clicks | tagpup/jobs/identify.grid called from the runtime's idle work after a start or a face pass, the same call the route makes | Integration | new caller of the existing build |
| Drawing a large grid | web/faces/grid.js, a screenful at a time from the payload the page already has | People | new in the existing module |
| One decision at a time (Suggestions) | web/faces/, over the person grid's clusters and the existing writes (`/api/faces/match-bulk`, `/api/faces/exclude`) | People | new view, no new write |

Steady-state writer: none new. Every write stays the existing face writes (face_people, face_assignment), which already
write the person's keyword into the file; the page only arranges them.

One-offs: none.

Cuts:
1. The four tabs (People, frontend): tabs in the header in place of the Task select, each with its count; People sorted
   by "needs attention" by default; Unknown faces opens the bucket directly. No server change.
2. Unknown faces without the wait (People + Integration): the grid built ahead of the click and kept (cached against the
   faces table as now), the page drawing a screenful at a time; the building card says the step and the time so far.
3. Suggestions: one decision at a time ("Is this X? 94%": Yes, Someone else, Not a person, Skip; keyboard keys; the next
   loaded ahead), over the existing clusters and writes.
