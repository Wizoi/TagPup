"""One-off (plan docs/plans/write-audit-and-picture-scrub.md): puts back the picture of a photo whose bytes a write
damaged, from the original kept under the desktop folder (D:\\Training\\Pictures), and leaves its metadata as it is.

Counted 2026-11-29: 8 photos of photo_index hold their size and do not decode (the first scan to the end of the file
has 25-70 bytes changed, at a 64-byte stride: the 2026-11-02 fault). Each has an original whose picture data is the
same length. The candidates are the photos whose row records no identity (B1 refused them as not decoding).

    .venv/Scripts/python.exe scripts/repair_pictures.py --library photo_index            # the dry run: names nothing, counts
    .venv/Scripts/python.exe scripts/repair_pictures.py --library photo_index --apply    # with TagPup closed

A photo is repaired only when its own picture does not decode, the original's does, the two pictures are the same
length and differ in at most MOST_DIFFERING bytes, and the new file decodes before it replaces the photo. The photo
as it was is kept first in data/backups/repair_pictures-<time>/. The file keeps its modified time, so the index's
row for it (size, stamp) stays true. Not journaled: it puts bytes back that a write changed (the 2026-11-02 repair
of kr-track was the same). Run it again after B1's --apply (mint_identities.py) so each is given its identity.
Deleted when its dry run says 0 left.
"""
import argparse
import os
import shutil
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import _root  # noqa: E402,F401
from tagpup import config as tagpup_config  # noqa: E402
from tagpup.core.library import Library  # noqa: E402
from tagpup.files import images, shares  # noqa: E402
from tagpup.store import db  # noqa: E402
from tagpup.store import roots as store_roots  # noqa: E402

SHARE = "\\\\idziserver\\Pictures\\Pictures\\"
ORIGINALS = "D:\\Training\\Pictures\\"
#: The most bytes a picture may differ in from its original and still be the same picture, damaged.
MOST_DIFFERING = 1000


def first_scan(data):
    """The offset of a JPEG's first scan (its picture data starts here), or -1."""
    at = 2
    while at < len(data) - 4:
        if data[at] != 0xFF:
            return -1
        if data[at + 1] == 0xDA:
            return at
        at += 2 + int.from_bytes(data[at + 2:at + 4], "big")
    return -1


def repaired(damaged, original):
    """(the damaged file with the original's picture data, how many bytes it changed), or (None, why) when the two are
    not the same picture, damaged."""
    here, there = first_scan(damaged), first_scan(original)
    if here < 0 or there < 0:
        return None, "a file with no scan"
    if len(damaged) - here != len(original) - there:
        return None, "the pictures are not the same length"
    picture = original[there:]
    differing = sum(1 for a, b in zip(damaged[here:], picture) if a != b)
    if differing > MOST_DIFFERING:
        return None, "the pictures differ in %d bytes: not one picture damaged" % differing
    return damaged[:here] + picture, differing


def decodes(path):
    try:
        images.opened(path, upright=True)
        return True
    except Exception:    # any reason a file does not decode: unreadable, truncated, not a picture
        return False


def candidates(db_path):
    """The (path, original's path) of each photo with no recorded identity whose file does not decode."""
    conn = db.connect(db.readonly_uri(db_path), uri=True)
    try:
        rows = conn.execute("SELECT path FROM photos WHERE document_id IS NULL AND kind != 'video'").fetchall()
        paths = [store_roots.from_row(conn, path) for (path,) in rows]
    finally:
        conn.close()
    return [(path, ORIGINALS + path[len(SHARE):]) for path in paths if not decodes(path)]


def read(path):
    _why, data = shares.read_whole(path)
    return data if data is not None else None


def run(db_path, apply, out=print, share=SHARE):
    found = candidates(db_path)
    out("%d photo(s) with no identity do not decode." % len(found))
    ready, left = [], 0
    for path, original in found:
        damaged, kept = read(path), read(original)
        if damaged is None or kept is None or not decodes(original):
            out("No original that decodes for one of them: left as it is.")
            left += 1
            continue
        new, changed = repaired(damaged, kept)
        if new is None:
            out("Left as it is: %s." % changed)
            left += 1
            continue
        ready.append((path, new, changed))
    out("%d to repair, %d left as they are." % (len(ready), left))
    if not apply:
        out("A dry run: nothing was written. --apply repairs them, with TagPup closed.")
        return 0
    folder = os.path.join(tagpup_config.data_dir(), "backups", "repair_pictures-" + time.strftime("%Y%m%dT%H%M%S"))
    done = 0
    for number, (path, new, changed) in enumerate(ready, 1):
        os.makedirs(folder, exist_ok=True)
        stamp = shares.stamp_of(path)
        if stamp is None or stamp is shares.UNANSWERED or stamp is shares.CANNOT_READ:
            out("Photo %d of %d: its file could not be reached." % (number, len(ready)))
            continue
        shutil.copy2(path, os.path.join(folder, "%d-%s" % (number, os.path.basename(path))))
        beside = path + ".repair_tmp"
        with open(beside, "wb") as handle:
            handle.write(new)
        if not decodes(beside):
            os.remove(beside)
            out("Photo %d of %d: the repaired file does not decode: left as it was." % (number, len(ready)))
            continue
        os.replace(beside, path)
        os.utime(path, (stamp[0], stamp[0]))
        done += 1
        out("Photo %d of %d: repaired, %d byte(s) put back." % (number, len(ready), changed))
    out("wrote %d. The photos as they were: %s" % (done, folder))
    return 0 if done == len(ready) else 1


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--library", required=True)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args(argv)
    named = args.library
    db_path = named if os.path.isabs(named) else tagpup_config.library_path(
        named if named.endswith(".db") else named + ".db")
    Library(db_path)
    return run(db_path, args.apply)


if __name__ == "__main__":
    sys.exit(main())
