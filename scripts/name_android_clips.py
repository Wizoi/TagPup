"""One-off: read again the clips whose row names no camera, so a video from an Android phone takes the camera its Android
keys name (QuickTime:AndroidMake and AndroidModel, read by the clip reader since the merge that added them).

Steady state: a clip indexed or changed afterwards is read with those fields by the indexer and by sync; no command.
This is sync's own re-read of a row (tagpup.services.refresh_rows: reread, edits_for), asked of the clips with no
camera, through the maintenance scaffold: a dry run by default (each library's count, the change rehearsed), --apply
writes one journaled change a library, undoable in History. Files are only read. A row whose file holds nothing new
is not written; a row the app saved meanwhile is skipped (edits_for). Deleted once its dry run says 0 left.

    TAGPUP_HOME=<the home> .venv/Scripts/python.exe scripts/name_android_clips.py [--library NAME] [--apply]
"""
import argparse
import os
import sys

import _root  # noqa: F401

from tagpup import config
from tagpup.core import fields as core_fields
from tagpup.core import photo_meta
from tagpup.core.library import Library
from tagpup.files import field_values
from tagpup.services import maintenance, refresh_rows
from tagpup.store import db
from tagpup.store import roots as store_roots
from tagpup.store import photos as store_photos

OPERATION = "name_android_clips"
_CLIPS = "lower(substr(path, -4)) IN ('.mp4', '.mov', '.m4v')"


def _plan(fields):
    def plan(library):
        conn = db.connect(library.path)
        try:
            ids = dict((store_roots.from_row(conn, path), photo_id) for photo_id, path in conn.execute(
                "SELECT id, path FROM photos WHERE camera IS NULL AND " + _CLIPS))
            records, to_write, _differing, unreadable, identities = refresh_rows.reread(conn, list(ids), fields)
            named = [path for path in to_write
                     if photo_meta.gear(records[path]["raw_metadata"]).camera
                     and core_fields.read_key("QuickTime:AndroidMake") in records[path]["raw_metadata"]]
            found = {}
            for path in named:
                tags, _people, captions, raw, mtime, size, _doc = store_photos.row_as_recorded(conn, path)
                found[path] = {"mtime": mtime, "size": size, "tags": tags, "captions": captions, "raw_metadata": raw}
        finally:
            conn.close()
        return maintenance.Plan(
            size=len(named),
            counts={"clips_with_no_camera": len(ids), "to_name": len(named), "unreadable": len(unreadable)},
            ids={"to_name": sorted(ids[path] for path in named)},
            work=(records, named, found, identities, ids))
    return plan


def _edits(planned):
    records, named, found, identities, ids = planned.work
    return refresh_rows.edits_for(records, named, found, identities, ids)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--library", help="one library by name (default: every library of the home)")
    parser.add_argument("--apply", action="store_true", help="write (default: a dry run)")
    args = parser.parse_args(argv)
    folder = config.data_dir()
    names = [args.library] if args.library else sorted(
        name[:-3] for name in os.listdir(folder) if name.endswith(".db"))
    left = 0
    with field_values.opened() as fields:
        for name in names:
            result = maintenance.run(Library(os.path.join(folder, name + ".db")), OPERATION, _plan(fields), _edits,
                                     apply=args.apply)
            counts = result.details["counts"]
            left += counts.get("to_name", 0) if not args.apply else 0
            print("%s: %s%s" % (name, counts, "" if not args.apply else ", wrote %d" % result.changed), flush=True)
            if not result.ok:
                print("   not written:", result.message())
            if result.skipped:
                print("   skipped: %d (saved meanwhile; the next sync reads them)" % len(result.skipped))
            rehearsal = result.details.get("rehearsal")
            if rehearsal and not rehearsal.get("exact", True):
                print("   the rehearsal's undo was not exact:", rehearsal)
    if not args.apply:
        print("dry run %d left" % left)
    return 0


if __name__ == "__main__":
    sys.exit(main())
