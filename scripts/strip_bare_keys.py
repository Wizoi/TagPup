"""One-off (stage B2 of docs/plans/own-metadata-library.md): strip each stored row's raw_metadata of the keys a read no
longer records. Until stage G (2026-11-29) a read recorded each field under its group's name and again bare; since, it
records grouped names only (metadata.raw_metadata) and every reader reads them alone, so the bare keys are read by
nothing. A row read or saved afterwards is recorded by G's recorders that way: no command keeps it so.

Counted read-only 2026-11-29: rows holding a bare key, photo_index 5,665, kr-track 2,169, renton_parkrun 1,305, mu_dance
1,284; rows the strip changes, 8,807, 2,169, 1,305 and 1,284 (the rest hold only grouped keys no read asks now). No row's
tags, captions, DocumentID, camera, lens or Date Taken reads otherwise once stripped (0 in each).

Rows only: no photo file is read or written. A row keeps its SourceFile and every key the scan reads, each value as it
holds it; it loses its bare keys and the grouped keys no read asks now (Composite:LensID and XMP:LensID, the MakerNotes
copies, EXIF's GPS beside Composite's, the location of 3 rows). Dry run by default: each library's rows and keys it
would strip, the rows a reader would read otherwise once stripped (a page holding one is refused), and a rehearsal of
each page. With --apply each page of rows is one change of the library's journal, which is its backup: History lists
the run as one line and undoes it (tests/test_bulk_scripts_back_up.py: no copy of the library is taken). It says what
it wrote, then counts again: "0 row(s) left" is done, and the merge that deletes this program says so.

Run it with the installed copy at or after 244b99db, which records grouped names: a pre-G copy's `structured` writes
bare keys back and "0 left" climbs again. The run is consistent with the app open (a changed row is skipped and named);
closing it is not required. A row saved or
tagged between the read of its page and its write is skipped and named by id, and the next run strips it if it still
holds a key to strip. Stopped part way, the pages written stay; run it again. Counts only: no path, no name, no value.

    .venv/Scripts/python.exe scripts/strip_bare_keys.py --library photo_index --library kr-track
    .venv/Scripts/python.exe scripts/strip_bare_keys.py --library photo_index --apply
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import _root  # noqa: E402,F401
from tagpup import config as tagpup_config  # noqa: E402
from tagpup.core.library import Library  # noqa: E402
from tagpup.services import maintenance, refresh_rows  # noqa: E402


def counted(counts):
    rows = counts.get("rows", 0)
    rest = ", ".join("%s %d" % (what, n) for what, n in sorted(counts.items()) if what != "rows")
    return "%d row(s) left to strip%s" % (rows, " (%s)" % rest if rest else "")


def run(db_path, apply, out=print):
    """Strip the library at `db_path` (or, without `apply`, count and rehearse); whether it went as asked."""
    name = os.path.splitext(os.path.basename(db_path))[0]
    if not os.path.isfile(db_path):
        out("%s: there is no library at the path given." % name)
        return False
    library = Library(db_path)
    planned, results = refresh_rows.strip_bare_keys(library, apply=apply)
    out("%s: %s." % (name, counted(planned)))
    ok = True
    for result in results:
        for line in maintenance.failed(result) + maintenance.skipped(result):
            out(line)
        if result.refused:
            out("Refused: %s" % result.refused)
        ok = ok and result.ok and not result.refused
    if not apply:
        exact = [result for result in results if (result.details.get("rehearsal") or {}).get("exact")
                 and result.details["rehearsal"]["derived_exact"]]
        out("Rehearsed %d page(s) of %d: each undo restored its rows exactly." % (len(exact), len(results)))
        for result in results:
            if result not in exact:
                out(maintenance.rehearsed(result))
        return ok and len(exact) == len(results)
    changes = [result.details["change"] for result in results if result.details.get("change")]
    named = ("" if not changes else ", change %d" % changes[0] if len(changes) == 1
             else ", changes %d to %d" % (changes[0], changes[-1]))
    out("wrote %d row(s)%s." % (sum(result.changed for result in results),
                                named + " (one line of History)" if changes else ""))
    left = refresh_rows.strip_planned(library)
    out("Read again: %s." % counted(left))
    return ok and not left.get("rows")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--library", required=True, action="append",
                        help="a library: its name in the data folder, or its .db file (more than once: each)")
    parser.add_argument("--apply", action="store_true", help="write; without it, count and rehearse, writing nothing")
    args = parser.parse_args(argv)
    every = True
    for named in args.library:
        db_path = named if os.path.isabs(named) else tagpup_config.library_path(
            named if named.endswith(".db") else named + ".db")
        every = run(db_path, args.apply) and every
    return 0 if every else 1


if __name__ == "__main__":
    sys.exit(main())
