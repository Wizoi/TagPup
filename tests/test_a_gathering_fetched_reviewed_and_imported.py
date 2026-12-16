"""The owner gathers an event's photos from connected accounts, reviews them and imports the keepers (Integration, I39;
docs/plans/event-gathering.md, F5): a Picker session fetched, stopped half way and fetched again takes nothing in twice;
a token that expires mid-fetch is refreshed and the fetch goes on; two sources sending one photo make one candidate and
a duplicate; a source removed while it is fetched stops after its item, what it took in kept; the owner approves and
imports through the routes, and the photo lands in the event folder with its provenance; the owner sees each
candidate's picture by its id and tags, titles and captions it while it waits, up to the moment its import places it,
and the file holds what the review left. A Takeout holding photos the library has already makes them duplicates of
the library's photos, never imported again; a source added while another of the gathering is fetched is taken, the
one being fetched refused.

Google and Microsoft are faked at tagpup.services.https_json (`ask` and `download`), the accounts connected through the
real connect flow (tests/test_connecting_accounts.FakeServices). A library in a home of its own, Flask's test client;
the fetch runs on the job's own thread, waited for. Fictional names and example.org only.
"""
import collections
import io
import os
import sys
import threading
import unittest
import urllib.parse
from unittest import mock

from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import photo_rows  # noqa: E402
from test_connecting_accounts import CLIENTS, FakeServices  # noqa: E402
from view_library import ViewLibrary, make_jpeg  # noqa: E402

from tagpup import runtime as runtimes  # noqa: E402
from tagpup.core.result import Result  # noqa: E402
from tagpup.jobs import gather_fetch as fetch_job  # noqa: E402
from tagpup.runtime import Runtime  # noqa: E402
from tagpup.core.result import Conflict  # noqa: E402
from tagpup.files import field_values, thumbs  # noqa: E402
from tagpup.services import accounts, connected_accounts, gather_fetch, gather_import, gatherings  # noqa: E402
from tagpup.services import https_json  # noqa: E402
from tagpup.services.sources import google_picker  # noqa: E402
from tagpup.store import gather  # noqa: E402
from tagpup.web import app as web  # noqa: E402

LOCAL = "http://localhost:8090"
SIGNED = {"X-TagPup": "1"}


class Services(FakeServices):
    """The token endpoints of FakeServices, and a Picker session and a OneDrive folder holding `items`."""

    def __init__(self):
        super().__init__()
        self.picked, self.folder, self.files, self.downloads = [], [], {}, []
        self.listed_with = []

    def add(self, where, remote_id, name, data, taken):
        url = "https://files.example.org/%s/%s" % (where, remote_id)
        self.files[url] = data
        (self.picked if where == "picker" else self.folder).append((remote_id, name, url, taken))

    def ask(self, url, form=None, bearer=None, timeout=None):
        if url.startswith(google_picker.MEDIA_ITEMS):
            self.listed_with.append(bearer)
            if self.tokens.get(bearer, ("",))[0] != "google":
                return 401, {}
            query = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
            start = int(query.get("pageToken", ["0"])[0])
            page = self.picked[start:start + 2]
            answer = {"mediaItems": [{"id": remote_id, "type": "PHOTO", "createTime": taken,
                                      "mediaFile": {"baseUrl": base, "filename": name}}
                                     for remote_id, name, base, taken in page]}
            if start + 2 < len(self.picked):
                answer["nextPageToken"] = str(start + 2)
            return 200, answer
        if url.startswith("https://graph.microsoft.com/v1.0/me/drive/items/"):
            return 200, {"value": [{"id": remote_id, "name": name, "file": {}, "photo": {"takenDateTime": taken},
                                    "@microsoft.graph.downloadUrl": url} for remote_id, name, url, taken in self.folder]}
        return super().ask(url, form, bearer, timeout)

    def download(self, url, take, bearer=None, timeout=None):
        base = url[:-2] if url.endswith("=d") else url
        self.downloads.append(base)
        return 200, take(io.BytesIO(self.files[base]))


def jpeg(folder, name, shade):
    with open(make_jpeg(os.path.join(folder, name), shade=shade, size=(48, 32)), "rb") as handle:
        return handle.read()


class AGathering(unittest.TestCase):
    def setUp(self):
        self.vl = ViewLibrary(self, "harbour")
        self.folder = os.path.join(self.vl.pictures, "Harbour Day")
        os.makedirs(self.folder)
        photo_rows.hold(self.vl.conn, self.folder)
        self.vl.conn.commit()
        self.home = self.vl.home
        self.enterContext(accounts.cheap_hashing_for_tests())
        accounts.make_first_admin(accounts.file_in(self.home.data), "warden", "Ada Warden", "a long meadow walk")
        connected_accounts.forget()
        self.addCleanup(connected_accounts.forget)
        self.services = Services()
        self.enterContext(mock.patch.object(https_json, "ask", self.services.ask))
        self.enterContext(mock.patch.object(https_json, "download", self.services.download))
        self.runtime = Runtime()
        made = web.create_app(startup=self.vl.library, runtime=self.runtime)
        made.testing = True
        self.client = made.test_client()
        for service, (client_id, secret) in CLIENTS.items():
            self.check(self.client.post("/api/connected/clients", base_url=LOCAL, json={
                "service": service, "client_id": client_id, "client_secret": secret}))
        self.gathering = self.post("create", folder=self.folder, window_start="2026-11-22T00:00:00Z",
                                   window_end="2026-11-23T00:00:00Z", zone="Europe/London", sources=[])["gathering"]["id"]
        self.sent = os.path.join(self.home.root, "sent")
        self.addCleanup(fetch_job.FETCHER.wait)

    def check(self, reply, status=200):
        self.assertEqual(status, reply.status_code, reply.get_data(as_text=True))
        return reply.get_json()

    def post(self, name, expect=200, **body):
        return self.check(self.client.post("/harbour/api/gather/" + name, base_url=LOCAL, headers=SIGNED, json=body),
                          expect)

    def get(self, name, **query):
        return self.check(self.client.get("/harbour/api/gather/" + name, base_url=LOCAL, query_string=query))

    def connect(self, service, account_id, address):
        url = self.check(self.client.post("/api/connected/start", base_url=LOCAL, headers=SIGNED, json={
            "service": service, "for_name": "Wren Ashby", "next": "/harbour/"}))["url"]
        asked = {key: values[0] for key, values in urllib.parse.parse_qs(urllib.parse.urlsplit(url).query).items()}
        code = self.services.grant(asked, service, account_id, address)
        self.client.get("/api/connected/%s/callback" % service, base_url=LOCAL,
                        query_string={"state": asked["state"], "code": code})
        return next(row["id"] for row in connected_accounts.listed(self.home.data)
                    if row["service_account_id"] == account_id)

    def picks(self, count, shade=40):
        for n in range(count):
            self.services.add("picker", "pick-%d" % n, "IMG_%04d.jpg" % n,
                              jpeg(self.sent, "p%d.jpg" % n, (shade + 50 * n, 90, 200 - 30 * n)),
                              "2026-11-22T1%d:00:00.000Z" % n)

    def add_picker(self, account):
        return self.post("sources/add", id=self.gathering, source="google_picker", account=account, session="sess-1")

    def picture(self, candidate, view, expect=200, **headers):
        reply = self.client.get("/harbour/api/gather/picture", base_url=LOCAL, headers=headers,
                                query_string={"candidate": candidate, "view": view})
        self.assertEqual(expect, reply.status_code, reply.get_data()[:200])
        return reply

    def queue(self, **query):
        return self.get("candidates", id=self.gathering, **query)["candidates"]

    def wait(self):
        self.assertTrue(fetch_job.FETCHER.wait(30))

    def added(self):
        return self.get("one", id=self.gathering)["gathering"]["added"]


class APickerSessionStoppedHalfWay(AGathering):

    def test_fetched_again_it_goes_on_and_takes_nothing_in_twice(self):
        account = self.connect("google", "g-1", "wren@example.org")
        self.picks(4)
        with mock.patch.object(fetch_job.Fetcher, "ask"):   # added, not fetched: the fetch is run below, stopped
            self.add_picker(account)
        taken = []
        original = gather_fetch._Run._take

        def counted(run, *args):
            original(run, *args)
            taken.append(1)
        with mock.patch.object(gather_fetch._Run, "_take", counted):
            result = gather_fetch.fetch(self.vl.library, self.home.data, self.gathering, lambda: len(taken) >= 3)
        self.assertEqual(3, result.changed)
        self.assertEqual(("stopped", gather_fetch.STOPPED_HERE), (self.added()[0]["state"], self.added()[0]["said"]))

        self.post("fetch", id=self.gathering)
        self.wait()
        self.assertEqual(4, len(self.queue()), "the fourth taken in, none twice")
        self.assertEqual(4, len(self.services.downloads), "nothing downloaded twice")
        self.assertEqual("done", self.added()[0]["state"])
        self.assertEqual(4, len(set(c["taken_at"] for c in self.queue())), "dated by Google where the file holds none")

    def test_a_fetch_killed_between_arrival_and_check_is_checked_first_next_time(self):
        account = self.connect("google", "g-1", "wren@example.org")
        self.picks(1)
        with mock.patch.object(gather_fetch, "arrive", side_effect=KeyboardInterrupt), \
                mock.patch.object(fetch_job.Fetcher, "ask"):
            self.add_picker(account)
            with self.assertRaises(KeyboardInterrupt):
                gather_fetch.fetch(self.vl.library, self.home.data, self.gathering, lambda: False)
        unsettled = lambda conn: conn.execute("SELECT COUNT(*) FROM candidates WHERE signature IS NULL").fetchone()[0]
        self.assertEqual(1, gather.read(gather.file_in(self.home.data), unsettled))
        self.post("fetch", id=self.gathering)
        self.wait()
        self.assertEqual(0, gather.read(gather.file_in(self.home.data), unsettled))
        self.assertEqual(1, len(self.services.downloads))


class ATokenExpiresMidFetch(AGathering):

    def test_it_is_refreshed_and_the_fetch_goes_on(self):
        account = self.connect("google", "g-1", "wren@example.org")
        self.picks(4)
        later = [0.0]
        real = connected_accounts.time.time
        self.enterContext(mock.patch.object(connected_accounts.time, "time", lambda: real() + later[0]))
        original = https_json.download

        def expiring(url, take, bearer=None, timeout=None):
            answer = original(url, take, bearer)
            later[0] = 7200.0   # the hour of the first token is past after the first item
            return answer
        with mock.patch.object(https_json, "download", expiring):
            self.add_picker(account)
            self.wait()
        self.assertEqual(4, len(self.queue()))
        self.assertGreater(len(set(self.services.listed_with)), 1, "the listing's token refreshed")
        self.assertEqual("done", self.added()[0]["state"])


class TwoSourcesSendOnePhoto(AGathering):

    def test_one_is_kept_and_the_other_a_duplicate_of_it(self):
        google = self.connect("google", "g-1", "wren@example.org")
        onedrive = self.connect("microsoft", "m-1", "wren@example.org")
        data = jpeg(self.sent, "same.jpg", (120, 60, 30))
        self.services.add("picker", "pick-a", "IMG_0001.jpg", data, "2026-11-22T10:00:00.000Z")
        self.services.add("folder", "od-a", "IMG_0001.jpg", data, "2026-11-22T10:00:00Z")
        self.add_picker(google)
        self.wait()
        self.post("sources/add", id=self.gathering, source="onedrive", account=onedrive, folder="folder-1")
        self.wait()
        statuses = sorted(c["status"] for c in self.queue())
        self.assertEqual(["duplicate", "pending"], statuses)


class ASourceRemovedWhileFetched(AGathering):

    def test_it_stops_after_its_item_and_keeps_what_came_in(self):
        account = self.connect("google", "g-1", "wren@example.org")
        self.picks(4)
        original = gather_fetch._Run._take

        def removing(run, *args):
            original(run, *args)
            gather.write(gather.file_in(self.home.data), lambda conn: conn.execute("DELETE FROM source_cursors"))
        with mock.patch.object(gather_fetch._Run, "_take", removing):
            self.add_picker(account)
            self.wait()
        self.assertEqual(1, len(self.queue()), "the item under way kept, no other fetched")
        self.assertEqual([], self.added())


class TheOwnerApprovesThenImports(AGathering):

    def test_the_photo_lands_in_the_event_folder_with_its_sender(self):
        account = self.connect("google", "g-1", "wren@example.org")
        self.picks(2)
        self.add_picker(account)
        self.wait()
        first, second = [c["id"] for c in self.queue()]
        decided = self.post("decide", id=self.gathering, candidates=[first, second, 999], status="approved")
        self.assertEqual((2, [999]), (decided["changed"], decided["unchanged"]))
        self.post("decide", id=self.gathering, candidates=[second], status="rejected")
        with mock.patch.object(runtimes, "index_folder", return_value=lambda folder, report: Result()):
            imported = self.post("import", id=self.gathering)
        self.assertEqual(1, imported["changed"])
        self.assertTrue(imported["indexing"])
        self.assertEqual(["IMG_0000.jpg"], sorted(os.listdir(self.folder)))
        shown = self.get("one", id=self.gathering)["gathering"]
        self.assertEqual({"imported": 1, "rejected": 1}, {k: v for k, v in shown["counts"].items() if v})
        self.assertEqual("Wren Ashby", shown["contributors"][0]["display_name"])
        self.assertEqual("imported", self.queue(status="imported")[0]["status"])
        self.assertEqual(0, self.post("decide", id=self.gathering, candidates=[first], status="pending")["changed"],
                         "an imported one is not moved")
        self.post("decide", 404, id=self.gathering + 1, candidates=[first], status="pending")


def keywords(path):
    """The tags the file at `path` holds, as the library's own reader reads them."""
    with field_values.opened() as reader:
        raw = reader.whole([path])[0]["raw_metadata"]
    held = raw.get("XMP:Subject") or []
    return sorted({held} if isinstance(held, str) else set(held))


class TheOwnerTagsWhileReviewing(AGathering):

    def setUp(self):
        super().setUp()
        self.picks(2)
        self.add_picker(self.connect("google", "g-1", "wren@example.org"))
        self.wait()
        self.first, self.second = [c["id"] for c in self.queue()]

    def review(self, expect=200, **body):
        return self.post("review", expect, id=self.gathering, **body)

    def import_approved(self, changed):
        with mock.patch.object(runtimes, "index_folder", return_value=lambda folder, report: Result()):
            self.assertEqual(changed, self.post("import", id=self.gathering)["changed"])

    def test_what_the_review_left_is_what_the_file_holds(self):
        shown = self.review(candidate=self.first, tags=["People/Wren Ashby", " Events/Harbour Day ", "People/Wren Ashby"],
                            title="On the quay")
        self.assertEqual(1, shown["changed"])
        self.assertEqual((["People/Wren Ashby", "Events/Harbour Day"], "On the quay", None),
                         (shown["candidate"]["tags"], shown["candidate"]["title"], shown["candidate"]["caption"]))
        self.assertEqual(0, self.review(candidate=self.first, title="On the quay")["changed"], "the same again: nothing")
        self.review(candidate=self.first, caption="Boats coming in")
        self.assertEqual(["People/Wren Ashby", "Events/Harbour Day"], self.queue()[0]["tags"], "a field left out is kept")
        self.post("decide", id=self.gathering, candidates=[self.first], status="approved")
        self.review(candidate=self.first, tags=["People/Wren Ashby"])   # approved, not yet imported: still the owner's
        self.import_approved(1)
        self.assertEqual(["People/Wren Ashby"], keywords(os.path.join(self.folder, "IMG_0000.jpg")))
        self.review(409, candidate=self.first, tags=[])   # imported: no longer the review's

    def test_a_tag_given_while_the_import_runs_is_written_until_the_candidate_is_placed(self):
        self.post("decide", id=self.gathering, candidates=[self.first, self.second], status="approved")
        real = gather_import._place
        data, library = self.home.data, self.vl.library

        def tagged_on_the_way(library_, gather_path, folder, candidate, indexing):
            if candidate.id == self.second:   # the first is placed: refused; the second is not yet: taken
                with self.assertRaises(Conflict):
                    gatherings.review(library, data, self.gathering, self.first, {"tags": ["Events/Late"]})
                gatherings.review(library, data, self.gathering, self.second, {"tags": ["People/Wren Ashby"]})
            return real(library_, gather_path, folder, candidate, indexing)
        with mock.patch.object(gather_import, "_place", tagged_on_the_way):
            self.import_approved(2)
        self.assertEqual([], keywords(os.path.join(self.folder, "IMG_0000.jpg")))
        self.assertEqual(["People/Wren Ashby"], keywords(os.path.join(self.folder, "IMG_0001.jpg")))

    def test_a_rejected_one_a_bad_tag_and_another_gatherings_candidate_are_refused(self):
        self.post("decide", id=self.gathering, candidates=[self.second], status="rejected")
        self.review(409, candidate=self.second, title="Gone")
        self.review(400, candidate=self.first, tags=["People//Wren"])
        self.review(400, candidate=self.first, tags="People/Wren Ashby")
        self.review(404, candidate=self.first + 100, title="Nobody")
        other = self.post("create", folder=None, window_start="2026-11-22T00:00:00Z", window_end="2026-11-23T00:00:00Z",
                          zone="Europe/London", sources=[])["gathering"]["id"]
        self.post("review", 404, id=other, candidate=self.first, title="Not this one")
        self.assertEqual((None, []), (self.queue()[0]["title"], self.queue()[0]["tags"]), "nothing changed")


#: held_clips.HeldClip's shape (F8, tagpup.services.held_clips).
HeldClip = collections.namedtuple("HeldClip", "poster playable media_type converted under_way problem")


class TheOwnerSeesEachCandidate(AGathering):

    def setUp(self):
        super().setUp()
        self.picks(2)
        self.add_picker(self.connect("google", "g-1", "wren@example.org"))
        self.wait()
        self.first, self.second = [c["id"] for c in self.queue()]

    def test_a_photo_by_its_id_small_and_full(self):
        for view, side in (("thumb", thumbs.SIZE), ("full", 2048)):
            reply = self.picture(self.first, view)
            self.assertEqual("image/jpeg", reply.mimetype)
            self.assertEqual("private, max-age=86400", reply.headers["Cache-Control"])
            with Image.open(io.BytesIO(reply.get_data())) as img:
                self.assertEqual((48, 32), img.size, "no larger than it is")
                self.assertLessEqual(max(img.size), side)
                self.assertNotIn("exif", img.info)
        self.picture(self.first, "original", 400)
        self.picture(self.first + 100, "thumb", 404)
        self.post("decide", id=self.gathering, candidates=[self.second], status="rejected")
        self.picture(self.second, "thumb", 404)   # let go: its held file removed

    def test_a_held_file_that_does_not_decode_is_the_placeholder(self):
        gather_path = gather.file_in(self.home.data)
        held = gather.read(gather_path, lambda conn: conn.execute(
            "SELECT held_name FROM candidates WHERE id = ?", (self.first,)).fetchone()[0])
        with open(os.path.join(gather_import.holding_folder(gather_path), held), "wb") as handle:
            handle.write(b"not a picture at all")
        self.assertEqual(thumbs.placeholder(), self.picture(self.first, "thumb").get_data())

    def test_a_video_answers_its_poster_and_what_plays_as_held_clips_makes_them(self):
        gather_path = gather.file_in(self.home.data)
        contributor = self.queue()[0]["contributor_id"]
        clip = gather_import.take_in(gather_path, self.gathering, contributor, "google_picker",
                                     io.BytesIO(b"a clip's bytes " * 100), "VID_0001.mov").details["candidate"]
        made = os.path.join(self.home.root, "made")
        os.makedirs(made)
        poster, playable = os.path.join(made, "poster.jpg"), os.path.join(made, "playable.mp4")
        with open(poster, "wb") as handle:
            handle.write(thumbs.placeholder())
        with open(playable, "wb") as handle:
            handle.write(b"x" * 5000)
        asked = []

        def answering(*made_so_far):
            def ask(folder, name, extension, find_ffmpeg):
                asked.append(extension)
                return HeldClip(*made_so_far)
            return mock.patch.object(gatherings, "_held_clips", return_value=mock.Mock(ask=ask))
        with answering(None, None, None, False, True, None):
            self.assertEqual({"success": True, "under_way": True}, self.picture(clip, "thumb", 202).get_json())
            self.picture(clip, "full", 202)
        with answering(poster, playable, "video/mp4", True, False, None):
            self.assertEqual(thumbs.placeholder(), self.picture(clip, "thumb").get_data())
            reply = self.picture(clip, "full", 206, Range="bytes=0-99")
            self.assertEqual((b"x" * 100, "video/mp4"), (reply.get_data(), reply.mimetype))
        with answering(None, None, None, False, False, "It is no video."):
            self.assertEqual(thumbs.placeholder(), self.picture(clip, "thumb").get_data())
            self.assertEqual("It is no video.", self.picture(clip, "full", 400).get_json()["error"])
        self.assertEqual({".mov"}, set(asked), "asked by the name it is imported under")



def exif_jpeg(shade, taken):
    """A JPEG of its own picture (`shade`) holding an EXIF DateTimeOriginal `taken`, as a camera writes it."""
    exif = Image.Exif()
    exif.get_ifd(0x8769)[0x9003] = taken
    out = io.BytesIO()
    Image.new("RGB", (64, 48), (shade, 120, 200 - shade)).save(out, "JPEG", exif=exif.tobytes())
    return out.getvalue()


class ATakeoutWithPhotosTheLibraryHas(AGathering):

    def test_they_are_duplicates_of_the_librarys_photos_and_only_the_new_one_is_imported(self):
        kept = exif_jpeg(30, "2026:11:22 10:00:00")
        with open(os.path.join(self.folder, "IMG_2201.jpg"), "wb") as handle:
            handle.write(kept)
        photo_id = photo_rows.add_indexed(self.vl.conn, os.path.join(self.folder, "IMG_2201.jpg"),
                                          {"EXIF:DateTimeOriginal": "2026:11:22 10:00:00"})
        self.vl.conn.commit()
        export = os.path.join(self.home.root, "takeout", "Takeout", "Google Photos")
        for folder, name, data in (("Photos from 2026", "IMG_2201.jpg", kept),
                                   ("Photos from 2026", "IMG_2202.jpg", exif_jpeg(160, "2026:11:22 11:00:00")),
                                   ("Harbour Day", "IMG_2201.jpg", kept)):   # an album holds it again
            os.makedirs(os.path.join(export, folder), exist_ok=True)
            with open(os.path.join(export, folder, name), "wb") as handle:
                handle.write(data)
        self.check(self.client.post("/harbour/api/gather/sources/takeout", base_url=LOCAL, headers=SIGNED, json={
            "id": self.gathering, "parts": [os.path.dirname(os.path.dirname(export))], "name": "Wren Ashby"}))
        self.wait()
        found = {c["original_name"]: c for c in self.queue()}
        self.assertEqual(["IMG_2201.jpg", "IMG_2202.jpg"], sorted(found), "the album's copy is the same item")
        self.assertEqual(("duplicate", photo_id), (found["IMG_2201.jpg"]["status"],
                                                   found["IMG_2201.jpg"]["duplicate_of_photo_id"]))
        self.assertEqual("pending", found["IMG_2202.jpg"]["status"])

        self.post("fetch", id=self.gathering)
        self.wait()
        self.assertEqual(2, len(self.queue()), "fetched again: nothing taken in twice")
        approved = self.post("decide", id=self.gathering, candidates=[found["IMG_2202.jpg"]["id"]], status="approved")
        self.assertEqual(1, approved["changed"])
        with mock.patch.object(runtimes, "index_folder", return_value=lambda folder, report: Result()):
            self.assertEqual(1, self.post("import", id=self.gathering)["changed"])
        self.assertEqual(["IMG_2201.jpg", "IMG_2202.jpg"], sorted(os.listdir(self.folder)), "the library's not again")


class ASourceAddedWhileAnotherIsFetched(AGathering):

    def test_it_is_taken_and_only_the_one_being_fetched_is_refused(self):
        google = self.connect("google", "g-1", "wren@example.org")
        onedrive = self.connect("microsoft", "m-1", "wren@example.org")
        self.picks(1)
        self.services.add("folder", "od-a", "IMG_0100.jpg", jpeg(self.sent, "od.jpg", (10, 200, 10)),
                          "2026-11-22T12:00:00Z")
        inside, go_on = threading.Event(), threading.Event()
        original = gather_fetch._Run._take

        def held(run, *args):
            inside.set()
            go_on.wait(30)
            original(run, *args)
        with mock.patch.object(gather_fetch._Run, "_take", held):
            self.add_picker(google)
            self.assertTrue(inside.wait(30))
            self.post("sources/add", 409, id=self.gathering, source="google_picker", account=google, session="sess-2")
            self.post("sources/add", id=self.gathering, source="onedrive", account=onedrive, folder="folder-1")
            go_on.set()
            self.wait()
        self.assertEqual(["IMG_0000.jpg", "IMG_0100.jpg"], sorted(c["original_name"] for c in self.queue()))
        self.assertEqual({"done"}, {source["state"] for source in self.added()})
