"""Give a Title to each photo whose file holds a caption and no title of its own, as another program (Lightroom) writes
them: XMP:Description and IPTC:Caption-Abstract (EXIF's ImageDescription and Windows' Comment beside them), no XMP:Title,
no IPTC:ObjectName. TagPup shows that caption as the photo's title; a reader of the file (a gallery) shows no title. Each
photo gets what a save of the title it shows writes (tagpup.services.tagging.promote_captions, the save's own rule): the
text in XMP:Title, and the caption fields holding it cleared (DECISIONS 2026-11-06, THE TITLE AND THE CAPTION ARE TWO
VALUES); IPTC:ObjectName too where the file is rewritten, not patched in place (DECISIONS 2026-11-03, A KEYWORD OR
CAPTION SAVE WRITES THE XMP COPY ONLY WHEN THE FILE IS PATCHED IN PLACE). Its tags are not written. A one-off (#3671): a photo given only a caption afterwards is put right
by its next save in TagPup, or by running this again.

Dry run by default: the photos the index names are read from their files, counted, nothing written. With --apply, they
are written as ONE change of the library's journal (History lists it; `tagpup_cli.py undo <id> --apply` takes it back),
each photo's row following its file. A photo holding a title of its own, a clip, a file gone or unreadable, and one on a
share that did not answer are left alone and counted. A file changed by another program between its read and its write is
a conflict, left as it is. Ctrl+C keeps what was written; run it again to do the rest. Counts and field names only: no
path, no name, no caption.

    .venv/Scripts/python.exe scripts/promote_captions_to_titles.py --library photo_index
    .venv/Scripts/python.exe scripts/promote_captions_to_titles.py --library photo_index --apply
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import _root  # noqa: E402,F401
from tagpup import config as tagpup_config  # noqa: E402
from tagpup import runtime  # noqa: E402
from tagpup.core.library import Library  # noqa: E402
from tagpup.services import file_changes, tagging  # noqa: E402

BEFORE = "Run --apply while the app is idle, after a backup of the library: it writes photo files and the library."


def library_at(named):
    """The library's file: a name in the data folder (photo_index), or a path to a .db."""
    if os.path.isabs(named) or os.sep in named or "/" in named:
        return named
    return tagpup_config.library_path(named if named.endswith(".db") else named + ".db")


def say(line):
    """A line of the run's output, flushed: a log the output is redirected to is current while it runs (#2623)."""
    print(line, flush=True)


def example(found):
    """One photo's planned write, by field name: the fields it held, and each set to the title or cleared."""
    before, after = found
    return ("One photo: it held %s; the write sets %s and clears %s (a write patched in place sets the XMP copy of the "
            "title only)." % (
        ", ".join(before), ", ".join(f for f, v in after.items() if v) or "nothing",
        ", ".join(f for f, v in after.items() if not v) or "nothing"))


def run(db_path, apply, out=say):
    """Say what the promotion of `db_path` finds, or does with `apply`. Returns the exit code."""
    name = os.path.splitext(os.path.basename(db_path))[0]
    if not os.path.isfile(db_path):
        out("%s: there is no library at the path given." % name)
        return 1
    library = Library(db_path)
    out(BEFORE)
    change = []
    try:
        # A dry run reads the library's settings without stamping them, and writes nothing.
        with runtime.fields(library, None if apply else runtime.peek_settings(library)) as fields:
            result = tagging.promote_captions(library, fields, apply=apply, on_planned=change.append,
                                              on_chunk=lambda done, of: out("%d of %d files carried out." % (done, of)))
    except KeyboardInterrupt as stopped:
        out(file_changes.what_a_stop_left(library, stopped, change[0] if change else None, who=name))
        return 130
    details, left = result.details, result.details["left alone"]
    out("%s: %d photo(s) the index shows a caption of as their title, with no title of their own; %d clip(s) left alone."
        % (name, details["named"], details["clips"]))
    if result.refused:
        out("Refused: %s" % result.refused)
    conflicts = len(details["conflicts"])
    out("Left alone: %d holding a title of their own, %d holding no caption, %d unreadable or gone, %d away (their "
        "network share did not answer)." % (left[tagging.OWN_TITLE], left[tagging.NO_CAPTION], left["unreadable or gone"],
                                            left["away"]))
    out("%d of them have a caption over 64 characters: XMP:Title holds the whole of it; where the write rewrites the file, "
        "IPTC:ObjectName its first 64 (all IPTC keeps)." % details["cut"])
    if details["example"]:
        out(example(details["example"]))
    if not apply:
        out("A dry run: nothing was written. --apply writes %d photo file(s)." % details["to write"])
        return 0
    out("Promoted: %d photo file(s) written. Conflicts: %d (changed since they were read; not written). Failed: %d."
        % (result.changed, conflicts, len(result.errors) - conflicts))
    if left["away"]:
        out("Run this again when the share is back to do the %d photo(s) not reached." % left["away"])
    out("Recorded as change %d in History; to undo it: tagpup_cli.py --db \"%s\" undo %d --apply"
        % (details["change"], db_path, details["change"]) if details.get("change") is not None
        else "Nothing was recorded: no file was written.")
    return 0 if result.ok and not left["away"] else 1


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--library", required=True, help="the library: its name in the data folder, or its .db file")
    parser.add_argument("--apply", action="store_true", help="write the files; without it, read and count only")
    args = parser.parse_args(argv)
    return run(library_at(args.library), args.apply)


if __name__ == "__main__":
    sys.exit(main())
