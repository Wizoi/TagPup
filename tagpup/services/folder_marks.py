"""The folders the Folders tab lists from the disk, each with its mark (docs/plans/workbench-cut-1-tree-lists-the-disk.md).

`children(library, folder)` answers what a branch of the tree shows when it is opened: each folder `folder` holds on
disk -- or, for no folder, each of the library's roots at its first place on this machine -- with how many photos and clips
it holds directly on disk (`own`), how many of its photos the library holds directly (`held`), whether it has folders
of its own to open (`folders`), and one mark:

* IGNORED: one of the library's ignored folders, or under one (tagpup.store.folders.is_ignored);
* INDEXING or QUEUED: the library's index queue is indexing it or holds it waiting (queue_marks, the words the
  navigator's Folders tab marks by too: tagpup.services.library_view._folders);
* UNANSWERED: its own listing did not answer (a network share that stopped answering): not known, never "empty";
* GONE: a root whose first place is not there (renamed or moved on the share since the library's map was written): only
  a listing that found nothing there, never one that did not answer (#3975);
* NEW_FILES: the library's (tagpup.store.folders: it holds photos in it, or it was added) and it holds more photos on
  disk than the library holds in it;
* HELD: the library's, and nothing more on disk;
* DISK_ONLY: not the library's. A folder holding no photo of its own is listed too, `own` 0 (the page dims it): whether
  a photo lies further down is a walk of it, which this never does (the plan's Decided 2).

The order of the reads: the queue first, then the disk, then the library's rows, so a folder whose index ends while the
disk is listed is marked INDEXING once more (the page reads the branch again as the queue moves), never counted from rows
read before its index wrote them. One listing a folder (tagpup.services.photos.folder_contents: by the entries' names
and kinds, no file stat'd), one read of the library's folders for the whole list, the queue asked once; a share that does
not answer is waited for once (tagpup.files.shares: a look that timed out takes the share as away, so the next is
answered at once). Reads only: nothing is added, indexed or written by being looked at.
"""
import os

from tagpup.core import paths
from tagpup.services import photos as photo_actions
from tagpup.store import db
from tagpup.store import folders as store_folders
from tagpup.store import roots as store_roots

#: A folder's mark while the library's index queue holds it waiting, and while it is indexing it (DECISIONS 2026-11-26).
QUEUED, INDEXING = "queued", "indexing"
#: A folder's other marks: see the module's docstring.
HELD, NEW_FILES, DISK_ONLY, IGNORED, UNANSWERED = "held", "new_files", "disk_only", "ignored", "unanswered"
#: A folder not there: what _contents answers for it, and a root's mark.
GONE = "gone"
MARKS = (HELD, NEW_FILES, DISK_ONLY, IGNORED, QUEUED, INDEXING, UNANSWERED, GONE)


def queue_marks(held):
    """{paths.key(folder): (its job, INDEXING or QUEUED)} of each folder the library's index queue holds now (`held`,
    IndexQueue.active's answer, or None): one being indexed is INDEXING though it waits to be indexed again too. The one
    reading of the queue for a folder's mark, the navigator's (library_view._folders) and the disk's (children)."""
    marks = {}
    for mark, jobs in ((QUEUED, (held or {}).get("queued")), (INDEXING, (held or {}).get("active"))):
        for job in jobs or ():
            marks[paths.key(job["folder"])] = (job, mark)
    return marks


def children(library, folder=None, indexing=None):
    """The rows a branch of the Folders tab shows: {"parent": `folder` as stored, or None; "own": the photos and clips
    `folder` holds directly on disk, or None for the roots; "folders": [{"path", "name", "own", "held", "folders",
    "mark"}]} in the tree's order (store.roots.path_order). For no `folder`, the library's roots, each at its first place
    on this machine and named by its root's name ([] for a library with no roots); else each folder `folder` holds that
    a walk goes into (not a link or a junction). `own` and `folders` are None for a row whose listing did not answer
    (UNANSWERED); a root whose first place is gone is listed GONE, `own` None and `folders` False (nothing on disk to
    count or open); a folder gone between the two listings is left out (its parent's next listing does not name it). `indexing` answers what the library's index queue
    holds now (IndexQueue.active): this library's, never another's.

    None when `folder` is on a network share that did not answer; raises the OSError of `folder`'s listing
    (FileNotFoundError: not there; another: Windows will not list it), and paths.RootsError for a root this machine does
    not place."""
    marks = queue_marks(indexing() if indexing else None)
    own = None
    if folder is None:
        roots = store_roots.roots_for(library)
        starts = [] if roots.identity else [(places[0], name) for name, places in sorted(roots.locations.items())]
    else:
        folder = paths.stored(folder)
        found = photo_actions.folder_contents(folder)
        if found is None:
            return None
        names, own = found
        starts = [(os.path.join(folder, name), name) for name in names]
    looked = [(path, name, _contents(path)) for path, name in starts]
    conn = db.connect(db.readonly_uri(library.path), uri=True)
    try:
        held = store_folders.of(conn)
    finally:
        conn.close()
    ignored = store_folders.ignored_test(held.ignored)
    rows = []
    for path, name, found in looked:
        gone = found == GONE
        if gone and folder is not None:
            continue
        subfolders, on_disk = ((), None) if gone else found if found is not None else (None, None)
        in_rows = held.rows.get(paths.key(path), (None, 0))[1]
        rows.append({"path": path, "name": name, "own": on_disk, "held": in_rows,
                     "folders": None if subfolders is None else bool(subfolders),
                     "mark": _mark(path, GONE if gone else on_disk, in_rows, marks, ignored, held)})
    rows.sort(key=lambda row: store_roots.path_order(row["path"]))
    return {"parent": folder, "own": own, "folders": rows}


def mark_of(library, folder, indexing=None, own=None):
    """The one mark of `folder` itself (the module's docstring), as its row in its parent's branch says it: what the
    membership reply of an opened folder carries (GET /api/folder/membership), so a folder the library holds -- most of
    it, or a part with new files in it -- is never said to be "not in" the library (#4049). `own`, the photos and clips
    it holds directly when a walk of it already counted them (libraries.membership), is not listed again; else one listing
    of it. Only its own row of the library's folders is read. None for a folder gone; raises the OSError of its listing
    (Windows will not list it). `indexing` as children's."""
    folder = paths.stored(folder)
    if own is None:
        found = _contents(folder)
        if found == GONE:
            return None
        on_disk = None if found is None else found[1]
    else:
        on_disk = own
    conn = db.connect(db.readonly_uri(library.path), uri=True)
    try:
        held = store_folders.of_one(conn, folder)
    finally:
        conn.close()
    in_rows = held.rows.get(paths.key(folder), (None, 0))[1]
    return _mark(folder, on_disk, in_rows, queue_marks(indexing() if indexing else None),
                 store_folders.ignored_test(held.ignored), held)


def _contents(path):
    """photos.folder_contents of a row: None when its share did not answer, GONE when it is gone since its parent was
    listed."""
    try:
        return photo_actions.folder_contents(path)
    except (FileNotFoundError, NotADirectoryError):
        return GONE


def _mark(path, on_disk, in_rows, marks, ignored, held):
    """The row's one mark (the module's docstring), the first that holds of IGNORED, the queue's, UNANSWERED, GONE
    (`on_disk` GONE), NEW_FILES or HELD, DISK_ONLY."""
    if ignored(path):
        return IGNORED
    queued = marks.get(paths.key(path))
    if queued is not None:
        return queued[1]
    if on_disk is None:
        return UNANSWERED
    if on_disk == GONE:
        return GONE
    if held.holds(path):
        return NEW_FILES if on_disk > in_rows else HELD
    return DISK_ONLY
