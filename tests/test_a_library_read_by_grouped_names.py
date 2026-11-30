"""A library read before 2026-11-29 and one read since read alike by every reader (DECISIONS 2026-11-26, Q3; stage G of
docs/plans/own-metadata-library.md).

What the owner lives through: nothing, but 6 photos' lens (Q4). Until 2026-11-29 a read asked ExifTool for each field
under its group's name and again bare, and recorded each grouped key twice, the second time bare, the last group
ExifTool answered winning (metadata.structured's old loop). Since, a read asks grouped names only and records them
alone, and every reader reads them alone. The rows read before keep their bare keys until a one-off strips them (B2, scripts/strip_bare_keys.py):
10,423 rows of the four libraries hold one (counted read-only 2026-11-29: 5,665, 2,169, 1,305 and 1,284), and none
holds a bare key without its grouped name beside it. So a library is old rows, new rows, or both (an index stopped
part way), and the page, the gear search, Smart Rename and the caption check must read each the same: its date, title,
captions, tags, DocumentID, camera and lens. An old row stripped holds what a read since records, and reads as one; a
strip stopped part way, or beside a save and a bulk tag, is finished by the next run, and undone from History. A clip names its camera in QuickTime alone (QuickTime:Make, 746 clips of
photo_index) and 2,601 clips their title in QuickTime alone, which a bare ask brought and a grouped one now asks by name.

A real JPEG and a real ffmpeg clip, their fields written by ExifTool as another program writes them. A new row is the
indexer's own read (Fields.whole); an old row is the read the trunk made before: ExifTool asked OLD_ASKED, the list
as it stood, and each grouped key copied bare as the old loop did (older_shape). Each row is recorded by the indexer's
record_indexed, the page read through Flask's test client, in a home of its own. Skipped, saying so, without ffmpeg or
ExifTool. Fictional names only.
"""
import json
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import corpus  # noqa: E402
import photo_rows  # noqa: E402
import strip_bare_keys  # noqa: E402
from test_a_clip_tagged_through_the_journal import EXIFTOOL, TOOLS, ALibraryHoldingAClip  # noqa: E402
from view_library import ViewLibrary  # noqa: E402

from tests import page_writes  # noqa: E402
from tagpup.core import fields, paths  # noqa: E402
from tagpup.files import field_values, names  # noqa: E402
from tagpup.files.exiftool_session import ExifToolSession  # noqa: E402
from tagpup.services import refresh_rows, tagging  # noqa: E402
from tagpup.store import journal, photos, search_index  # noqa: E402

#: What a read asked ExifTool for until 2026-11-29 (tagpup.core.fields.METADATA_FIELDS as it stood): the old rows' shape.
OLD_ASKED = [
    "IPTC:Keywords", "Keywords", "XMP:Subject", "Subject", "XMP:HierarchicalSubject", "HierarchicalSubject",
    "IPTC:Caption-Abstract", "Caption-Abstract", "XMP:Description", "Description", "XMP:Title", "Title",
    "IPTC:ObjectName", "ObjectName", "EXIF:DateTimeOriginal", "DateTimeOriginal", "XMP:DateTimeOriginal",
    "EXIF:CreateDate", "CreateDate", "QuickTime:CreationDate", "XMP:City", "City", "XMP:State", "State", "XMP:Country",
    "Country", "IPTC:Province-State", "Province-State", "IPTC:Country-PrimaryLocationName", "Country-PrimaryLocationName",
    "Composite:GPSLatitude", "GPSLatitude", "Composite:GPSLongitude", "GPSLongitude", "EXIF:Make", "Make", "EXIF:Model",
    "Model", "EXIF:LensModel", "LensModel", "XMP:LensModel", "EXIF:LensMake", "LensMake", "Composite:LensID", "LensID",
    "XMP:Rating", "Rating", "XMP-xmpMM:DocumentID", "XMP:DocumentID", "DocumentID",
]

TITLE = "Slipway at dusk"
CAPTION = "The old ferry slip at low water"
PHOTO_FIELDS = {
    "XMP:Title": TITLE, "IPTC:ObjectName": TITLE, "XMP:Description": CAPTION, "IPTC:Caption-Abstract": CAPTION,
    "XMP:Subject": ["Trips/Harbour"], "IPTC:Keywords": ["Trips/Harbour"], "XMP:HierarchicalSubject": ["Trips/Harbour"],
    "EXIF:DateTimeOriginal": "2019:07:14 10:30:00", "EXIF:CreateDate": "2019:07:14 10:30:00",
    "XMP:CreateDate": "2019:07:14 10:30:00", "EXIF:Make": "Tidewater", "EXIF:Model": "Skiff 8",
    "EXIF:LensModel": "Harbour 24-70mm F2.8", "EXIF:LensMake": "Tidewater",
    "XMP-xmpMM:DocumentID": "xmp.did:0b7e9c1d-4f2a-4c8e-9a51-6d3f2e8b7a10", "XMP:Rating": 3,
}
#: A photo whose camera only its XMP names (XMP:Make beside EXIF's in 228 photo_index rows).
XMP_CAMERA = {"XMP:Make": "Lanternfly", "XMP:Model": "Dory 3", "XMP:Subject": ["Trips/Pier"]}
CLIP_TITLE = "Jetty in the rain"
#: A clip's camera as an Apple phone keeps it: its Keys, which ExifTool answers as QuickTime:Make and QuickTime:Model.
CLIP_FIELDS = {"Keys:Make": "Tidewater", "Keys:Model": "Skiff 8", "XMP-dc:Subject": ["Trips/Pier"],
               "XMP-xmpMM:DocumentID": "xmp.did:5c1a7e2f-8b3d-4e6a-b9c0-2f4d6a8e1b37"}
#: The searches of the gear index (search_index.cameras_with) each case answers.
GEAR_TERMS = ("skiff", "24-70", "dory", "lanternfly")


def older_shape(raw):
    """`raw`, a record ExifTool answered, as the trunk's metadata.structured recorded it until 2026-11-29: each grouped
    key and again under its bare name, the last group answered under a name holding the bare copy."""
    shaped = {}
    for key, value in raw.items():
        shaped[key] = value
        if ":" in key:
            shaped[key.split(":")[-1]] = value
    return shaped


class ALibraryReadByGroupedNames(ALibraryHoldingAClip):
    maxDiff = None

    def setUp(self):
        super().setUp()
        corpus.jpeg(self.photo_path, PHOTO_FIELDS, EXIFTOOL, size=(32, 32))
        corpus.clip(self.clip_path, ["-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=size=160x120:rate=10",
                                     "-t", "1", "-pix_fmt", "yuv420p", "-metadata", "title=" + CLIP_TITLE,
                                     "-metadata", "creation_time=2021-03-05T18:20:00Z"], TOOLS.ffmpeg)
        with ExifToolSession(executable=EXIFTOOL) as et:
            et.set_tags([self.clip_path], tags=CLIP_FIELDS, params=["-overwrite_original"])
        self.xmp_camera_path = corpus.jpeg(os.path.join(self.folder, "dory.jpg"), XMP_CAMERA, EXIFTOOL, size=(32, 32))
        self.files = [self.photo_path, self.clip_path, self.xmp_camera_path]
        self.libraries = {"library": self.vl}

    # ---- the two reads, and the libraries they are recorded in ------------------------------------------------------

    def new_reads(self, *photo_paths):
        """{path key: record} of each, as the indexer reads it now."""
        return {paths.key(record["path"]): record for record in photo_rows.read_whole(EXIFTOOL, photo_paths)}

    def old_reads(self, *photo_paths):
        """{path key: record} of each, as the indexer read it until 2026-11-29: OLD_ASKED, shaped by the old loop."""
        with mock.patch.object(fields, "METADATA_FIELDS", OLD_ASKED):
            records = photo_rows.read_whole(EXIFTOOL, photo_paths)
        return {paths.key(record["path"]): photo_rows.as_read(record["path"], older_shape(
            {key: value for key, value in record["raw_metadata"].items() if key != "SourceFile"}))
            for record in records}

    def library(self, name):
        """A second library of the home, holding the same folder (two libraries holding one folder: F5)."""
        library = ViewLibrary(self, name, home=self.home)
        library.tree("Trips/Coast", "Trips/Harbour", "Trips/Pier")
        self.libraries[name] = library
        return library

    def lay(self, library, records):
        for record in records:
            photo_rows.added(library.conn, record["path"])
            photos.record_indexed(library.conn, record["path"], record)
        library.conn.commit()

    # ---- what every reader reads of a library ---------------------------------------------------------------------

    def opened(self, name, photo_path):
        photo_id = self.libraries[name].rows("SELECT id FROM photos WHERE path = ?", paths.stored(photo_path))[0][0]
        reply = self.client.get("/%s/api/library/photo" % name, query_string={"id": photo_id})
        self.assertEqual(200, reply.status_code, reply.data)
        return reply.get_json()["photo"]

    def read_by_every_reader(self, name, photo_paths=None):
        """{path: what the page, the row and the gear search read of it} in library `name`: the page's record but its
        raw_metadata, the row's tags, captions, people and DocumentID, and the gear searches that find it."""
        library = self.libraries[name]
        read = {}
        for photo_path in photo_paths or self.files:
            page = {key: value for key, value in self.opened(name, photo_path).items() if key != "raw_metadata"}
            row = library.rows("SELECT id, tags, captions, document_id FROM photos WHERE path = ?",
                               paths.stored(photo_path))[0]
            found = [term for term in GEAR_TERMS if row[0] in search_index.cameras_with(library.conn, term)]
            read[paths.key(photo_path)] = dict(page, row_tags=json.loads(row[1]), captions=json.loads(row[2]),
                                               document_id=row[3], found_by=found)
        return read

    # ---- the scenarios --------------------------------------------------------------------------------------------

    def test_an_old_row_and_a_new_read_of_a_photo_and_a_clip_are_read_alike_by_every_reader(self):
        new, old = self.new_reads(*self.files), self.old_reads(*self.files)
        for key, record in new.items():
            with self.subTest(path=os.path.basename(key)):
                self.assertEqual([], [name for name in record["raw_metadata"] if ":" not in name and name != "SourceFile"],
                                 "a read since records grouped names alone")
                bare = [name for name in old[key]["raw_metadata"] if ":" not in name and name != "SourceFile"]
                self.assertTrue(bare, "an old row holds bare keys")
                held = {name.split(":")[-1] for name in old[key]["raw_metadata"] if ":" in name}
                self.assertEqual([], [name for name in bare if name not in held],
                                 "and each beside its grouped name, as every live row holds them")
        self.lay(self.vl, new.values())
        self.lay(self.library("older"), old.values())
        read = self.read_by_every_reader("library")
        self.assertEqual(read, self.read_by_every_reader("older"), "an old row reads as a new read")
        photo, clip, xmp_camera = (read[paths.key(path)] for path in self.files)
        self.assertEqual((TITLE, ["Trips/Harbour"], [TITLE, CAPTION], PHOTO_FIELDS["XMP-xmpMM:DocumentID"]),
                         (photo["title"], photo["tags"], photo["captions"], photo["document_id"]))
        self.assertEqual(("Tidewater Skiff 8", "Tidewater Harbour 24-70mm F2.8", "2019", ["skiff", "24-70"]),
                         (photo["camera"], photo["lens"], photo["year"], photo["found_by"]))
        self.assertEqual((CLIP_TITLE, ["Trips/Pier"], CLIP_FIELDS["XMP-xmpMM:DocumentID"], "2021"),
                         (clip["title"], clip["tags"], clip["document_id"], clip["year"]),
                         "a clip's title in QuickTime alone, its date its QuickTime one")
        self.assertEqual(("Tidewater Skiff 8", ["skiff"]), (clip["camera"], clip["found_by"]),
                         "a clip whose camera only QuickTime names")
        self.assertEqual(("Lanternfly Dory 3", ["dory", "lanternfly"]), (xmp_camera["camera"], xmp_camera["found_by"]),
                         "a photo whose camera only XMP names")

    def test_a_library_whose_index_stopped_part_way_reads_its_old_and_new_rows_alike(self):
        new, old = self.new_reads(*self.files), self.old_reads(*self.files)
        self.lay(self.vl, new.values())
        mixed = self.library("mixed")
        self.lay(mixed, [old[paths.key(self.photo_path)], new[paths.key(self.clip_path)],
                         old[paths.key(self.xmp_camera_path)]])
        self.assertEqual(self.read_by_every_reader("library"), self.read_by_every_reader("mixed"))

    def test_smart_rename_and_the_caption_check_read_a_clip_titled_only_in_quicktime_by_field(self):
        with field_values.opened(EXIFTOOL) as reader:
            self.assertEqual({self.clip_path: CLIP_TITLE, self.photo_path: TITLE},
                             names.read_for_renaming(reader, [self.clip_path, self.photo_path]),
                             "Smart Rename names a clip by its QuickTime title")
        long_title = "Jetty " * 340
        long_clip = os.path.join(self.folder, "long title.mp4")
        corpus.clip(long_clip, ["-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=size=160x120:rate=10", "-t",
                                "1", "-pix_fmt", "yuv420p", "-metadata", "title=" + long_title], TOOLS.ffmpeg)
        with field_values.opened(EXIFTOOL) as reader:
            self.assertIn("2,000 bytes", tagging._caption_problem(reader, long_clip, long_title + "x") or "",
                          "a title over 2,000 bytes is refused")
            self.assertIsNone(tagging._caption_problem(reader, long_clip, long_title.strip()),
                              "unless the clip holds it already, in its QuickTime title")

    def test_a_save_its_undo_and_a_bulk_tag_on_an_old_row_leave_every_reader_as_a_fresh_read(self):
        self.lay(self.vl, self.old_reads(self.photo_path).values())
        self.assertIn("Subject", json.loads(self.vl.rows("SELECT raw_metadata FROM photos")[0][0]), "an old row")
        reply = self.post("photos/write", {"op": "tags", "changes": {self.photo_path: {"add": ["Trips/Pier"]}}})
        self.assertEqual((200, True), (reply.status_code, reply.get_json()["success"]), reply.get_json())
        self.assert_reads_as_a_fresh_read("fresh_after_a_bulk_tag", ["Trips/Harbour", "Trips/Pier"], TITLE)
        record = self.opened("library", self.photo_path)
        reply = self.post("photos/write", page_writes.save(self.vl.library, **{
            "path": record["path"], "title": "Slipway at first light", "tags": record["tags"] + ["Trips/Coast"],
            "stamp": {"mtime": record["mtime"], "size": record["size"]},
            "base": {"tags": record["tags"], "title": record["title"]}}))
        self.assertEqual((200, True), (reply.status_code, reply.get_json()["success"]), reply.get_json())
        self.assert_reads_as_a_fresh_read("fresh_after_the_save", ["Trips/Coast", "Trips/Harbour", "Trips/Pier"],
                                          "Slipway at first light")
        change = self.vl.rows("SELECT MAX(change_id) FROM change_files")[0][0]
        rehearsal = self.post("history/%d/undo" % change, {})
        self.assertEqual((200, []), (rehearsal.status_code, rehearsal.get_json()["differences"]), rehearsal.data)
        reply = self.post("history/%d/undo" % change, {"apply": True})
        self.assertEqual((200, 1, []), (reply.status_code, reply.get_json()["changed"], reply.get_json()["errors"]))
        self.assert_reads_as_a_fresh_read("fresh_after_the_undo", ["Trips/Harbour", "Trips/Pier"], TITLE)

    # ---- the old rows stripped of their bare keys (B2) -------------------------------------------------------------

    def strip(self, library, apply):
        """(whether it went as asked, the lines it said) of scripts/strip_bare_keys.py run on `library`."""
        said = []
        return strip_bare_keys.run(library.path, apply, out=said.append), said

    def raw_of(self, library):
        return {paths.key(path): json.loads(raw) for path, raw in library.rows("SELECT path, raw_metadata FROM photos")}

    def test_an_old_row_stripped_holds_what_a_read_since_records_and_a_second_run_strips_nothing(self):
        new, old = self.new_reads(*self.files), self.old_reads(*self.files)
        self.lay(self.library("fresh"), new.values())
        self.lay(self.vl, old.values())
        other = self.library("other")
        self.lay(other, old.values())
        before = self.raw_of(self.vl)
        ok, said = self.strip(self.vl, apply=False)
        self.assertTrue(ok, said)
        self.assertRegex(said[0], r"^library: 3 row\(s\) left to strip \(.*bare keys \d+", said)
        self.assertNotIn("read otherwise", said[0], "no reader reads a stripped key")
        self.assertEqual("Rehearsed 1 page(s) of 1: each undo restored its rows exactly.", said[1], said)
        self.assertEqual(before, self.raw_of(self.vl), "a dry run writes nothing")
        ok, said = self.strip(self.vl, apply=True)
        self.assertTrue(ok, said)
        self.assertRegex(said[-2], r"^wrote 3 row\(s\), change \d+ \(one line of History\)\.$", said)
        self.assertEqual("Read again: 0 row(s) left to strip.", said[-1], said)
        def but_source(raw):
            return {key: value for key, value in raw.items() if key != "SourceFile"}

        stripped = self.raw_of(self.vl)
        self.assertEqual({key: but_source(record["raw_metadata"]) for key, record in new.items()},
                         {key: but_source(raw) for key, raw in stripped.items()},
                         "each row holds what a read since records, its grouped keys as they were")
        self.assertEqual({key: raw["SourceFile"] for key, raw in before.items()},
                         {key: raw["SourceFile"] for key, raw in stripped.items()}, "and its SourceFile as it held it")
        self.assertEqual(self.read_by_every_reader("fresh"), self.read_by_every_reader("library"),
                         "and reads as one: page, row, word index and gear search")
        self.assertEqual(before, self.raw_of(other), "a second library holding the folder is its own: left as it was")
        self.assertEqual((True, ["library: 0 row(s) left to strip.", "Rehearsed 0 page(s) of 0: each undo restored "
                                 "its rows exactly."]), self.strip(self.vl, apply=False), "a second run strips nothing")
        (change,) = self.vl.rows("SELECT id FROM changes WHERE operation = ?", refresh_rows.STRIP_OPERATION)[0]
        reply = self.post("history/%d/undo" % change, {"apply": True})
        self.assertEqual((200, []), (reply.status_code, reply.get_json()["errors"]), reply.data)
        self.assertEqual(before, self.raw_of(self.vl), "undone from History, each row holds its old keys again")

    def test_a_strip_stopped_part_way_or_beside_a_save_and_a_bulk_tag_is_finished_by_the_next_run(self):
        old = self.old_reads(*self.files)
        clip, photo, xmp_camera = (paths.key(path) for path in (self.clip_path, self.photo_path, self.xmp_camera_path))
        self.lay(self.vl, [old[clip], old[photo], old[xmp_camera]])
        written = []

        def ctrl_c_at_the_second_page(step):
            if step == "forward written":
                written.append(step)
                if len(written) == 2:
                    raise KeyboardInterrupt

        with mock.patch.object(journal, "_reached", side_effect=ctrl_c_at_the_second_page), \
                self.assertRaises(KeyboardInterrupt):
            refresh_rows.strip_bare_keys(self.vl.library, apply=True, page=1)
        self.assertEqual(2, refresh_rows.strip_planned(self.vl.library)["rows"], "the first page kept, the second not")
        ok, said = self.strip(self.vl, apply=False)
        self.assertTrue(said[0].startswith("library: 2 row(s) left to strip"), said)

        record = self.opened("library", self.xmp_camera_path)
        reply = self.post("photos/write", page_writes.save(self.vl.library, **{
            "path": record["path"], "title": "Dory at the pier", "tags": record["tags"],
            "stamp": {"mtime": record["mtime"], "size": record["size"]},
            "base": {"tags": record["tags"], "title": record["title"]}}))
        self.assertEqual((200, True), (reply.status_code, reply.get_json()["success"]), reply.get_json())
        real_page, tagged = refresh_rows._strip_page, []

        def bulk_tagged_meanwhile(library, after, page):
            found = real_page(library, after, page)
            if found[1] and not tagged:
                tagged.append(self.post("photos/write", {"op": "tags", "changes": {self.photo_path: {"add": ["Trips/Pier"]}}}))
            return found

        with mock.patch.object(refresh_rows, "_strip_page", side_effect=bulk_tagged_meanwhile):
            ok, said = self.strip(self.vl, apply=True)
        self.assertEqual((200, True), (tagged[0].status_code, tagged[0].get_json()["success"]), tagged[0].get_json())
        photo_id = self.vl.rows("SELECT id FROM photos WHERE path = ?", paths.stored(self.photo_path))[0][0]
        self.assertFalse(ok, said)
        self.assertEqual(["library: 1 row(s) left to strip", "Skipped photos %d: not what the plan read: raw_metadata "
                          "changed" % photo_id, "wrote 0 row(s).", "Read again: 1 row(s) left to strip"],
                         [line.split(" (")[0].rstrip(".") if index in (0, 3) else line for index, line in enumerate(said)],
                         "the save read its photo back by grouped names; the bulk tag kept the bare keys and is skipped")
        ok, said = self.strip(self.vl, apply=True)
        self.assertTrue(ok, said)
        self.assertEqual("Read again: 0 row(s) left to strip.", said[-1], said)
        self.assertEqual(["Trips/Harbour", "Trips/Pier"], sorted(self.opened("library", self.photo_path)["tags"]),
                         "the bulk tag kept")
        self.assertEqual([], [key for raw in self.raw_of(self.vl).values() for key in raw
                              if ":" not in key and key != "SourceFile"])

    def assert_reads_as_a_fresh_read(self, name, tags, title):
        fresh = self.new_reads(self.photo_path)
        self.lay(self.library(name), fresh.values())
        read = self.read_by_every_reader("library", [self.photo_path])
        self.assertEqual(self.read_by_every_reader(name, [self.photo_path]), read)
        self.assertEqual((sorted(tags), title), (sorted(read[paths.key(self.photo_path)]["tags"]),
                                                 read[paths.key(self.photo_path)]["title"]))
        held = json.loads(self.vl.rows("SELECT raw_metadata FROM photos")[0][0])
        self.assertEqual({key: value for key, value in fresh[paths.key(self.photo_path)]["raw_metadata"].items()
                          if key != "SourceFile"},
                         {key: value for key, value in held.items() if fields.scan_reads(key)},
                         "every key a read since asks, as it records it (a bare key, or a Composite:LensID no read "
                         "asks now, left: no reader reads it)")


if __name__ == "__main__":
    unittest.main()
