"""A Google Takeout export of Google Photos, read: each photo and video in it with the fields it was taken with
(docs/plans/event-gathering.md, T1). It reads and yields; it writes nothing but the one scratch copy of the item being
looked at, in the caller's work folder, and never the export.

**The export.** What Google gives: the `.zip` or `.tgz` parts (each a whole archive of its own, an item's file in one part
and its JSON in another), or a folder they were unpacked into. Inside, `Takeout/Google Photos/<folder>/<file>`: a year
folder (`Photos from 2019`) holds every item once; an album folder holds again the items of the album. Beside each item
Google writes a JSON sidecar of what it knew (`photoTakenTime`, `geoData`, `description`, `title`: the name it was
uploaded under, `url`). An item is the same item in a year folder and an album when its bytes are (its size and CRC-32,
which a zip part keeps and the other forms read): it is yielded once, from the year folder, with every album it is in.

**Pairing a file with its JSON** (`pair`), within its folder, whichever part holds each, under Google's names:
- `IMG_1234.jpg.supplemental-metadata.json` (since 2024), `IMG_1234.jpg.json` (before);
- the JSON's name cut at TRUNCATED_AT characters or more, its counter aside (`...supplemental-meta.json`): taken
  as the file's only when its `title` names the file (an apostrophe in the title is `_` in the file's name); a file of
  no counter takes a cut name of another counter whose title names it when no other file wants it and every part was
  read whole (with a part cut short, the file that JSON is for may be in what was lost);
- `name(1).jpg` paired with `name.jpg(1).json` (or `name.jpg.supplemental-metadata(1).json`): the counter is the pair's;
- `name-edited.jpg` shares the JSON of `name.jpg` (`edited_of`), or takes it when no original is there;
- a file whose own name holds a counter or `-edited` (`Screenshot (1).png`, uploaded so) is paired by that name first:
  the counter or suffix is Google's only when no JSON is named for the whole name;
- a Live or Motion photo's video (`IMG_1234.MP4` beside `IMG_1234.HEIC`) shares its still's JSON (`motion_of`), when
  every part was read whole: with a part cut short, a video with no JSON may be another camera's whose JSON was lost,
  and is left unpaired.
Two candidates equally good for one JSON pair neither: never a guess. A file left without a JSON, and a JSON left
without a file, are each reported (`Reading.unpaired_files`, `unpaired_sidecars`).

A path is taken from `Google Photos/` on, wherever it starts (a part's `Takeout/Google Photos/...`, a folder given at
`Takeout` or at `Google Photos` itself): the parts pair across however each was given.

**Exif wins.** An item's date taken, place and description are the file's own fields where it holds them, read by the
library's own reader (field_values.Fields.whole: one record shape, never ExifTool), and the JSON's only where it holds
none; `taken_from` and the others say which. A date the file holds with no zone (EXIF's DateTimeOriginal) is read in
the zone `read` is given, else as this PC's local time; a clip's QuickTime header and a JSON's photoTakenTime are UTC
(core.dates.instant_taken). A zone this PC knows nothing of is refused by `read`, before anything is read.

**How it fails.** A part that is no whole archive (cut short, corrupt) is named in `problems` and the rest read; a tgz cut
short keeps what was read before the cut; a file whose bytes fail their CRC is named and left out; a JSON that does not
parse is named and pairs nothing; an item whose copy fails is read from its next copy (an album's) when it has one. An export of 40,000 items is streamed: the first pass keeps one small entry an item
and a JSON's few fields (never its bytes), the second copies one item at a time into the work folder, removed before
the next is read, each copy named for its reading (two readings into one work folder never share a name); a copy
Windows will not remove (the caller still holds it open) is tried again at the end, and named in `problems` if it
stays. A file of a kind the library keeps no row of (a HEIC, a GIF) is not yielded: `not_kept` names it,
and its JSON still dates its Live photo's video. Nor is what the export's `Trash` folder holds (photos deleted in
Google Photos, kept there 60 days): `not_kept` names each; `Archive` is read as any album.
"""
import dataclasses
import datetime
import json
import os
import posixpath
import pathlib
import re
import tarfile
import uuid
import zipfile
import zlib

from tagpup.core import dates, fields
from tagpup.files import field_values, images, shares

#: The shortest name (its counter and `.json` included, the counter's digits aside) Google cuts a JSON's name at.
TRUNCATED_AT = 46
#: What a JSON's name adds to the file's name since 2024.
SUPPLEMENTAL = ".supplemental-metadata"
#: What an edited copy's name adds to its original's.
EDITED = "-edited"
#: The folder of an export every item is under: a path is read from it on (_inside).
GOOGLE_PHOTOS = "Google Photos"
#: The folder of what was deleted in Google Photos: never read (`Reading.not_kept`).
TRASH = "Trash"
#: A year folder's name: every item is in one.
YEAR_FOLDER = re.compile(r"^Photos from \d{4}$")
#: Where an item's date, place and description were read from.
FROM_FILE, FROM_SIDECAR = "file", "takeout_json"

_COUNTER = re.compile(r"^(.*)\((\d+)\)$")
_PIECE = 1 << 20


@dataclasses.dataclass(frozen=True)
class Item:
    """One photo or video of the export, as a source hands it to the holding area."""
    member: str             # where it is: "<part's name>: <path in it>"
    path: str               # a file holding its bytes, there until the next item is asked for
    original_name: str      # the name it was uploaded under (its JSON's title), else its file's name
    kind: str               # 'photo' or 'video' (images.kind_of)
    size: int
    taken_at: str = None    # a UTC instant, "2026-12-15T09:30:00Z"
    taken_from: str = None  # FROM_FILE or FROM_SIDECAR
    latitude: float = None
    longitude: float = None
    place_from: str = None
    description: str = ""
    description_from: str = None
    width: int = None
    height: int = None
    albums: tuple = ()
    remote_id: str = None   # the JSON's url, on the item whose JSON it is (not an edited copy's, not a motion video's)
    edited_of: str = None   # the original's file name, of an edited copy
    motion_of: str = None   # the still's file name, of a Live or Motion photo's video
    sidecar: str = None     # where its JSON is, "<part's name>: <path in it>"
    file_unread: str = None  # why the file's own fields were not read: the JSON's alone were


@dataclasses.dataclass
class _Sidecar:
    folder: str
    name: str
    where: str
    title: str
    taken: str
    latitude: float
    longitude: float
    description: str
    url: str


@dataclasses.dataclass(eq=False)
class _Entry:
    part: object
    member: str
    folder: str
    name: str
    size: int
    crc: int
    sidecar: _Sidecar = None
    borrowed: bool = False
    shares_with: str = None
    key: tuple = None       # the name it was paired by (_key, or its own name whole)
    copies: list = None     # the album copies it stands for, its own entry first
    copy: bool = False      # an album's copy of an item yielded from elsewhere
    fallback: int = 0       # which of `copies` it is read from: the next when this one fails


def _key(name):
    """(the name the file's JSON is named by, its counter, whether it is an edited copy) of a file's name."""
    stem, extension = os.path.splitext(name)
    edited = stem.endswith(EDITED)
    if edited:
        stem = stem[:-len(EDITED)]
    found = _COUNTER.match(stem)
    base, counter = (found.group(1), int(found.group(2))) if found else (stem, 0)
    if not edited and base.endswith(EDITED):
        base, edited = base[:-len(EDITED)], True
    return base + extension, counter, edited


def _sidecar_key(name):
    """(what a JSON's name says of its file's, its counter, its length its counter aside)."""
    rest = name[:-len(".json")]
    found = _COUNTER.match(rest)
    if found:
        return found.group(1), int(found.group(2)), len(name) - len(found.group(2)) - 2
    return rest, 0, len(name)


def _same_title(title, name):
    """Whether a JSON's title names a file of `name`: Google writes a title's apostrophe as `_` in the file's name."""
    return title is not None and title.replace("'", "_") == name.replace("'", "_")


def pair(files, sidecars, whole=True):
    """{a file's name: (its JSON's name, the file whose JSON it shares, or None for its own)} of the files of one folder
    (their names) and its JSON sidecars ({name: its title, or None}), by Google's names (the module's text). A file it
    cannot pair, or can pair only by a guess between two, is left out. `whole` False (a part was read short): a video
    with no JSON never shares its still's, and a file never takes a cut name of another counter."""
    return _pairing(files, sidecars, whole)[0]


def _pairing(files, sidecars, whole=True):
    """(pair's answer, {a file's name: the key it was paired by: _key's, or (its own name, 0, False)})."""
    named, cut = {}, {}
    for name, title in sidecars.items():
        said, counter, length = _sidecar_key(name)
        named.setdefault((said, counter), []).append(name)
        if length >= TRUNCATED_AT:
            cut.setdefault(said, []).append((name, title, counter))
    lengths = sorted({len(said) for said in cut})

    def candidates(key):
        """{JSON name: score}: 2 named in full; 1 its name cut, of the file's counter, its title (when it holds one) the
        file's; 0.5 its name cut, of another counter, its title the file's (of a file of no counter)."""
        original, counter, _ = key
        found = {json_name: 2 for said in (original, original + SUPPLEMENTAL)
                 for json_name in named.get((said, counter), ())}
        full = original + SUPPLEMENTAL
        for length in lengths:
            if length >= len(full) or full[:length] == original:
                continue
            for json_name, title, its in cut.get(full[:length], ()):
                if its == counter and (title is None or _same_title(title, original)):
                    found.setdefault(json_name, 1)
                elif whole and counter == 0 and _same_title(title, original):
                    found.setdefault(json_name, 0.5)
        return found

    keys = {}
    for name in files:
        literal = (name, 0, False)
        found = candidates(literal)
        own = any(score == 2 or sidecars.get(json_name) is not None for json_name, score in found.items())
        keys[name] = literal if own else _key(name)

    paired, taken = {}, set()

    def claim(names):
        """Pair each of `names` with its one best JSON not taken, best score first; a tie pairs neither."""
        wanting = {name: candidates(keys[name]) for name in names}
        for score in (2, 1, 0.5):
            asked = {}
            for name, found in wanting.items():
                if name in paired:
                    continue
                mine = [json_name for json_name, value in found.items() if value == score and json_name not in taken]
                if len(mine) == 1:
                    asked.setdefault(mine[0], []).append(name)
            for json_name, askers in asked.items():
                if len(askers) == 1:
                    paired[askers[0]] = (json_name, None)
                    taken.add(json_name)

    claim([name for name in files if not keys[name][2]])
    originals = {keys[name][:2]: name for name in paired}
    for name in files:
        if keys[name][2] and keys[name][:2] in originals:
            original = originals[keys[name][:2]]
            paired[name] = (paired[original][0], original)
    claim([name for name in files if keys[name][2] and name not in paired])
    stills = {}
    for name in paired:
        if images.kind_of(name) != "video" and paired[name][1] is None:
            stills.setdefault((os.path.splitext(keys[name][0])[0], keys[name][1]), []).append(name)
    for name in files if whole else ():
        if name not in paired and images.kind_of(name) == "video":
            still = stills.get((os.path.splitext(keys[name][0])[0], keys[name][1]), [])
            if len(still) == 1:
                paired[name] = (paired[still[0]][0], still[0])
    return paired, keys


def _sidecar_of(folder, name, where, data):
    """A _Sidecar of a JSON's bytes; None for a JSON that is no sidecar (an album's metadata.json, the export's other
    lists); raises ValueError for one that does not parse."""
    held = json.loads(data.decode("utf-8-sig"))
    if not isinstance(held, dict) or "photoTakenTime" not in held and "creationTime" not in held:
        return None
    taken = None
    try:
        seconds = int((held.get("photoTakenTime") or {}).get("timestamp") or 0)
        if seconds > 0:
            taken = dates.instant(datetime.datetime.fromtimestamp(seconds, datetime.timezone.utc))
    except (TypeError, ValueError, OverflowError, OSError, AttributeError):
        taken = None
    latitude = longitude = None
    for place in ("geoData", "geoDataExif"):
        geo = held.get(place) or {}
        try:
            latitude, longitude = float(geo.get("latitude") or 0), float(geo.get("longitude") or 0)
        except (TypeError, ValueError, AttributeError):
            latitude = longitude = 0.0
        if latitude or longitude:
            break
        latitude = longitude = None
    description = held.get("description")
    return _Sidecar(folder, name, where, held.get("title") if isinstance(held.get("title"), str) else None, taken,
                    latitude, longitude, description.strip() if isinstance(description, str) else "",
                    held.get("url") if isinstance(held.get("url"), str) else None)


def _inside(member):
    """A path in a part (an archive's member names and _Folder's are spelled with "/") from GOOGLE_PHOTOS on, else
    with the leading `Takeout/` left out: the parts and a folder unpacked from them agree, wherever it was given."""
    parts = [piece for piece in pathlib.PurePosixPath(member).parts if piece != "/"]
    if GOOGLE_PHOTOS in parts:
        parts = parts[parts.index(GOOGLE_PHOTOS) + 1:]
    elif parts and parts[0].lower() == "takeout":
        parts = parts[1:]
    return posixpath.join(*parts) if parts else ""


class _Part:
    """One part of the export: `listed` (the first pass) yields (member, size, crc or None, a JSON's bytes or None);
    `copied` (the second) yields (member, a file holding its bytes) of the members asked, in the part's order."""
    def __init__(self, path):
        self.path, self.name = path, os.path.basename(os.path.normpath(path))

    def crc(self, member):
        return None


class _Folder(_Part):
    def __init__(self, path):
        super().__init__(path)
        self._paths = {}    # member: the listing's path of its file

    def listed(self, reading):
        folders = [("", self.path)]
        while folders:
            inside, folder = folders.pop()
            try:
                found = shares.listing(folder)
            except OSError as error:
                reading.lost("%s: the folder %s could not be listed: %s" % (self.name, inside or ".", error))
                continue
            if found is shares.UNANSWERED:
                reading.lost("%s: the folder %s did not answer" % (self.name, inside or "."))
                continue
            for entry in sorted(found, key=lambda each: each.name, reverse=True):
                member = inside + "/" + entry.name if inside else entry.name
                if entry.is_dir():
                    folders.append((member, entry.path))
                    continue
                data = None
                if entry.name.lower().endswith(".json"):
                    why, data = shares.read_whole(entry.path)
                    if data is None:
                        reading.lost("%s: %s was not read: %s" % (self.name, member, why))
                        continue
                else:
                    self._paths[member] = entry.path
                yield member, entry.stat().st_size, None, data

    def crc(self, member):
        path = self._paths[member]
        stamp = shares.stamp_of(path)
        why = shares.not_stamped(stamp)
        if why:
            raise OSError(why)
        crc = 0
        for piece in shares.file_pieces(path, stamp):
            crc = zlib.crc32(piece, crc)
        return crc

    def copied(self, members, work, reading):
        for member in members:
            yield member, self._paths[member]


def _copy(source, target):
    with open(target, "wb") as out:
        while True:
            piece = source.read(_PIECE)
            if not piece:
                return
            out.write(piece)


class _Zip(_Part):
    def listed(self, reading):
        try:
            archive = zipfile.ZipFile(self.path)
        except (zipfile.BadZipFile, OSError) as error:
            reading.lost("%s: not a whole zip, nothing of it read: %s" % (self.name, error))
            return
        with archive:
            for info in archive.infolist():
                if info.is_dir():
                    continue
                data = None
                if info.filename.lower().endswith(".json"):
                    try:
                        data = archive.read(info)
                    except (zipfile.BadZipFile, OSError, zlib.error, EOFError) as error:
                        reading.lost("%s: %s could not be read: %s" % (self.name, info.filename, error))
                        continue
                yield info.filename, info.file_size, info.CRC, data

    def copied(self, members, work, reading):
        wanted = set(members)
        try:
            archive = zipfile.ZipFile(self.path)
        except (zipfile.BadZipFile, OSError) as error:
            reading.problem("%s: could not be opened again, its files not read: %s" % (self.name, error))
            return
        with archive:
            for info in archive.infolist():
                if info.filename not in wanted:
                    continue
                target = reading.scratch(info.filename)
                try:
                    with archive.open(info) as source:
                        _copy(source, target)
                except (zipfile.BadZipFile, OSError, zlib.error, EOFError) as error:
                    reading.forget(target)
                    reading.problem("%s: %s could not be read: %s" % (self.name, info.filename, error))
                    continue
                yield info.filename, target


class _Tgz(_Part):
    def _members(self, reading, take, wanted=None):
        """take(member, its open file) of each file of the part, in its order, read to its end before the next (a tgz is
        one stream); a part cut short or corrupt named in `problems`, what came before kept."""
        try:
            with tarfile.open(self.path, "r|*") as archive:
                for info in archive:
                    if info.isfile() and (wanted is None or info.name in wanted):
                        yield take(info, archive.extractfile(info))
        except (tarfile.TarError, OSError, EOFError, zlib.error) as error:
            reading.lost("%s: cut short or corrupt, read up to there: %s" % (self.name, error or "it ended"))

    def listed(self, reading):
        def take(info, handle):
            if info.name.lower().endswith(".json"):
                return info.name, info.size, None, handle.read()
            crc = 0
            while True:
                piece = handle.read(_PIECE)
                if not piece:
                    return info.name, info.size, crc, None
                crc = zlib.crc32(piece, crc)
        return self._members(reading, take)

    def copied(self, members, work, reading):
        def take(info, handle):
            target = reading.scratch(info.name)
            _copy(handle, target)
            return info.name, target
        return self._members(reading, take, set(members))


def _part(path):
    lower = path.lower()
    if lower.endswith(".zip"):
        return _Zip(path)
    if lower.endswith((".tgz", ".tar.gz")):
        return _Tgz(path)
    return _Folder(path)


class Reading:
    """The items of an export (`read`): iterate it once. What it found besides, complete once the items are all read:
    `problems` (a part or a file not read, a JSON that does not parse: each a sentence naming it), `unpaired_files` and
    `unpaired_sidecars` (where each is), `not_kept` (where each file of a kind the library keeps no row of is, and each
    in the Trash), and
    `first_taken`, `last_taken` (the span of the items yielded, UTC instants)."""
    def __init__(self, parts, work, zone=None):
        self._parts = [_part(path) for path in parts]
        self._work, self._zone = work, None if zone is None else dates.zone_named(zone)
        self._scratch, self._named, self._made, self._held = None, "takeout-%s-" % uuid.uuid4().hex[:12], 0, []
        self.problems, self.unpaired_files, self.unpaired_sidecars, self.not_kept = [], [], [], []
        self.first_taken = self.last_taken = None
        self._short = False

    def problem(self, sentence):
        if sentence not in self.problems:
            self.problems.append(sentence)

    def lost(self, sentence):
        """A part or a JSON not read whole: a problem, and a JSON may be missing (pair's `whole`)."""
        self._short = True
        self.problem(sentence)

    def scratch(self, member):
        self.forget(self._scratch)
        self._made += 1
        self._scratch = os.path.join(self._work, "%s%d%s" % (self._named, self._made,
                                                             os.path.splitext(member)[1].lower()))
        return self._scratch

    def forget(self, path):
        if path is not None:
            try:
                os.remove(path)
            except FileNotFoundError:
                pass
            except PermissionError:
                self._held.append(path)
        if path == self._scratch:
            self._scratch = None

    def _forget_held(self):
        """The copies Windows would not remove while they were open, tried once more; each still held named."""
        held, self._held = self._held, []
        for path in held:
            self.forget(path)
        for path in self._held:
            self.problem("%s: the copy of an item could not be removed, something still holds it open" % path)

    def _listed(self):
        """The first pass: [_Entry] of every file and {folder: {JSON name: _Sidecar}}."""
        entries, sidecars = [], {}
        for part in self._parts:
            for member, size, crc, data in part.listed(self):
                inside = _inside(member)
                folder, name = posixpath.split(inside)
                where = "%s: %s" % (part.name, member)
                if pathlib.PurePosixPath(folder).parts[:1] == (TRASH,):
                    if data is None:
                        self.not_kept.append(where)
                    continue
                if data is None:
                    entries.append(_Entry(part, member, folder, name, size, crc))
                    continue
                try:
                    sidecar = _sidecar_of(folder, name, where, data)
                except (ValueError, UnicodeDecodeError) as error:
                    self.problem("%s: the JSON does not parse: %s" % (where, error))
                    continue
                if sidecar is not None:
                    sidecars.setdefault(folder, {})[name] = sidecar
        return entries, sidecars

    def _paired(self, entries, sidecars):
        by_folder = {}
        for entry in entries:
            by_folder.setdefault(entry.folder, []).append(entry)
        used = set()
        for folder, held in by_folder.items():
            known = sidecars.get(folder, {})
            found, keys = _pairing([entry.name for entry in held], {name: car.title for name, car in known.items()},
                                   whole=not self._short)
            for entry in held:
                entry.key = keys[entry.name]
                if entry.name in found:
                    json_name, entry.shares_with = found[entry.name]
                    entry.sidecar, entry.borrowed = known[json_name], entry.shares_with is not None
                    used.add(id(entry.sidecar))
        for folder in sorted(sidecars):
            for name in sorted(sidecars[folder]):
                if id(sidecars[folder][name]) not in used:
                    self.unpaired_sidecars.append(sidecars[folder][name].where)

    def _one_of_each(self, entries):
        """Marks each album copy of an item another entry stands for (same size and CRC-32), the year folder's kept."""
        by_size = {}
        for entry in entries:
            by_size.setdefault(entry.size, []).append(entry)
        for same in by_size.values():
            if len(same) < 2:
                continue
            by_crc = {}
            for entry in same:
                if entry.crc is None:
                    try:
                        entry.crc = entry.part.crc(entry.member)
                    except (OSError, shares.Unavailable, shares.FileChanged) as error:
                        self.problem("%s: %s could not be read: %s" % (entry.part.name, entry.member, error))
                        continue
                by_crc.setdefault(entry.crc, []).append(entry)
            for copies in by_crc.values():
                if len(copies) < 2:
                    continue
                copies.sort(key=lambda each: (not YEAR_FOLDER.match(posixpath.basename(each.folder)),
                                              each.sidecar is None))
                kept = copies[0]
                kept.copies = copies
                for other in copies[1:]:
                    other.copy = True
                    if kept.sidecar is None and other.sidecar is not None:
                        kept.sidecar, kept.borrowed = other.sidecar, other.borrowed

    def __iter__(self):
        entries, sidecars = self._listed()
        self._paired(entries, sidecars)
        self._one_of_each(entries)
        by_part = {}
        for entry in entries:
            if entry.copy:
                continue
            if images.kind_of(entry.name) is None:
                self.not_kept.append("%s: %s" % (entry.part.name, entry.member))
                continue
            if entry.sidecar is None:
                self.unpaired_files.append("%s: %s" % (entry.part.name, entry.member))
            by_part.setdefault(id(entry.part), {})[entry.member] = entry
        del entries, sidecars
        reader = field_values.opened()
        try:
            while by_part:
                again = {}
                for part in self._parts:
                    wanted = by_part.pop(id(part), {})
                    if not wanted:
                        continue
                    for member, path in part.copied(list(wanted), self._work, self):
                        item = self._item(wanted.pop(member), path, reader)
                        if item.taken_at:
                            self.first_taken = min(self.first_taken or item.taken_at, item.taken_at)
                            self.last_taken = max(self.last_taken or item.taken_at, item.taken_at)
                        yield item
                    for entry in wanted.values():
                        other = _next_copy(entry)
                        if other is not None:
                            again.setdefault(id(other.part), {})[other.member] = other
                by_part = again
        finally:
            self.forget(self._scratch)
            self._forget_held()

    def _item(self, entry, path, reader):
        kind = images.kind_of(entry.name)
        record = reader.whole([path])[0]
        unread = record.get("read_error") or record.get("unread")
        raw = {} if unread else record.get("raw_metadata") or {}
        taken = dates.instant_taken(raw, kind, self._zone)
        latitude, longitude = (_degrees(raw.get("Composite:GPSLatitude")),
                               _degrees(raw.get("Composite:GPSLongitude")))
        description = fields.description_of(raw)
        car = entry.sidecar
        values = {"taken_at": taken, "taken_from": FROM_FILE if taken else None,
                  "latitude": latitude, "longitude": longitude, "description": description,
                  "place_from": FROM_FILE if latitude is not None and longitude is not None else None,
                  "description_from": FROM_FILE if description else None}
        if values["place_from"] is None:
            values["latitude"] = values["longitude"] = None
        if car is not None:
            if not taken and car.taken:
                values.update(taken_at=car.taken, taken_from=FROM_SIDECAR)
            if values["place_from"] is None and car.latitude is not None:
                values.update(latitude=car.latitude, longitude=car.longitude, place_from=FROM_SIDECAR)
            if not description and car.description:
                values.update(description=car.description, description_from=FROM_SIDECAR)
        width = height = None
        if kind == "photo" and not unread:
            try:
                width, height = images.picture_size(path)
            except OSError:
                width = height = 0
            width, height = (width, height) if width and height else (None, None)
        copies = entry.copies or [entry]
        albums = sorted({posixpath.basename(copy.folder) for copy in copies
                         if not YEAR_FOLDER.match(posixpath.basename(copy.folder))})
        own = car is not None and not entry.borrowed
        original, _, edited = entry.key
        return Item(
            member="%s: %s" % (entry.part.name, entry.member), path=path,
            original_name=car.title if own and car.title else entry.name, kind=kind, size=entry.size,
            width=width, height=height, albums=tuple(albums), remote_id=car.url if own else None,
            edited_of=original if edited else None,
            motion_of=entry.shares_with if entry.borrowed and kind == "video" and not edited else None, sidecar=car.where if car is not None else None,
            file_unread=str(unread) if unread else None, **values)


def _next_copy(entry):
    """The item of `entry`, whose copy could not be read, as its next copy (an album's) holds it; None when it has no
    other."""
    copies = entry.copies or [entry]
    at = entry.fallback + 1
    if at >= len(copies):
        return None
    return dataclasses.replace(entry, part=copies[at].part, member=copies[at].member, fallback=at)


def _degrees(value):
    try:
        return float(value) if value is not None and value != "" else None
    except (TypeError, ValueError):
        return None


def read(parts, work, zone=None):
    """The items of a Google Takeout export (a Reading: iterate it once), from `parts`: its `.zip` or `.tgz` parts, or the
    folders they were unpacked into, in any order. `work`, a folder of this PC's the caller owns: each item of an archive
    is copied there while it is looked at (Item.path), removed when the next is asked for or the reading ends; an
    unpacked item's path is its own file, never written. `zone`, the gathering's (an IANA name): a date a file holds
    with no zone is read in it; None, this PC's local time (dates.instant_taken). Raises ValueError, a sentence naming
    the zone, for a zone this PC knows none of (dates.zone_named), an empty one too: nothing is read."""
    return Reading(list(parts), work, zone)
