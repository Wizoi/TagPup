"""The owner hands TagPup a Google Takeout export of Google Photos, as Google gives it (the .zip or .tgz parts, or the
folder they were unpacked into), and each photo and video comes out once, with the date, place and description it was
taken with: the file's own where it holds them, the JSON beside it only where it does not (F18;
tagpup.services.sources.takeout; docs/plans/event-gathering.md, T1).

The export is built here, small and synthetic (fictional names, tiny JPEGs made with Pillow, a clip made of its boxes as
tests/test_a_clips_fields_read_from_its_boxes.py makes one), holding each of Google's naming quirks: the sidecar's
`.supplemental-metadata.json` and the older `.json`, its name cut at 46 and at 51 characters, `name(1).jpg` paired with
`name.jpg(1).json`, an `-edited` copy, a Live photo's video beside its HEIC, an album repeating a year folder's photo; and
what goes wrong: a file and a JSON each left alone, a JSON that does not parse, a zip part cut short, a tgz cut short.
"""
import datetime
import io
import json
import os
import random
import struct
import tarfile
import tempfile
import time
import unittest
import zipfile
from unittest import mock

from PIL import Image

from tagpup.core import dates
from tagpup.services.sources import takeout

YEAR = "Takeout/Google Photos/Photos from 2019/"
ALBUM = "Takeout/Google Photos/Lake Weekend/"


def utc(seconds):
    return datetime.datetime.fromtimestamp(seconds, datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def local_as_utc(*when):
    """A date a file holds with no zone, as the reader takes it: this PC's local time."""
    return datetime.datetime(*when).astimezone(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def xmp(description):
    return ("<x:xmpmeta xmlns:x='adobe:ns:meta/'><rdf:RDF xmlns:rdf='http://www.w3.org/1999/02/22-rdf-syntax-ns#'>"
            "<rdf:Description rdf:about='' xmlns:dc='http://purl.org/dc/elements/1.1/'><dc:description><rdf:Alt>"
            "<rdf:li xml:lang='x-default'>" + description + "</rdf:li></rdf:Alt></dc:description></rdf:Description>"
            "</rdf:RDF></x:xmpmeta>").encode("utf-8")


def jpeg(shade, taken=None, place=None, description=None):
    """A tiny JPEG of its own bytes (`shade`), holding an EXIF DateTimeOriginal, a GPS position, an XMP description."""
    picture = Image.new("RGB", (8 + shade % 5, 6), (shade % 256, 40, 90))
    exif = Image.Exif()
    if taken:
        exif.get_ifd(0x8769)[0x9003] = taken
    if place:
        gps = exif.get_ifd(0x8825)
        gps[1], gps[2], gps[3], gps[4] = "N", (place[0], 0.0, 0.0), "W", (place[1], 0.0, 0.0)
    out = io.BytesIO()
    options = {"exif": exif.tobytes()} if taken or place else {}
    if description:
        options["xmp"] = xmp(description)
    picture.save(out, "JPEG", **options)
    return out.getvalue()


def box(kind, payload=b""):
    return struct.pack(">I", 8 + len(payload)) + kind.encode("latin-1") + payload


def full(kind, payload):
    return box(kind, bytes(4) + payload)


def clip(seconds=0, filler=64):
    """An .mp4 of boxes alone; `seconds` its QuickTime dates since 1904 (0: none, as a phone's motion clip may hold)."""
    return (box("ftyp", b"mp42\0\0\0\0isommp42")
            + box("moov", full("mvhd", struct.pack(">II", seconds, seconds) + bytes(92))
                  + box("trak", full("tkhd", struct.pack(">II", seconds, seconds) + bytes(72))
                        + box("mdia", full("mdhd", struct.pack(">II", seconds, seconds) + bytes(12))
                              + full("hdlr", bytes(4) + b"vide" + bytes(12)))))
            + box("mdat", random.Random(filler).randbytes(filler)))


def since_1904(*when):
    """A UTC time as QuickTime keeps it: seconds since 1904."""
    return int((datetime.datetime(*when, tzinfo=datetime.timezone.utc)
                - datetime.datetime(1904, 1, 1, tzinfo=datetime.timezone.utc)).total_seconds())


def sidecar(title, seconds, place=None, description="", url=None):
    held = {"title": title, "description": description,
            "photoTakenTime": {"timestamp": str(seconds), "formatted": "fictional"},
            "creationTime": {"timestamp": str(seconds + 3600)},
            "url": url or "https://photos.google.com/photo/" + title.replace(" ", "-")}
    if place:
        held["geoData"] = {"latitude": place[0], "longitude": place[1], "altitude": 0.0}
    return json.dumps(held).encode("utf-8")


#: Two long names, their JSONs' names cut by Google at 51 and at 46 characters.
LONG_51 = "Grandma Odile reading to the twins at dusk.jpg"
LONG_46 = "Uncle Bertram flipping pancakes on the deck.jpg"
JULY_2018, MAY_2019, JUNE_2019, AUGUST_2019 = 1530000000, 1557000000, 1560000000, 1565000000


def export():
    """{path in the export: bytes}: every quirk, once."""
    first = jpeg(1, taken="2019:07:14 10:22:31")
    return {
        # Exif wins: the file says 14 July 2019, its JSON says July 2018; the place and the description only the JSON has.
        YEAR + "IMG_0001.jpg": first,
        YEAR + "IMG_0001.jpg.supplemental-metadata.json": sidecar("IMG_0001.jpg", JULY_2018, (47.5, -122.25),
                                                                  "Picnic at the lake"),
        # Its edited copy shares its JSON.
        YEAR + "IMG_0001-edited.jpg": jpeg(2),
        # No date of its own: the JSON's, by its older name.
        YEAR + "IMG_0002.jpg": jpeg(3),
        YEAR + "IMG_0002.jpg.json": sidecar("IMG_0002.jpg", MAY_2019),
        # The file holds a place and a description: they win over the JSON's.
        YEAR + "IMG_0005.jpg": jpeg(4, place=(40.0, 74.0), description="Sandcastle contest"),
        YEAR + "IMG_0005.jpg.supplemental-metadata.json": sidecar("IMG_0005.jpg", JUNE_2019, (1.0, 2.0), "Not this"),
        # Two uploads of one name: name(1).jpg is paired with the JSON of the same counter.
        YEAR + "IMG_0003.jpg": jpeg(5),
        YEAR + "IMG_0003(1).jpg": jpeg(6),
        YEAR + "IMG_0003.jpg.supplemental-metadata.json": sidecar("IMG_0003.jpg", MAY_2019, url="u-3"),
        YEAR + "IMG_0003.jpg.supplemental-metadata(1).json": sidecar("IMG_0003.jpg", AUGUST_2019, url="u-3b"),
        # A Live photo: the library keeps no HEIC, its video takes the still's JSON.
        YEAR + "IMG_0004.HEIC": b"\0\0\0\x18ftypheic" + bytes(32),
        YEAR + "IMG_0004.MP4": clip(),
        YEAR + "IMG_0004.HEIC.supplemental-metadata.json": sidecar("IMG_0004.HEIC", JUNE_2019),
        # The JSON names cut at 51 and at 46 characters.
        YEAR + LONG_51: jpeg(7),
        YEAR + (LONG_51 + takeout.SUPPLEMENTAL)[:46] + ".json": sidecar(LONG_51, JUNE_2019),
        YEAR + LONG_46: jpeg(8),
        YEAR + (LONG_46 + takeout.SUPPLEMENTAL)[:41] + ".json": sidecar(LONG_46, AUGUST_2019),
        # Left alone: a file with no JSON, a JSON with no file, a JSON that does not parse.
        YEAR + "lonely.jpg": jpeg(9),
        YEAR + "ghost.jpg.supplemental-metadata.json": sidecar("ghost.jpg", MAY_2019),
        YEAR + "broken.jpg": jpeg(10),
        YEAR + "broken.jpg.supplemental-metadata.json": b"{not json",
        # An album repeats IMG_0001 (the same bytes, its own JSON) and holds the album's metadata.json.
        ALBUM + "IMG_0001.jpg": first,
        ALBUM + "IMG_0001.jpg.supplemental-metadata.json": sidecar("IMG_0001.jpg", JULY_2018, (47.5, -122.25),
                                                                   "Picnic at the lake"),
        ALBUM + "metadata.json": json.dumps({"title": "Lake Weekend", "description": "", "access": "protected"}
                                            ).encode("utf-8"),
        "Takeout/archive_browser.html": b"<html></html>",
    }


def write_zip(path, members):
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in members.items():
            archive.writestr(name, data)


def write_tgz(path, members):
    with tarfile.open(path, "w:gz") as archive:
        for name, data in members.items():
            info = tarfile.TarInfo(name)
            info.size, info.mtime = len(data), 1560000000
            archive.addfile(info, io.BytesIO(data))


class ATakeoutExport(unittest.TestCase):
    def setUp(self):
        held = tempfile.TemporaryDirectory()
        self.addCleanup(held.cleanup)
        self.root = held.name
        self.work = os.path.join(self.root, "work")
        os.mkdir(self.work)

    def read(self, parts):
        reading = takeout.read(parts, self.work)
        items = list(reading)
        return reading, {item.member.split(": ", 1)[1].rpartition("/")[2]: item for item in items}, items

    def unpacked(self, members):
        folder = os.path.join(self.root, "unpacked")
        for name, data in members.items():
            path = os.path.join(folder, *name.split("/"))
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as handle:
                handle.write(data)
        return folder

    def assert_the_whole_export_read(self, reading, items, listed, short=False):
        """`short`: a part was read short, so the Live photo's video, holding no JSON, is left unpaired (it could be
        another camera's whose JSON was in what was lost)."""
        # Each kept photo and video once: the album's copy of IMG_0001 is not another item, the HEIC not one at all.
        self.assertEqual(sorted(["IMG_0001.jpg", "IMG_0001-edited.jpg", "IMG_0002.jpg", "IMG_0005.jpg", "IMG_0003.jpg",
                                 "IMG_0003(1).jpg", "IMG_0004.MP4", LONG_51, LONG_46, "lonely.jpg", "broken.jpg"]),
                         sorted(items))
        self.assertEqual(11, len(listed))
        first = items["IMG_0001.jpg"]
        # Exif wins: the file's date, though its JSON says a year before; the JSON fills what the file lacks.
        self.assertEqual((local_as_utc(2019, 7, 14, 10, 22, 31), takeout.FROM_FILE), (first.taken_at, first.taken_from))
        self.assertEqual((47.5, -122.25, takeout.FROM_SIDECAR), (first.latitude, first.longitude, first.place_from))
        self.assertEqual(("Picnic at the lake", takeout.FROM_SIDECAR), (first.description, first.description_from))
        self.assertIn("Photos from 2019", first.member)
        self.assertEqual(("Lake Weekend",), first.albums)
        self.assertEqual(("photo", "IMG_0001.jpg"), (first.kind, first.original_name))
        self.assertEqual((8 + 1, 6), (first.width, first.height))
        self.assertIsNotNone(first.remote_id)
        edited = items["IMG_0001-edited.jpg"]
        self.assertEqual(("IMG_0001.jpg", utc(JULY_2018), takeout.FROM_SIDECAR, None),
                         (edited.edited_of, edited.taken_at, edited.taken_from, edited.remote_id))
        self.assertEqual((utc(MAY_2019), takeout.FROM_SIDECAR), (items["IMG_0002.jpg"].taken_at,
                                                                  items["IMG_0002.jpg"].taken_from))
        fifth = items["IMG_0005.jpg"]
        self.assertEqual((40.0, -74.0, takeout.FROM_FILE), (fifth.latitude, fifth.longitude, fifth.place_from))
        self.assertEqual(("Sandcastle contest", takeout.FROM_FILE), (fifth.description, fifth.description_from))
        self.assertEqual((utc(MAY_2019), "u-3", "IMG_0003.jpg"),
                         (items["IMG_0003.jpg"].taken_at, items["IMG_0003.jpg"].remote_id,
                          items["IMG_0003.jpg"].original_name))
        self.assertEqual((utc(AUGUST_2019), "u-3b"), (items["IMG_0003(1).jpg"].taken_at,
                                                      items["IMG_0003(1).jpg"].remote_id))
        motion = items["IMG_0004.MP4"]
        self.assertEqual(("video", None, None, None, None) if short else
                         ("video", "IMG_0004.HEIC", utc(JUNE_2019), takeout.FROM_SIDECAR, None),
                         (motion.kind, motion.motion_of, motion.taken_at, motion.taken_from, motion.remote_id))
        self.assertEqual(utc(JUNE_2019), items[LONG_51].taken_at)
        self.assertEqual(utc(AUGUST_2019), items[LONG_46].taken_at)
        # What was left alone is said, by where it is.
        self.assertEqual([("lonely.jpg", None), ("broken.jpg", None)],
                         [(name, items[name].taken_at) for name in ("lonely.jpg", "broken.jpg")])
        self.assertEqual(["IMG_0004.MP4"] * short + ["broken.jpg", "lonely.jpg"],
                         sorted(where.rpartition("/")[2] for where in reading.unpaired_files))
        self.assertEqual(["ghost.jpg.supplemental-metadata.json"],
                         [where.rpartition("/")[2] for where in reading.unpaired_sidecars])
        self.assertEqual(["IMG_0004.HEIC", "archive_browser.html"],
                         sorted(where.rpartition("/")[2] for where in reading.not_kept))
        self.assertEqual(1, len([problem for problem in reading.problems if "broken.jpg.supplemental-metadata.json"
                                 in problem and "does not parse" in problem]), reading.problems)
        self.assertEqual((utc(JULY_2018), utc(AUGUST_2019)),
                         (reading.first_taken, reading.last_taken))

    def test_an_unpacked_export_reads_every_quirk_and_says_what_it_left(self):
        folder = self.unpacked(export())
        reading, items, listed = self.read([folder])
        self.assert_the_whole_export_read(reading, items, listed)
        self.assertEqual([], [problem for problem in reading.problems if "does not parse" not in problem])
        # An unpacked item is read where it is: nothing copied.
        self.assertTrue(items["IMG_0002.jpg"].path.startswith(folder))
        self.assertEqual([], os.listdir(self.work))

    def test_zip_parts_with_an_item_in_one_and_its_json_in_another_and_a_part_cut_short(self):
        members = export()
        jsons = {name: data for name, data in members.items() if name.endswith(".json")}
        files = {name: data for name, data in members.items() if not name.endswith(".json")}
        one, two, three = (os.path.join(self.root, "takeout-20261215T000000Z-00%d.zip" % n) for n in (1, 2, 3))
        write_zip(one, files)
        write_zip(two, jsons)
        write_zip(three, {YEAR + "IMG_0099.jpg": jpeg(99)})
        with open(three, "r+b") as handle:
            handle.truncate(os.path.getsize(three) // 2)
        reading, items, listed = self.read([three, one, two])
        self.assert_the_whole_export_read(reading, items, listed, short=True)
        cut = [problem for problem in reading.problems if "does not parse" not in problem]
        self.assertEqual(1, len(cut), reading.problems)
        self.assertTrue(cut[0].startswith(os.path.basename(three) + ": not a whole zip"), cut)
        self.assertTrue(items["IMG_0002.jpg"].sidecar.startswith(os.path.basename(two)))
        # Every copy made to read an item is gone once the reading ends.
        self.assertEqual([], os.listdir(self.work))

    def test_a_zip_and_a_folder_given_at_its_google_photos_folder_pair_across(self):
        members = export()
        jsons = os.path.join(self.root, "takeout-002.zip")
        write_zip(jsons, {name: data for name, data in members.items() if name.endswith(".json")})
        folder = self.unpacked({name: data for name, data in members.items() if not name.endswith(".json")})
        reading, items, listed = self.read([os.path.join(folder, "Takeout", "Google Photos"), jsons])
        self.assertEqual(11, len(listed))
        self.assertEqual(["broken.jpg", "lonely.jpg"],
                         sorted(where.rpartition("/")[2] for where in reading.unpaired_files))
        self.assertEqual(["ghost.jpg.supplemental-metadata.json"],
                         [where.rpartition("/")[2] for where in reading.unpaired_sidecars])
        self.assertEqual(("IMG_0004.HEIC", utc(MAY_2019)), (items["IMG_0004.MP4"].motion_of,
                                                            items["IMG_0002.jpg"].taken_at))

    def test_a_zip_part_whose_file_fails_its_check_names_it_and_reads_the_rest(self):
        archive = os.path.join(self.root, "takeout-001.zip")
        damaged, sound = jpeg(70, taken="2019:09:01 12:00:00"), jpeg(71, taken="2019:09:02 12:00:00")
        with zipfile.ZipFile(archive, "w", zipfile.ZIP_STORED) as written:
            written.writestr(YEAR + "IMG_0070.jpg", damaged)
            written.writestr(YEAR + "IMG_0071.jpg", sound)
        with open(archive, "r+b") as handle:
            held = handle.read()
            at = held.index(damaged) + len(damaged) // 2
            handle.seek(at)
            handle.write(bytes([held[at] ^ 0xFF]))
        reading, items, _ = self.read([archive])
        self.assertEqual(["IMG_0071.jpg"], sorted(items))
        self.assertEqual(1, len(reading.problems), reading.problems)
        self.assertIn("IMG_0070.jpg could not be read", reading.problems[0])
        self.assertEqual([], os.listdir(self.work))

    def test_a_year_folders_copy_damaged_is_read_from_the_albums(self):
        archive = os.path.join(self.root, "takeout-001.zip")
        whole = jpeg(70, taken="2019:09:01 12:00:00")
        with zipfile.ZipFile(archive, "w", zipfile.ZIP_STORED) as written:
            written.writestr(YEAR + "IMG_0070.jpg", whole)
            written.writestr(ALBUM + "IMG_0070.jpg", whole)
        with open(archive, "r+b") as handle:
            held = handle.read()
            at = held.index(whole) + len(whole) // 2
            handle.seek(at)
            handle.write(bytes([held[at] ^ 0xFF]))
        reading, items, listed = self.read([archive])
        self.assertEqual(1, len(listed))
        self.assertEqual((ALBUM + "IMG_0070.jpg", ("Lake Weekend",), local_as_utc(2019, 9, 1, 12, 0, 0)),
                         (items["IMG_0070.jpg"].member.split(": ", 1)[1], items["IMG_0070.jpg"].albums,
                          items["IMG_0070.jpg"].taken_at))
        self.assertEqual(1, len(reading.problems), reading.problems)
        self.assertIn("Photos from 2019/IMG_0070.jpg could not be read", reading.problems[0])
        self.assertEqual([], os.listdir(self.work))

    def test_what_the_trash_holds_is_not_read_and_the_archive_is(self):
        archive = os.path.join(self.root, "takeout-001.zip")
        write_zip(archive, {"Takeout/Google Photos/Trash/IMG_0090.jpg": jpeg(90),
                            "Takeout/Google Photos/Trash/IMG_0090.jpg.supplemental-metadata.json":
                                sidecar("IMG_0090.jpg", MAY_2019),
                            "Takeout/Google Photos/Archive/IMG_0091.jpg": jpeg(91),
                            "Takeout/Google Photos/Archive/IMG_0091.jpg.supplemental-metadata.json":
                                sidecar("IMG_0091.jpg", JUNE_2019)})
        reading, items, _ = self.read([archive])
        self.assertEqual({"IMG_0091.jpg": utc(JUNE_2019)}, {name: item.taken_at for name, item in items.items()})
        self.assertEqual(["Trash/IMG_0090.jpg"], [where.split("Google Photos/")[1] for where in reading.not_kept])
        self.assertEqual(([], []), (reading.unpaired_files, reading.unpaired_sidecars))

    def test_a_tgz_export_and_a_tgz_part_cut_short_keeps_what_came_before_the_cut(self):
        whole = os.path.join(self.root, "takeout-001.tgz")
        write_tgz(whole, export())
        early = jpeg(50, taken="2019:08:01 09:00:00")
        cut = os.path.join(self.root, "takeout-002.tgz")
        write_tgz(cut, {YEAR + "IMG_0050.jpg": early, YEAR + "IMG_0051.mp4": clip(filler=400000)})
        with open(cut, "r+b") as handle:
            handle.truncate(os.path.getsize(cut) * 2 // 3)
        reading, items, listed = self.read([whole, cut])
        # What the cut part held before its cut is read; what it cut off is not, and the cut is said once.
        self.assertEqual((local_as_utc(2019, 8, 1, 9, 0, 0), takeout.FROM_FILE),
                         (items["IMG_0050.jpg"].taken_at, items["IMG_0050.jpg"].taken_from))
        self.assertNotIn("IMG_0051.mp4", items)
        said = [problem for problem in reading.problems if "does not parse" not in problem]
        self.assertEqual(1, len(said), reading.problems)
        self.assertTrue(said[0].startswith("takeout-002.tgz: cut short"), said)
        # The whole part reads as the unpacked export does.
        self.assertEqual(12, len(listed))
        self.assertEqual((local_as_utc(2019, 7, 14, 10, 22, 31), ("Lake Weekend",)),
                         (items["IMG_0001.jpg"].taken_at, items["IMG_0001.jpg"].albums))
        # A part cut short: a video with no JSON may be another camera's whose JSON was cut off, and is not dated
        # by the still beside it.
        self.assertEqual((None, None), (items["IMG_0004.MP4"].motion_of, items["IMG_0004.MP4"].taken_at))
        self.assertEqual(["ghost.jpg.supplemental-metadata.json"],
                         [where.rpartition("/")[2] for where in reading.unpaired_sidecars])
        self.assertEqual([], os.listdir(self.work))

    def test_one_item_at_a_time_is_held_in_the_work_folder(self):
        archive = os.path.join(self.root, "takeout-001.zip")
        write_zip(archive, export())
        seen = []
        for item in takeout.read([archive], self.work):
            for earlier in seen:
                self.assertFalse(os.path.exists(earlier) and earlier != item.path, earlier)
            self.assertEqual([os.path.basename(item.path)], os.listdir(self.work))
            seen.append(item.path)
        self.assertEqual([], os.listdir(self.work))
        # A reading left part way (the owner closed the page) leaves nothing either.
        reading = iter(takeout.read([archive], self.work))
        next(reading)
        reading.close()
        self.assertEqual([], os.listdir(self.work))

    def test_in_the_gatherings_zone_a_photos_own_date_moves_and_a_clips_utc_header_does_not(self):
        archive = os.path.join(self.root, "takeout-001.zip")
        write_zip(archive, {YEAR + "VID_0001.mp4": clip(since_1904(2019, 7, 14, 18, 30, 0)),
                            YEAR + "IMG_0001.jpg": jpeg(1, taken="2019:07:14 10:22:31")})
        tokyo = datetime.timezone(datetime.timedelta(hours=9))
        # This PC may hold no time zone data (its Python reads none from Windows): the zone's name stands for +09:00.
        with mock.patch.object(dates.zoneinfo, "ZoneInfo", lambda name: tokyo):
            items = {item.original_name: item.taken_at for item in takeout.read([archive], self.work, "Asia/Tokyo")}
        self.assertEqual({"VID_0001.mp4": "2019-07-14T18:30:00Z", "IMG_0001.jpg": "2019-07-14T01:22:31Z"}, items)

    def test_a_zone_this_pc_does_not_know_is_refused_before_anything_is_read(self):
        archive = os.path.join(self.root, "takeout-001.zip")
        write_zip(archive, export())
        for zone in ("Nowhere/Zone", "", "  ", "../x"):
            with self.assertRaises(ValueError) as refused:
                takeout.read([archive], self.work, zone)
            self.assertIn("time zone", str(refused.exception))
        self.assertEqual([], os.listdir(self.work))

    def test_a_copy_still_held_open_and_two_readings_into_one_work_folder(self):
        archive = os.path.join(self.root, "takeout-001.zip")
        write_zip(archive, export())
        # The caller keeps each item's file open while it asks for the next: the reading goes on and says so.
        held = []
        try:
            reading = takeout.read([archive], self.work)
            for item in reading:
                held.append(open(item.path, "rb"))
            self.assertEqual(11, len(held))
            stuck = [problem for problem in reading.problems if "still holds it open" in problem]
            self.assertEqual(11, len(stuck), reading.problems)
        finally:
            for handle in held:
                handle.close()
        for name in os.listdir(self.work):
            os.remove(os.path.join(self.work, name))
        # Two readings at once into one work folder: each its own copies.
        first, second = iter(takeout.read([archive], self.work)), iter(takeout.read([archive], self.work))
        for one, two in zip(first, second):
            self.assertNotEqual(one.path, two.path)
            self.assertEqual(sorted([os.path.basename(one.path), os.path.basename(two.path)]),
                             sorted(os.listdir(self.work)))
        first.close()
        second.close()
        self.assertEqual([], os.listdir(self.work))

    def test_an_unpacked_item_is_read_where_the_listing_found_it_whatever_the_slashes(self):
        folder = self.unpacked({YEAR + "IMG_0002.jpg": jpeg(3), YEAR + "IMG_0002.jpg.json": sidecar("IMG_0002.jpg", MAY_2019)})
        _, items, _ = self.read([folder.replace(os.sep, "/") + "/"])
        self.assertEqual(os.path.join(folder, "Takeout", "Google Photos", "Photos from 2019", "IMG_0002.jpg"),
                         items["IMG_0002.jpg"].path)

    def test_a_json_cut_by_google_pairs_only_the_file_its_title_names_and_a_tie_pairs_neither(self):
        twin_a, twin_b = ("Our long summer holiday at the seaside with the cousins, part %s.jpg" % part for part in "AB")
        cut_a, cut_b = ((name + takeout.SUPPLEMENTAL)[:46] + ".json" for name in (twin_a, twin_b))
        self.assertEqual(cut_a, cut_b)
        self.assertEqual({}, takeout.pair([twin_a, twin_b], {cut_a: None}))
        self.assertEqual({twin_b: (cut_a, None)}, takeout.pair([twin_a, twin_b], {cut_a: twin_b}))

    def test_a_name_uploaded_with_a_counter_or_edited_in_it_keeps_its_own_json(self):
        own = takeout.SUPPLEMENTAL + ".json"
        self.assertEqual({"Screenshot (1).png": ("Screenshot (1).png" + own, None)},
                         takeout.pair(["Screenshot (1).png"], {"Screenshot (1).png" + own: "Screenshot (1).png"}))
        # Beside Google's own duplicate: each its JSON, the literal name's by its name, Google's by its counter.
        self.assertEqual({"photo(1).jpg": ("photo(1).jpg.json", None), "photo.jpg": ("photo.jpg.json", None)},
                         takeout.pair(["photo(1).jpg", "photo.jpg"],
                                      {"photo(1).jpg.json": "photo(1).jpg", "photo.jpg.json": "photo.jpg"}))
        self.assertEqual({"photo.jpg": ("photo.jpg.json", None), "photo(1).jpg": ("photo.jpg(1).json", None)},
                         takeout.pair(["photo(1).jpg", "photo.jpg"],
                                      {"photo.jpg(1).json": "photo.jpg", "photo.jpg.json": "photo.jpg"}))
        # An -edited name uploaded so is an item of its own, edited from nothing.
        archive = os.path.join(self.root, "takeout-001.zip")
        write_zip(archive, {YEAR + "sunset-edited.jpg": jpeg(20),
                            YEAR + "sunset-edited.jpg" + own: sidecar("sunset-edited.jpg", MAY_2019, url="u-s")})
        reading, items, _ = self.read([archive])
        sunset = items["sunset-edited.jpg"]
        self.assertEqual((utc(MAY_2019), None, "u-s", []),
                         (sunset.taken_at, sunset.edited_of, sunset.remote_id, reading.unpaired_files))

    def test_cut_json_names_told_apart_by_a_counter_and_a_title_with_an_apostrophe(self):
        twin_a, twin_b = ("Screenshot_20190714-102231_Some Long App Name Here %s.jpg" % part for part in "AB")
        cut = (twin_a + takeout.SUPPLEMENTAL)[:46]
        self.assertEqual({twin_a: (cut + ".json", None), twin_b: (cut + "(1).json", None)},
                         takeout.pair([twin_a, twin_b], {cut + ".json": twin_a, cut + "(1).json": twin_b}))
        # Google's own duplicate of one long name: the counter still decides.
        long = LONG_46
        counted = long[:-4] + "(1).jpg"
        long_cut = (long + takeout.SUPPLEMENTAL)[:41]
        self.assertEqual({long: (long_cut + ".json", None), counted: (long_cut + "(1).json", None)},
                         takeout.pair([long, counted], {long_cut + ".json": long, long_cut + "(1).json": long}))
        titled = "Nana's birthday party at the lake house 2019 no 1.jpg"
        on_disk = titled.replace("'", "_")
        cut_name = (on_disk + takeout.SUPPLEMENTAL)[:46] + ".json"
        self.assertEqual({on_disk: (cut_name, None)}, takeout.pair([on_disk], {cut_name: titled}))

    def test_with_a_part_cut_short_a_long_name_never_takes_its_twins_cut_json(self):
        long_cut = (LONG_46 + takeout.SUPPLEMENTAL)[:41]
        one, three = (os.path.join(self.root, "takeout-00%d.zip" % n) for n in (1, 3))
        # The second upload of the same name, LONG(1).jpg, and the first's JSON were in the part cut short.
        write_zip(one, {YEAR + LONG_46: jpeg(30), YEAR + long_cut + "(1).json": sidecar(LONG_46, AUGUST_2019)})
        write_zip(three, {YEAR + LONG_46[:-4] + "(1).jpg": jpeg(31), YEAR + long_cut + ".json": sidecar(LONG_46, MAY_2019)})
        with open(three, "r+b") as handle:
            handle.truncate(os.path.getsize(three) // 2)
        reading, items, _ = self.read([one, three])
        self.assertEqual((None, None), (items[LONG_46].taken_at, items[LONG_46].sidecar))
        self.assertEqual([long_cut + "(1).json"], [where.rpartition("/")[2] for where in reading.unpaired_sidecars])

    def test_a_folder_of_forty_thousand_names_pairs_in_one_pass(self):
        files = ["PXL_2019%04d_%06d.jpg" % (n // 1000, n) for n in range(40000)]
        sidecars = {name + takeout.SUPPLEMENTAL + ".json": name for name in files}
        started = time.monotonic()
        paired = takeout.pair(files, sidecars)
        self.assertEqual(40000, len(paired))
        self.assertLess(time.monotonic() - started, 10)


if __name__ == "__main__":
    unittest.main()
