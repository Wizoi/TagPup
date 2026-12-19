"""Photos, clips and libraries made once by the real writer, and copied for each test.

A test's photo is made by the code that makes the real thing (CLAUDE.md): PIL saves it and ExifTool writes its fields, a
clip is ffmpeg's, a library is schema.ensure's. Made per test, that was about half of the suite's time (a JPEG given its
fields by a fresh ExifTool is 0.4 s, a copy of it 1 ms; docs/plans/fast-trustworthy-test-suite.md, cut 2). So each item
is made once, under a name that is the digest of what it was made with -- the recipe the test gives (its content: size,
colour, fields, the command's arguments) and the writer's identity (identity: a new ExifTool or ffmpeg is a new key) --
and each test is given a copy of it at the path it names.

    corpus.jpeg(path, values, exiftool)                   # the JPEG FilesCase.make made, at `path`
    corpus.noise_jpeg(path, seed, size, values, exiftool)  # damaged_photos.whole_jpeg's noise, given `values`
    corpus.clip(path, arguments, ffmpeg)                   # what `ffmpeg <arguments> <path>` makes
    corpus.library(path)                                   # a new library, as schema.ensure makes one
    corpus.made(path, recipe, build, tool)                 # any file: build(target) makes it, once per run
    corpus.segment(marker, body)                           # a JPEG segment laid by hand (and xmp_, iptc_, exif_segment)
    corpus.of(name, folder, exiftool, ffmpeg)              # the conformance corpus's item `name` (ITEMS), in `folder`

Kept across runs: what an external writer makes for this module's makers (jpeg, noise_jpeg, clip; ExifTool and ffmpeg
are not ours: given the same input and arguments they make the same bytes, owner 2026-11-24) is kept in the machine's
folder, %LOCALAPPDATA%\\TagPupTestCache\\corpus (CACHE_ENV names another), under a folder of its generation: the
digest of the code the makers run (this module, tests/damaged_photos.py, tests/baked_files.py: extended_xmp's bake,
tagpup's ExifToolSession) and of Python's and
PIL's versions, so a change to any of them makes every item again. Every worktree and the checkout share it; nothing in
it is a checkout's. Its size is capped (CAP): past it, the items used least recently are deleted (a use marks an item's
modified time, at most once an hour). What our own code makes (a library: the schema and its migrations change from one
commit to the next), and what a test makes by a build of its own (made), stays in the run's folder: tools/run_tests.py
makes one for the run (ENV, inherited by every file's process) and removes it at the end; a test file run on its own
gets one for its process, removed as the process ends. Never under the owner's home or library.

What a copy is: the bytes of the item, in a new file (shutil.copyfile: never a link), so a write to it changes neither the
corpus nor another test's copy. Its modified time is the copy's, now, and its file id a new one, as a file just made
has; nothing in tagpup reads a file id, and a test that wants an older time sets it after, as it did. Two copies of one
recipe hold the same bytes, as two files made by one recipe did: what makes the photos of a test distinct is still its
recipe (a tag, a date), never the copy. What a writer stamps into a file as the time it made it (a .wmv's ASF creation
time) is when the item was made, perhaps days before: no assertion reads it (a .wmv is never dated by it).

Two processes asking for one item at once (two tests, or two runs in two worktrees): the maker takes a turn on its
folder's lock for the item (one of STRIPES, tagpup.core.byte_lock), looks again, and makes it under a name of its own
(`<key>-part-making<ext>`) that it renames into place (os.replace), so the item's name only ever holds a whole item. A
run killed part-way leaves at most a part file, never read (and deleted by the next eviction once STALE), and a lock
the system lets go of. A folder deleted mid-run, or an item evicted by another process while this one copies it, is
made again by the next test that asks. An item is read-only (its read-only attribute, set before it takes its name): a
test that opens it for writing fails at once.
"""
import atexit
import contextlib
import hashlib
import io
import json
import os
import shutil
import stat
import struct
import sys
import tempfile
import threading
import time
import zlib

WORKSPACE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if WORKSPACE_DIR not in sys.path:
    sys.path.insert(0, WORKSPACE_DIR)

from tagpup.core import byte_lock  # noqa: E402
from tagpup.files import xmp_packet  # noqa: E402

#: The run's corpus folder, named by tools/run_tests.py for every file's process: the items not kept across runs.
ENV = "TAGPUP_TEST_CORPUS"
#: Another folder than the machine's for the items kept across runs (kept_root).
CACHE_ENV = "TAGPUP_TEST_CORPUS_CACHE"
#: How long a process waits for another making an item of its stripe (an ffmpeg clip is about a second; a loaded
#: machine, more).
WAIT = 120.0
#: The kept items' bytes, every generation together, past which the least recently used are deleted down to 80% of it.
CAP = 512 * 1024 * 1024
#: An item's use is marked (its modified time) when its mark is older than this, so a copy rarely writes.
TOUCH = 3600.0
#: A part file older than this is a killed maker's (a maker of a whole clip takes seconds).
STALE = 600.0
#: The locks the makers of a folder take turns on: one per key, folded, so their number is bounded.
STRIPES = 64
#: The code the makers of kept items run: a change to one makes every kept item again.
#: The captured layouts a recipe reads (structure and fictional texts of the same length only).
FIXTURES = os.path.join(WORKSPACE_DIR, "tests", "fixtures")
MAKERS = (os.path.abspath(__file__), os.path.join(WORKSPACE_DIR, "tests", "damaged_photos.py"),
          os.path.join(WORKSPACE_DIR, "tests", "baked_files.py"),
          os.path.join(WORKSPACE_DIR, "tests", "oracle.py"),
          os.path.join(FIXTURES, "xmp_in_ifd0.json"), os.path.join(FIXTURES, "clip_headers.json"),
          os.path.join(FIXTURES, "exif_ifd_followed_by_data.json"),
          os.path.join(FIXTURES, "exif_opaque_maker_note.json"), os.path.join(FIXTURES, "png_and_tiff_layouts.json"))

_own = None
_generation = None
_identities = {}


def folder():
    """The run's corpus folder: the runner's, else one of this process's own, removed as it ends."""
    global _own
    named = os.environ.get(ENV)
    if named:
        return named
    if _own is None:
        _own = tempfile.mkdtemp(prefix="tagpup_corpus_")
        atexit.register(remove, _own)
    return _own


def kept_root():
    """The machine's folder of the items kept across runs: CACHE_ENV's, else under %LOCALAPPDATA%."""
    return os.environ.get(CACHE_ENV) or os.path.join(
        os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "TagPupTestCache", "corpus")


def kept():
    """The folder of this generation's kept items: under kept_root, named by the digest of the makers' code (MAKERS) and
    Python's and PIL's versions."""
    global _generation
    if _generation is None:
        import PIL
        made_with = [list(sys.version_info[:2]), PIL.__version__]
        for each in MAKERS:
            with open(each, "rb") as handle:
                made_with.append(hashlib.sha256(handle.read()).hexdigest())
        _generation = hashlib.sha256(json.dumps(made_with).encode("utf-8")).hexdigest()[:16]
    return os.path.join(kept_root(), _generation)


def identity(tool):
    """What the writer at `tool` is, as far as what it makes. The Windows ExifTool is a small launcher beside
    `exiftool_files`, the same through an upgrade: its library's version, size and time, and the launcher's size. Ffmpeg:
    its own answer to -version (its version, its build's configuration, its libraries'). Any other program: its path,
    size and modified time. Asked again whenever the files looked at change; once per process otherwise."""
    path = os.path.abspath(tool)
    held = os.stat(path)
    library = os.path.join(os.path.dirname(path), "exiftool_files", "lib", "Image", "ExifTool.pm")
    if os.path.exists(library):
        lib = os.stat(library)
        stamp = [held.st_size, lib.st_size, lib.st_mtime_ns]

        def ask():
            return ["exiftool", _version_said(library)] + stamp
    elif os.path.splitext(os.path.basename(path))[0].lower() == "ffmpeg":
        stamp = [held.st_size, held.st_mtime_ns]

        def ask():
            return ["ffmpeg", _version_answered(path)]
    else:
        return [os.path.normcase(path), held.st_size, held.st_mtime_ns]
    known = _identities.get(path)
    if known is None or known[0] != stamp:
        known = (stamp, ask())
        _identities[path] = known
    return known[1]


def _version_said(library):
    with open(library, encoding="latin-1") as handle:
        for line in handle:
            if line.startswith("$VERSION"):
                return line.split("=", 1)[1].strip().strip(";").strip("'\"")
    raise RuntimeError("%s says no $VERSION" % library)


def _version_answered(program):
    from tagpup.core import processes
    done = processes.run([program, "-version"], capture_output=True, timeout=60)
    if done.returncode != 0:
        raise RuntimeError("%s -version failed: %s" % (program, done.stderr.decode("utf-8", "replace")))
    return done.stdout.decode("utf-8", "replace").replace("\r\n", "\n")


def key(recipe, tool=None):
    """The digest of what an item is made with: `recipe` (JSON: the content and the arguments) and `tool`'s identity."""
    text = json.dumps([recipe, identity(tool) if tool else None], sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:32]


def item(recipe, tool=None, ext="", keep=False):
    """Where the item of `recipe` is (or will be): in the kept folder (`keep`) or the run's."""
    return os.path.join(kept() if keep else folder(), key(recipe, tool) + ext)


def made(path, recipe, build, tool=None, keep=False):
    """A copy at `path` of the item `build(target)` makes -- with the real writer, at `target`, a new file of `path`'s
    extension -- made once for `recipe` and `tool`: once per run, or once while it is kept (`keep`: only this module's
    makers, whose recipe is all their build is given). Returns `path`."""
    ext = os.path.splitext(path)[1]
    source = item(recipe, tool, ext, keep)
    try:
        held = os.stat(source)
    except FileNotFoundError:
        _make(source, build, keep)
    else:
        if keep and time.time() - held.st_mtime > TOUCH:
            with contextlib.suppress(OSError):
                os.utime(source)   # used: the last to be evicted
    try:
        shutil.copyfile(source, path)
    except FileNotFoundError:
        if os.path.exists(os.path.dirname(os.path.abspath(path))) and not os.path.exists(source):
            _make(source, build, keep)   # its folder deleted, or the item evicted, meanwhile: made again
            shutil.copyfile(source, path)
        else:
            raise
    return path


class _Held(threading.local):
    """The stripe locks this thread holds: a build that makes a second item meets its own stripe once in 64."""
    def __init__(self):
        self.paths = set()


_held = _Held()


def _make(source, build, keep):
    where, name = os.path.split(source)
    os.makedirs(where, exist_ok=True)
    stripe = int(name[:8], 16) % STRIPES
    lock_path = os.path.join(where, "stripe-%02d.lock" % stripe)
    turn = None
    if lock_path not in _held.paths:   # an item whose build makes another (_over, a clip) may meet its own stripe: the lock is not re-entrant
        turn = byte_lock.Lock(lock_path)
        if not turn.acquire(wait=WAIT):
            raise RuntimeError("another test process has been making an item of %s's stripe for %d s" % (name, WAIT))
        _held.paths.add(lock_path)
    try:
        if os.path.exists(source):
            return   # another process made it while this one waited
        stem, ext = os.path.splitext(source)
        part = "%s-part-making%s" % (stem, ext)
        _discard(part)   # left by a maker killed part-way (one maker at a time holds the item's lock; the part carries no process number: a file's name is in the ExifTool replay key)
        try:
            build(part)
            os.chmod(part, stat.S_IREAD)
            os.replace(part, source)
        except BaseException:
            _discard(part)
            raise
    finally:
        if turn is not None:
            _held.paths.discard(lock_path)
            turn.release()
    if keep:
        evict(kept_root())


def evict(root):
    """Delete the kept items under `root` used least recently until they hold under 80% of CAP, when they hold more;
    and every part a killed maker left (older than STALE). An item another process is copying this moment is left
    (Windows refuses its deletion); one it is about to copy is made again by it. Returns the items deleted."""
    now = time.time()
    found = []
    for generation in _listing(root):
        where = os.path.join(root, generation)
        for name in _listing(where):
            path = os.path.join(where, name)
            if name.endswith(".lock"):
                continue
            try:
                held = os.stat(path)
            except OSError:
                continue
            if "-part-" in name:
                if now - held.st_mtime > STALE:
                    with contextlib.suppress(OSError):
                        _discard(path)
                continue
            found.append((held.st_mtime, held.st_size, path))
    total = sum(size for _, size, _ in found)
    gone = []
    if total <= CAP:
        return gone
    for _, size, path in sorted(found):
        if total < CAP * 0.8:
            break
        try:
            _discard(path)
        except OSError:
            continue
        total -= size
        gone.append(path)
    return gone


def _listing(where):
    try:
        return os.listdir(where)
    except (FileNotFoundError, NotADirectoryError):
        return []


def _discard(path):
    if os.path.exists(path):
        os.chmod(path, stat.S_IREAD | stat.S_IWRITE)
        os.remove(path)


def remove(path):
    """Remove a corpus folder, read-only items and all; True when it is gone. A file still held is left to the temporary
    folder (said by the runner): a corpus left behind decides nothing, the next run names a folder of its own."""
    def writable(_function, failed, _error):
        with contextlib.suppress(OSError):
            os.chmod(failed, stat.S_IREAD | stat.S_IWRITE)
            os.remove(failed)
    shutil.rmtree(path, onerror=writable)
    return not os.path.exists(path)


@contextlib.contextmanager
def for_run():
    """A corpus folder for a run of tools/run_tests.py, named in this process's environment, and so in every test
    file's process it starts, until the run ends; then removed."""
    path = tempfile.mkdtemp(prefix="tagpup_corpus_")
    before = os.environ.get(ENV)
    os.environ[ENV] = path
    try:
        yield path
    finally:
        if before is None:
            os.environ.pop(ENV, None)
        else:
            os.environ[ENV] = before
        if not remove(path):
            print("note: could not delete %s" % path, flush=True)


def jpeg(path, values, exiftool, size=(16, 12), colour=(90, 110, 130)):
    """At `path`, the JPEG PIL saves of `size` in one `colour`, given `values` ({field: value}) by ExifTool as another
    program writes a file (-overwrite_original): what tests/test_file_journal.FilesCase.make made per photo."""
    def build(target):
        from PIL import Image
        Image.new("RGB", tuple(size), tuple(colour)).save(target, "JPEG")
        _written(target, values, exiftool)
    return made(path, ["jpeg", list(size), list(colour), values], build, exiftool, keep=True)


def noise_jpeg(path, seed, size, values, exiftool):
    """At `path` (its folder made), the JPEG of noise damaged_photos.whole_jpeg saves for `seed` and `size`, given
    `values` by ExifTool as another program writes a file; with no values, PIL's alone (milliseconds: not kept)."""
    import damaged_photos
    if not values:
        damaged_photos.whole_jpeg(path, seed=seed, size=tuple(size))
        return path
    os.makedirs(os.path.dirname(path), exist_ok=True)

    def build(target):
        damaged_photos.whole_jpeg(target, seed=seed, size=tuple(size))
        _written(target, values, exiftool)
    return made(path, ["noise", seed, list(size), values], build, exiftool, keep=True)


def clip(path, arguments, ffmpeg):
    """At `path`, what `ffmpeg <arguments> <target>` makes (the format `path`'s extension names, unless the arguments
    name one). Returns `path`."""
    def build(target):
        from tagpup.core import processes
        done = processes.run([ffmpeg] + list(arguments) + [target], capture_output=True, timeout=120)
        if done.returncode != 0:
            raise RuntimeError("ffmpeg failed: %s" % done.stderr.decode("utf-8", "replace"))
    return made(path, ["ffmpeg", list(arguments)], build, ffmpeg, keep=True)


def _written(target, values, exiftool, params=()):
    """`target` given `values` ({tag: value}) and the raw arguments `params` (-ExifByteOrder=II, -ThumbnailImage<=) by
    ExifTool, as another program writes a file."""
    from tests.oracle import ExifToolSession
    with ExifToolSession(executable=exiftool) as et:
        et.set_tags([target], tags=values, params=["-overwrite_original", *params])


def library(path):
    """A new library at `path`, as schema.ensure makes one: a copy of one made once per run (not kept: the schema is ours), checkpointed into a file of
    its own by the db's owner (db.copy_database: rollback-journal mode, nothing beside it). Returns `path`."""
    from tagpup.store import db, schema

    def build(target):
        scratch = target + ".made.db"
        schema.ensure(scratch)
        db.copy_database(scratch, target)
        for leftover in (scratch, scratch + "-wal", scratch + "-shm"):
            _discard(leftover)
    with open(schema.__file__, "rb") as handle:
        version = hashlib.sha256(handle.read()).hexdigest()
    return made(path, ["library", version], build)


# Segments laid by hand, byte by byte: what a test of a layout gives the readers and editors.

def segment(marker, body):
    return b"\xff" + bytes([marker]) + struct.pack(">H", 2 + len(body)) + body


def xmp_segment(between=b"\n" + b" " * 99):
    packet = (b'<?xpacket begin="" id="W5M0MpCehiHzreSzNTczkc9d"?><x:xmpmeta xmlns:x="adobe:ns:meta/"></x:xmpmeta>'
              + between + b'<?xpacket end="w"?>')
    return segment(0xE1, b"http://ns.adobe.com/xap/1.0/\0" + packet)


def resource(resource_id, data):
    return b"8BIM" + struct.pack(">H", resource_id) + b"\0\0" + struct.pack(">I", len(data)) + data + b"\0" * (len(data) & 1)


def _dataset(record, number, value):
    """An IPTC-IIM dataset: its tag marker, record, number, length and `value`."""
    return bytes([0x1C, record, number]) + struct.pack(">H", len(value)) + value


def iptc_segment(*resources, after=b""):
    return segment(0xED, b"Photoshop 3.0\0" + b"".join(resources) + after)


def exif_segment(zeros):
    """A little-endian TIFF: IFD0 with one ASCII entry whose value sits after the IFD, then `zeros` zero bytes."""
    artist = b"Someone\0\0\0"
    ifd = struct.pack("<H", 1) + struct.pack("<HHII", 0x013B, 2, len(artist), 8 + 2 + 12 + 4) + struct.pack("<I", 0)
    return segment(0xE1, b"Exif\0\0" + b"II*\0" + struct.pack("<I", 8) + ifd + artist + bytes(zeros))


#: Photoshop's Print Flags Information resource as 7 of 300 photo_index JPEGs hold one (a reviewer's count, 2026-11-03):
#: 8BIM 0x2710, no name, a body of 22 bytes.
PRINT_FLAGS = resource(0x2710, bytes(range(1, 23)))


#: A thumbnail resource (0x040C) and an IPTCDigest (0x0425), as Photoshop lays them after the IPTC block; the
#: thumbnail's bytes fictional.
SPLIT_THUMBNAIL = resource(0x040C, b"\xff\xd8" + bytes(range(256)) * 2 + b"\xff\xd9")
SPLIT_AT = 200
DIGEST = resource(0x0425, bytes(range(16)))


def second_app13(data):
    """The JPEG `data` whose APP13 is split over two segments as every live one is (0 / 2 / 0 / 3, counted 2026-11-30):
    the first its resources then the first SPLIT_AT bytes of a thumbnail resource, the second the rest of the
    thumbnail and the IPTCDigest, each segment its own "Photoshop 3.0" head."""
    from tagpup.files import containers
    first = containers.read(io.BytesIO(data)).of_kind("iptc")[0]
    body = data[first.offset + 4:first.end]
    return (data[:first.offset] + segment(0xED, body + SPLIT_THUMBNAIL[:SPLIT_AT])
            + iptc_segment(SPLIT_THUMBNAIL[SPLIT_AT:], DIGEST) + data[first.end:])


#: The header of a photo_index JPEG whose EXIF's IFD0 holds an XMP packet (0x02BC: 39 / 0 / 0 / 0, #3108), captured,
#: its values fictional.
with open(os.path.join(FIXTURES, "xmp_in_ifd0.json"), encoding="utf-8") as _f:
    XMP_IN_IFD0 = json.load(_f)


#: The EXIF blocks of two photo_index JPEGs whose Exif IFD a Date Taken outgrows (2,904 / 0 / 1 / 0 JPEGs hold one),
#: captured, their texts fictional: the Padding after the table, or DateTimeOriginal's value.
with open(os.path.join(FIXTURES, "exif_ifd_followed_by_data.json"), encoding="utf-8") as _f:
    EXIF_IFD_FOLLOWED = json.load(_f)["layouts"]
#: The EXIF blocks of two photo_index scans whose MakerNote is no IFD (25 / 0 / 0 / 0 of them hold no CreateDate),
#: captured, their texts and the note's body fictional: a date moves the Exif IFD's table past the block's old end.
with open(os.path.join(FIXTURES, "exif_opaque_maker_note.json"), encoding="utf-8") as _f:
    EXIF_OPAQUE_NOTE = json.load(_f)["layouts"]


#: Four real layouts of the libraries' PNGs and TIFFs (P1), captured read-only: a PNG's chunks, a TIFF's IFDs and their
#: values, every text fictional of the same length, the pictures noise (png_of, tiff_of).
with open(os.path.join(FIXTURES, "png_and_tiff_layouts.json"), encoding="utf-8") as _f:
    PNG_AND_TIFF = json.load(_f)["layouts"]


def captured_exif(held):
    """The EXIF segment's body ('Exif\\0\\0' and its TIFF) of a captured layout `held` (a value of EXIF_IFD_FOLLOWED or
    EXIF_OPAQUE_NOTE)."""
    from tagpup.files import containers

    bytes_of = bytearray(held["tiff_size"])
    for at, hexed in held["tiff"]:
        bytes_of[at:at + len(hexed) // 2] = bytes.fromhex(hexed)
    return containers.EXIF_HEAD + bytes(bytes_of)


def photo_with_captured_exif(path, held):
    """A JPEG holding the captured EXIF block `held` (captured_exif), after the APP0 of a picture PIL makes."""
    from PIL import Image

    picture = io.BytesIO()
    Image.new("RGB", (16, 12), (70, 90, 110)).save(picture, "JPEG")
    picture = picture.getvalue()
    jfif = 4 + int.from_bytes(picture[4:6], "big")
    with open(path, "wb") as handle:
        handle.write(picture[:jfif] + segment(0xE1, captured_exif(held)) + picture[jfif:])


def png_of(held):
    """The bytes of the PNG of the captured layout `held` (a value of PNG_AND_TIFF): its chunks in order, each given its
    CRC; a chunk held as {"noise": n} (IDAT) n bytes of noise, {"zeros": n} (caBX) n zeros, {"text": ...} its bytes."""
    import random
    from tagpup.files import containers

    out = [containers.SIGNATURES["png"]]
    for kind, data in held["chunks"]:
        body = (bytes.fromhex(data) if isinstance(data, str) else data["text"].encode("latin-1") if "text" in data
                else bytes(data["zeros"]) if "zeros" in data else random.Random(SEED).randbytes(data["noise"]))
        typed = kind.encode("ascii") + body
        out.append(len(body).to_bytes(4, "big") + typed + zlib.crc32(typed).to_bytes(4, "big"))
    return b"".join(out)


def tiff_of(held):
    """The bytes of the TIFF of the captured layout `held` (a value of PNG_AND_TIFF): its runs of bytes and of text where
    the TIFF held them, then `noise` bytes of noise, each strip (an entry of `strips`: where its array lies, its type and
    count, offsets or counts) one byte of it."""
    import random

    data = bytearray(held["size"])
    for at, hexed in held["runs"]:
        data[at:at + len(hexed) // 2] = bytes.fromhex(hexed)
    for at, text in held["texts"]:
        data[at:at + len(text)] = text.encode("ascii")
    at, count = held["noise"]
    data[at:at + count] = random.Random(SEED).randbytes(count)
    order = "<" if data[:2] == b"II" else ">"
    for where, kind, n, role in held["strips"]:
        laid = struct.pack(order + ("H" if kind == 3 else "I") * n, *([at + i for i in range(n)] if role == "offsets"
                                                                        else [1] * n))
        data[where:where + len(laid)] = laid
        at += n if role == "counts" else 0
    return bytes(data)


def _captured_file(path, name, of):
    """The item `name` of PNG_AND_TIFF, laid by `of` (png_of, tiff_of)."""
    def build(target):
        with open(target, "wb") as handle:
            handle.write(of(PNG_AND_TIFF[name]))
    return made(path, ["laid", name], build)


def photo_with_xmp_in_ifd0(path, tag=0x02BC):
    """A JPEG holding the captured header's EXIF, its IFD0's packet entry under `tag`, then its APP1 packet, as the photo
    held them (its ICC profile between the two left out), before a picture PIL makes."""
    from PIL import Image
    from tagpup.files import containers

    tiff = bytearray(XMP_IN_IFD0["tiff_size"])
    for at, hexed in XMP_IN_IFD0["tiff"]:
        tiff[at:at + len(hexed) // 2] = bytes.fromhex(hexed)
    packet, at = XMP_IN_IFD0["ifd0_packet"].encode("utf-8"), XMP_IN_IFD0["ifd0_packet_at"]
    tiff[at:at + len(packet)] = packet
    walked = containers.exif_tiff(bytes(tiff))
    ifd0 = walked.named["ifd0"]
    at = ifd0.offset + 2 + 12 * [entry[0] for entry in ifd0.entries].index(0x02BC)
    tiff[at:at + 2] = struct.pack(walked.order + "H", tag)
    xmp = XMP_IN_IFD0["xmp"].replace("<?xpacket end", " " * XMP_IN_IFD0["xmp_padding"] + "<?xpacket end", 1)
    picture = io.BytesIO()
    Image.new("RGB", (16, 12), (90, 110, 130)).save(picture, "JPEG")
    picture = picture.getvalue()
    jfif = 4 + int.from_bytes(picture[4:6], "big")
    with open(path, "wb") as handle:
        handle.write(picture[:jfif] + segment(0xE1, containers.EXIF_HEAD + bytes(tiff))
                     + segment(0xE1, containers.XMP_HEAD + xmp.encode("utf-8")) + picture[jfif:])
    return path


#: Real clips' header layouts (tests/fixtures/clip_headers.json: their headers' bytes, captured read-only by container,
#: version and track count, their dates moved to a fictional day): the shape of most of the 681
#: clips the one-off dated, of the clips holding version 1 headers, of a dated three-track .mov, and of one whose track
#: and media headers disagree.
with open(os.path.join(FIXTURES, "clip_headers.json"), encoding="utf-8") as _f:
    SHAPES = json.load(_f)["shapes"]
ZERO_HEADERS = "mp4 version 0, two tracks, zero headers"
VERSION_ONE = "mp4 version 1 movie and track headers, version 0 media headers, two tracks, zero"
THREE_TRACKS = "mov version 0, three tracks, dated"
DISAGREEING = "mov version 0, four tracks whose track and media headers disagree"


def _box(kind, content=b""):
    return struct.pack(">I", 8 + len(content)) + kind.encode("latin-1") + content


def _boxes(entries, at, depth):
    made = b""
    while at < len(entries) and entries[at]["depth"] == depth:
        entry = entries[at]
        children, at = _boxes(entries, at + 1, depth + 1)
        made += bytes.fromhex(entry["bytes"]) if entry["bytes"] else _box(entry["type"], children)
    return made, at


def clip_of(shape, moov_after_mdat=False):
    """The bytes of a clip laid out as the real clips of `shape` are: its boxes under moov as the fixture lists them (a
    header's bytes as captured, any other box empty), an ftyp before them and an mdat before or after."""
    moov, _ = _boxes(SHAPES[shape]["boxes"], 0, 0)
    brand = b"qt  \0\0\0\0qt  " if shape.startswith("mov") else b"isom\0\0\2\0isomiso2mp41"
    mdat = _box("mdat", bytes(64))
    return _box("ftyp", brand) + (mdat + moov if moov_after_mdat else moov + mdat)


# An EXIF segment's body laid by hand as cameras lay one out: its IFDs, a MakerNote, a thumbnail and slack.

THUMB = b"\xff\xd8\xff\xdb" + bytes(range(40)) + b"\xff\xd9"


def text(value):
    return value.encode("utf-8") + b"\0"


def ucs2(value):
    return value.encode("utf-16-le") + b"\0\0"


def layout_tiff(order, groups, slack, tail):
    """The TIFF bytes of `groups` ((name, entries, bytes after its values), laid in that order), `slack` zero bytes and
    `tail`. An entry is (tag, type, data); data may be a function of (the groups' offsets, its own offset)."""
    from tagpup.files import containers
    pos = {}
    for _pass in range(2):  # the first measures, the second points: no size depends on a pointer
        out = bytearray(b"II*\0" if order == "<" else b"MM\0*") + struct.pack(order + "I", 8)
        for name, entries, extra in groups:
            pos[name] = len(out)
            values_at = len(out) + 2 + 12 * len(entries) + 4
            table, values = struct.pack(order + "H", len(entries)), b""
            for tag, kind, data in entries:
                if callable(data):
                    data = data(pos, values_at + len(values))
                head = struct.pack(order + "HHI", tag, kind, len(data) // containers.TIFF_TYPE_SIZES[kind])
                if len(data) <= 4:
                    table += head + data.ljust(4, b"\0")
                else:
                    table += head + struct.pack(order + "I", values_at + len(values))
                    values += data + bytes(len(data) & 1)
            out += table + struct.pack(order + "I", pos.get("ifd1", 0) if name == "ifd0" else 0) + values
            pos[name + "+"] = len(out)
            out += extra
        out += bytes(slack) + tail
    return bytes(out)


def block(order="<", ifd0=None, exif=None, slack=64, tail=b"", make=b"TestCam", sort=True, thumb=True, note=None):
    """An EXIF segment's body: IFD0, Exif (exif=False: none), GPS, IFD1 and its thumbnail, as a camera lays them out,
    then the slack. `sort=False` puts the owned IFD0 tags after the others, out of tag order."""
    u16, u32 = (lambda v: struct.pack(order + "H", v)), (lambda v: struct.pack(order + "I", v))
    if ifd0 is None:
        ifd0 = {0x010E: (2, text("A day at the lake")), 0x0112: (3, u16(1)), 0x9C9C: (1, ucs2("Kites")),
                0x9C9E: (1, ucs2("Beach;Kites"))}
    if exif is None:
        exif = {0x9003: (2, text("2019:07:14 10:22:31")), 0x9004: (2, text("2019:07:14 10:22:31")),
                0x9290: (2, text("42")), 0x9291: (2, text("042")), 0x9292: (2, text("0420"))}
    zero = [(0x010F, 2, text(make.decode())), (0x0131, 2, text("Darkroom 2.1")),
            (0x8825, 4, lambda p, _at: u32(p.get("gps", 0)))]
    if exif is not False:
        zero.append((0x8769, 4, lambda p, _at: u32(p.get("exif", 0))))
    zero = sorted(zero, key=lambda e: e[0]) + [(tag, kind, data) for tag, (kind, data) in ifd0.items()]
    groups = [("ifd0", sorted(zero, key=lambda e: e[0]) if sort else zero, b"")]
    if exif is not False:
        sub = [(0x829A, 5, u32(1) + u32(250)), (0x9000, 7, b"0232")]
        sub += [(tag, kind, data) for tag, (kind, data) in exif.items()] + ([(0x927C, 7, note)] if note else [])
        groups.append(("exif", sorted(sub, key=lambda e: e[0]), b""))
    groups.append(("gps", [(0x0000, 1, b"\2\3\0\0")], b""))
    if thumb:
        groups.append(("ifd1", [(0x0103, 3, u16(6)), (0x0201, 4, lambda p, _at: u32(p.get("ifd1+", 0))),
                                (0x0202, 4, u32(len(THUMB)))], THUMB))
    return b"Exif\0\0" + layout_tiff(order, groups, slack, tail)


def note_ifd(order, shift=0, footer=False, told=None):
    """A MakerNote with one IFD whose one value lies inside it, counted from the TIFF header as if it had been written
    `shift` bytes before where it lies (Canon's form; `footer`: ending in Canon's record of where it was written, or
    of where it was `told` it was written, `told` bytes before where it lies)."""
    def made(_pos, at):
        base = at - shift
        data = (struct.pack(order + "H", 1) + struct.pack(order + "HHII", 0x0007, 2, 8, base + 18) + bytes(4)
                + b"FW 1.0.0")
        said = base if told is None else at - told
        return data + ((b"II*\0" if order == "<" else b"MM\0*") + struct.pack(order + "I", said) if footer else b"")
    return made


def xmp_of_zeros(data):
    """The JPEG `data`, its XMP packet's bytes all zero, its segment's length as it was: 3 / 0 / 0 / 0 photos (#2349),
    which ExifTool reads as "Invalid XMP" and leaves as they were."""
    header = b"http://ns.adobe.com/xap/1.0/\x00"
    at = data.index(header)
    start, length = at + len(header), int.from_bytes(data[at - 2:at], "big") - 2 - len(header)
    return data[:start] + bytes(length) + data[start + length:]


# A clip's XMP packet as Adobe's tools write one: properties as attributes, padded.

BOM = chr(0xFEFF).encode("utf-8")
ADOBE_BEGIN = b'<?xpacket begin="' + BOM + b'" id="W5M0MpCehiHzreSzNTczkc9d"?>'
#: A clip's packet as Adobe Premiere and Media Encoder write it (40 live; the `premiere_mp4` item): its text properties attributes of the one
#: Description, element children after them, wrapped, with padding.
PREMIERE = ADOBE_BEGIN + b"""
<x:xmpmeta xmlns:x="adobe:ns:meta/" x:xmptk="Adobe XMP Core 5.6-c148 79.164036, 2019/08/13-01:06:57        ">
 <rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">
  <rdf:Description rdf:about=""
    xmlns:xmp="http://ns.adobe.com/xap/1.0/"
    xmlns:xmpDM="http://ns.adobe.com/xmp/1.0/DynamicMedia/"
    xmlns:tiff="http://ns.adobe.com/tiff/1.0/"
    xmlns:xmpMM="http://ns.adobe.com/xap/1.0/mm/"
    xmlns:stEvt="http://ns.adobe.com/xap/1.0/sType/ResourceEvent#"
    xmlns:dc="http://purl.org/dc/elements/1.1/"
   xmp:CreateDate="2018-06-02T14:03:11Z"
   xmp:MetadataDate="2018-06-02T15:00:00-07:00"
   xmpDM:videoFrameRate="29.970030"
   tiff:Orientation="1"
   xmpMM:InstanceID="xmp.iid:7c2d0e4a"
   xmpMM:DocumentID="xmp.did:7c2d0e4a"
   dc:format="H.264">
   <xmpDM:duration
    xmpDM:value="1001"
    xmpDM:scale="1/30000"/>
   <xmpMM:History>
    <rdf:Seq>
     <rdf:li
      stEvt:action="saved"
      stEvt:instanceID="xmp.iid:7c2d0e4a"
      stEvt:softwareAgent="Adobe Media Encoder 2020.0 (Windows)"
      stEvt:changed="/"/>
    </rdf:Seq>
   </xmpMM:History>
  </rdf:Description>
 </rdf:RDF>
</x:xmpmeta>""" + xmp_packet.padding(2400) + b'<?xpacket end="w"?>'


_EVENT = b"""
     <rdf:li
      stEvt:action="%s"
      stEvt:instanceID="xmp.iid:%08x-4b1e-4c2a-9d3f-%012x"
      stEvt:when="2018-06-%02dT14:%02d:%02d-07:00"
      stEvt:softwareAgent="Adobe Premiere Pro CC 2018.1 (Windows)"
      stEvt:changed="/"
      stEvt:parameters="from application/vnd.adobe.premiere-project to video/mp4 (H.264, Match Source - High bitrate, VBR 2 pass)"/>"""
_PANTRY = b"""
     <rdf:li>
      <rdf:Description
       xmpMM:InstanceID="xmp.iid:%08x-0d2e-4f61-8a17-000000000000"
       xmpMM:DocumentID="xmp.did:%08x-0d2e-4f61-8a17-000000000000"
       xmpMM:OriginalDocumentID="xmp.did:%08x-0d2e-4f61-8a17-000000000000"
       xmp:CreateDate="2018-06-02T14:03:11Z"
       xmpDM:videoFrameRate="29.970030"/>
     </rdf:li>"""


def premiere(events=515, pantry=15):
    """A clip's packet as Premiere writes one after many saves, PREMIERE grown as the 1 live packet over 64 KB is
    (counted 2026-11-12: 206,986 bytes, of which 204,918 XML, 16 rdf:Descriptions, 530 rdf:li, 2,068 of padding):
    `events` saves in its xmpMM:History and `pantry` Descriptions in its xmpMM:Pantry, mostly XML. lr is declared, as
    in a packet TagPup saved a keyword into once, so a keyword added and taken off gives its bytes back."""
    history = b"".join(_EVENT % ((b"saved", b"converted")[n % 2], n, n, 1 + n % 28, n % 60, n * 7 % 60)
                       for n in range(events))
    stored = b"".join(_PANTRY % (n, n, n) for n in range(pantry))
    grown = PREMIERE.replace(b"""
     <rdf:li
      stEvt:action="saved"
      stEvt:instanceID="xmp.iid:7c2d0e4a"
      stEvt:softwareAgent="Adobe Media Encoder 2020.0 (Windows)"
      stEvt:changed="/"/>""", history).replace(
        b"   </xmpMM:History>\n", b"   </xmpMM:History>\n   <xmpMM:Pantry>\n    <rdf:Bag>" + stored
        + b"\n    </rdf:Bag>\n   </xmpMM:Pantry>\n").replace(
        b'    xmlns:dc="http://purl.org/dc/elements/1.1/"\n',
        b'    xmlns:dc="http://purl.org/dc/elements/1.1/"\n    xmlns:lr="http://ns.adobe.com/lightroom/1.0/"\n')
    return grown.replace(xmp_packet.padding(2400), xmp_packet.padding(2068))


# The conformance corpus (docs/plans/own-metadata-t1.md, section 1): an item of each layout of the libraries a field's
# read or write turns on, by name (ITEMS; `of`). Kept: a noise picture PIL makes, then ExifTool's or ffmpeg's write, its
# build calling nothing of tagpup's (the values it writes are in its recipe, so its key). Laid: bytes laid by Python
# over a kept item's, per run. Every text fictional, every picture noise; each recipe names its live count (the plan's
# census, section 3, unless marked) or the user action that makes it.

#: Every item's noise picture: its size and seed (about 5 KB of real entropy, what the picture check compares).
NOISE, SEED = (64, 48), 31
#: The items' texts: `&`, `<` and letters outside ASCII, all inside cp1252 (IPTC holds them with no 1:90), but
#: UTF8_CAPTION's.
TAGS = ("Trips/Dune Départ", "People/Ellis Marlowe")
CAPTION = "Kites over the dunes & <pier> — café"
UTF8_CAPTION = "Kites over Łeba — żalno"
TITLE = "The dunes at noon"
TAKEN = "2019:06:01 10:00:00"
CAMERA = {"EXIF:Make": "Fieldcam", "EXIF:Model": "FC-1", "EXIF:DateTimeOriginal": TAKEN, "EXIF:CreateDate": TAKEN,
          "EXIF:Orientation#": 1}
#: A clip's ffmpeg arguments: 64 x 48, 1 s, no stamp of when or by which build it was made.
CLIP = ["-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=size=64x48:rate=10", "-t", "1", "-pix_fmt", "yuv420p",
        "-map_metadata", "-1", "-fflags", "+bitexact", "-flags:v", "+bitexact"]
#: {name: (extension, maker(path, exiftool, ffmpeg))}: every item, in the order they are named below.
ITEMS = {}


def of(name, folder, exiftool, ffmpeg=None):
    """A copy of the item `name` in `folder` (made), named for it: its path."""
    ext, maker = ITEMS[name]
    os.makedirs(folder, exist_ok=True)
    return maker(os.path.join(folder, name + ext), exiftool, ffmpeg)


def _item(ext, name=None):
    def named(maker):
        ITEMS[name or maker.__name__] = (ext, maker)
        return maker
    return named


def _tagged_values():
    """Every owned field of a photo, as the product spells them (its keyword, caption and title fields)."""
    from tagpup.core import fields
    return {**fields.keyword_fields(*fields.expand_tag_fields(list(TAGS))), **fields.caption_fields(CAPTION),
            **fields.title_fields(TITLE), "XMP:DateTimeOriginal": TAKEN, "XMP-xmpMM:DocumentID": "xmp.did:corpus-tagged",
            fields.PRESERVED_NAME: "Dunes 0412.jpg", "XMP:Rating": 3, "EXIF:GPSLatitude": 51.5,
            "EXIF:GPSLatitudeRef": "N", "EXIF:GPSLongitude": 1.25, "EXIF:GPSLongitudeRef": "E"}


def _xmp_only(values):
    return {tag: value for tag, value in values.items() if tag.startswith("XMP")}


def _camera_made(path, exiftool, values, params=()):
    """The kept JPEG of noise given `values`, `params` and an IFD1 thumbnail by ExifTool (the write that makes its EXIF:
    -ExifByteOrder is taken there alone)."""
    def build(target):
        import damaged_photos
        from PIL import Image
        damaged_photos.whole_jpeg(target, seed=SEED, size=NOISE)
        thumb = target + "-thumb.jpg"
        Image.new("RGB", (16, 12), (40, 60, 80)).save(thumb, "JPEG")
        try:
            _written(target, values, exiftool, ["-ThumbnailImage<=" + thumb, *params])
        finally:
            _discard(thumb)
    return made(path, ["camera", SEED, list(NOISE), values, list(params)], build, exiftool, keep=True)


def _over(path, exiftool, values, name, camera_params=()):
    """A kept item: the camera photo (made with `camera_params`) given `values` by ExifTool."""
    def build(target):
        _camera_made(target, exiftool, CAMERA, camera_params)
        _written(target, values, exiftool)
    return made(path, [name, CAMERA, values, list(camera_params)], build, exiftool, keep=True)


def _laid(path, exiftool, base, lay, ffmpeg=None):
    """A laid item: `lay(bytes)` of the item `base`'s bytes, per run."""
    def build(target):
        ITEMS[base][1](target, exiftool, ffmpeg)
        with open(target, "rb") as handle:
            data = handle.read()
        with open(target, "wb") as handle:
            handle.write(lay(data))
    name = os.path.splitext(os.path.basename(path))[0]
    return made(path, ["laid", name, base, identity(ffmpeg) if ffmpeg else None], build, exiftool)


def _jpeg_of(data):
    from tagpup.files import containers
    return containers.read(io.BytesIO(data))


def _one(data, kind):
    return _jpeg_of(data).of_kind(kind)[0]


def _twice(kind):
    """`data` with its first segment of `kind` once more after it."""
    def lay(data):
        held = _one(data, kind)
        return data[:held.end] + data[held.offset:held.end] + data[held.end:]
    return lay


@_item(".jpg")
def camera(path, exiftool, _ffmpeg=None):
    """A camera's photo: EXIF (Make, Model, DateTimeOriginal, Orientation 1, an IFD1 thumbnail), no XMP, no IPTC. User
    action: a camera's photo added, before its bake (no JPEG row without XMP in the four libraries after it)."""
    return _camera_made(path, exiftool, CAMERA)


@_item(".jpg")
def tagged(path, exiftool, _ffmpeg=None):
    """`camera` given every owned field (XMP; IPTC with no 1:90; the XP copies; keywords with a person's path, caption,
    title, dates, DocumentID, PreservedFileName, Rating, GPS). Every JPEG holds XMP (62,161); IPTC with no 1:90
    15,444 / 4 / 0 / 0; Rating 55,695 / 172 / 4 / 817; GPS 1,552 / 1 / 0 / 0."""
    return _over(path, exiftool, _tagged_values(), "tagged")


@_item(".jpg")
def tagged_ii(path, exiftool, _ffmpeg=None):
    """`tagged` with its EXIF in Intel order (II); ExifTool makes Motorola's (MM). User action: a photo of a camera that
    writes Intel order added (no row holds its byte order, and the segment census counts none: counted 2026-11-27)."""
    return _over(path, exiftool, _tagged_values(), "tagged_ii", ["-ExifByteOrder=II"])


@_item(".jpg")
def iptc_alone(path, exiftool, _ffmpeg=None):
    """`camera` given IPTC Keywords and an XMP packet with no dc:subject: 149 / 0 / 0 / 0 (counted 2026-11-27)."""
    return _over(path, exiftool, {"IPTC:Keywords": list(TAGS), "XMP:Title": TITLE}, "iptc_alone")


@_item(".jpg")
def iptc_utf8(path, exiftool, _ffmpeg=None):
    """`tagged` written with a caption outside cp1252, its IPTC in UTF-8 (1:90): 124 / 0 / 0 / 0."""
    from tagpup.core import fields
    values = {**_tagged_values(), **fields.caption_fields(UTF8_CAPTION), "IPTC:CodedCharacterSet": "UTF8"}
    return _over(path, exiftool, values, "iptc_utf8")


@_item(".jpg")
def app13_without_iptc(path, exiftool, _ffmpeg=None):
    """`tagged`, its APP13 holding a 0x03ED resource alone (Photoshop's resolution): 18 / 2 / 3 / 0."""
    def lay(data):
        held = _one(data, "iptc")
        return data[:held.offset] + iptc_segment(resource(0x03ED, bytes(16))) + data[held.end:]
    return _laid(path, exiftool, "tagged", lay)


@_item(".jpg")
def two_app13(path, exiftool, _ffmpeg=None):
    """`tagged`'s APP13 split over two segments mid-resource (second_app13): 0 / 2 / 3 / 0."""
    return _laid(path, exiftool, "tagged", second_app13)


@_item(".jpg")
def two_exif(path, exiftool, _ffmpeg=None):
    """`tagged`, its Exif APP1 once more after it: 73 / 0 / 0 / 0."""
    return _laid(path, exiftool, "tagged", _twice("exif"))


@_item(".jpg")
def two_xmp(path, exiftool, _ffmpeg=None):
    """`tagged`, its XMP APP1 once more after it: 0, the refusal arm's one item (J2, J3a)."""
    return _laid(path, exiftool, "tagged", _twice("xmp"))


def _baked(path, exiftool, name, faces, lay=None):
    """A laid item: `tagged` given a bake of `faces` faces (baked_files.values_of) by the one writer, then `lay(bytes)`."""
    def build(target):
        import baked_files
        from tagpup.files import field_values
        tagged(target, exiftool)
        with field_values.opened() as fields_of:
            fields_of.write(target, baked_files.values_of(baked_files.record(faces=faces)))
        if lay is not None:
            with open(target, "rb") as handle:
                data = handle.read()
            with open(target, "wb") as handle:
                handle.write(lay(data))
    return made(path, ["laid", name], build, exiftool)


@_item(".jpg")
def extended_xmp(path, exiftool, _ffmpeg=None):
    """`tagged` given a bake of 40 faces, ExifTool splitting its packet into an extended one of one part: 398 / 61 / 5 /
    6 (an extension of any parts: 2,489 / 85 / 5 / 7; the J2 census, 2026-11-30)."""
    return _baked(path, exiftool, "extended_xmp", 40)


@_item(".jpg")
def extended_xmp_parts(path, exiftool, _ffmpeg=None):
    """`tagged` given a bake of 100 faces, its extension in three segments. More than one part: 2,091 / 24 / 0 / 1 (the
    J2 census, 2026-11-30: photo_index's of 2 to 46 parts, ridge-track's 23 of 2 and 1 of 3, dance_school's 1 of 2)."""
    return _baked(path, exiftool, "extended_xmp_parts", 100)


def _parts_laid(path, exiftool, lay):
    """A laid item: `extended_xmp_parts` with its extension segments (contiguous, as ExifTool lays them) laid anew by
    `lay(their bytes in order)`."""
    def laid(data):
        parts = _jpeg_of(data).of_kind("xmp-extension")
        return data[:parts[0].offset] + lay([data[each.offset:each.end] for each in parts]) + data[parts[-1].end:]
    return _laid(path, exiftool, "extended_xmp_parts", laid)


@_item(".jpg")
def extension_reordered(path, exiftool, _ffmpeg=None):
    """`extended_xmp_parts`, its extension's parts last first: joined by their offsets, as ExifTool joins them. 0 / 0 /
    0 / 0; user action: a program that lays the parts so."""
    return _parts_laid(path, exiftool, lambda parts: b"".join(reversed(parts)))


@_item(".jpg")
def extension_part_missing(path, exiftool, _ffmpeg=None):
    """`extended_xmp_parts` without its middle part: the refusal arm (xmp_packet.EXTENSION_NOT_WHOLE), 0 / 0 / 0 / 0;
    user action: a program that drops a segment it does not know."""
    return _parts_laid(path, exiftool, lambda parts: parts[0] + b"".join(parts[2:]))


@_item(".jpg")
def extension_part_twice(path, exiftool, _ffmpeg=None):
    """`extended_xmp_parts`, its first part once more after its last: the refusal arm, 0 / 0 / 0 / 0."""
    return _parts_laid(path, exiftool, lambda parts: b"".join(parts) + parts[0])


@_item(".jpg")
def extension_guid_unnamed(path, exiftool, _ffmpeg=None):
    """`extended_xmp`, its main packet's xmpNote:HasExtendedXMP naming another GUID than its extension's: the refusal
    arm, 0 of the 2,585 JPEGs with an extension."""
    def lay(data):
        held = _one(data, "xmp")
        guid = data[_one(data, "xmp-extension").offset + 4 + 35:][:32]
        return data[:held.offset] + data[held.offset:held.end].replace(guid, b"0" * 32) + data[held.end:]
    return _laid(path, exiftool, "extended_xmp", lay)


@_item(".jpg")
def extension_copies_differing(path, exiftool, _ffmpeg=None):
    """`extended_xmp`, its extension given an exif:DateTimeOriginal another second than the main packet's and an
    xmp:Rating another than its, its GUID the new digest: ExifTool reads the extension after every segment, so answers
    the main packet's DateTimeOriginal (read at priority 0: segment_edits._FIRST_COPY_KEPT) and the extension's Rating.
    0 of 2,500 photo_index JPEGs sampled (113 with an extension; counted 2026-11-30); user action: none through the real
    writers (ExifTool's split moves a property whole), a program that writes the extension alone."""
    def lay(data):
        from tagpup.files import containers
        main, part = _one(data, "xmp"), _one(data, "xmp-extension")
        body = data[part.offset + 4 + len(containers.XMP_EXTENSION_HEAD):part.end]
        extended = body[40:].replace(b"</rdf:RDF>", (
            b"<rdf:Description rdf:about='' xmlns:exif='http://ns.adobe.com/exif/1.0/'"
            b" xmlns:xmp='http://ns.adobe.com/xap/1.0/'>"
            b"<exif:DateTimeOriginal>2019-06-01T10:00:07</exif:DateTimeOriginal>"
            b"<xmp:Rating>5</xmp:Rating></rdf:Description></rdf:RDF>"), 1)
        guid = hashlib.md5(extended).hexdigest().upper().encode("ascii")
        laid = segment(0xE1, containers.XMP_EXTENSION_HEAD + guid + struct.pack(">II", len(extended), 0) + extended)
        return (data[:main.offset] + data[main.offset:main.end].replace(body[:32], guid) + data[main.end:part.offset]
                + laid + data[part.end:])
    return _laid(path, exiftool, "extended_xmp", lay)


@_item(".jpg")
def extension_holds_subject(path, exiftool, _ffmpeg=None):
    """`extended_xmp`, its main packet's dc:subject moved into its extension (its GUID the new digest): ExifTool's split
    moves a property of more than 10 KB into the extension whole, so a keyword write of it must write the extension, the
    copy ExifTool's read answers; the library's edit of the main packet alone leaves it to ExifTool's rewrite. User
    action: a photo of many keywords given ExifTool's bake."""
    def lay(data):
        import re
        from tagpup.files import containers
        main, part = _one(data, "xmp"), _one(data, "xmp-extension")
        packet = data[main.offset:main.end]
        subject = re.search(rb"\s*<dc:subject>.*?</dc:subject>", packet, re.S).group(0)
        body = data[part.offset + 4 + len(containers.XMP_EXTENSION_HEAD):part.end]
        extended = body[40:].replace(b"</rdf:RDF>", (
            b"<rdf:Description rdf:about='' xmlns:dc='http://purl.org/dc/elements/1.1/'>" + subject
            + b"</rdf:Description></rdf:RDF>"), 1)
        guid = hashlib.md5(extended).hexdigest().upper().encode("ascii")
        packet = packet[4:].replace(subject, b"").replace(body[:32], guid)
        laid = segment(0xE1, containers.XMP_EXTENSION_HEAD + guid + struct.pack(">II", len(extended), 0) + extended)
        return data[:main.offset] + segment(0xE1, packet) + data[main.end:part.offset] + laid + data[part.end:]
    return _laid(path, exiftool, "extended_xmp", lay)


def _filled_to_the_limit(data):
    """`data` with its XMP packet filled to what its segment holds (xmp_packet.MAIN_MOST): its padding but its last line
    break dropped, as ExifTool lays a packet whose padding would not fit, and blanks laid before its largest
    rdf:Description's end tag (whitespace between elements: every value as it was)."""
    import re
    from tagpup.files import containers, xmp_packet
    held = _one(data, "xmp")
    packet = data[held.offset + 4 + len(containers.XMP_HEAD):held.end]
    root_end = packet.rindex(b"</x:xmpmeta>") + len(b"</x:xmpmeta>")
    packet = packet[:root_end] + b"\n" + packet[packet.rindex(b"<?xpacket end"):]
    blocks = [(found.end() - found.start(), found.end()) for found in re.finditer(
        rb"<rdf:Description\b.*?</rdf:Description>", packet, re.S)]
    at = max(blocks)[1] - len(b"</rdf:Description>")
    packet = packet[:at] + b" " * (xmp_packet.MAIN_MOST - len(packet)) + packet[at:]
    return data[:held.offset] + segment(0xE1, containers.XMP_HEAD + packet) + data[held.end:]


@_item(".jpg")
def xmp_at_its_limit(path, exiftool, _ffmpeg=None):
    """`tagged` given a bake of 18 faces, its packet filled to what its segment holds (_filled_to_the_limit): a keyword
    added splits it into an extension, as ExifTool's write lays one (xmp_packet.split), the bake's description, its
    largest, moved. Of the J3a census, 69 / 37 / 61 operations (a keyword added, the last keyword taken off, a caption
    set) grew a packet past its segment; a packet of 60 KB or more 202 / 40 / 5 / 9 (a bake near the limit). User
    action: a keyword added to a photo whose bake nearly fills its XMP."""
    return _baked(path, exiftool, "xmp_at_its_limit", 18, _filled_to_the_limit)


@_item(".jpg")
def baked(path, exiftool, _ffmpeg=None):
    """`tagged` given a bake of 3 faces, its regions and face vectors in the main packet: 62,158 of 62,161 JPEGs hold a
    bake."""
    return _baked(path, exiftool, "baked", 3)


@_item(".jpg")
def big_xmp(path, exiftool, _ffmpeg=None):
    """`tagged` given a hierarchy of fictional keywords, its packet near 60 KB, no extension: 202 / 40 / 5 / 9."""
    from tagpup.core import fields
    many = ["Places/Region %02d/Harbour %03d" % (n % 12, n) for n in range(BIG_KEYWORDS)]
    values = _xmp_only(fields.keyword_fields(*fields.expand_tag_fields(list(TAGS) + many)))
    return _over(path, exiftool, {**_tagged_values(), **values}, "big_xmp")


#: The keywords that bring big_xmp's packet near 60 KB (under ExifTool's 65,502 of one segment).
BIG_KEYWORDS = 560


@_item(".jpg")
def mpf(path, exiftool, _ffmpeg=None):
    """PIL's MPO of two noise frames given `tagged`'s fields by ExifTool: 2,811 / 14 / 0 / 0."""
    values = {**CAMERA, **_tagged_values()}

    def build(target):
        import random
        from PIL import Image
        frames = [Image.frombytes("RGB", NOISE, random.Random(SEED + n).randbytes(NOISE[0] * NOISE[1] * 3))
                  for n in range(2)]
        frames[0].save(target, "MPO", save_all=True, append_images=frames[1:], quality=90)
        _written(target, values, exiftool)
    return made(path, ["mpf", SEED, list(NOISE), values], build, exiftool, keep=True)


@_item(".jpg")
def trailer(path, exiftool, _ffmpeg=None):
    """`tagged` with 64 bytes after its EOI: 46 / 3 / 0 / 0."""
    return _laid(path, exiftool, "tagged", lambda data: data + bytes(range(64)))


@_item(".jpg")
def maker_note(path, exiftool, _ffmpeg=None):
    """`tagged`, its EXIF a body laid by hand holding a Canon-footed MakerNote moved 64 bytes (note_ifd): moved notes,
    Canon's 10,716, Sony's 5,108 (photo_index). Synthetic: a captured note is J1's or J3a's (T1 brief, Q5)."""
    def lay(data):
        held = _one(data, "exif")
        body = block(">", make=b"Canon", note=note_ifd(">", 64, footer=True))
        return data[:held.offset] + segment(0xE1, body) + data[held.end:]
    return _laid(path, exiftool, "tagged", lay)


@_item(".jpg")
def maker_note_no_orientation(path, exiftool, _ffmpeg=None):
    """`maker_note` whose IFD0 holds no Orientation (nor caption or keywords): a turn moves IFD0's table, the note's
    bytes and pointers left where they were. Of photo_index's 16,988 JPEGs holding no Orientation, 406 hold a
    MakerNote (moved, shift unknown 353; moved by the Canon footer's shift 22; note-relative 18; TIFF-relative 11; 2
    pointing outside it, still refused), counted 2026-11-30."""
    def lay(data):
        held = _one(data, "exif")
        body = block(">", ifd0={}, make=b"Canon", note=note_ifd(">", 64, footer=True))
        return data[:held.offset] + segment(0xE1, body) + data[held.end:]
    return _laid(path, exiftool, "tagged", lay)


@_item(".jpg")
def no_taken(path, exiftool, _ffmpeg=None):
    """`camera` without DateTimeOriginal (nor CreateDate), its Exif IFD holding an exposure time: 60 / 0 / 3 / 0, each an
    Exif IFD (an EXIF segment with none: 0 / 0 / 0 / 0, every JPEG read 2026-12-06)."""
    held = {tag: value for tag, value in CAMERA.items() if tag not in ("EXIF:DateTimeOriginal", "EXIF:CreateDate")}
    held["EXIF:ExposureTime"] = "1/250"
    return _camera_made(path, exiftool, held)


@_item(".jpg")
def no_orientation(path, exiftool, _ffmpeg=None):
    """`camera` without Orientation, given a title in XMP (no caption): its IFD0's values laid after its table, as in
    21,605 JPEGs of the four libraries that hold no Orientation (16,967 / 2,092 / 1,249 / 1,297, counted 2026-11-30), so
    a turn makes an IFD0 entry, and a caption set on a photo holding none makes two (ImageDescription, XPComment: 2)."""
    held = {tag: value for tag, value in CAMERA.items() if tag != "EXIF:Orientation#"}

    def build(target):
        _camera_made(target, exiftool, held)
        _written(target, {"XMP:Title": TITLE}, exiftool)
    return made(path, ["no_orientation", held, TITLE], build, exiftool, keep=True)


@_item(".jpg")
def exif_ifd_padded(path, _exiftool=None, _ffmpeg=None):
    """The captured EXIF whose Exif IFD the Padding Windows writes follows (photo_with_captured_exif)."""
    return made(path, ["laid", "exif_ifd_padded"],
                lambda target: photo_with_captured_exif(target, EXIF_IFD_FOLLOWED["padding_after"]))


@_item(".jpg")
def exif_ifd_date_after(path, _exiftool=None, _ffmpeg=None):
    """The captured EXIF whose Exif IFD its DateTimeOriginal's value follows (photo_with_captured_exif)."""
    return made(path, ["laid", "exif_ifd_date_after"],
                lambda target: photo_with_captured_exif(target, EXIF_IFD_FOLLOWED["date_after"]))


@_item(".jpg")
def exif_opaque_note(path, _exiftool=None, _ffmpeg=None):
    """The captured EXIF of a scan whose MakerNote is no IFD, its Exif IFD holding no CreateDate (photo_with_captured_exif):
    a date moves the table past the block's old end, no byte inside the block taken beside the note."""
    return made(path, ["laid", "exif_opaque_note"],
                lambda target: photo_with_captured_exif(target, EXIF_OPAQUE_NOTE["scanner"]))


@_item(".jpg")
def ifd0_xmp(path, exiftool, _ffmpeg=None):
    """The captured header whose IFD0 holds an XMP packet (photo_with_xmp_in_ifd0): 39 / 0 / 0 / 0 (#3108)."""
    return made(path, ["laid", "ifd0_xmp"], photo_with_xmp_in_ifd0)


@_item(".jpg")
def ifd0_xmp_differing(path, exiftool, _ffmpeg=None):
    """`ifd0_xmp`, its APP1 packet's first keyword another of the same length than the IFD0 packet's: ExifTool answers
    the packet it reads later, the APP1 one after the EXIF segment. Of the 39 photo_index JPEGs holding both packets, 25
    hold a property read otherwise in the two (the J2 census, 2026-11-30: DateTimeOriginal 24, dc:title 2, xmp:Rating
    1). User action: a program that writes the APP1 packet alone."""
    def lay(data):
        held = _one(data, "xmp")
        return data[:held.offset] + data[held.offset:held.end].replace(b"Robin Lark", b"Robin Lake", 1) + data[held.end:]
    return _laid(path, exiftool, "ifd0_xmp", lay)


@_item(".jpg")
def ifd0_xmp_rating_differing(path, exiftool, _ffmpeg=None):
    """`ifd0_xmp`, its APP1 packet given an xmp:Rating another than the IFD0 packet's and the EXIF's, its length as it
    was: ExifTool answers the later packet's, xmp:Rating being read at priority 1 and the EXIF's Rating at 0 (1 / 0 / 0
    / 0 JPEGs, counted 2026-11-30)."""
    def lay(data):
        import re
        held = _one(data, "xmp")
        segment = data[held.offset:held.end]
        about = re.search(rb"rdf:about=('[^']*')", segment).group(1)
        rating = (b"<rdf:Description rdf:about=" + about + b" xmlns:xmp='http://ns.adobe.com/xap/1.0/'>"
                  b"<xmp:Rating>4</xmp:Rating></rdf:Description>\n")
        laid = segment.replace(b"</rdf:RDF>", rating + b"</rdf:RDF>", 1).replace(b" " * len(rating) + b"<?xpacket end",
                                                                               b"<?xpacket end", 1)
        assert len(laid) == len(segment), "the packet's padding takes the description"
        return data[:held.offset] + laid + data[held.end:]
    return _laid(path, exiftool, "ifd0_xmp", lay)


@_item(".jpg")
def ifd0_xmp_padded_after(path, exiftool, _ffmpeg=None):
    """`ifd0_xmp`, its IFD0 packet's padding but one blank moved after the wrapper's end, its length as it was, as 27 /
    0 / 0 / 0 JPEGs hold theirs (counted 2026-11-30): ExifTool reads it."""
    def lay(data):
        import re
        held = _one(data, "exif")
        end = re.compile(rb"(\s+)(<\?xpacket end=['\"]w['\"]\?>)").search(data, held.offset, held.end)
        blanks, closing = end.group(1), end.group(2)
        return data[:end.start()] + blanks[:1] + closing + blanks[1:] + data[end.end():]
    return _laid(path, exiftool, "ifd0_xmp", lay)


@_item(".jpg")
def ifd0_xmp_date_differing(path, exiftool, _ffmpeg=None):
    """`ifd0_xmp`, its APP1 packet's DateTimeOriginal another second than the IFD0 packet's: ExifTool answers the IFD0
    packet's, the first XMP copy, exif:DateTimeOriginal being read at priority 0 (segment_edits._FIRST_COPY_KEPT): 24
    photo_index JPEGs (the J2 census, 2026-11-30)."""
    def lay(data):
        import re
        held = _one(data, "xmp")
        segment = re.sub(rb"(exif:DateTimeOriginal[>=\"']+\d{4}-\d\d-\d\dT\d\d:\d\d:)(\d)(\d)",
                         lambda found: found.group(1) + found.group(2) + (b"7" if found.group(3) != b"7" else b"3"),
                         data[held.offset:held.end], count=1)
        assert segment != data[held.offset:held.end], "the APP1 packet holds a DateTimeOriginal"
        return data[:held.offset] + segment + data[held.end:]
    return _laid(path, exiftool, "ifd0_xmp", lay)


@_item(".jpg")
def nul_xmp(path, exiftool, _ffmpeg=None):
    """`tagged`, its XMP packet all zero bytes (xmp_of_zeros): 3 / 0 / 0 / 0 (#2349)."""
    return _laid(path, exiftool, "tagged", xmp_of_zeros)


@_item(".jpg")
def no_wrapper(path, exiftool, _ffmpeg=None):
    """`tagged`, its packet with no <?xpacket wrapper, starting at its x:xmpmeta as the live ones do (none has a byte
    before it, counted 2026-11-29): 52 / 7 / 0 / 0."""
    import re

    def lay(data):
        held = _one(data, "xmp")
        head = b"http://ns.adobe.com/xap/1.0/\0"
        packet = re.sub(rb"<\?xpacket[^>]*\?>", b"", data[held.offset + 4 + len(head):held.end]).lstrip()
        return data[:held.offset] + segment(0xE1, head + packet) + data[held.end:]
    return _laid(path, exiftool, "tagged", lay)


@_item(".jpg")
def other_appn(path, exiftool, _ffmpeg=None):
    """`tagged` given an APP11, an APP15 and a COM after its XMP: 1,622 / 1,049 / 2,468 (photo_index)."""
    def lay(data):
        at = _one(data, "xmp").end
        others = segment(0xEB, b"JP\0\0corpus") + segment(0xEF, bytes(12)) + segment(0xFE, b"A fictional comment")
        return data[:at] + others + data[at:]
    return _laid(path, exiftool, "tagged", lay)


@_item(".jpg")
def thumb_turn(path, exiftool, _ffmpeg=None):
    """`tagged` given an IFD1 Orientation and an XMP-tiff:Orientation (hazard c): a thumbnail, 52,306 / 2,178 / 1,304 /
    1,280."""
    return _over(path, exiftool, {**_tagged_values(), "IFD1:Orientation#": 1, "XMP-tiff:Orientation#": 1}, "thumb_turn")


# The JPEG reader's layouts (docs/plans/own-metadata-library.md, J1): headers laid by hand before the noise picture, no
# writer's, each a shape of what the reader reads (the camera, the lens, the Rating, the GPS IFD) or of a block it cannot
# follow. Laid per run. The library counts are photo_index / ridge-track / harbour_parkrun / dance_school JPEG rows (2026-11-29).

def _packed(order, kind, *values):
    return struct.pack(order + kind * len(values), *values)


def _rationals(order, *pairs, signed=False):
    return b"".join(struct.pack(order + ("ii" if signed else "II"), n, d) for n, d in pairs)


def laid_tiff(order, ifd0=(), exif=(), gps=(), ifd1=(), interop=()):
    """The TIFF bytes (layout_tiff) of IFD0's `ifd0` entries (tag, type, data), and an Exif IFD of `exif`, a GPS IFD of
    `gps` and an IFD1 of `ifd1` where given, each pointed at from IFD0 as a camera does, and an Interoperability IFD
    of `interop`, pointed at from the Exif IFD."""
    zero = list(ifd0)
    if interop:
        exif = list(exif) + [(0xA005, 4, lambda p, _at: _packed(order, "I", p.get("interop", 0)))]
    for name, tag, entries in (("exif", 0x8769, exif), ("gps", 0x8825, gps)):
        if entries:
            zero.append((tag, 4, lambda p, _at, name=name: _packed(order, "I", p.get(name, 0))))
    groups = [("ifd0", sorted(zero, key=lambda e: e[0]), b"")]
    groups += [(name, sorted(entries, key=lambda e: e[0]), b"")
               for name, entries in (("exif", exif), ("interop", interop), ("gps", gps), ("ifd1", ifd1)) if entries]
    return layout_tiff(order, groups, 16, b"")


def raw_tiff(order, entries, next_at=0):
    """The TIFF bytes of IFD0 alone, at 8, holding `entries` as given -- (tag, type, count, its four bytes: the value or
    where it lies) -- and its next IFD at `next_at`: a table that may point anywhere, as a damaged block's does."""
    table = b"".join(_packed(order, "H", tag, kind) + _packed(order, "I", count) + four
                     for tag, kind, count, four in entries)
    return ((b"II*\0" if order == "<" else b"MM\0*") + _packed(order, "I", 8) + _packed(order, "H", len(entries)) + table
            + _packed(order, "I", next_at))


def packet(attributes="", body=""):
    """An XMP packet of one rdf:Description holding `attributes` and `body`, the namespaces J1 reads declared."""
    return ('<?xpacket begin="" id="W5M0MpCehiHzreSzNTczkc9d"?><x:xmpmeta xmlns:x="adobe:ns:meta/">'
            '<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#"><rdf:Description rdf:about=""'
            ' xmlns:tiff="http://ns.adobe.com/tiff/1.0/" xmlns:xmp="http://ns.adobe.com/xap/1.0/"'
            ' xmlns:aux="http://ns.adobe.com/exif/1.0/aux/" xmlns:exifEX="http://cipa.jp/exif/1.0/" %s>%s'
            '</rdf:Description></rdf:RDF></x:xmpmeta>\n<?xpacket end="w"?>' % (attributes, body)).encode("utf-8")


def _exif_of(tiff):
    return segment(0xE1, b"Exif\0\0" + tiff)


def _xmp_of(data):
    return segment(0xE1, b"http://ns.adobe.com/xap/1.0/\0" + data)


def _before_picture(path, name, *segments):
    """A laid item: `segments` after the SOI of the noise picture PIL makes (damaged_photos.whole_jpeg)."""
    def build(target):
        import damaged_photos
        data = damaged_photos.whole_jpeg(target, seed=SEED, size=NOISE)
        with open(target, "wb") as handle:
            handle.write(data[:2] + b"".join(segments) + data[2:])
    return made(path, ["laid", name], build)


@_item(".jpg")
def exif_lens_rating(path, exiftool=None, _ffmpeg=None):
    """EXIF in Intel order: IFD0's Make and Model ending in blanks (ExifTool's read takes them off) and a Rating, the
    Exif IFD's LensMake and LensModel ending in blanks (kept). EXIF:LensModel 740 / 1,412 / 2 / 1,280, EXIF:Rating
    55,490 / 51 / 3 / 582."""
    o = "<"
    tiff = laid_tiff(o, ifd0=[(0x010F, 2, b"Fieldcam   \0\0"), (0x0110, 2, b"FC-1 \0"), (0x4746, 3, _packed(o, "H", 4))],
                     exif=[(0xA433, 2, b"Lensco  \0"), (0xA434, 2, b"LC 50mm F1.8  \0")])
    return _before_picture(path, "exif_lens_rating", _exif_of(tiff))


@_item(".jpg")
def xmp_camera_lens(path, exiftool=None, _ffmpeg=None):
    """XMP alone: tiff:Make and Model, exifEX:LensMake and LensModel, xmp:Rating, as attributes and as elements, and an
    aux:Lens (no field's). XMP:Make 228 / 0 / 0 / 0, XMP:LensModel 319 / 1,296 / 1 / 1,188, XMP:Rating 55,468 / 172 /
    4 / 817."""
    held = packet('tiff:Make="Fieldcam" xmp:Rating="3" exifEX:LensMake="Lensco" aux:Lens="LC 50mm"',
                  "<tiff:Model>FC-1 </tiff:Model><exifEX:LensModel>LC 50mm F1.8</exifEX:LensModel>")
    return _before_picture(path, "xmp_camera_lens", _xmp_of(held))


@_item(".jpg")
def xmp_lowercase_names(path, exiftool=None, _ffmpeg=None):
    """XMP whose element names are spelled in lower case (`tiff:make`, `tiff:model`, `xmp:rating`), as one camera's
    firmware writes them: ExifTool finds the tag by its name in any case. 1 of 500 photo_index JPEGs drawn with seed
    20261129 (J1's measure), counted 2026-11-29."""
    held = packet("", "<tiff:make>Fieldcam</tiff:make><tiff:model>FC-1</tiff:model><xmp:rating>3</xmp:rating>")
    return _before_picture(path, "xmp_lowercase_names", _xmp_of(held))


@_item(".jpg")
def gps_south_west(path, exiftool=None, _ffmpeg=None):
    """EXIF in Motorola order, its GPS IFD south and west, in thirds (ExifTool rounds each rational to 10 digits before
    it sums them), the longitude SRATIONALs. West: 1,160 / 1 / 0 / 0; SRATIONAL positions 2 / 0 / 0 / 0."""
    o = ">"
    gps = [(0x0000, 1, b"\2\3\0\0"), (0x0001, 2, b"S\0"), (0x0002, 5, _rationals(o, (1, 3), (1, 3), (1, 3))),
           (0x0003, 2, b"W\0"), (0x0004, 10, _rationals(o, (2, 3), (2, 7), (1, 9)))]
    return _before_picture(path, "gps_south_west", _exif_of(laid_tiff(o, ifd0=[(0x010F, 2, b"Fieldcam\0")], gps=gps)))


@_item(".jpg")
def gps_zero_denominators(path, exiftool=None, _ffmpeg=None):
    """A GPS IFD whose minutes and seconds have zero denominators: ExifTool answers "" north, 0 west. A position
    answered "": 20 / 0 / 0 / 0."""
    o = "<"
    gps = [(0x0000, 1, b"\2\3\0\0"), (0x0001, 2, b"N\0"), (0x0002, 5, _rationals(o, (51, 1), (30, 0), (0, 0))),
           (0x0003, 2, b"W\0"), (0x0004, 5, _rationals(o, (1, 1), (0, 0), (0, 0)))]
    return _before_picture(path, "gps_zero_denominators", _exif_of(laid_tiff(o, gps=gps)))


@_item(".jpg")
def gps_negative_parts(path, exiftool=None, _ffmpeg=None):
    """A GPS IFD of SRATIONALs whose parts are negative, the latitude north, the longitude west: ExifTool takes the sum's
    absolute value and its reference alone signs it, 51.5 and -1.25. SRATIONAL positions 2 / 0 / 0 / 0, a negative
    part in none (counted 2026-11-29); user action: a program that writes the sign into the parts."""
    o = "<"
    gps = [(0x0000, 1, b"\2\3\0\0"), (0x0001, 2, b"N\0"),
           (0x0002, 10, _rationals(o, (-51, 1), (-30, 1), (0, 1), signed=True)),
           (0x0003, 2, b"W\0"), (0x0004, 10, _rationals(o, (-1, 1), (-15, 1), (0, 1), signed=True))]
    return _before_picture(path, "gps_negative_parts", _exif_of(laid_tiff(o, gps=gps)))


@_item(".jpg")
def make_in_ifd1(path, exiftool=None, _ffmpeg=None):
    """IFD0 with no Make or Model, IFD1 (a thumbnail's) holding both: ExifTool answers IFD1's. A Make in IFD1: 119 / 0 /
    0 / 0 (census of the headers)."""
    o = "<"
    tiff = laid_tiff(o, ifd0=[(0x0112, 3, _packed(o, "H", 1))], ifd1=[(0x010F, 2, b"Othercam\0"), (0x0110, 2, b"OC-2\0")])
    return _before_picture(path, "make_in_ifd1", _exif_of(tiff))


@_item(".jpg")
def make_in_ifd0_and_exif(path, exiftool=None, _ffmpeg=None):
    """A Make in IFD0 and another in the Exif IFD: ExifTool answers the Exif IFD's (its walk reads it later), a choice
    the own reader makes for no pair of IFDs the libraries do not hold: refused. 0 / 0 / 0 / 0 (census of every header,
    2026-11-29); user action: none of TagPup's writers, a program that copies IFD0's tags into the Exif IFD."""
    o = "<"
    tiff = laid_tiff(o, ifd0=[(0x010F, 2, b"Fieldcam\0")], exif=[(0x010F, 2, b"Othercam\0")])
    return _before_picture(path, "make_in_ifd0_and_exif", _exif_of(tiff))


@_item(".jpg")
def dates_in_exif_and_interop(path, exiftool=None, _ffmpeg=None):
    """DateTimeOriginal and CreateDate in the Exif IFD and again in its Interoperability IFD, the copies differing:
    ExifTool answers the Interoperability IFD's (its walk reads it later, at equal priority). 1 / 0 / 0 / 0 (census of
    every header, 2026-11-29; that photo's two copies are equal)."""
    o = "<"
    tiff = laid_tiff(o, ifd0=[(0x010F, 2, b"Fieldcam\0")],
                     exif=[(0x9003, 2, TAKEN.encode() + b"\0"), (0x9004, 2, TAKEN.encode() + b"\0")],
                     interop=[(0x9003, 2, b"2020:07:02 11:00:00\0"), (0x9004, 2, b"2020:07:02 11:00:01\0")])
    return _before_picture(path, "dates_in_exif_and_interop", _exif_of(tiff))


@_item(".jpg")
def exif_and_xmp_disagree(path, exiftool=None, _ffmpeg=None):
    """EXIF's Make and Rating one value, XMP's another: each answered under its own group. 0 / 0 / 0 / 0; user action: a
    Rating or a camera set by a program that writes XMP alone."""
    o = "<"
    tiff = laid_tiff(o, ifd0=[(0x010F, 2, b"Fieldcam\0"), (0x4746, 3, _packed(o, "H", 2))])
    return _before_picture(path, "exif_and_xmp_disagree", _exif_of(tiff),
                           _xmp_of(packet('tiff:Make="Othercam" xmp:Rating="4"')))


@_item(".jpg")
def xmp_dates_spaced(path, exiftool=None, _ffmpeg=None):
    """XMP's two dates in shapes ExifTool's ConvertXMPDate makes EXIF's of and no TagPup write has: a blank before the
    zone, and a line break after the seconds (Perl's `$` matches before it). 0 / 0 / 0 / 0 (counted 2026-11-29); user
    action: a packet written by another program."""
    held = packet("", '<xmp:CreateDate>2019-06-15T10:30:00 +01:00</xmp:CreateDate><exif:DateTimeOriginal'
                  ' xmlns:exif="http://ns.adobe.com/exif/1.0/">2019-06-15T10:30:00Z\n</exif:DateTimeOriginal>')
    return _before_picture(path, "xmp_dates_spaced", _xmp_of(held))


@_item(".jpg")
def xmp_text_returns(path, exiftool=None, _ffmpeg=None):
    """XMP texts holding carriage returns as bytes: a caption ending its lines in CR LF, as ExifTool's rewrite of a
    caption holding one writes it, and keywords holding a lone CR and a CR written &#13;. ExifTool keeps each CR; XML's
    end-of-line rule reads the bytes as LF. 0 / 0 / 0 / 0 XMP values (3 / 0 / 0 / 0 IPTC captions hold CR LF; stored
    rows, counted 2026-11-30); user action: a caption holding CR LF saved through ExifTool's rewrite
    (tests/test_exiftool_encoding.py), or written by another program."""
    held = packet('xmlns:dc="http://purl.org/dc/elements/1.1/"',
                  "<dc:description><rdf:Alt><rdf:li xml:lang='x-default'>Kites\r\nover the dunes \r\n#2 of 3</rdf:li>"
                  "</rdf:Alt></dc:description><dc:subject><rdf:Bag><rdf:li>Dune\rD\u00e9part</rdf:li>"
                  "<rdf:li>Pier&#13;\nEnd</rdf:li></rdf:Bag></dc:subject>")
    return _before_picture(path, "xmp_text_returns", _xmp_of(held))


#: The descriptions of rdf_root's packet, as a phone and then TagPup's writes left them: one namespace each.
_RDF_ROOT_DESCRIPTIONS = (
    ("xmlns:GCamera='http://ns.google.com/photos/1.0/camera/'", "<GCamera:GFileMetadata/>"),
    ("xmlns:GContainer='http://ns.google.com/photos/1.0/container/'\n"
     "  xmlns:Item='http://ns.google.com/photos/1.0/container/item/'",
     "<GContainer:Directory>\n   <rdf:Bag>\n" + "".join(
         "    <rdf:li rdf:parseType='Resource'>\n     <Item:Length>%d</Item:Length>\n     <Item:Mime>image/jpeg</Item:Mime>"
         "\n     <Item:Padding>0</Item:Padding>\n     <Item:Semantic>%s</Item:Semantic>\n    </rdf:li>\n" % each
         for each in ((0, "Primary"), (1024, "GainMap"))) + "   </rdf:Bag>\n  </GContainer:Directory>"),
    ("xmlns:dc='http://purl.org/dc/elements/1.1/'",
     "<dc:subject>\n   <rdf:Bag>\n    <rdf:li>Dune Départ</rdf:li>\n    <rdf:li>Ellis Marlowe</rdf:li>\n   </rdf:Bag>\n"
     "  </dc:subject>"),
    ("xmlns:hdrgm='http://ns.adobe.com/hdr-gain-map/1.0/'", "<hdrgm:Version>1.0</hdrgm:Version>"),
    ("xmlns:lr='http://ns.adobe.com/lightroom/1.0/'",
     "<lr:hierarchicalSubject>\n   <rdf:Bag>\n" + "".join("    <rdf:li>%s</rdf:li>\n" % tag for tag in TAGS)
     + "   </rdf:Bag>\n  </lr:hierarchicalSubject>"),
    ("xmlns:tagpup='http://ns.tagpup.app/bake/1.0/'",
     "<tagpup:FaceModel>corpus</tagpup:FaceModel>\n  <tagpup:FacesFound>0</tagpup:FacesFound>"),
    ("xmlns:xmpMM='http://ns.adobe.com/xap/1.0/mm/'", "<xmpMM:DocumentID>xmp.did:corpus-rdf-root</xmpMM:DocumentID>"),
)


@_item(".jpg")
def rdf_root(path, exiftool=None, _ffmpeg=None):
    """An XMP packet whose root is rdf:RDF, no x:xmpmeta, inside a whole <?xpacket?> wrapper, laid as one live packet is
    (its names and whitespace, every value fictional): a phone's container descriptions, then the keywords, the bake
    and the DocumentID TagPup's writes added, each property in an rdf:Description of its own, ExifTool's padding.
    ExifTool reads it. 225 / 0 / 0 / 0 (census of every header, 2026-11-29: each wrapped, none holding x:xmpmeta)."""
    from tagpup.files import xmp_packet
    descriptions = "".join("\n <rdf:Description rdf:about=''\n  %s>\n  %s\n </rdf:Description>\n" % each
                           for each in _RDF_ROOT_DESCRIPTIONS)
    held = (("<?xpacket begin='" + chr(0xFEFF) + "' id='W5M0MpCehiHzreSzNTczkc9d'?>\n<rdf:RDF xmlns:rdf="
             "'http://www.w3.org/1999/02/22-rdf-syntax-ns#'>\n" + descriptions + "</rdf:RDF>").encode("utf-8")
            + xmp_packet.padding(xmp_packet.RESERVE) + b"<?xpacket end='w'?>")
    return _before_picture(path, "rdf_root", _xmp_of(held))


@_item(".jpg")
def no_exif(path, exiftool=None, _ffmpeg=None):
    """PIL's JPEG (its JFIF APP0), then an XMP packet holding a keyword and an sRGB ICC profile (APP2), no EXIF segment:
    laid as the photos another program saved with no EXIF are (APP0, APP1 XMP, APP2 ICC). 0 / 0 / 3 / 0 (the JPEG headers
    of ridge-track, harbour_parkrun and dance_school counted 2026-12-01, photo_index's by J3a's census; the 3 all laid so). A
    turn, a Date Taken or a keyword copy outside XMP gives it an EXIF segment, laid
    after its APP0 as ExifTool lays one (exif_block.blank), and a Date Taken the Exif IFD that holds it."""
    def build(target):
        import damaged_photos
        from PIL import ImageCms
        data = damaged_photos.whole_jpeg(target, seed=SEED, size=NOISE)
        icc = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
        # Its header's date (bytes 24-36) fixed, and its profile ID (84-100) zeros, "not computed": littleCMS stamps the
        # time the profile is made, and a recipe is its bytes.
        icc = icc[:24] + struct.pack(">6H", 2026, 1, 1, 0, 0, 0) + icc[36:84] + bytes(16) + icc[100:]
        held = packet('xmlns:dc="http://purl.org/dc/elements/1.1/"',
                      "<dc:subject><rdf:Bag><rdf:li>Trips/Dune</rdf:li></rdf:Bag></dc:subject>")
        at = 4 + int.from_bytes(data[4:6], "big")       # after the APP0 PIL writes first
        with open(target, "wb") as handle:
            handle.write(data[:at] + _xmp_of(held) + segment(0xE2, b"ICC_PROFILE\0\1\1" + icc) + data[at:])
    return made(path, ["laid", "no_exif"], build)


#: The x:xmpmeta and rdf:RDF start tags ExifTool lays, and their end tags.
_XMP_OPEN = ("<x:xmpmeta xmlns:x='adobe:ns:meta/' x:xmptk='Image::ExifTool 12.76'>\n"
             "<rdf:RDF xmlns:rdf='http://www.w3.org/1999/02/22-rdf-syntax-ns#'>\n")
_XMP_CLOSE = "</rdf:RDF>\n</x:xmpmeta>\n"


def _descriptions(*each):
    return "".join("\n <rdf:Description rdf:about=''\n  %s>\n  %s\n </rdf:Description>\n" % one for one in each)


@_item(".jpg")
def no_wrapper_extended(path, exiftool=None, _ffmpeg=None):
    """A phone's motion photo baked by ExifTool's write: its main XMP packet with no <?xpacket?> wrapper and no padding
    (as the phone wrote it, which ExifTool's write keeps: XMP_NO_XPACKET), naming an extension in two segments that
    holds the phone's HDR+ maker note alone, laid as one live photo's headers are (an EXIF segment first, the
    descriptions' namespaces and order, the extension's size; every value fictional). 46 / 7 / 0 / 0 (every JPEG header, counted 2026-12-01): the
    library joins it into the main packet for a write that outgrows the segment beside it, and lays the split with no
    wrapper again."""
    import base64
    import random
    from tagpup.files import containers, xmp_packet
    note = random.Random(SEED).randbytes(57000)
    extended = (_XMP_OPEN + _descriptions(("xmlns:GCamera='http://ns.google.com/photos/1.0/camera/'",
                                           "<GCamera:HdrPlusMakernote>%s</GCamera:HdrPlusMakernote>"
                                           % base64.b64encode(note).decode("ascii"))) + _XMP_CLOSE).encode("utf-8")
    guid = hashlib.md5(extended).hexdigest().upper()
    main = (_XMP_OPEN + _descriptions(
        ("xmlns:xmpNote='http://ns.adobe.com/xmp/note/'", "<xmpNote:HasExtendedXMP>%s</xmpNote:HasExtendedXMP>" % guid),
        _RDF_ROOT_DESCRIPTIONS[3], _RDF_ROOT_DESCRIPTIONS[6], _RDF_ROOT_DESCRIPTIONS[1], _RDF_ROOT_DESCRIPTIONS[5])
        + _XMP_CLOSE).encode("utf-8")
    parts = [segment(0xE1, containers.XMP_EXTENSION_HEAD + part) for part in xmp_packet.parts(extended)]
    exif = _exif_of(laid_tiff("<", ifd0=[(0x010F, 2, b"Pixfone\0"), (0x0110, 2, b"PF 7\0")]))
    return _before_picture(path, "no_wrapper_extended", exif, _xmp_of(main), *parts)


#: The main XMP packet of a Pixel's motion photo that came through Google Photos, as one live file lays it (captured
#: 2026-12-19 from photo_index, its values a camera's, none a person's): no <?xpacket?> wrapper, the descriptions'
#: namespaces and attributes in its order, its extension's GUID in lowercase where %s stands.
_GOOGLE_MAIN = """<x:xmpmeta xmlns:x="adobe:ns:meta/" x:xmptk="Adobe XMP Core 7.0-c000">
<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#" xmlns:xmp="http://ns.adobe.com/xap/1.0/" \
xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:exif="http://ns.adobe.com/exif/1.0/" \
xmlns:xml="http://www.w3.org/XML/1998/namespace" xmlns:Container="http://ns.google.com/photos/1.0/container/" \
xmlns:GCamera="http://ns.google.com/photos/1.0/camera/" xmlns:Item="http://ns.google.com/photos/1.0/container/item/" \
xmlns:hdrgm="http://ns.adobe.com/hdr-gain-map/1.0/" xmlns:xmpNote="http://ns.adobe.com/xmp/note/">
  <rdf:Description rdf:about="" GCamera:GFileMetadata="SgQIAxAB" GCamera:MotionPhoto="1" \
GCamera:MotionPhotoPresentationTimestampUs="300074" GCamera:MotionPhotoVersion="1" hdrgm:Version="1.0" \
xmpNote:HasExtendedXMP="%s">
    <Container:Directory>
      <rdf:Bag>
        <rdf:li>
          <rdf:Description>
            <Item:Length>0</Item:Length>
            <Item:Mime>image/jpeg</Item:Mime>
            <Item:Padding>0</Item:Padding>
            <Item:Semantic>Primary</Item:Semantic>
          </rdf:Description>
        </rdf:li>
        <rdf:li>
          <rdf:Description>
            <Item:Length>155873</Item:Length>
            <Item:Mime>image/jpeg</Item:Mime>
            <Item:Padding>0</Item:Padding>
            <Item:Semantic>GainMap</Item:Semantic>
          </rdf:Description>
        </rdf:li>
      </rdf:Bag>
    </Container:Directory>
  </rdf:Description>
</rdf:RDF>
</x:xmpmeta>
"""
#: Its extended packet: a root of rdf:RDF, no x:xmpmeta and no wrapper, holding the HDR+ maker note alone (%s).
_GOOGLE_EXTENDED = """<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#" xmlns:xmp="http://ns.adobe.com/xap/1.0/" \
xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:exif="http://ns.adobe.com/exif/1.0/" \
xmlns:xml="http://www.w3.org/XML/1998/namespace" xmlns:GCamera="http://ns.google.com/photos/1.0/camera/">
  <rdf:Description rdf:about="" GCamera:HdrPlusMakernote="%s"/>
</rdf:RDF>
"""
#: The bytes of the extended packet each of Google's extension segments holds: 65,400, where ExifTool cuts at 65,458
#: (xmp_packet.PART_MOST).
GOOGLE_PART = 65400


def _google_photos_laid(path, name, lay=lambda parts: parts, extended_of=lambda extended: extended,
                        named_of=lambda guid: guid):
    """A laid item: a Pixel's motion photo that came through Google Photos, as 31 photo_index rows lay their headers
    (captured 2026-12-19 from one of them: segments and XMP text, its picture and maker note made here): a JFIF APP0, an
    EXIF segment, an APP13 holding an empty IPTC resource and its digest, the main XMP packet (_GOOGLE_MAIN) and its
    extension in two segments of GOOGLE_PART and the rest, each naming the extension's MD5 in lowercase hex, as the main
    packet does. Left out: the APP11 (JUMBF), APP2 (ICC, gain map, MPF) segments and the gain map after the picture,
    which no read of a field turns on. `lay(the extension's segments)` lays them in the file; `extended_of(extended)`
    the bytes they hold, after their GUID is the digest of the extended packet as made; `named_of(guid)` the GUID the
    main packet's HasExtendedXMP names."""
    import base64
    import random
    from tagpup.files import containers
    note = base64.b64encode(random.Random(SEED).randbytes(87207)).decode("ascii")
    extended = (_GOOGLE_EXTENDED % note).encode("utf-8")
    guid = hashlib.md5(extended).hexdigest()
    held = extended_of(extended)
    parts = [segment(0xE1, containers.XMP_EXTENSION_HEAD + guid.encode("ascii") + struct.pack(">II", len(held), at)
                     + held[at:at + GOOGLE_PART]) for at in range(0, len(held), GOOGLE_PART)]
    exif = _exif_of(laid_tiff("<", ifd0=[(0x010F, 2, b"Pixfone\0"), (0x0110, 2, b"PF 8 Pro\0")],
                              exif=[(0x9003, 2, b"2024:07:14 15:42:08\0")]))
    iptc = iptc_segment(resource(0x0404, b""), resource(0x0425, bytes(range(16))))
    main = _xmp_of((_GOOGLE_MAIN % named_of(guid)).encode("utf-8"))

    def build(target):
        import damaged_photos
        data = damaged_photos.whole_jpeg(target, seed=SEED, size=NOISE)
        app0 = data[2:4 + struct.unpack(">H", data[4:6])[0]]
        assert app0[:2] == b"\xff\xe0", "PIL's JPEG starts with its JFIF APP0"
        with open(target, "wb") as handle:
            handle.write(data[:2] + app0 + exif + iptc + main + b"".join(lay(parts)) + data[2 + len(app0):])
    return made(path, ["laid", name], build)


@_item(".jpg")
def google_photos_extended(path, exiftool=None, _ffmpeg=None):
    """A Pixel's motion photo that came through Google Photos (_google_photos_laid): its extension's GUID in lowercase,
    in two segments of Google's size, its extended packet a root of rdf:RDF with no wrapper. ExifTool reads it, and so
    does the library since #5314 (refused before, EXTENSION_NOT_WHOLE: 31 / 0 / 0 / 0 rows read empty, 2026-12-19);
    a write keeps both parts byte for byte."""
    return _google_photos_laid(path, "google_photos_extended")


@_item(".jpg")
def google_photos_reordered(path, exiftool=None, _ffmpeg=None):
    """`google_photos_extended`, its extension's parts last first: joined by their offsets, in either case. 0 / 0 / 0 /
    0; user action: a program that lays the parts so."""
    return _google_photos_laid(path, "google_photos_reordered", lay=lambda parts: list(reversed(parts)))


@_item(".jpg")
def google_photos_digest_differs(path, exiftool=None, _ffmpeg=None):
    """`google_photos_extended`, one byte of its maker note changed after the GUID was taken: a digest that differs in
    either case, the refusal arm (xmp_packet.EXTENSION_NOT_WHOLE). 0 / 0 / 0 / 0; user action: a program that edits the
    extension and leaves its GUID."""
    def changed(extended):
        at = extended.index(b'HdrPlusMakernote="') + 40
        return extended[:at] + (b"B" if extended[at:at + 1] != b"B" else b"C") + extended[at + 1:]
    return _google_photos_laid(path, "google_photos_digest_differs", extended_of=changed)


@_item(".jpg")
def google_photos_guid_case_differs(path, exiftool=None, _ffmpeg=None):
    """`google_photos_extended`, its main packet naming the extension's GUID in uppercase where its segments hold it in
    lowercase: a part's GUID is compared with HasExtendedXMP exactly, as ExifTool compares them, and the case folded only
    where the digest is compared, so its parts are another GUID's, the refusal arm (xmp_packet.EXTENSION_NOT_WHOLE).
    0 / 0 / 0 / 0 (the 31 live files hold one GUID in one case in both places, 2026-12-19); user action: a program that
    rewrites the main packet and spells the GUID anew."""
    return _google_photos_laid(path, "google_photos_guid_case_differs", named_of=str.upper)


@_item(".jpg")
def end_without_begin(path, exiftool=None, _ffmpeg=None):
    """A main XMP packet with half a wrapper, laid as one live photo's is (captured 2026-12-19 from kr_band: its layout,
    every value fictional): x:xmpmeta from its first byte, no <?xpacket begin?>, then a line break and 12,288 blanks of
    padding and <?xpacket end='w'?>, naming an extension in uppercase, in two segments, that holds no field the library
    reads. ExifTool reads it, and so does the library (refused before: "The packet's <?xpacket?> wrapper is not whole",
    the row read empty and owed a fingerprint no bake could write, 0 / 0 / 0 / 0 / 1 (kr_band) / 0, 2026-12-19); an edit
    pays from its padding and keeps the half wrapper."""
    from tagpup.files import containers, xmp_packet
    extended = (_XMP_OPEN + _descriptions(("xmlns:GCamera='http://ns.google.com/photos/1.0/camera/'",
                                           "<GCamera:HdrPlusMakernote>%s</GCamera:HdrPlusMakernote>"
                                           % ("A" * 67000))) + _XMP_CLOSE).encode("utf-8")
    guid = hashlib.md5(extended).hexdigest().upper()
    main = (_XMP_OPEN + _descriptions(
        ("xmlns:xmpNote='http://ns.adobe.com/xmp/note/'", "<xmpNote:HasExtendedXMP>%s</xmpNote:HasExtendedXMP>" % guid),
        ("xmlns:dc='http://purl.org/dc/elements/1.1/'", "<dc:subject><rdf:Bag><rdf:li>Trips/Dune</rdf:li></rdf:Bag>"
                                                       "</dc:subject>"))
        + _XMP_CLOSE.rstrip("\n")).encode("utf-8") + b"\r\n" + b" " * 12288 + b"<?xpacket end='w'?>"
    parts = [segment(0xE1, containers.XMP_EXTENSION_HEAD + part) for part in xmp_packet.parts(extended)]
    exif = _exif_of(laid_tiff("<", ifd0=[(0x010F, 2, b"Pixfone\0"), (0x0110, 2, b"PF 3\0")]))
    return _before_picture(path, "end_without_begin", exif, _xmp_of(main), *parts)


#: An entry the damaged blocks share: IFD0's Make, held in its entry.
_INLINE_MAKE = (0x010F, 2, 4, b"FC1\0")


@_item(".jpg")
def exif_value_outside(path, exiftool=None, _ffmpeg=None):
    """IFD0's Model pointing past the end of its block: a block the walk cannot follow, refused (exif_block.UNFOLLOWED),
    0 / 0 / 0 / 0 (the J2 census, 2026-11-30)."""
    return _before_picture(path, "exif_value_outside",
                           _exif_of(raw_tiff("<", [_INLINE_MAKE, (0x0110, 2, 9, _packed("<", "I", 0x1000))])))


@_item(".jpg")
def exif_count_overflow(path, exiftool=None, _ffmpeg=None):
    """IFD0's Artist of 0x40000001 LONGs, whose length is 4 in 32 bits and far past the block: a block the walk cannot
    follow, refused, 0 / 0 / 0 / 0."""
    return _before_picture(path, "exif_count_overflow",
                           _exif_of(raw_tiff("<", [_INLINE_MAKE, (0x013B, 4, 0x40000001, _packed("<", "I", 8))])))


@_item(".jpg")
def exif_cut_mid_ifd(path, exiftool=None, _ffmpeg=None):
    """An EXIF segment that stops inside IFD0's table, its third entry cut: a block the walk cannot follow, refused, 0 /
    0 / 0 / 0."""
    entries = [_INLINE_MAKE, (0x0110, 2, 2, b"M\0\0\0"), (0x0112, 3, 1, _packed("<", "H", 1, 0)),
               (0x4746, 3, 1, _packed("<", "H", 3, 0))]
    return _before_picture(path, "exif_cut_mid_ifd", _exif_of(raw_tiff("<", entries)[:8 + 2 + 12 * 2 + 6]))


@_item(".jpg")
def exif_next_cut(path, exiftool=None, _ffmpeg=None):
    """An EXIF segment whose IFD0 (Make, Orientation 6) stops before its next-IFD offset: refused, 0 / 0 / 0 / 0 (the J2
    census, 2026-11-30). ExifTool 13.59 reads its Make, which the walk read nothing of before; a refusal, not less."""
    return _before_picture(path, "exif_next_cut", _exif_of(
        raw_tiff("<", [_INLINE_MAKE, (0x0112, 3, 1, _packed("<", "H", 6, 0))])[:-4]))


@_item(".jpg")
def exif_thumbnail_outside(path, exiftool=None, _ffmpeg=None):
    """IFD0 (Make, Orientation 6) and an IFD1 whose thumbnail runs past the end of its block: the walk marks it and reads
    the rest, as ExifTool does, 7 / 0 / 0 / 0 (the J2 census, 2026-11-30)."""
    ifd0 = raw_tiff("<", [_INLINE_MAKE, (0x0112, 3, 1, _packed("<", "H", 6, 0))], next_at=8 + 2 + 2 * 12 + 4)
    ifd1 = struct.pack("<HHHIHHHHIIHHII", 3, 0x0103, 3, 1, 6, 0, 0x0201, 4, 1, 80, 0x0202, 4, 1, 0x1000) + bytes(4)
    return _before_picture(path, "exif_thumbnail_outside", _exif_of(ifd0 + ifd1 + bytes(16)))


@_item(".jpg")
def exif_ifd_loop(path, exiftool=None, _ffmpeg=None):
    """IFD0 whose next IFD is itself: walked once, as ExifTool walks it. A failure mode J1's brief names; no live count
    (the walk takes a loop in its stride, so the census of the headers cannot tell one)."""
    return _before_picture(path, "exif_ifd_loop",
                           _exif_of(raw_tiff(">", [_INLINE_MAKE, (0x0110, 2, 2, b"M\0\0\0")], next_at=8)))


@_item(".jpg")
def iptc_cut_short(path, exiftool=None, _ffmpeg=None):
    """IPTC with no 1:90, its third Keywords dataset saying 64 bytes and holding 5: read up to it, 251 / 0 / 0 / 0."""
    data = b"\x1c\x02\x19\x00\x05Kites\x1c\x02\x19\x00\x05Dunes\x1c\x02\x19\x00\x40short"
    return _before_picture(path, "iptc_cut_short", iptc_segment(resource(0x0404, data)))


@_item(".jpg")
def iptc_marked_twice(path, exiftool=None, _ffmpeg=None):
    """IPTC holding the UTF-8 marker (1:90) twice, its datasets laid as the 3 / 0 / 0 / 0 JPEGs holding two lay theirs
    (record, dataset and length): read as ExifTool reads it, a keyword outside ASCII among them."""
    marker = _dataset(1, 90, b"\x1b%G")
    iptc = (marker + marker + _dataset(1, 0, b"\0\x04") + _dataset(2, 0, b"\0\x04")
            + _dataset(2, 5, b"Picnic by the dam") + _dataset(2, 55, b"20140621") + _dataset(2, 60, b"143015+0000")
            + _dataset(2, 25, "Events/Caf\u00e9 picnics 14".encode()) + _dataset(2, 25, b"People/Family/Ida Corwell Junior"))
    resources = resource(0x0404, iptc) + resource(0x0425, bytes(16)) + resource(0x03ED, bytes(16))
    return _before_picture(path, "iptc_marked_twice", iptc_segment(resources))


@_item(".jpg")
def iptc_after_phut(path, exiftool=None, _ffmpeg=None):
    """IPTC (a UTF-8 marker, an ObjectName, a caption of one letter) after two of ImageReady's PHUT resources, laid as
    1 / 0 / 0 / 0 JPEGs lay it (record, dataset and length; resource ids and sizes): ExifTool's read walks past them."""
    iptc = _dataset(1, 90, b"\x1b%G") + _dataset(2, 5, b"Harbour at dusk 2") + _dataset(2, 120, b"K")
    resources = (resource(0x03ED, bytes(16)) + resource(0x03F3, bytes(8)) + resource(0x2710, bytes(10))
                 + resource(0x03F5, bytes(72)) + resource(0x0400, bytes(2)) + resource(0x0402, bytes(2))
                 + b"PHUT" + resource(0x0835, bytes(68))[4:] + b"PHUT" + resource(0x0834, bytes(4))[4:]
                 + resource(0x0406, bytes(7)) + resource(0x0404, iptc))
    return _before_picture(path, "iptc_after_phut", iptc_segment(resources))


def _app13_laid(base, block=lambda data: data, before=b"", after=b""):
    """A lay of the item `base`: its APP13's IPTC block made `block(its data)`, `before` laid before its first resource
    and `after` after its last."""
    def lay(data):
        from tagpup.files import containers
        held = _one(data, "iptc")
        body = data[held.offset + 4:held.end]
        resources, _stray = containers.walked_resources(held)
        laid = b"".join(resource(each.id, block(body[each.data:each.data + each.length])) if each.iptc
                        else body[each.offset:each.offset + each.size] for each in resources)
        return data[:held.offset] + iptc_segment(before + laid, after=after) + data[held.end:]
    return lay


@_item(".jpg")
def iptc_tail(path, exiftool, _ffmpeg=None):
    """`tagged`, its IPTC block ending in a Keywords dataset that says 64 bytes and holds 5, as the 251 / 0 / 0 / 0 JPEGs
    hold bytes no whole dataset: read up to it, kept byte for byte by a write (J3b)."""
    return _laid(path, exiftool, "tagged", _app13_laid("tagged", lambda data: data + b"\x1c\x02\x19\x00\x40short"))


@_item(".jpg")
def iptc_hidden_datasets(path, exiftool, _ffmpeg=None):
    """`tagged`, its IPTC block laid as the 251 / 0 / 0 / 0 JPEGs lay it: 25 NUL bytes, then a UTF-8 marker (1:90), a
    By-line (2:80) and a Caption-Abstract (2:120), whole datasets that no reader reads (ExifTool: "Bad IPTC data tag",
    marker 0x0) and a write keeps byte for byte (J3b). The values are fictional."""
    hidden = (_dataset(1, 90, b"\x1b%G") + _dataset(2, 80, "Rowan Fictional".encode()) +
              _dataset(2, 120, "A harbour at dusk".encode()))
    return _laid(path, exiftool, "tagged", _app13_laid("tagged", lambda data: bytes(25) + hidden))


@_item(".jpg")
def iptc_utf8_marked_twice(path, exiftool, _ffmpeg=None):
    """`iptc_utf8`, its UTF-8 marker (1:90) held twice, as the 3 / 0 / 0 / 0 JPEGs hold it: kept by a write (J3b)."""
    marker = _dataset(1, 90, b"\x1b%G")
    return _laid(path, exiftool, "iptc_utf8", _app13_laid("iptc_utf8", lambda data: data.replace(marker, marker * 2, 1)))


@_item(".jpg")
def app13_phut(path, exiftool, _ffmpeg=None):
    """`tagged`, its APP13 holding two of ImageReady's PHUT resources before its IPTC block, as 1 / 0 / 0 / 0 JPEGs hold
    them: walked past by the read, kept by a write (J3b)."""
    phut = b"PHUT" + resource(0x0835, bytes(68))[4:] + b"PHUT" + resource(0x0834, bytes(4))[4:]
    return _laid(path, exiftool, "tagged", _app13_laid("tagged", before=phut))


@_item(".jpg")
def app13_stray(path, exiftool, _ffmpeg=None):
    """`tagged`, its APP13 ending in 6 bytes that begin no resource, as 1 / 0 / 0 / 0 JPEGs end it: kept by a write
    (J3b)."""
    return _laid(path, exiftool, "tagged", _app13_laid("tagged", after=b"\0\0\x01\x02\0\0"))


def _picture_made(path, exiftool, kind, values):
    """The kept PNG or TIFF (`kind`, PIL's) of noise given `values` by ExifTool."""
    def build(target):
        import random
        from PIL import Image
        Image.frombytes("RGB", NOISE, random.Random(SEED).randbytes(NOISE[0] * NOISE[1] * 3)).save(target, kind)
        _written(target, values, exiftool)
    return made(path, [kind, SEED, list(NOISE), values], build, exiftool, keep=True)


@_item(".png")
def png(path, exiftool, _ffmpeg=None):
    """PIL's PNG given XMP (iTXt), EXIF (eXIf) and IPTC by ExifTool: 24 of the 26 PNGs."""
    return _picture_made(path, exiftool, "PNG", {**CAMERA, **_tagged_values()})


@_item(".png")
def png_xmp_only(path, exiftool, _ffmpeg=None):
    """PIL's PNG given XMP alone: 2 of the 26 PNGs."""
    return _picture_made(path, exiftool, "PNG", _xmp_only(_tagged_values()))


@_item(".tif")
def tiff(path, exiftool, _ffmpeg=None):
    """PIL's TIFF (II) given XMP (tag 700), DateTimeOriginal, XPComment, Rating and Orientation: 17 of 17."""
    values = {**_xmp_only(_tagged_values()), "EXIF:DateTimeOriginal": TAKEN, "EXIF:XPComment": CAPTION,
              "EXIF:Orientation#": 1}
    return _picture_made(path, exiftool, "TIFF", values)


@_item(".png")
def png_exif_iptc(path, _exiftool=None, _ffmpeg=None):
    """A captured PNG of the 24 of chunks IHDR sBIT iCCP iTXt zTXt eXIf IDAT IEND: its XMP packet ending end='r', its IPTC
    ImageMagick's hex profile, its eXIf big-endian holding XPKeywords."""
    return _captured_file(path, "png_exif_iptc", png_of)


@_item(".png")
def png_c2pa(path, _exiftool=None, _ffmpeg=None):
    """The captured PNG holding a C2PA box (caBX, its body zeros) after its XMP: 1 of the 26."""
    return _captured_file(path, "png_c2pa", png_of)


@_item(".tif")
def tiff_thumbnail_icc(path, _exiftool=None, _ffmpeg=None):
    """A captured TIFF of the 5 holding XPKeywords, a thumbnail (0x501B, zeros) and an ICC profile (0x8773, zeros)."""
    return _captured_file(path, "tiff_thumbnail_icc", tiff_of)


@_item(".tif")
def tiff_subifds(path, _exiftool=None, _ffmpeg=None):
    """A captured TIFF of the 4 holding SubIFDs (0x014A), each with strips of its own."""
    return _captured_file(path, "tiff_subifds", tiff_of)


def _pillow_tiff(path, name, **save):
    """The TIFF Pillow's writer lays with `save` (its options) of noise, holding an XMP packet (tag 700), an
    ImageDescription, a Make and an Orientation it writes itself: ExifTool's write would lay IFD0 again at offset 8, so
    none is made (not kept: milliseconds)."""
    def build(target):
        import random
        from PIL import Image, TiffImagePlugin
        frames = [Image.frombytes("RGB", NOISE, random.Random(SEED + n).randbytes(NOISE[0] * NOISE[1] * 3))
                  for n in range(2)]
        info = TiffImagePlugin.ImageFileDirectory_v2()
        subjects = "".join("<rdf:li>%s</rdf:li>" % tag for tag in TAGS).encode("utf-8")
        info[270], info[271], info[274] = "Kites over the dunes", "Fieldcam", 6
        info[700] = (ADOBE_BEGIN + b'<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/'
                     b'22-rdf-syntax-ns#"><rdf:Description rdf:about="" xmlns:dc="http://purl.org/dc/elements/1.1/" '
                     b'xmlns:xmp="http://ns.adobe.com/xap/1.0/"><dc:subject><rdf:Bag>' + subjects + b'</rdf:Bag>'
                     b'</dc:subject><xmp:Rating>3</xmp:Rating></rdf:Description></rdf:RDF></x:xmpmeta>\n'
                     b'<?xpacket end="w"?>')
        pages = {"append_images": frames[1:]} if save.get("save_all") else {}   # Pillow saves every page it is given
        frames[0].save(target, "TIFF", tiffinfo=info, **pages, **save)
    return made(path, ["pillow", name, SEED, list(NOISE), save], build)


@_item(".tif")
def tiff_lzw(path, _exiftool=None, _ffmpeg=None):
    """Pillow's LZW TIFF, laid by libtiff as GIMP's, ImageMagick's and many scanners' are: its picture first, then IFD0
    and its values (0 of the 17; user action: such a TIFF added)."""
    return _pillow_tiff(path, "tiff_lzw", compression="tiff_lzw")


@_item(".tif")
def tiff_deflate(path, _exiftool=None, _ffmpeg=None):
    """Pillow's Deflate TIFF, laid by libtiff, its IFD0 after its picture (as tiff_lzw)."""
    return _pillow_tiff(path, "tiff_deflate", compression="tiff_adobe_deflate")


@_item(".tif")
def tiff_pages(path, _exiftool=None, _ffmpeg=None):
    """Pillow's TIFF of two pages: IFD0's next IFD is the second page's, laid after the first page's picture (0 of the
    17; user action: a multi-page scan added)."""
    return _pillow_tiff(path, "tiff_pages", save_all=True)


@_item(".tif")
def tiff_photoshop(path, exiftool, _ffmpeg=None):
    """PIL's TIFF given every owned field and Photoshop's IPTCDigest by ExifTool: IPTC-NAA (33723) and Photoshop's
    resources (34377, the digest alone), as a Photoshop or Lightroom TIFF saved again by ExifTool holds them (0 of the
    17; user action: such a TIFF added and tagged)."""
    return _picture_made(path, exiftool, "TIFF", {**_tagged_values(), "Photoshop:IPTCDigest": "new"})


def _clip_made(path, exiftool, ffmpeg, values):
    """The kept clip ffmpeg makes (clip, of CLIP: the format `path`'s extension names) given `values` by ExifTool."""
    def build(target):
        clip(target, CLIP, ffmpeg)
        _written(target, values, exiftool)
    return made(path, ["clip", CLIP, values, identity(exiftool)], build, ffmpeg, keep=True)


def _clip_values():
    from tagpup.core import fields
    return _xmp_only({**fields.keyword_fields(*fields.expand_tag_fields(list(TAGS))), **fields.title_fields(TITLE),
                      "XMP:DateTimeOriginal": TAKEN})


@_item(".mp4")
def mp4(path, exiftool, ffmpeg):
    """ffmpeg's MP4 given XMP by ExifTool (a uuid box after moov): .mp4 1,745."""
    return _clip_made(path, exiftool, ffmpeg, _clip_values())


@_item(".mov")
def mov(path, exiftool, ffmpeg):
    """ffmpeg's .mov given XMP by ExifTool (inside moov): .mov 1,173."""
    return _clip_made(path, exiftool, ffmpeg, _clip_values())


@_item(".mp4")
def mp4_bare(path, exiftool, ffmpeg):
    """ffmpeg's MP4 with no XMP (the patch appends one). User action: a phone's clip added."""
    return clip(path, CLIP, ffmpeg)


@_item(".mp4")
def premiere_mp4(path, exiftool, ffmpeg):
    """`mp4_bare` given PREMIERE in a uuid box at its end, as an MP4's XMP box lies. User action: a clip exported by
    Adobe Premiere (40 live packets of its shape, test_an_adobe_clip_packet_edited_and_read_back)."""
    def lay(data):
        from tagpup.files import containers
        return data + struct.pack(">I", 24 + len(PREMIERE)) + b"uuid" + containers.XMP_UUID + PREMIERE
    return _laid(path, exiftool, "mp4_bare", lay, ffmpeg)


def _clip_headers(n, shape):
    def maker(path, exiftool, _ffmpeg=None):
        """A clip laid out as the captured clips of one shape of tests/fixtures/clip_headers.json (clip_of)."""
        def build(target):
            with open(target, "wb") as handle:
                handle.write(clip_of(shape))
        return made(path, ["laid", "clip_headers", shape], build)
    _item("." + shape[:3], "clip_headers_%d" % n)(maker)


for _n, _shape in enumerate(SHAPES):
    _clip_headers(_n, _shape)


@_item(".jpg")
def cut_short(path, exiftool, _ffmpeg=None):
    """A JPEG cut short (damaged_photos.truncated). User action: a copy that stopped."""
    import damaged_photos
    return made(path, ["laid", "cut_short"], damaged_photos.truncated)


@_item(".jpg")
def no_picture(path, exiftool, _ffmpeg=None):
    """`tagged`'s header with no scan after it: 0. User action: a copy cut short before its picture."""
    return _laid(path, exiftool, "tagged", lambda data: data[:_jpeg_of(data).image_offset])


@_item(".jpg")
def zeros(path, exiftool, _ffmpeg=None):
    """A file of zero bytes named as a photo (damaged_photos.all_zeros). User action: a file zeroed."""
    import damaged_photos
    return made(path, ["laid", "zeros"], damaged_photos.all_zeros)


@_item(".jpg")
def text_named_jpg(path, exiftool, _ffmpeg=None):
    """A text file named .jpg (#46). User action: a file misnamed."""
    def build(target):
        with open(target, "wb") as handle:
            handle.write(b"Not a photo: a note saved under a photo's name.\r\n")
    return made(path, ["laid", "text_named_jpg"], build)
