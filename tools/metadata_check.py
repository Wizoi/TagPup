"""The check of TagPup's own JPEG writer against ExifTool's, on copies (docs/PLAN_OWN_METADATA.md, M4 step 4c, the
verification bar's points 1, 2 and 6): a program the owner or a developer runs by hand, never a merge gate (DECISIONS
2026-11-26, A GATE IS A TEST CORPUS; the CLI's `metadata-check` until docs/plans/metadata-step-x.md, X3). It never
writes the library or a photo.

    .venv/Scripts/python.exe tools/metadata_check.py --library data/photo_index.db
    .venv/Scripts/python.exe tools/metadata_check.py --library data/ridge-track.db --sample 3000 --reveal

Exit status: 0 when the writers agreed on every photo compared; 1 when they differ anywhere, or when refused, nothing
compared (a sample under one, a library holding a root this machine does not place, another run on this PC); 2 when the
run stopped early with no difference found (Ctrl+C, the sandbox's disk without room for the next photo's copies).

Of a library's JPEGs, a seeded draw (drawn: SEED, the retired census's, by default) is read, each file through shares (read_whole: a
file gone, changed while it was read, that cannot be read, or on a share that does not answer is counted by
shares.why_not_read's word and passed over), into a sandbox of this PC: SANDBOX in the temporary folder, one run on the PC at a time (byte_lock),
left by a run that was killed removed by the next, and removed at the run's end however it ends (Ctrl+C too; a file of
it another program holds a moment, as an antivirus scans a copy just written, tried once more: _removed). Each photo's
copies are in a folder of their own, numbered, so one whose removal failed is never in the next photo's way. Nothing the
run calls reads a home (the planners are pure, the writers write the copy they are given), so the sandbox is a folder,
not a home. Free space is checked before each photo (MARGIN, and COPIES of its size).

Each of OPERATIONS is planned as the app plans it (tagging's, photos' and fields' planners) from the fields the copy holds,
skipped when the copy holds the plan already, and written twice, each time on a fresh copy in a folder of its own,
once by ExifTool's rewrite, the oracle's (tests/oracle.py, Oracle.rewrite: ExifTool is no part of TagPup), once
through the one writer (field_values.write) as a journaled write is (given a `saving` that saves nothing: the own
writer's patch when it fits, else the library's rewrite, else refused: oracle.written). Then compared, a difference
each:
- every segment but the EXIF, XMP and IPTC ones, in order, and the picture (its first scan to its end): the copy's own;
- the fields written, as each side reads back (fields.reads_same of fields.as_patched: a copy the own writer left stale
  holds what it held), and ExifTool's whole read of the two, tag for tag (oracle.Oracle: every copy of a tag, each by its
  family 0 and 1 groups, what SET_ASIDE names aside), a tag held empty as one not held (fields.field_values: an empty
  caption ExifTool's rewrite drops and the own writer's patch leaves): a copy the own writer left stale holds the
  original's value, KNOWN tags may differ, and so may a MADE tag neither the original nor the own copy holds;
- what ExifTool says of each copy as it reads it (each warning and error of its validation, by its text: oracle.READER_SAYS),
  where the own writer's copy says a thing neither ExifTool's copy nor the original says (one ExifTool heals as it reads
  still reads the same tags, and another reader may refuse it; a warning the original held already is not the writer's,
  and a copy saying fewer of the original's is no worse: its validation's counts are not compared; nor is its saying
  the copy lacks a MADE tag the original does not hold, MADE_SAYS);
- a side failing where the other wrote; a copy that could not be compared;
- a side whose second write of the same values changes a byte of its copy (each writer's write is idempotent).
How each side wrote (patch, rewrite, unchanged, failed) is counted, and whether both agree; a disagreement is counted by
its direction and is no difference (both are a correct write; the bar is what the file holds; main session, 2026-11-05).
A photo whose IFD0 holds an XMP packet beside APP1's (exif_block.PACKET, #3108) differs by design where a write reaches
a property that packet holds: the library writes that copy with the APP1 packet and ExifTool's rewrite leaves it as it
was (DECISIONS 2026-11-30), so ExifTool's copy reads a date or an orientation written as not written, and the run counts
it a difference. It is not set aside (KNOWN names tags that differ on any photo; one set aside for these would hide a
fault of the own writer's there too): the conformance suite checks the IFD0 copy itself
(tests/test_a_photos_fields_read_and_written.py, IFD0_PACKET_ITEMS; #3654).

Counts only, by default: no path, name, tag or value (the library is photographs of real people, many of them minors);
`reveal` lists each difference's photo, operation and values.

The comparison (what is set aside, KNOWN, MADE, OPERATIONS, tags_differing) is tests/oracle.py's, which the conformance
suite reads too (tests/test_a_photos_fields_read_and_written.py); this program is its run over a library.
"""
import argparse
import collections
import json
import os
import random
import shutil
import sys
import tempfile
import time
from contextlib import closing, contextmanager

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from tagpup.core import math_threads  # noqa: E402

math_threads.use(math_threads.LOOKING)   # first: before anything loads numpy (tagpup.core.math_threads)

from tagpup.core import byte_lock, fields as core_fields, paths  # noqa: E402
from tagpup.core.library import Library  # noqa: E402
from tagpup.core.result import Refused  # noqa: E402
from tagpup.files import field_values, images, shares  # noqa: E402
from tagpup.services import roots as roots_service  # noqa: E402
from tagpup.store import db, inspection  # noqa: E402
from tests import oracle  # noqa: E402

#: Photos compared by default; the bar is 3,000 a library (the owner's run).
SAMPLE = 100
#: The draw's seed by default (the JPEG segment census's, retired 2026-12-07), so a run repeats the photos an earlier
#: one compared.
SEED = 20261103
#: The sandbox's folder in this PC's temporary folder; its lock is beside it, SANDBOX + ".lock".
SANDBOX = "tagpup-metadata-check"
#: Bytes left free on the sandbox's disk beyond COPIES of a photo's size, else the run stops.
MARGIN = 1 << 30
#: Copies of a photo the sandbox holds at once at most: the original, the two sides', and ExifTool's new file beside
#: a side's before it is moved over it.
COPIES = 4
#: (name, whether its write is given a `saving`: tried as a patch in place by the own writer).
SIDES = (("ExifTool", False), ("own", True))
TWO_AT_ONCE = "Another metadata check is running on this PC; wait for it to end."
#: Seconds the sandbox's removal waits before its one retry, when a file of it was held by another program.
REMOVAL_RETRY = 1.0
#: Why a run ended early.
INTERRUPTED = "interrupted"
NO_ROOM = "the sandbox's disk has less than %d MB free"


def drawn(jpegs, sample, seed):
    """`sample` of the paths `jpegs` (all of them when fewer), drawn with `seed`, in the order of `jpegs`."""
    return [jpegs[index] for index in sorted(random.Random(seed).sample(range(len(jpegs)), min(sample, len(jpegs))))]


def sandbox_root():
    return os.path.join(tempfile.gettempdir(), SANDBOX)


def _removed(folder):
    """Remove `folder` and all it holds; when a file of it is held (another program's handle, WinError 32), once more
    after REMOVAL_RETRY. What is left after that is removed by the next run's start."""
    for wait in (REMOVAL_RETRY, None):
        try:
            shutil.rmtree(folder)
            return
        except FileNotFoundError:
            return
        except OSError:
            if wait is None:
                return
            time.sleep(wait)


@contextmanager
def sandbox():
    """The run's sandbox folder; Refused while another run holds it. Removed at the end."""
    root = sandbox_root()
    held = byte_lock.Lock(root + ".lock")
    if not held.acquire():
        raise Refused(TWO_AT_ONCE)
    try:
        _removed(root)                                   # a run killed before its cleanup
        os.makedirs(root, exist_ok=True)
        yield root
    finally:
        _removed(root)
        held.release()


class _Run:
    def __init__(self, library, fields, oracle, reveal):
        self.library, self.fields, self.oracle, self.reveal = library, fields, oracle, reveal
        self.looked, self.skipped = collections.Counter(), collections.Counter()
        self.how, self.differences = collections.defaultdict(collections.Counter), collections.Counter()
        self.revealed = []

    def written(self, copy, values, own):
        """(how the side's write of `values` into `copy` went, the fields it left stale, why it failed): the library's
        (`own`: oracle.written, as a journaled write is) or ExifTool's rewrite (the oracle's, Oracle.rewrite)."""
        if own:
            return oracle.written(self.fields, copy, values, own)
        try:
            self.oracle.rewrite(copy, values)
        except Exception as error:
            return "failed", (), str(error)
        return "rewrite", (), None

    def differ(self, path, operation, what, detail=None):
        self.differences[what] += 1
        if self.reveal:
            self.revealed.append({"photo": path, "operation": operation, "difference": what, "detail": detail})

    def photo(self, path, folder):
        """Compare the writers on the photo at `path`, in `folder`; None, or why the run is to stop."""
        state, data = shares.read_whole(path)
        if state == "read" and oracle.outside(data) is None:
            state = "not a JPEG with a picture"
        if state != "read":
            self.looked[state] += 1
            return None
        need = MARGIN + COPIES * len(data)
        if shutil.disk_usage(folder).free < need:
            return NO_ROOM % (need >> 20)
        original = os.path.join(folder, "original.jpg")
        with open(original, "wb") as handle:
            handle.write(data)
        before = self.fields.read([original], oracle.READ).get(paths.key(original))
        if not isinstance(before, dict):
            self.looked["read, not by ExifTool"] += 1
            return None
        self.looked["read"] += 1
        try:
            whole = self.oracle.whole([original]).get(paths.key(original), {})
        except OSError as error:
            self.differ(path, "the original", "a copy could not be compared", str(error))
            return None
        for number, (operation, planner) in enumerate(oracle.OPERATIONS):
            plan = planner(self.library)(original, before)
            after = plan if isinstance(plan, dict) else plan.after
            if not after or core_fields.reads_same(before, after):
                self.skipped[operation] += 1
                continue
            each = os.path.join(folder, str(number))
            os.makedirs(each)
            try:
                self.operation(path, operation, data, before, after, whole, each)
            except Exception as error:      # ExifTool refused a read of a copy, or stopped answering
                self.differ(path, operation, "a copy could not be compared", str(error))
            finally:
                shutil.rmtree(each, ignore_errors=True)
        return None

    def operation(self, path, operation, data, before, after, whole, folder):
        copies, sides = [], []
        for name, own in SIDES:
            copy = os.path.join(folder, name + ".jpg")
            with open(copy, "wb") as handle:
                handle.write(data)
            copies.append(copy)
            sides.append(self.written(copy, after, own))
        (theirs, _, their_error), (own, stale, own_error) = sides
        self.how[operation]["%s, own %s" % (theirs, own)] += 1
        if (theirs == "failed") != (own == "failed"):
            self.differ(path, operation, "one side failed", their_error or own_error)
        if "failed" in (theirs, own):
            return
        kept = oracle.outside(data)
        for (name, _own), copy in zip(SIDES, copies):
            with open(copy, "rb") as handle:
                now = oracle.outside(handle.read())
            if now is None or now[1] != kept[1]:
                self.differ(path, operation, "%s changed the picture" % name)
            elif now[0] != kept[0]:
                self.differ(path, operation, "%s changed a segment outside EXIF, XMP and IPTC" % name)
        read_back = self.fields.read(copies, list(after))
        was = {field: before.get(field, []) for field in after}
        for (name, _own), copy, left in zip(SIDES, copies, ((), stale)):
            held = read_back.get(paths.key(copy))
            if not isinstance(held, dict) or not core_fields.reads_same(held, core_fields.as_patched(was, after, left)):
                self.differ(path, operation, "%s's fields read back other than written" % name, held)
        found = self.oracle.whole(copies)
        for tag in oracle.tags_differing(whole, found.get(paths.key(copies[0]), {}), found.get(paths.key(copies[1]), {}),
                                         set(stale)):
            self.differ(path, operation, "the sides differ in %s" % tag,
                        [found.get(paths.key(copy), {}).get(tag) for copy in copies])
        for (name, own), copy in zip(SIDES, copies):
            with open(copy, "rb") as handle:
                first = handle.read()
            how, _stale, error = self.written(copy, after, own)
            with open(copy, "rb") as handle:
                if handle.read() != first:
                    self.differ(path, operation, "%s's second write of the same values changed the file" % name,
                                error or how)


def check(library, sample=SAMPLE, seed=SEED, reveal=False, say=None):
    """The shadow comparison of `sample` of `library`'s JPEGs (the module): {"jpegs", "sampled", "seed", "looked",
    "skipped", "how", "differences", "stopped" (None, or why the run ended early), "revealed"}. Refused: a sample under
    one, a library whose root this machine does not place, a run already going on this PC. `say(line)` is told the
    progress. ExifTool is the machine's (tests/oracle.py, installed: where its installer puts it, else the one on PATH),
    never a library's setting: none names one (DECISIONS 2026-12-07)."""
    if sample < 1:
        raise Refused("A metadata check compares one photo or more.")
    sentence = roots_service.problem(library)
    if sentence:
        raise Refused(sentence)
    with closing(db.connect(db.readonly_uri(library.path), uri=True)) as conn:
        jpegs = [path for _photo_id, path in inspection.photo_files(conn) if images.content_type(path) == "image/jpeg"]
    chosen = drawn(jpegs, sample, seed)
    stopped = None
    with sandbox() as root, field_values.opened() as fields, oracle.Oracle() as whole_reader:
        run = _Run(library, fields, whole_reader, reveal)
        try:
            for done, path in enumerate(chosen, 1):
                folder = tempfile.mkdtemp(prefix="%d-" % done, dir=root)
                try:
                    stopped = run.photo(path, folder)
                finally:
                    shutil.rmtree(folder, ignore_errors=True)
                if stopped:
                    break
                if say and done % 100 == 0:
                    say("%d of %d photos compared, %d differences so far." % (done, len(chosen),
                                                                               sum(run.differences.values())))
        except KeyboardInterrupt:
            stopped = INTERRUPTED
    return {"jpegs": len(jpegs), "sampled": len(chosen), "seed": seed, "looked": dict(run.looked),
            "skipped": dict(run.skipped), "how": {name: dict(found) for name, found in run.how.items()},
            "differences": dict(run.differences), "stopped": stopped, "revealed": run.revealed}


def lines(found):
    """The check's answer as the lines printed: counts only (and, revealed, each difference)."""
    said = ["%d JPEGs, %d drawn (seed %d)%s." % (found["jpegs"], found["sampled"], found["seed"],
                                                 "; stopped: " + found["stopped"] if found["stopped"] else ""),
            "  looked: " + (", ".join("%s %d" % item for item in sorted(found["looked"].items())) or "none")]
    for operation, _planner in oracle.OPERATIONS:
        how = found["how"].get(operation, {})
        agreed = sum(n for key, n in how.items() if len(set(key.split(", own "))) == 1)
        said.append("  %s: %d written, %d agreed on patch or rewrite, %d held it already (%s)" % (
            operation, sum(how.values()), agreed, found["skipped"].get(operation, 0),
            ", ".join("ExifTool %s %d" % item for item in sorted(how.items())) or "none"))
    said.append("  differences: %d" % sum(found["differences"].values()))
    said.extend("    %s: %d" % item for item in sorted(found["differences"].items()))
    said.extend("    %s" % json.dumps(each, ensure_ascii=False) for each in found["revealed"])
    return said


def main(argv=None, out=print):
    """Run the check on the library `--library` names, telling `out` each line; the exit status (the module)."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--library", required=True, help="the library's database file")
    parser.add_argument("--sample", type=int, default=SAMPLE,
                        help="how many of the library's JPEGs to compare, drawn with --seed (default %(default)s)")
    parser.add_argument("--seed", type=int, default=SEED, help="the draw's seed (default %(default)s)")
    parser.add_argument("--reveal", action="store_true",
                        help="list each difference's photo, operation and values (paths and values can name people)")
    args = parser.parse_args(argv)
    if not os.path.exists(args.library):
        out("There is no library at %s." % args.library)
        return 1
    library = Library(args.library)
    try:
        found = check(library, sample=args.sample,
                      seed=args.seed, reveal=args.reveal, say=out)
    except Refused as refused:
        out(str(refused))
        return 1
    for line in lines(found):
        out(line)
    return 1 if found["differences"] else 2 if found["stopped"] else 0


if __name__ == "__main__":
    sys.exit(main())
