"""The owner gathers one event from every source and files the keepers (Integration, I42; docs/plans/event-gathering.md,
R1): the journeys that cross the units, each through the routes the pages ask, from the guest's or the service's first
byte to the file in the event folder.

- A guest opens the drop link at the public door, types the passcode and their name, and sends a photo (cut off part
  way and resumed), a video and a PNG in chunks; the owner, at this PC, sees them in the queue under the guest's name,
  tags and captions them, approves two and turns one down, and imports: each lands in the event folder with its tags,
  the photo's caption, the name it was sent under (PreservedFileName) and the guest credited; Finish closes the link
  (410) and lets the held files go.
- The owner's Google holds a photo and a messenger's smaller copy of it, a relative's OneDrive the same photo, and
  Google a copy of a photo the library has: the two sizes stack with the larger kept though it came second, the
  OneDrive's same file is a duplicate of it, and the import files the larger once with both senders credited, the
  kept copy's the photographer; the smaller copy waits in the stack for the owner (a near copy may be another frame:
  gather_duplicates); the library's photo is not imported again and its sender is credited on it.
- A Google Takeout zip (JSON sidecars; the file's own date wins over its JSON's) into a backfill gathering: its photos
  and video are grouped by time into suggested folders, an afternoon inside an existing folder's day offered to it and
  imported there, another day offered a new folder named for its day, which Create folder makes beside the event folder,
  adds to the library and files that afternoon into: asked again, it makes none and says the one there; a share that
  stops answering after the folder is made leaves it, added and empty, and importing into it carries on.
- The event folder renamed outside the app while its gathering is open: the import is refused in one sentence, nothing
  moves; the owner adds the renamed folder to the library, chooses it for the gathering (Choose the folder, which a
  folder not held, a finished gathering and a backfill are refused) and the import lands there. Renamed once more
  between the choice and the import, the import is refused again, saying the folder is gone.

The files are the committed test library, tests/gathering_library/ (made once, 2026-12-18, with Pillow and ffmpeg, as
the other fixtures make theirs: IMG_3101.jpg, a 480x360 scene with an EXIF DateTimeOriginal of 2026:11:22 12:30:00;
IMG_3101_small.jpg, the same scene at 240x180 and lower quality, its date kept; IMG_3102.jpg, another scene taken
13:05:00; pier.png, 160x120 with no date; VID_3103.mp4, one second of ffmpeg's testsrc at 160x120, H.264, its QuickTime
creation time 2026-11-22T12:45:00Z). The services are the fakes the unit tests use (tests/test_a_gathering_fetched_reviewed_and_imported.Services
over tests/test_connecting_accounts.FakeServices, at tagpup.services.https_json); the drop link's guest is driven by
tests/test_a_guest_drops_files_into_a_gathering's own requests. Each in a home of its own through Flask's test client;
fictional names and example.org only.
"""
import datetime
import json
import os
import shutil
import sys
import unittest
import zipfile
from unittest import mock

from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import page_fixtures  # noqa: E402
import photo_rows  # noqa: E402
import test_a_gathering_fetched_reviewed_and_imported as fetched  # noqa: E402
import test_a_google_takeout_read_with_its_sidecars as takeout_export  # noqa: E402
import test_a_guest_drops_files_into_a_gathering as drops  # noqa: E402
from test_gathered_files_imported_into_the_event_folder import preserved  # noqa: E402
from test_the_remote_door import HOST, REMOTE  # noqa: E402
from view_library import ViewLibrary  # noqa: E402

from tagpup import runtime as runtimes  # noqa: E402
from tagpup.core import fields as core_fields, paths  # noqa: E402
from tagpup.core.result import Result  # noqa: E402
from tagpup.files import holding, shares  # noqa: E402
from tagpup.runtime import Runtime  # noqa: E402
from tagpup.services import accounts, gather_import, gatherings, photos as photo_actions, settings  # noqa: E402
from tagpup.services.sources import drop  # noqa: E402
from tagpup.store import folders, gather, gather_imports, photo_fingerprints, photos  # noqa: E402
from tagpup.web import app as web, security  # noqa: E402

LIBRARY_FILES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "gathering_library")
LOCAL, SIGNED = fetched.LOCAL, fetched.SIGNED
#: The route's index of the folder an import wrote, stood in for: the index is the index's tests'.
NO_INDEX = lambda folder, report: Result()   # noqa: E731


def sent(name):
    """The bytes of one file of the committed test library."""
    with open(os.path.join(LIBRARY_FILES, name), "rb") as handle:
        return handle.read()


def held_files(gather_path):
    """The files the holding area holds, its part files' folder aside."""
    folder = gather_import.holding_folder(gather_path)
    return sorted(name for name in os.listdir(folder) if name != holding.PARTS) if os.path.isdir(folder) else []


def stopped_indexing():
    return mock.patch.object(runtimes, "index_folder", return_value=NO_INDEX)


class AGuestsDropIsReviewedImportedAndFinished(unittest.TestCase):
    """The library `harbour` holding the event folder `Harbour Day`, its gathering made at this PC with the drop link
    on; the guest at the public door."""

    # The guest's requests and the admin's link, as the drop link's own test sends them.
    admin_post = drops.AGuestDrops.admin_post
    link = drops.AGuestDrops.link
    unlock = drops.AGuestDrops.unlock
    ask = drops.AGuestDrops.ask
    guest = drops.AGuestDrops.guest
    begin = drops.AGuestDrops.begin
    chunk = drops.AGuestDrops.chunk
    send = drops.AGuestDrops.send

    def setUp(self):
        self.vl = ViewLibrary(self, "harbour")
        self.home = self.vl.home
        self.folder = os.path.join(self.vl.pictures, "Harbour Day")
        os.makedirs(self.folder)
        photo_rows.hold(self.vl.conn, self.folder)
        self.vl.conn.commit()
        self.enterContext(mock.patch.dict(os.environ, {"TAGPUP_REMOTE_HOSTS": HOST}))
        self.enterContext(accounts.cheap_hashing_for_tests())
        accounts.forget_limits()
        accounts.make_first_admin(accounts.file_in(self.home.data), "warden", "Ada Warden", "a long meadow walk")
        # Small chunks, so a photo is several; the rate limits are the drop link's own test's.
        for name, value in (("MOST_CHUNK", drops.SMALL_CHUNK),
                            ("CHUNKS_PER_ADDRESS", drop.accounts.Limit(10 ** 6, 1.0, 0.0)),
                            ("CHUNKS_PER_LINK", drop.accounts.Limit(10 ** 6, 1.0, 0.0))):
            self.enterContext(mock.patch.object(drop, name, value))
        runtime = Runtime()
        apps = [web.create_app(startup=self.vl.library, runtime=runtime, door=door, public=public)
                for door, public in ((security.LOCAL_DOOR, False), (security.REMOTE_DOOR, True))]
        for made in apps:
            made.testing = True
        self.local, self.public = (made.test_client() for made in apps)
        self.gather_path = gather.file_in(self.home.data)
        self.gathering = self.post("create", folder=self.folder, window_start="2026-11-22T00:00:00Z",
                                   window_end="2026-11-23T00:00:00Z", zone="Europe/London",
                                   sources=["drop"])["gathering"]["id"]

    def post(self, name, expect=200, **body):
        reply = self.local.post("/harbour/api/gather/" + name, base_url=LOCAL, headers=SIGNED, json=body)
        self.assertEqual(expect, reply.status_code, reply.get_data(as_text=True))
        return reply.get_json()

    def get(self, name, **query):
        reply = self.local.get("/harbour/api/gather/" + name, base_url=LOCAL, query_string=query)
        self.assertEqual(200, reply.status_code, reply.get_data(as_text=True))
        return reply.get_json()

    def test_a_guest_sends_photos_and_a_clip_the_owner_imports_two_and_finishes(self):
        token = self.link()
        self.assertEqual(200, self.public.get("/s/%s/drop" % token, base_url=REMOTE, headers=drops.PHONE).status_code)
        guest = self.guest(token, "Marta Quillfeather")
        photo, clip, png = sent("IMG_3101.jpg"), sent("VID_3103.mp4"), sent("pier.png")
        chunk = drops.SMALL_CHUNK
        self.assertGreater(len(photo), 2 * chunk, "the photo is several chunks")

        # The photo is cut off after its first chunk: the page asks where it stands and sends the rest from there.
        upload = self.begin(token, guest, "IMG_3101.jpg", photo)
        self.assertEqual(200, self.chunk(token, upload, 0, photo[:chunk])[0])
        self.assertEqual([], self.get("candidates", id=self.gathering)["candidates"], "nothing before it is whole")
        status, told = self.ask("GET", token, "chunk?upload=" + upload)
        self.assertEqual((200, chunk, False), (status, told["offset"], told["done"]))
        offset = told["offset"]
        while offset < len(photo):
            status, told = self.chunk(token, upload, offset, photo[offset:offset + chunk])
            self.assertEqual(200, status, told)
            offset = told["offset"]
        self.assertTrue(told["done"])
        self.send(token, guest, "VID_3103.mp4", clip)
        self.send(token, guest, "pier.png", png)

        # The owner's queue: each under the guest's name, by the drop link, waiting.
        queue = {c["original_name"]: c for c in self.get("candidates", id=self.gathering)["candidates"]}
        self.assertEqual({"IMG_3101.jpg": ("photo", len(photo)), "VID_3103.mp4": ("video", len(clip)),
                          "pier.png": ("photo", len(png))}, {name: (c["kind"], c["size"]) for name, c in queue.items()})
        self.assertEqual({("Marta Quillfeather", "drop", "pending", False)},
                         {(c["contributor"], c["source"], c["status"], c["out_of_window"]) for c in queue.values()})
        photo_id, clip_id, png_id = (queue[name]["id"] for name in ("IMG_3101.jpg", "VID_3103.mp4", "pier.png"))
        self.post("describe", id=self.gathering, candidate=photo_id, tags=["Trips/Harbour", "People/Marta Quillfeather"],
                  title="Boats at noon", caption="The boats coming in")
        self.post("describe", id=self.gathering, candidate=clip_id, tags=["Trips/Harbour"], caption="Waves")
        self.assertEqual(2, self.post("decide", id=self.gathering, candidates=[photo_id, clip_id],
                                      status="approved")["changed"])
        self.assertEqual(1, self.post("decide", id=self.gathering, candidates=[png_id], status="rejected")["changed"])

        with stopped_indexing():
            imported = self.post("import", id=self.gathering)
        self.assertEqual((2, True), (imported["changed"], imported["indexing"]), imported)
        # The video's caption is said, not written: TagPup writes no video's caption.
        self.assertEqual([["candidate %d" % clip_id, gather_import.CAPTION_OF_A_CLIP]], imported["skipped"])
        self.assertEqual(["IMG_3101.jpg", "VID_3103.mp4"], sorted(os.listdir(self.folder)))
        photo_path, clip_path = (os.path.join(self.folder, name) for name in ("IMG_3101.jpg", "VID_3103.mp4"))
        photo_read, clip_read = photo_rows.read_whole([photo_path, clip_path])
        self.assertEqual(["People/Marta Quillfeather", "Trips/Harbour"], sorted(photo_read["tags"]))
        self.assertEqual("The boats coming in", core_fields.caption_of(photo_read["raw_metadata"]))
        self.assertEqual(["Trips/Harbour"], clip_read["tags"])
        self.assertEqual(("IMG_3101.jpg", "VID_3103.mp4"), (preserved(photo_path), preserved(clip_path)))
        contributor = queue["IMG_3101.jpg"]["contributor_id"]
        for candidate_id, name in ((photo_id, "IMG_3101.jpg"), (clip_id, "VID_3103.mp4")):
            library_photo = imported["imported"][str(candidate_id)]
            self.assertEqual(os.path.join(self.folder, name), photos.path_and_kind(self.vl.conn, library_photo)[0])
            credited = gather.read(self.gather_path, lambda conn, photo=library_photo: gather_imports.provenance_of(
                conn, self.vl.library.file_key, photo))
            self.assertEqual([(contributor, "drop", name, 1)], credited, "the guest is the photographer")
        # The rows are the library's, and the index owes each its vector.
        on_disk = {paths.key(path): (path,) + shares.known_stamp(path) for path in (photo_path, clip_path)}
        owed = photo_fingerprints.owed(self.vl.conn, settings.photo_key_on(self.vl.conn), None, on_disk)
        self.assertEqual(set(imported["imported"].values()), set(owed))
        self.assertEqual(1, len(held_files(self.gather_path)), "the imported files left holding; the PNG waits")
        with stopped_indexing():
            self.assertEqual(0, self.post("import", id=self.gathering)["changed"], "nothing approved is left")

        finished = self.post("finish", id=self.gathering)
        self.assertEqual((1, len(png), 1), (finished["files"], finished["bytes"], finished["link_closed"]), finished)
        self.assertEqual([], held_files(self.gather_path), "the turned-down PNG let go")
        self.assertEqual(410, self.ask("GET", token, "data")[0], "the link is closed")
        self.assertEqual(410, self.ask("POST", token, "upload", json={"guest": guest, "name": "IMG_3104.jpg",
                                                                      "size": len(photo)})[0])
        self.assertEqual(["IMG_3101.jpg", "VID_3103.mp4"], sorted(os.listdir(self.folder)), "Finish moves no file")


class TwoRelativesAccountsSendOnePhoto(fetched.AGathering):
    """The library `harbour` holding `Harbour Day` with IMG_3102.jpg in it, its gathering's sources a Google account of
    the owner's and a relative's OneDrive."""

    def test_the_larger_copy_is_kept_and_imported_with_both_senders_and_the_librarys_photo_is_credited(self):
        library_copy = os.path.join(self.folder, "IMG_3102.jpg")
        shutil.copyfile(os.path.join(LIBRARY_FILES, "IMG_3102.jpg"), library_copy)
        library_photo = photo_rows.add_indexed(self.vl.conn, library_copy, {"EXIF:DateTimeOriginal": "2026:11:22 13:05:00"})
        self.vl.conn.commit()
        google = self.connect("google", "g-1", "wren@example.org")
        onedrive = self.connect("microsoft", "m-7", "theo@example.org", for_name="Theo Brannock")
        self.services.add("picker", "pick-1", "IMG_3101.jpg", sent("IMG_3101_small.jpg"), "2026-11-22T12:30:00.000Z")
        self.services.add("picker", "pick-2", "IMG_3102.jpg", sent("IMG_3102.jpg"), "2026-11-22T13:05:00.000Z")
        self.services.add("picker", "pick-3", "IMG_3101.jpg", sent("IMG_3101.jpg"), "2026-11-22T12:30:00.000Z")
        self.services.add("folder", "od-1", "IMG_3101.jpg", sent("IMG_3101.jpg"), "2026-11-22T12:30:00Z")
        self.add_picker(google)
        self.wait()
        self.post("sources/add", id=self.gathering, source="onedrive", account=onedrive, folder="folder-1")
        self.wait()

        queue = {(c["source"], c["original_name"]): c for c in self.queue()}
        queue = {(c["source"], c["width"], c["original_name"]): c for c in self.queue()}
        small, full, again, relatives = (queue[key] for key in (
            ("google_picker", 240, "IMG_3101.jpg"), ("google_picker", 480, "IMG_3101.jpg"),
            ("google_picker", 480, "IMG_3102.jpg"), ("onedrive", 480, "IMG_3101.jpg")))
        self.assertEqual((full["id"], full["id"]), (full["stack"], small["stack"]),
                         "one stack, kept by the larger though it came second")
        self.assertEqual(("pending", "pending"), (full["status"], small["status"]), "each waits with its own review")
        self.assertEqual(("duplicate", full["id"]), (relatives["status"], relatives["duplicate_of"]), "the same file")
        self.assertEqual(("duplicate", library_photo), (again["status"], again["duplicate_of_photo_id"]))

        self.post("decide", id=self.gathering, candidates=[full["id"]], status="approved")
        with stopped_indexing():
            imported = self.post("import", id=self.gathering)
        self.assertEqual(1, imported["changed"], imported)
        self.assertEqual(["IMG_3101.jpg", "IMG_3102.jpg"], sorted(os.listdir(self.folder)), "the library's not again")
        with Image.open(os.path.join(self.folder, "IMG_3101.jpg")) as kept:
            self.assertEqual((480, 360), kept.size, "the full-size copy is the one filed")
        new_photo = imported["imported"][str(full["id"])]
        gather_path = gather.file_in(self.home.data)
        names = dict(gather.read(gather_path, lambda conn: conn.execute(
            "SELECT id, display_name FROM contributors").fetchall()))

        def credited(photo_id):
            return [(names[row[0]], row[1], row[3]) for row in gather.read(
                gather_path, lambda conn: gather_imports.provenance_of(conn, self.vl.library.file_key, photo_id))]
        self.assertEqual([("Wren Ashby", "google_picker", 1), ("Theo Brannock", "onedrive", 0)], credited(new_photo),
                         "both senders, the kept copy's the photographer")
        self.assertEqual(("pending", full["id"]), next((c["status"], c["stack"]) for c in self.queue()
                                                       if c["id"] == small["id"]), "the smaller copy is the owner's")
        self.assertEqual([("Wren Ashby", "google_picker", 0)], credited(library_photo))
        self.assertEqual({"Theo Brannock", "Wren Ashby"},
                         {c["display_name"] for c in self.get("one", id=self.gathering)["gathering"]["contributors"]})


#: The replies of Create folder the Gather view's page test answers from (tests/frontend/write-replies.mjs).
NEW_FOLDER_REPLIES = page_fixtures.path_of("gather_new_folder_replies.json")


def hold_replies(test, pictures, replies):
    """Hold `replies` {name: (status, reply)} in NEW_FOLDER_REPLIES beside the other test's (page_fixtures.hold_to), the
    home's `pictures` folder spelled as the page test's library spells it: the shape is the route's, the values the
    test's."""
    here = json.dumps(paths.stored(pictures))[1:-1]
    held = {}
    if os.path.exists(NEW_FOLDER_REPLIES):
        with open(NEW_FOLDER_REPLIES, encoding="utf-8") as handle:
            held = json.load(handle)
    for name, (status, reply) in replies.items():
        held[name] = {"status": status, "reply": json.loads(json.dumps(reply).replace(here, "D:\\\\Pictures"))}
    page_fixtures.hold_to(test, NEW_FOLDER_REPLIES, json.dumps(held, indent=1, sort_keys=True) + "\n",
                          "tests.test_an_event_gathered_from_every_source", "the Gather view's Create folder")


def exif_photo(shade, taken):
    """A photo of its own colour holding an EXIF DateTimeOriginal `taken`, as a camera writes it."""
    return fetched.exif_jpeg(shade, taken)


def seconds(instant):
    """A UTC instant as a Takeout JSON's photoTakenTime holds it: seconds since 1970."""
    return int(datetime.datetime.strptime(instant, "%Y-%m-%dT%H:%M:%SZ").replace(
        tzinfo=datetime.timezone.utc).timestamp())


class ATakeoutBackfill(fetched.AGathering):
    """The library `harbour` holding `Harbour Day`, its one photo taken on 2026-11-22, and a backfill gathering (no
    folder) given a Google Takeout zip."""

    def export(self):
        """The zip: Nov 22's afternoon (the test library's photo, whose JSON is wrong and whose EXIF wins; its video; its
        PNG, dated by its JSON alone; five more) and Aug 15's (eight photos), each beside its JSON sidecar."""
        year = "Takeout/Google Photos/Photos from 2026/"
        items = [("IMG_3101.jpg", sent("IMG_3101.jpg"), seconds("2025-06-01T09:00:00Z")),   # wrong: EXIF wins
                 ("VID_3103.mp4", sent("VID_3103.mp4"), seconds("2026-11-22T12:45:00Z")),
                 ("pier.png", sent("pier.png"), seconds("2026-11-22T13:40:00Z"))]           # the PNG's only date
        for n in range(5):   # 12:50 to 13:30, London's winter time being UTC
            minutes = 12 * 60 + 50 + 10 * n
            taken = "2026:11:22 %02d:%02d:00" % divmod(minutes, 60)
            items.append(("IMG_32%02d.jpg" % n, exif_photo(20 + 25 * n, taken),
                          seconds("2026-11-22T%02d:%02d:00Z" % divmod(minutes, 60))))
        for n in range(8):   # 14:00 to 15:45 British Summer Time, an hour ahead of UTC
            minutes = 14 * 60 + 15 * n
            items.append(("IMG_08%02d.jpg" % n, exif_photo(33 + 15 * n, "2026:08:15 %02d:%02d:00" % divmod(minutes, 60)),
                          seconds("2026-08-15T%02d:%02d:00Z" % divmod(minutes - 60, 60))))
        path = os.path.join(self.home.root, "takeout", "takeout-20261201T000000Z-001.zip")
        os.makedirs(os.path.dirname(path))
        with zipfile.ZipFile(path, "w") as archive:
            for name, data, taken in items:
                archive.writestr(year + name, data)
                archive.writestr(year + name + ".supplemental-metadata.json", takeout_export.sidecar(name, taken))
        return path

    def test_its_afternoons_are_offered_folders_and_one_is_imported_into_the_folder_of_its_day(self):
        shutil.copyfile(os.path.join(LIBRARY_FILES, "IMG_3102.jpg"), os.path.join(self.folder, "IMG_3102.jpg"))
        photo_rows.add_indexed(self.vl.conn, os.path.join(self.folder, "IMG_3102.jpg"),
                               {"EXIF:DateTimeOriginal": "2026:11:22 13:05:00"})
        self.vl.conn.commit()
        backfill = self.post("create", folder=None, window_start="2026-01-01T00:00:00Z",
                             window_end="2026-12-31T23:59:59Z", zone="Europe/London", sources=[])["gathering"]["id"]
        self.check(self.client.post("/harbour/api/gather/sources/takeout", base_url=LOCAL, headers=SIGNED, json={
            "id": backfill, "parts": [self.export()], "name": "Wren Ashby"}))
        self.wait()

        found = {c["original_name"]: c for c in self.get("candidates", id=backfill, limit=50)["candidates"]}
        self.assertEqual(16, len(found))
        self.assertEqual("2026-11-22T12:30:00Z", found["IMG_3101.jpg"]["taken_at"], "the file's own date, not its JSON's")
        self.assertEqual("2026-11-22T13:40:00Z", found["pier.png"]["taken_at"], "dated by its JSON where it holds none")
        suggestions = self.get("suggestions", id=backfill)["suggestions"]
        self.assertEqual([("Aug 15, 2:00 to 3:45 PM: 8 photos, from 1 person. Create folder?", None, 8),
                          ("Nov 22, 12:30 to 1:40 PM: 7 photos, 1 video, from 1 person. Add to Harbour Day?",
                           paths.stored(self.folder), 8)],
                         [(s["sentence"], s["folder"], len(s["candidates"])) for s in suggestions])

        harbour = suggestions[1]
        self.assertEqual(8, self.post("decide", id=backfill, candidates=harbour["candidates"],
                                      status="approved")["changed"])
        with stopped_indexing():
            refused = self.post("import", 400, id=backfill)
            self.assertEqual(gather_import.NAME_A_FOLDER, refused["error"], "a backfill names the folder it files into")
            imported = self.post("import", id=backfill, folder=harbour["folder"])
        self.assertEqual(8, imported["changed"], imported)
        self.assertEqual(sorted(["IMG_3101.jpg", "IMG_3102.jpg", "VID_3103.mp4", "pier.png"]
                                + ["IMG_32%02d.jpg" % n for n in range(5)]), sorted(os.listdir(self.folder)))
        self.assertEqual("IMG_3101.jpg", preserved(os.path.join(self.folder, "IMG_3101.jpg")))
        left = self.get("suggestions", id=backfill)["suggestions"]
        self.assertEqual([suggestions[0]["sentence"]], [s["sentence"] for s in left],
                         "the afternoon filed is offered no more; the other day's still is")

        august = left[0]
        self.assertEqual(("2026-08-15", None), (august["new_name"], august["parent"]),
                         "named for its day; a backfill of a library with no root: the owner picks where")
        new = os.path.join(self.vl.pictures, "2026-08-15")
        asked = dict(id=backfill, folder=self.vl.pictures, new_folder=august["new_name"], candidates=august["candidates"])
        self.assertEqual(gatherings.NONE_APPROVED, self.post("import", 400, **asked)["error"])
        self.assertFalse(os.path.exists(new), "nothing approved: no empty folder made")
        self.post("decide", id=backfill, candidates=august["candidates"], status="approved")
        with stopped_indexing():
            filed = self.post("import", **asked)
            again = self.post("import", 400, **asked)
        self.assertEqual((8, paths.stored(new), True), (filed["changed"], filed["new_folder"], filed["indexing"]))
        self.assertEqual(["IMG_08%02d.jpg" % n for n in range(8)], sorted(os.listdir(new)))
        self.assertTrue(folders.holds(self.vl.conn, paths.stored(new)), "added to the library")
        self.assertEqual(gatherings.NONE_APPROVED, again["error"], "pressed again once filed: nothing more is made")
        hold_replies(self, self.vl.pictures, {"made": (200, filed)})
        self.assertEqual([], self.get("suggestions", id=backfill)["suggestions"])

    def test_create_folder_whose_import_finds_the_share_away_leaves_the_folder_and_importing_into_it_carries_on(self):
        backfill = self.post("create", folder=None, window_start="2026-01-01T00:00:00Z",
                             window_end="2026-12-31T23:59:59Z", zone="Europe/London", sources=[])["gathering"]["id"]
        self.check(self.client.post("/harbour/api/gather/sources/takeout", base_url=LOCAL, headers=SIGNED, json={
            "id": backfill, "parts": [self.export()], "name": "Wren Ashby"}))
        self.wait()
        august = self.get("suggestions", id=backfill)["suggestions"][0]
        self.post("decide", id=backfill, candidates=august["candidates"], status="approved")
        new = paths.stored(os.path.join(self.vl.pictures, "2026-08-15"))
        real = gather_import._refusal
        with stopped_indexing(), mock.patch.object(gather_import, "_refusal", lambda library, folder, indexing: (
                shares.folder_refusal(folder, "unanswered") if paths.same(folder, new) else real(library, folder, indexing))):
            away = self.client.post("/harbour/api/gather/import", base_url=LOCAL, headers=SIGNED, json=dict(
                id=backfill, folder=self.vl.pictures, new_folder="2026-08-15", candidates=august["candidates"]))
        self.assertEqual((503, new), (away.status_code, away.get_json()["new_folder"]), away.get_data(as_text=True))
        self.assertEqual([], os.listdir(new), "made, and nothing in it")
        self.assertTrue(folders.holds(self.vl.conn, new), "added: the import into it is the next step")
        again = self.post("import", 409, id=backfill, folder=self.vl.pictures, new_folder="2026-08-15",
                          candidates=august["candidates"])
        self.assertEqual((photo_actions.FOLDER_TAKEN % ("2026-08-15", paths.stored(self.vl.pictures)), new),
                         (again["error"], again["new_folder"]), "asked again (another tab): none made, the one there named")
        hold_replies(self, self.vl.pictures, {"away": (503, away.get_json()), "taken": (409, again)})
        with stopped_indexing():
            carried = self.post("import", id=backfill, folder=new, candidates=august["candidates"])
        self.assertEqual(8, carried["changed"])
        self.assertNotIn("new_folder", carried, "nothing made this time")


class TheEventFolderRenamedOutsideTheApp(fetched.AGathering):
    """The library `harbour` holding `Harbour Day`, its gathering fed by the owner's Google; the folder renamed in
    Explorer between the approval and the import."""

    def test_the_import_is_refused_in_a_sentence_and_lands_once_the_owner_chooses_the_folder_again(self):
        self.services.add("picker", "pick-1", "IMG_3101.jpg", sent("IMG_3101.jpg"), "2026-11-22T12:30:00.000Z")
        self.add_picker(self.connect("google", "g-1", "wren@example.org"))
        self.wait()
        candidate = self.queue()[0]["id"]
        self.post("decide", id=self.gathering, candidates=[candidate], status="approved")
        away = self.folder + " (old)"
        os.rename(self.folder, away)

        with stopped_indexing():
            refused = self.post("import", 400, id=self.gathering)
        self.assertEqual((gather_import.FOLDER_GONE, True), (refused["error"], refused.get("folder_gone")))
        self.assertEqual([], os.listdir(away), "nothing moved")
        self.assertFalse(os.path.exists(self.folder), "no folder made at the old name")
        self.assertEqual(("approved", None), (self.queue()[0]["status"], self.queue()[0]["imported_photo_id"]))
        self.assertEqual(1, len(held_files(gather.file_in(self.home.data))), "the file still held")

        self.assertEqual(gatherings.NOT_HELD, self.post("folder", 400, id=self.gathering, folder=away)["error"],
                         "a folder the library does not hold is refused: it is added first")
        with stopped_indexing():
            self.check(self.client.post("/harbour/api/folder/index-start", base_url=LOCAL, headers=SIGNED,
                                        json={"folder_path": away}))
        pointed = self.post("folder", id=self.gathering, folder=away)
        self.assertEqual((1, paths.stored(away), "Harbour Day (old)"),
                         (pointed["changed"], pointed["gathering"]["folder"], pointed["gathering"]["folder_name"]))
        self.assertEqual(0, self.post("folder", id=self.gathering, folder=away)["changed"], "chosen twice: one change")
        with stopped_indexing():
            self.assertEqual(1, self.post("import", id=self.gathering)["changed"])
        self.assertEqual(["IMG_3101.jpg"], os.listdir(away))
        self.assertEqual([], held_files(gather.file_in(self.home.data)))
        self.assertEqual(paths.stored(away), self.get("one", id=self.gathering)["gathering"]["folder"],
                         "the gathering keeps the folder chosen")

    def test_choose_the_folder_refuses_a_backfill_a_finished_gathering_and_a_folder_gathered_already(self):
        other = os.path.join(self.vl.pictures, "Harbour Night")
        os.makedirs(other)
        photo_rows.hold(self.vl.conn, other)
        self.vl.conn.commit()
        night = self.post("create", folder=other, window_start="2026-11-22T00:00:00Z", window_end="2026-11-23T00:00:00Z",
                          zone="Europe/London", sources=[])["gathering"]["id"]
        self.assertEqual(gatherings.GATHERED_ALREADY,
                         self.post("folder", 409, id=self.gathering, folder=other)["error"])
        backfill = self.post("create", folder=None, window_start="2026-01-01T00:00:00Z",
                             window_end="2026-12-31T23:59:59Z", zone="Europe/London", sources=[])["gathering"]["id"]
        self.assertEqual(gatherings.NO_EVENT_FOLDER, self.post("folder", 400, id=backfill, folder=self.folder)["error"])
        self.post("finish", id=night)
        self.assertEqual(gatherings.FINISHED, self.post("folder", 400, id=night, folder=self.folder)["error"])
        self.assertEqual(1, self.post("folder", id=self.gathering, folder=other)["changed"],
                         "a folder whose gathering is finished may be chosen")

    def test_the_folder_renamed_again_between_the_choice_and_the_import_is_refused_again(self):
        self.services.add("picker", "pick-1", "IMG_3101.jpg", sent("IMG_3101.jpg"), "2026-11-22T12:30:00.000Z")
        self.add_picker(self.connect("google", "g-1", "wren@example.org"))
        self.wait()
        self.post("decide", id=self.gathering, candidates=[self.queue()[0]["id"]], status="approved")
        away = self.folder + " (old)"
        os.rename(self.folder, away)
        photo_rows.hold(self.vl.conn, away)
        self.vl.conn.commit()
        self.post("folder", id=self.gathering, folder=away)
        os.rename(away, away + " again")
        with stopped_indexing():
            refused = self.post("import", 400, id=self.gathering)
        self.assertEqual((gather_import.FOLDER_GONE, True), (refused["error"], refused.get("folder_gone")))
        self.assertEqual([], os.listdir(away + " again"), "nothing moved")


if __name__ == "__main__":
    unittest.main()
