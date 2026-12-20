"""Print a library's write audit (tagpup.store.write_audit), read-only: the view of its binary files for an emergency.

    .venv/Scripts/python.exe tools/audit_dump.py --db data/photo_index.db               # a line a record, no paths
    .venv/Scripts/python.exe tools/audit_dump.py --db data/photo_index.db --paths       # with each photo's path
    .venv/Scripts/python.exe tools/audit_dump.py --db data/photo_index.db --path "D:/Photos/a.jpg" --header out/

A line says when, the operation (done, undone, or a review: tagpup.services.picture_scrub), its change, how the file
was written (a review: what it found), its size before and after, the
header bytes kept (before/after lengths, or why none) and the picture's CRC32. Paths are printed only with --paths: a
path names the people in a photo. `--path X --header FOLDER` writes the header bytes of X's latest record into FOLDER
(header-before.bin and header-after.bin; a clip's ranges as span-<at>-before.bin and -after.bin), to be put back by
hand. Nothing here writes the library, its photos or its audit.
"""
import argparse
import datetime
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from tagpup.core import math_threads  # noqa: E402

math_threads.use(math_threads.LOOKING)   # first: before anything loads numpy (tagpup.core.math_threads)

from tagpup.core import paths  # noqa: E402
from tagpup.core.library import Library  # noqa: E402
from tagpup.store import write_audit  # noqa: E402


def line(record, with_path):
    when = datetime.datetime.fromtimestamp(record.time).isoformat(sep=" ", timespec="seconds")
    sizes = "%s -> %s" % (record.before[1] if record.before else "?", record.after[1] if record.after else "?")
    if record.bytes == write_audit.SEEN:
        held = "header %s" % ", ".join("%d/%d at %d" % (len(old), len(new), at) for at, old, new in record.spans)
    else:
        held = "no header bytes (%s)" % write_audit.BYTES[record.bytes]
    picture = write_audit.PICTURES.get(record.picture, "?")
    if record.picture_crc is not None:
        picture += " crc %08x" % record.picture_crc
    how = (write_audit.RESULTS.get(record.result, "?") if record.op == write_audit.REVIEW
           else write_audit.METHODS.get(record.method, "?"))
    parts = [when, write_audit.OPS.get(record.op, "?"), "change %d" % record.change_id,
             how, "size %s" % sizes, held, "picture %s" % picture]
    if with_path:
        parts.append(record.path)
    return "  ".join(parts)


def write_headers(record, folder):
    """The files the header bytes of `record` are written to, in `folder`."""
    os.makedirs(folder, exist_ok=True)
    made = []
    for at, old, new in record.spans:
        stem = "header" if len(record.spans) == 1 and at == 0 else "span-%d" % at
        for side, data in (("before", old), ("after", new)):
            target = os.path.join(folder, "%s-%s.bin" % (stem, side))
            with open(target, "wb") as handle:
                handle.write(data)
            made.append(target)
    return made


def main(argv=None, out=sys.stdout):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--db", required=True, help="the library's database file")
    parser.add_argument("--paths", action="store_true", help="print each photo's path (paths name people)")
    parser.add_argument("--path", help="with --header: the photo whose latest record's header bytes to write")
    parser.add_argument("--header", metavar="FOLDER", help="with --path: the folder to write them into")
    args = parser.parse_args(argv)
    if bool(args.path) != bool(args.header):
        parser.error("--path and --header go together")
    library = Library(args.db)
    skipped, latest, count = [], None, 0
    for record in write_audit.read(library, skipped):
        count += 1
        if args.path:
            if record.op in write_audit.WRITES and paths.same(record.path, args.path):
                latest = record
            continue
        print(line(record, args.paths), file=out)
    if args.path:
        if latest is None:
            print("No record of that photo.", file=out)
            return 1
        if latest.bytes != write_audit.SEEN:
            print("Its latest record holds no header bytes (%s)." % write_audit.BYTES[latest.bytes], file=out)
            return 1
        made = write_headers(latest, args.header)
        print("%s: wrote %d file(s) into %s" % (line(latest, False), len(made), args.header), file=out)
    print("%d record(s); %d stretch(es) passed over" % (count, len(skipped)), file=out)
    for each in skipped:
        print("  passed over: %s at byte %d: %s" % (each.file, each.at, each.why), file=out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
