"""A table of files, for tests of writes: what the journaled write reads, writes and reads back, at the library's seams.

`Files` holds each photo's fields as the library's reader answers them (`{path: {"XMP:Subject": [...],
"EXIF:DateTimeOriginal": "..."}}`, under the key a field is read by: tagpup.core.fields.read_key). `standing_in(testcase)`
puts it in the library's own place, until the test ends: its read of a file's fields (field_values._own_row: the table's
row of any path, a JPEG's, a PNG's or a clip's alike, a file on disk or a row alone) and its rewrite of one
(field_values._rewritten), the patch in place off (field_values._patched): a table holds fields, not bytes, so there is
no segment to patch, and every write is a rewrite that writes every field (left_as_they_were answers ()). A test reaches
into the middle of a write through the hooks:

* `on_read(path, n)`: called before the n-th read of `path` is answered -- another program edits the file between the
  plan's read and the write's, or the share stops answering one file (it raises `away()`);
* `on_write(path, n)`: called before the n-th write of any file (a test pauses a job here: set an event, wait for
  another; or it raises `away(writing=True)`);
* `unreadable`, `fails`: the keys (tagpup.core.paths.key) of paths whose read is refused as a file of no format the
  library reads (NOT_A_PHOTO_READ), and whose write fails;
* `stalls_from(n)`: the share stops answering at the n-th read from now (`writing`: the n-th write), and every read and
  write after it raises NotAnswered, as the library's bound raises it (in_place.Away), until `stalls_from(None)`;
* a write of a photo whose scratch file (`scratch`, field_values.write's) is on disk is refused as the library's rewrite
  refuses it (ScratchInTheWay), before `on_write` is called.

A write the library's converter refuses is refused by the table, by asking that converter (segment_edits.refusal_of: a
field no editor writes, more than one text in a field holding one, a value its editor cannot spell), with its
sentence (a containers.Refusal: field_values.write raises Refused(WRITE_REFUSED)), the table untouched. A value the table
takes is kept as the oracle's rewrite writes it (oracle.written_values, the one rule of both).

A file is also a real one on disk when the test made it so (tests/view_library.py make_jpeg), which the lock-free parts
of a write (the stat, the Recycle Bin) look at. A write of one is made as the library's rewrite makes it: its new file,
a copy of the photo (the table holds the fields), written beside it at its scratch, then the real picture check
(field_values._landed) moves it over the photo; a photo only in the table has no new file and nothing is moved. The
check is given the photo's bytes outside its picture as the library's rewrite reads them (in_place.outside_picture), so a photo
another program wrote between that read and the move (in `scratch_written`) is not written over (CHANGED_MEANWHILE),
the table left as it was.
"""
import os
import shutil
import threading
from unittest import mock

from tagpup.core import fields, paths
from tagpup.files import field_values, in_place, segment_edits
from tests import oracle


def away(writing=False):
    """What the library raises for a share that did not answer a read of a file's fields (`writing`: its rewrite)."""
    if writing:
        return field_values.NotAnswered(field_values.REWRITE_NOT_ANSWERED % in_place.SECONDS)
    return field_values.NotAnswered("its folder did not answer the read of its fields in %d s" % in_place.SECONDS)


def standing_in(testcase):
    """The table of files in the library's place for `testcase`, until it ends (the module's docstring)."""
    files = Files()
    for patcher in (mock.patch("tagpup.files.field_values._own_row", files.row),
                    mock.patch("tagpup.files.field_values._rewritten", files.rewritten),
                    mock.patch("tagpup.files.field_values._patched", return_value=False)):
        patcher.start()
        testcase.addCleanup(patcher.stop)
    return files


class Files:
    def __init__(self):
        self.fields = {}
        self.reads = {}
        self.writes = 0
        self.writes_of = {}
        self.on_read = None
        self.on_write = None
        self.unreadable = set()
        self.fails = set()
        self.lock = threading.Lock()
        # stalls_from's: the count of reads and of writes, and the one (kind, count) from which the share is away.
        self._asked = {"read": 0, "write": 0}
        self._stall = None

    # ---- what the tests set up and look at -------------------------------------------------------

    def hold(self, path, **held):
        """The file at `path` holds these fields (keys with the group's ":" written "__": XMP__Subject)."""
        self.fields[paths.key(path)] = {fields.read_key(key.replace("__", ":")): value for key, value in held.items()}
        return path

    def keep_tags(self, path, tags):
        """The file holds exactly `tags` as a program writing keywords leaves every keyword field (tagpup.core.fields)."""
        flat, hierarchical = fields.expand_tag_fields(list(tags))
        held = self.fields.setdefault(paths.key(path), {})
        for field, value in fields.keyword_fields(flat, hierarchical).items():
            held[fields.read_key(field)] = value

    def tags_of(self, path):
        return list(self.fields[paths.key(path)].get("XMP:Subject") or [])

    def taken_of(self, path):
        return self.fields[paths.key(path)].get("EXIF:DateTimeOriginal")

    def stalls_from(self, n, writing=False):
        """The share stops answering at the n-th read (`writing`: write) from now, and every read and write after it;
        None: it answers again."""
        with self.lock:
            kind = "write" if writing else "read"
            self._stall = None if n is None else (kind, self._asked[kind] + n)

    def _stalled(self, kind):
        """Count one read or write; raise what the library raises when the share is away from it on."""
        with self.lock:
            self._asked[kind] += 1
            stall = self._stall
            if stall is not None and stall[0] == kind and self._asked[kind] >= stall[1]:
                self._stall = ("away", 0)
            stalled = self._stall is not None and self._stall[0] == "away"
        if stalled:
            raise away(writing=kind == "write")

    # ---- the library's side: field_values._own_row and _rewritten ------------------------------------

    def row(self, photo_path, wanted, kind=None):
        """field_values._own_row's answer: the row of the fields of `wanted` the table holds of `photo_path` (its `kind`
        the table does not need: it keeps each file's fields by its path)."""
        key = paths.key(photo_path)
        with self.lock:
            self.reads[key] = self.reads.get(key, 0) + 1
            n = self.reads[key]
        self._stalled("read")
        if self.on_read is not None:
            self.on_read(photo_path, n)
        if key in self.unreadable:
            raise field_values.Unreadable(field_values.NOT_A_PHOTO_READ)
        held = self.fields.get(key, {})
        found = {fields.read_key(field): held[fields.read_key(field)] for field in wanted if fields.read_key(field) in held}
        return {"SourceFile": paths.exiftool_spelling(photo_path), **found}

    def rewritten(self, photo_path, values, scratch, scratch_written, seen):
        """field_values._rewritten's write of `values` into the table: refused while the scratch file is there; the
        converter's refusal (segment_edits.refusal_of) answered as the library's rewrite answers it, nothing written; else the photo's
        new file made at `scratch` and checked and moved over it (_landed, given what the rewrite read outside its
        picture) when the photo is a file, then each value kept as written (oracle.written_values; None clears the
        field). Returns (): every field written."""
        key = paths.key(photo_path)
        with self.lock:
            self.writes += 1
            n = self.writes
        if os.path.exists(scratch):
            raise in_place.ScratchInTheWay()
        self._stalled("write")
        if self.on_write is not None:
            self.on_write(photo_path, n)
        if key in self.fails:
            raise RuntimeError("the file is locked")
        refused = segment_edits.refusal_of(values)
        if refused is not None:
            return refused
        with self.lock:
            self.writes_of[key] = self.writes_of.get(key, 0) + 1   # a write that was cut short by the hook is no write
        read = None
        if os.path.exists(photo_path):
            with open(photo_path, "rb") as handle:
                read = in_place.outside_picture(handle)
            shutil.copyfile(photo_path, scratch)
        if scratch_written is not None:
            scratch_written()
        if os.path.exists(scratch):
            field_values._landed(photo_path, scratch, seen, read)
        held = self.fields.setdefault(key, {})
        for field, value in oracle.written_values(values).items():
            if value is None:
                held.pop(fields.read_key(field), None)
            else:
                held[fields.read_key(field)] = value
        return ()

