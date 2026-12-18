"""The owner gathers one event from every source and files the keepers (Integration, I42; docs/plans/event-gathering.md,
R1): the journeys that cross the units, each through the routes the pages ask, from the guest's or the service's first
byte to the file in the event folder.

- A guest opens the drop link at the public door, types the passcode and their name, and sends a photo (cut off part
  way and resumed), a video and a PNG in chunks; the owner, at this PC, sees them in the queue under the guest's name,
  tags and captions them, approves two and turns one down, and imports: each lands in the event folder with its tags,
  the photo's caption, the name it was sent under (PreservedFileName) and the guest credited; Finish closes the link
  (410) and lets the held files go. Each file is dated by its own (the clip by its QuickTime time) as it lands, with no
  fetch run, as are a second guest's smaller copy of the photo, which stacks with the first's, and a guest's copy of a
  photo the library has, which is matched to it and never imported again. A settle the library's share stops answering
  part way logs how many it settled and what stopped it, and the next settle checks the rest. A guest's copy of a photo
  the library has, dropped during an update and approved by the owner on the next start before its settle, is matched
  to the library's photo all the same, its guest credited there, and the import copies nothing. A gathering whose
  guest's file is being settled, or waits to be behind another gathering's, is not finished: Finish is refused in a
  sentence until the settle ends, and then finishes it.
- The owner's Google holds a photo and a messenger's smaller copy of it, a relative's OneDrive the same photo, and
  Google a copy of a photo the library has: the two sizes stack with the larger kept though it came second, the
  OneDrive's same file is a duplicate of it, and the import files the larger once with both senders credited, the
  kept copy's the photographer; the smaller copy waits in the stack for the owner (a near copy may be another frame:
  gather_duplicates); the library's photo is not imported again and its sender is credited on it.
- A Google Takeout zip (JSON sidecars; the file's own date wins over its JSON's) into a backfill gathering: its photos
  and video are grouped by time into suggested folders, an afternoon inside an existing folder's day offered to it and
  imported there, another day offered a new folder.
- The event folder renamed outside the app while its gathering is open: the import is refused in one sentence, nothing
  moves, and once the folder is where the gathering keeps it again the import lands.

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
import logging
import os
import shutil
import sys
import threading
import unittest
import zipfile
from unittest import mock

from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import photo_rows  # noqa: E402
import test_a_gathering_fetched_reviewed_and_imported as fetched  # noqa: E402
import test_a_google_takeout_read_with_its_sidecars as takeout_export  # noqa: E402
import test_a_guest_drops_files_into_a_gathering as drops  # noqa: E402
from test_gathered_files_imported_into_the_event_folder import preserved  # noqa: E402
from test_the_remote_door import HOST, REMOTE  # noqa: E402
from view_library import ViewLibrary  # noqa: E402

from tagpup import runtime as runtimes  # noqa: E402
from tagpup.core import fields as core_fields, paths  # noqa: E402
from tagpup.core.result import Result, Unavailable  # noqa: E402
from tagpup.files import holding, shares  # noqa: E402
from tagpup.jobs import gather_fetch as fetch_job  # noqa: E402
from tagpup.runtime import Runtime  # noqa: E402
from tagpup.services import accounts, gather_duplicates, gather_fetch, gather_import, gatherings  # noqa: E402
from tagpup.services import job_runs, settings  # noqa: E402
from tagpup.services.sources import drop  # noqa: E402
from tagpup.store import gather, gather_imports, gather_review, photo_fingerprints, photos  # noqa: E402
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
    """The files the holding area holds, its folders of part files and of what is made of them aside."""
    folder = gather_import.holding_folder(gather_path)
    return sorted(name for name in os.listdir(folder)
                  if name not in (holding.PARTS, holding.MADE)) if os.path.isdir(folder) else []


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
        fetch_job.FETCHER.start()   # as the server starts it: a server a test before ran (tagpup_web.main) stopped it
        self.addCleanup(fetch_job.FETCHER.wait)   # a settle a drop asked for ends before the home goes
        self.enterContext(mock.patch.dict(os.environ, {"TAGPUP_REMOTE_HOSTS": HOST}))
        self.enterContext(accounts.cheap_hashing_for_tests())
        accounts.forget_limits()
        accounts.make_first_admin(accounts.file_in(self.home.data), "warden", "Ada Warden", "a long meadow walk")
        # Small chunks, so a photo is several; the rate limits are the drop link's own test's.
        for name, value in (("MOST_CHUNK", drops.SMALL_CHUNK),
                            ("CHUNKS_PER_ADDRESS", drop.accounts.Limit(10 ** 6, 1.0, 0.0)),
                            ("CHUNKS_PER_LINK", drop.accounts.Limit(10 ** 6, 1.0, 0.0))):
            self.enterContext(mock.patch.object(drop, name, value))
        self.runtime = runtime = Runtime()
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
        self.assertTrue(fetch_job.FETCHER.wait(30), "each whole file settled on the fetch job's thread")

        # The owner's queue: each under the guest's name, by the drop link, waiting, dated by its own file.
        queue = {c["original_name"]: c for c in self.get("candidates", id=self.gathering)["candidates"]}
        self.assertEqual({"IMG_3101.jpg": ("photo", len(photo)), "VID_3103.mp4": ("video", len(clip)),
                          "pier.png": ("photo", len(png))}, {name: (c["kind"], c["size"]) for name, c in queue.items()})
        self.assertEqual({"IMG_3101.jpg": "2026-11-22T12:30:00Z", "VID_3103.mp4": "2026-11-22T12:45:00Z",
                          "pier.png": None}, {name: c["taken_at"] for name, c in queue.items()},
                         "the photo's Exif read in the gathering's zone, the clip's QuickTime time; the PNG holds none")
        self.assertEqual([], job_runs.runs(self.vl.library, fetch_job.JOB, 5), "no fetch ran")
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
        self.runtime.index_queues.of(self.vl.library).wait()   # the import's index (none here) ends: else INDEXED_NOW
        with stopped_indexing():
            self.assertEqual(0, self.post("import", id=self.gathering)["changed"], "nothing approved is left")

        finished = self.post("finish", id=self.gathering)
        self.assertEqual((1, len(png), 1), (finished["files"], finished["bytes"], finished["link_closed"]), finished)
        self.assertEqual([], held_files(self.gather_path), "the turned-down PNG let go")
        self.assertEqual(410, self.ask("GET", token, "data")[0], "the link is closed")
        self.assertEqual(410, self.ask("POST", token, "upload", json={"guest": guest, "name": "IMG_3104.jpg",
                                                                      "size": len(photo)})[0])
        self.assertEqual(["IMG_3101.jpg", "VID_3103.mp4"], sorted(os.listdir(self.folder)), "Finish moves no file")

    def test_a_file_dropped_while_the_server_is_updated_is_settled_when_the_next_one_starts(self):
        token = self.link()
        guest = self.guest(token, "Marta Quillfeather")
        self.addCleanup(fetch_job.FETCHER.start)
        self.assertTrue(fetch_job.FETCHER.stop(30))   # the drain: the settle the file asks for is let go
        self.send(token, guest, "IMG_3101.jpg", sent("IMG_3101.jpg"))
        (dropped,) = self.get("candidates", id=self.gathering)["candidates"]
        self.assertIsNone(dropped["taken_at"], "taken in, not settled")

        fetch_job.FETCHER.start()   # the next server, once the library is brought up to date (tagpup_web)
        fetch_job.FETCHER.settle_left(self.home.data, self.vl.library)
        self.assertTrue(fetch_job.FETCHER.wait(30))
        (dropped,) = self.get("candidates", id=self.gathering)["candidates"]
        self.assertEqual("2026-11-22T12:30:00Z", dropped["taken_at"])

    def test_two_guests_copies_of_one_photo_stack_and_a_copy_of_the_librarys_is_matched_with_no_fetch(self):
        library_copy = os.path.join(self.folder, "IMG_3102.jpg")
        shutil.copyfile(os.path.join(LIBRARY_FILES, "IMG_3102.jpg"), library_copy)
        library_photo = photo_rows.add_indexed(self.vl.conn, library_copy, {"EXIF:DateTimeOriginal": "2026:11:22 13:05:00"})
        self.vl.conn.commit()
        token = self.link()
        first, second = self.guest(token, "Marta Quillfeather"), self.guest(token, "Osric Tallowmere")
        # The second guest's messenger copy, smaller, lands first; the first guest's full-size photo after it.
        self.send(token, second, "IMG_3101.jpg", sent("IMG_3101_small.jpg"))
        self.send(token, first, "IMG_3101.jpg", sent("IMG_3101.jpg"))
        self.send(token, second, "IMG_3102.jpg", sent("IMG_3102.jpg"))
        self.assertTrue(fetch_job.FETCHER.wait(30))

        queue = {(c["contributor"], c["original_name"]): c for c in self.get("candidates", id=self.gathering)["candidates"]}
        full, small, again = (queue[key] for key in (("Marta Quillfeather", "IMG_3101.jpg"),
                                                     ("Osric Tallowmere", "IMG_3101.jpg"),
                                                     ("Osric Tallowmere", "IMG_3102.jpg")))
        self.assertEqual(("2026-11-22T12:30:00Z", "2026-11-22T12:30:00Z"), (full["taken_at"], small["taken_at"]))
        self.assertEqual((full["id"], full["id"]), (full["stack"], small["stack"]),
                         "one stack, kept by the larger though it came second")
        self.assertEqual(("pending", "pending"), (full["status"], small["status"]), "each waits with its own review")
        self.assertEqual(("duplicate", library_photo), (again["status"], again["duplicate_of_photo_id"]),
                         "the library's photo is not offered again")
        self.assertEqual([], job_runs.runs(self.vl.library, fetch_job.JOB, 5), "no fetch ran")

    def test_a_settle_the_library_stops_part_way_says_what_it_settled_and_the_next_settles_the_rest(self):
        token = self.link()
        guest = self.guest(token, "Marta Quillfeather")
        self.addCleanup(fetch_job.FETCHER.start)
        self.assertTrue(fetch_job.FETCHER.stop(30))   # both taken in during an update, neither settled
        self.send(token, guest, "IMG_3101.jpg", sent("IMG_3101.jpg"))
        self.send(token, guest, "IMG_3102.jpg", sent("IMG_3102.jpg"))
        fetch_job.FETCHER.start()
        real, asked = gather_duplicates.in_library, []

        def away_on_the_second(*args):
            asked.append(args)
            if len(asked) == 2:
                raise Unavailable("The share did not answer in time.")
            return real(*args)

        def unsettled():
            return [row[0] for row in gather.read(self.gather_path, lambda conn: gather_review.unsettled(
                conn, self.gathering))]
        _first, second = unsettled()
        with mock.patch.object(gather_duplicates, "in_library", side_effect=away_on_the_second), \
                self.assertLogs("tagpup.jobs.gather_fetch", level=logging.INFO) as said:
            fetch_job.FETCHER.settle(self.home.data, self.gathering)
            self.assertTrue(fetch_job.FETCHER.wait(30))
        (line,) = said.output
        self.assertTrue(line.startswith("WARNING:") and "settled 1 candidate(s); " in line, line)
        self.assertIn("did not answer", line)
        self.assertEqual([second], unsettled(), "the first checked, the second waits")

        with self.assertLogs("tagpup.jobs.gather_fetch", level=logging.INFO) as said:
            fetch_job.FETCHER.settle(self.home.data, self.gathering)
            self.assertTrue(fetch_job.FETCHER.wait(30))
        self.assertEqual(["INFO:tagpup.jobs.gather_fetch:The settle of gathering %d settled 1 candidate(s)"
                          % self.gathering], said.output)
        self.assertEqual([], unsettled())

    def test_a_copy_of_the_librarys_photo_approved_before_its_settle_is_matched_and_never_imported_again(self):
        library_copy = os.path.join(self.folder, "IMG_3102.jpg")
        shutil.copyfile(os.path.join(LIBRARY_FILES, "IMG_3102.jpg"), library_copy)
        library_photo = photo_rows.add_indexed(self.vl.conn, library_copy, {"EXIF:DateTimeOriginal": "2026:11:22 13:05:00"})
        self.vl.conn.commit()
        token = self.link()
        guest = self.guest(token, "Osric Tallowmere")
        self.addCleanup(fetch_job.FETCHER.start)
        self.assertTrue(fetch_job.FETCHER.stop(30))   # dropped during an update: its settle let go
        self.send(token, guest, "IMG_3102.jpg", sent("IMG_3102.jpg"))
        (dropped,) = self.get("candidates", id=self.gathering)["candidates"]
        fetch_job.FETCHER.start()   # the next server; the owner approves it before settle_left reaches it
        self.assertEqual(1, self.post("decide", id=self.gathering, candidates=[dropped["id"]], status="approved")["changed"])

        fetch_job.FETCHER.settle_left(self.home.data, self.vl.library)
        self.assertTrue(fetch_job.FETCHER.wait(30))
        (settled,) = self.get("candidates", id=self.gathering)["candidates"]
        self.assertEqual(("duplicate", library_photo, "2026-11-22T13:05:00Z"),
                         (settled["status"], settled["duplicate_of_photo_id"], settled["taken_at"]))
        credited = gather.read(self.gather_path, lambda conn: gather_imports.provenance_of(
            conn, self.vl.library.file_key, library_photo))
        self.assertEqual([(dropped["contributor_id"], "drop", "IMG_3102.jpg", 0)], credited,
                         "the guest credited on the library's photo, not as its photographer")
        with stopped_indexing():
            self.assertEqual(0, self.post("import", id=self.gathering)["changed"])
        self.assertEqual(["IMG_3102.jpg"], os.listdir(self.folder), "never copied in again")

    def _approved_and_taken_by_its_import_before_its_settle(self, placed):
        """A copy of the library's photo dropped during an update, approved on the next start, and its import has copied
        it into the folder (or placed it) by the time its settle runs. The candidate."""
        library_copy = os.path.join(self.folder, "IMG_3102.jpg")
        shutil.copyfile(os.path.join(LIBRARY_FILES, "IMG_3102.jpg"), library_copy)
        self.library_photo = photo_rows.add_indexed(self.vl.conn, library_copy,
                                                    {"EXIF:DateTimeOriginal": "2026:11:22 13:05:00"})
        self.vl.conn.commit()
        token = self.link()
        guest = self.guest(token, "Osric Tallowmere")
        self.addCleanup(fetch_job.FETCHER.start)
        self.assertTrue(fetch_job.FETCHER.stop(30))
        self.send(token, guest, "IMG_3102.jpg", sent("IMG_3102.jpg"))
        (dropped,) = self.get("candidates", id=self.gathering)["candidates"]
        fetch_job.FETCHER.start()
        self.assertEqual(1, self.post("decide", id=self.gathering, candidates=[dropped["id"]], status="approved")["changed"])

        def import_steps(conn):   # the import's own steps, as its _place takes them
            gather_imports.placing(conn, dropped["id"], "IMG_3102 (1).jpg")
            if placed:
                gather_imports.placed(conn, dropped["id"], self.vl.library.file_key, self.library_photo + 1000)
            else:
                gather_imports.copied(conn, dropped["id"], "IMG_3102 (1).jpg")
        gather.write(self.gather_path, import_steps)
        fetch_job.FETCHER.settle_left(self.home.data, self.vl.library)
        self.assertTrue(fetch_job.FETCHER.wait(30))
        return dropped

    def _left_approved_and_uncredited(self, dropped):
        (settled,) = self.get("candidates", id=self.gathering)["candidates"]
        self.assertEqual(("approved", None), (settled["status"], settled["duplicate_of_photo_id"]),
                         "its import has taken it: the settle leaves it approved, naming no photo")
        self.assertEqual([], gather.read(self.gather_path, lambda conn: gather_imports.provenance_of(
            conn, self.vl.library.file_key, self.library_photo)), "no sender credited on a photo it was not matched to")

    def test_a_copy_of_the_librarys_photo_its_import_has_copied_before_its_settle_stays_approved_and_the_import_ends(self):
        dropped = self._approved_and_taken_by_its_import_before_its_settle(placed=False)
        self._left_approved_and_uncredited(dropped)
        with stopped_indexing():
            self.post("import", id=self.gathering)
        (ended,) = self.get("candidates", id=self.gathering)["candidates"]
        self.assertEqual(("imported", None), (ended["status"], ended["duplicate_of_photo_id"]))

    def test_a_copy_of_the_librarys_photo_its_import_has_placed_before_its_settle_stays_approved(self):
        dropped = self._approved_and_taken_by_its_import_before_its_settle(placed=True)
        self._left_approved_and_uncredited(dropped)

    def test_finish_is_refused_while_a_guests_file_is_settled_or_waits_to_be(self):
        night = os.path.join(self.vl.pictures, "Harbour Night")
        os.makedirs(night)
        photo_rows.hold(self.vl.conn, night)
        self.vl.conn.commit()
        other = self.post("create", folder=night, window_start="2026-11-22T00:00:00Z", window_end="2026-11-23T00:00:00Z",
                          zone="Europe/London", sources=["drop"])["gathering"]["id"]
        token = self.link()
        guest = self.guest(token, "Marta Quillfeather")
        running, release, real = threading.Event(), threading.Event(), gather_fetch.settle

        def held_up(data_folder, gathering_id, stopping):
            if gathering_id == self.gathering:
                running.set()
                release.wait(30)
            return real(data_folder, gathering_id, stopping)
        self.addCleanup(release.set)
        with mock.patch.object(gather_fetch, "settle", side_effect=held_up):
            self.send(token, guest, "IMG_3101.jpg", sent("IMG_3101.jpg"))   # its settle runs, held up
            self.assertTrue(running.wait(30))
            fetch_job.FETCHER.settle(self.home.data, other)   # another gathering's drop: its settle waits behind
            for gathering_id in (self.gathering, other):
                refused = self.post("finish", expect=409, id=gathering_id)
                self.assertEqual(gatherings.STILL_FETCHING, refused["error"], gathering_id)
            release.set()
            self.assertTrue(fetch_job.FETCHER.wait(30))
        for gathering_id in (self.gathering, other):
            self.post("finish", id=gathering_id)
            self.assertIsNotNone(self.get("one", id=gathering_id)["gathering"]["finished_at"])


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


class TheEventFolderRenamedOutsideTheApp(fetched.AGathering):
    """The library `harbour` holding `Harbour Day`, its gathering fed by the owner's Google; the folder renamed in
    Explorer between the approval and the import."""

    def test_the_import_is_refused_in_a_sentence_and_lands_once_the_folder_is_where_the_gathering_keeps_it(self):
        self.services.add("picker", "pick-1", "IMG_3101.jpg", sent("IMG_3101.jpg"), "2026-11-22T12:30:00.000Z")
        self.add_picker(self.connect("google", "g-1", "wren@example.org"))
        self.wait()
        candidate = self.queue()[0]["id"]
        self.post("decide", id=self.gathering, candidates=[candidate], status="approved")
        away = self.folder + " (old)"
        os.rename(self.folder, away)

        with stopped_indexing():
            refused = self.post("import", 400, id=self.gathering)
        self.assertEqual(gather_import.FOLDER_GONE, refused["error"])
        self.assertEqual([], os.listdir(away), "nothing moved")
        self.assertFalse(os.path.exists(self.folder), "no folder made at the old name")
        self.assertEqual(("approved", None), (self.queue()[0]["status"], self.queue()[0]["imported_photo_id"]))
        self.assertEqual(1, len(held_files(gather.file_in(self.home.data))), "the file still held")

        os.rename(away, self.folder)
        with stopped_indexing():
            self.assertEqual(1, self.post("import", id=self.gathering)["changed"])
        self.assertEqual(["IMG_3101.jpg"], os.listdir(self.folder))
        self.assertEqual([], held_files(gather.file_in(self.home.data)))


if __name__ == "__main__":
    unittest.main()
