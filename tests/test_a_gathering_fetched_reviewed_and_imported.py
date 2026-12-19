"""The owner gathers an event's photos from connected accounts, reviews them and imports the keepers (Integration, I39;
docs/plans/event-gathering.md, F5): a Picker session fetched, stopped half way and fetched again takes nothing in twice;
a token that expires mid-fetch is refreshed and the fetch goes on; two sources sending one photo make one candidate and
a duplicate; a source removed while it is fetched stops after its item, what it took in kept; the owner approves and
imports through the routes, and the photo lands in the event folder with its provenance; the owner sees each
candidate's picture by its id; the tags, title and caption given in review, while pending or approved and up to the
moment its import places it, are what it lands with. A source added while another of the gathering is fetched
is taken, the one being fetched refused. The replies the Gather page reads of each write are held to its page test's
fixture (tests/frontend/fixtures/gather_replies.json; tests/frontend/write-replies.mjs). The owner presses Pick from
Google (G2): a Picker session is made with the connection's token and added as the source, fetched once picked, and
deleted at Google once fetched whole; a second press starts the source over with a new session; a connection not
there, one to sign in again, a finished gathering and Google not answering are each said, and nothing is added. The owner chooses a OneDrive folder (the root, a
subfolder and its parent, hundreds of children read page after page, a connection not there, refused by Microsoft
or Microsoft away), and it fetches the photos and videos directly in it, on an event's gathering only those near its
dates (a family's folder of years: a stop part way goes on with nothing brought twice or skipped), on a backfill's every
one; by default a OneDrive source is the Camera Roll and its folders, only those taken in the window, a stop going on
in the folder it stopped in, and a folder shared with the same account is a source beside it.

Google and Microsoft are faked at tagpup.services.https_json (`ask` and `download`), the accounts connected through the
real connect flow (tests/test_connecting_accounts.FakeServices). A library in a home of its own, Flask's test client;
the fetch runs on the job's own thread, waited for. Fictional names and example.org only.
"""
import collections
import io
import json
import os
import sys
import threading
import unittest
import urllib.parse
from unittest import mock

from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import corpus  # noqa: E402
import page_fixtures  # noqa: E402
import photo_rows  # noqa: E402
from test_connecting_accounts import CLIENTS, FakeServices  # noqa: E402
from view_library import ViewLibrary, make_jpeg  # noqa: E402

from tagpup import runtime as runtimes  # noqa: E402
from tagpup.core.result import Result  # noqa: E402
from tagpup.jobs import gather_fetch as fetch_job  # noqa: E402
from tagpup.runtime import Runtime  # noqa: E402
from tagpup.files import field_values, holding, thumbs  # noqa: E402
from tagpup.services import accounts, connected_accounts, gather_fetch, gather_import, gatherings  # noqa: E402
from tagpup.services import https_json  # noqa: E402
from tagpup.core.result import Unavailable  # noqa: E402
from tagpup.services.sources import google_picker, onedrive  # noqa: E402
from tagpup.store import gather, gather_review  # noqa: E402
from tagpup.web import app as web  # noqa: E402

LOCAL = "http://localhost:8090"
SIGNED = {"X-TagPup": "1"}


class Services(FakeServices):
    """The token endpoints of FakeServices, and a Picker session and a OneDrive folder holding `items`."""

    def __init__(self):
        super().__init__()
        self.picked, self.folder, self.files, self.downloads = [], [], {}, []
        self.listed_with, self.sessions = [], []
        self.made, self.ended, self.unpicked = [], [], set()   # Picker sessions made, deleted, and not yet picked
        self.made_with = []   # (bearer, JSON body, whether the Picker's host was the one allowed) of each session asked
        self.picker_down = self.sessions_refused = False
        self.session_status, self.session_left_out = 200, ()   # Google's answer to a create, and keys it leaves out

    def add(self, where, remote_id, name, data, taken):
        url = "https://files.example.org/%s/%s" % (where, remote_id)
        self.files[url] = data
        (self.picked if where == "picker" else self.folder).append((remote_id, name, url, taken))

    def ask(self, url, form=None, bearer=None, timeout=None, hosts=None, body=None, method=None):
        if url == google_picker.SESSIONS or url.startswith(google_picker.SESSIONS + "/"):
            return self._session(url, bearer, hosts, body, method)
        if url.startswith(google_picker.MEDIA_ITEMS):
            self.listed_with.append(bearer)
            if self.tokens.get(bearer, ("",))[0] != "google":
                return 401, {}
            query = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
            self.sessions.append(query["sessionId"][0])
            if query["sessionId"][0] in self.unpicked:
                return 400, {"error": {"code": 400, "status": google_picker.NOT_PICKED_YET}}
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

    def _session(self, url, bearer, hosts, body, method):
        """Google's sessions: one made by a POST (not yet picked: its listing answers NOT_PICKED_YET), deleted by a
        DELETE, as Google's PickingSession is shaped."""
        if self.picker_down:
            raise https_json.Unavailable("photospicker.googleapis.com did not answer (TimeoutError)")
        if self.tokens.get(bearer, ("",))[0] != "google" or self.sessions_refused:
            return 401, {}
        if method == "DELETE":
            self.ended.append(urllib.parse.unquote(url.rsplit("/", 1)[1]))
            return 200, {}
        self.made_with.append((bearer, body, hosts(urllib.parse.urlsplit(url).hostname)))
        if self.session_status != 200:
            return self.session_status, {"error": {"code": self.session_status, "status": "PERMISSION_DENIED"}}
        session = "picker-%d" % (len(self.made) + 1)
        self.made.append(session)
        self.unpicked.add(session)
        # the keys and shapes of a real session's answer (one made and deleted 2026-12-16), values invented
        answer = {"id": session, "mediaItemsSet": False, "pickerUri": "https://photos.example.org/picker/" + session,
                  "pollingConfig": {"pollInterval": "5s", "timeoutIn": "1799.512345678s"},
                  "expireTime": "2026-11-23T10:00:00.123456Z"}
        return 200, {key: value for key, value in answer.items() if key not in self.session_left_out}

    def download(self, url, take, bearer=None, timeout=None, hosts=None):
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

    def held_folder(self, name):
        """Another folder the library holds: a second gathering's, since a folder has one unfinished at a time."""
        folder = os.path.join(self.vl.pictures, name)
        os.makedirs(folder)
        photo_rows.hold(self.vl.conn, folder)
        self.vl.conn.commit()
        return folder

    def check(self, reply, status=200):
        self.assertEqual(status, reply.status_code, reply.get_data(as_text=True))
        return reply.get_json()

    def post(self, name, expect=200, **body):
        return self.check(self.client.post("/harbour/api/gather/" + name, base_url=LOCAL, headers=SIGNED, json=body),
                          expect)

    def get(self, name, **query):
        return self.check(self.client.get("/harbour/api/gather/" + name, base_url=LOCAL, query_string=query))

    def connect(self, service, account_id, address, for_name="Wren Ashby"):
        url = self.check(self.client.post("/api/connected/start", base_url=LOCAL, headers=SIGNED, json={
            "service": service, "for_name": for_name, "next": "/harbour/"}))["url"]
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

    def add_picker(self, account, session="sess-1"):
        """A Picker session added, then its Fetch pressed, as the page's Pick and its asking do: the add's reply."""
        added = self.post("sources/add", id=self.gathering, source="google_picker", account=account, session=session)
        self.fetch_source("google_picker", account)
        return added

    def add_onedrive(self, account, folder, gathering=None, **more):
        """A OneDrive source added, then its Fetch pressed, as the page's Use this folder does."""
        gathering = self.gathering if gathering is None else gathering
        self.post("sources/add", id=gathering, source="onedrive", account=account, folder=folder, **more)
        self.fetch_source("onedrive", account, folder, gathering=gathering)

    def fetch_source(self, source, account, folder="", expect=200, gathering=None):
        """The source's own Fetch pressed (POST /api/gather/fetch naming it)."""
        return self.post("fetch", expect, id=self.gathering if gathering is None else gathering, source=source,
                         account=account, folder=folder)

    def sources(self, gathering=None):
        """The keys (source, account_id, place) of the gathering's sources, in the order store.sources lists them."""
        return list(gather.read(gather.file_in(self.home.data), lambda conn: gather_review.sources(
            conn, self.gathering if gathering is None else gathering)))

    def press_fetch(self, expect=200, gathering=None):
        """Each source's own Fetch pressed, one after another, as the owner presses each source's button."""
        for source, account, place in self.sources(gathering):
            self.fetch_source(source, account, place, expect, gathering)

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
            result = gather_fetch.fetch(self.vl.library, self.home.data, self.gathering, lambda: len(taken) >= 3, self.sources()[0])
        self.assertEqual(3, result.changed)
        self.assertEqual(("stopped", gather_fetch.STOPPED_HERE), (self.added()[0]["state"], self.added()[0]["said"]))

        self.press_fetch()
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
                gather_fetch.fetch(self.vl.library, self.home.data, self.gathering, lambda: False, self.sources()[0])
        unsettled = lambda conn: conn.execute("SELECT COUNT(*) FROM candidates WHERE signature IS NULL").fetchone()[0]
        self.assertEqual(1, gather.read(gather.file_in(self.home.data), unsettled))
        self.press_fetch()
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

        def expiring(url, take, bearer=None, timeout=None, hosts=None):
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
        self.add_onedrive(onedrive, "folder-1")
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

    def test_removed_and_added_again_mid_item_the_new_session_is_not_written_over(self):
        account = self.connect("google", "g-1", "wren@example.org")
        self.picks(3)
        original, data = gather_fetch._Run._take, self.home.data

        def started_over(run, *args):
            original(run, *args)
            if run.cursor.get("session") == "sess-1":
                gatherings.remove_source(self.vl.library, data, self.gathering, "google_picker", account)
                gatherings.add_source(self.vl.library, data, self.gathering, "google_picker", account, where="sess-2")
        with mock.patch.object(gather_fetch._Run, "_take", started_over):
            self.add_picker(account)
            self.wait()
        self.assertEqual([("waiting", 0)], [(s["state"], s["fetched"]) for s in self.added()],
                         "the new start, as it was added: the first session's fetch wrote nothing over it")
        self.press_fetch()
        self.wait()
        self.assertEqual("sess-2", self.services.sessions[-1], "the new session is the one fetched")
        self.assertEqual(3, len(self.queue()), "each picked once")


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


class TheOwnerFinishesAGathering(AGathering):

    def test_its_unwanted_held_files_are_let_go_once_nothing_is_approved_or_fetched(self):
        self.picks(3)
        self.add_picker(self.connect("google", "g-1", "wren@example.org"))
        self.wait()
        kept, rejected, pending = [c["id"] for c in self.queue()]
        gather_path = gather.file_in(self.home.data)
        held = dict(gather.read(gather_path, lambda conn: conn.execute("SELECT id, held_name FROM candidates").fetchall()))
        sizes = dict(gather.read(gather_path, lambda conn: conn.execute("SELECT id, size FROM candidates").fetchall()))
        self.post("decide", id=self.gathering, candidates=[kept], status="approved")
        self.post("decide", id=self.gathering, candidates=[rejected], status="rejected")
        refused = self.post("finish", 409, id=self.gathering)
        self.assertEqual(1, refused["still_approved"], refused)
        with mock.patch.object(runtimes, "index_folder", return_value=lambda folder, report: Result()):
            self.assertEqual(1, self.post("import", id=self.gathering)["changed"])
        with mock.patch.object(fetch_job.FETCHER, "fetching", return_value=True):
            self.post("finish", 409, id=self.gathering)

        finished = self.post("finish", id=self.gathering)
        self.assertEqual((2, sizes[rejected] + sizes[pending]), (finished["files"], finished["bytes"]))
        folder = gather_import.holding_folder(gather_path)
        self.assertEqual([False, False], [os.path.isfile(holding.path_of(folder, held[each])) for each in (rejected, pending)])
        shown = self.get("one", id=self.gathering)["gathering"]
        self.assertIsNotNone(shown["finished_at"])
        self.assertFalse(shown["open"])
        self.post("decide", 400, id=self.gathering, candidates=[rejected], status="pending")
        self.assertEqual("finished", self.post("finish", 409, id=self.gathering)["ended"])
        self.assertTrue(gather_fetch.fetch(self.vl.library, self.home.data, self.gathering, lambda: False,
                                           self.sources()[0]).refused)

    def test_a_file_held_open_while_it_finishes_is_removed_by_the_next_sweep(self):
        self.picks(2)
        self.add_picker(self.connect("google", "g-1", "wren@example.org"))
        self.wait()
        rejected, pending = [c["id"] for c in self.queue()]
        gather_path = gather.file_in(self.home.data)
        held = dict(gather.read(gather_path, lambda conn: conn.execute("SELECT id, held_name FROM candidates").fetchall()))
        folder = gather_import.holding_folder(gather_path)
        self.post("decide", id=self.gathering, candidates=[rejected], status="rejected")
        with open(holding.path_of(folder, held[rejected]), "rb"):   # another program holds it open
            finished = self.post("finish", id=self.gathering)
        self.assertEqual(1, finished["files"], "the one not held open removed; the other said nowhere as removed")
        self.assertTrue(os.path.isfile(holding.path_of(folder, held[rejected])))
        self.assertEqual(1, gather_import.swept(gather_path), "a finished gathering's candidates want no file")
        self.assertFalse(os.path.isfile(holding.path_of(folder, held[rejected])))
        self.assertFalse(os.path.isfile(holding.path_of(folder, held[pending])))


class TheOwnerKeepsADuplicateAfterAll(AGathering):

    def test_once_its_keeper_is_imported_it_is_not_moved_and_its_file_is_let_go(self):
        self.picks(1)
        self.add_picker(self.connect("google", "g-1", "wren@example.org"))
        self.wait()
        gather_path = gather.file_in(self.home.data)
        folder = gather_import.holding_folder(gather_path)
        keeper = self.queue()[0]
        other = gather_import.take_in(gather_path, self.gathering, keeper["contributor_id"], "google_picker",
                                      io.BytesIO(jpeg(self.sent, "q.jpg", (41, 90, 200))), "IMG_9000.jpg")
        other = other.details["candidate"]
        gather.write(gather_path, lambda conn: (   # stacked on the keeper, as the duplicate check stacks a near one
            gather.set_status(conn, other, gather.DUPLICATE),
            conn.execute("UPDATE candidates SET duplicate_of = ? WHERE id = ?", (keeper["id"], other))))
        held = dict(gather.read(gather_path, lambda conn: conn.execute("SELECT id, held_name FROM candidates").fetchall()))
        self.post("decide", id=self.gathering, candidates=[keeper["id"]], status="approved")
        real, said = holding.released, []

        def kept_after_all(folder_, names, wait=None):
            # the owner keeps the duplicate after all, while the release waits for a read of its file to end
            if held[other] in names and not said:
                said.append(self.post("decide", id=self.gathering, candidates=[other], status="pending"))
            return real(folder_, names, wait)
        with mock.patch.object(holding, "released", kept_after_all), \
                mock.patch.object(runtimes, "index_folder", return_value=lambda folder, report: Result()):
            self.assertEqual(1, self.post("import", id=self.gathering)["changed"])
        self.assertEqual((0, [other]), (said[0]["changed"], said[0]["unchanged"]),
                         "its keeper imported, its file is let go: it is not moved")
        status = gather.read(gather_path, lambda conn: conn.execute(
            "SELECT status FROM candidates WHERE id = ?", (other,)).fetchone()[0])
        self.assertEqual("duplicate", status)
        self.assertFalse(os.path.isfile(holding.path_of(folder, held[other])))
        self.post("decide", id=self.gathering, candidates=[other], status="approved")
        self.assertEqual("duplicate", self.queue(status="duplicate")[0]["status"], "nor approved later")


class TheOwnerPicksFromGoogle(AGathering):
    """Pick from Google: the session made and added in one press, picked in Google's tab, fetched, deleted at Google."""

    def session(self, account, expect=200):
        return self.post("google/session", expect, gathering=self.gathering, account=account)

    def test_the_session_is_made_and_added_then_fetched_once_picked_and_deleted_at_google(self):
        account = self.connect("google", "g-1", "wren@example.org")
        self.picks(2)
        with mock.patch.object(fetch_job.Fetcher, "ask") as asked:
            made = self.session(account)
        self.assertFalse(asked.called, "the fetch waits for the picks: the page's Fetch begins it")
        self.assertEqual({"success": True, "session": "picker-1", "picker_uri": "https://photos.example.org/picker/picker-1",
                          "poll_after": 5.0}, {k: v for k, v in made.items() if k != "source"})
        self.assertEqual("google_picker", made["source"]["source"], "the Source as add_source shows it")
        (bearer, body, own_host), = self.services.made_with
        self.assertEqual(("google", {}, True), (self.services.tokens[bearer][0], body, own_host),
                         "asked with the connection's token, as JSON, at the Picker's own host")
        added = self.added()
        self.assertEqual([("google_picker", account, "waiting", 0)],
                         [(s["source"], s["account_id"], s["state"], s["fetched"]) for s in added])
        self.assertEqual("Wren Ashby", self.get("one", id=self.gathering)["gathering"]["contributors"][0]["display_name"])

        self.press_fetch()   # pressed before the person has finished picking
        self.wait()
        self.assertEqual(("waiting", gather_fetch.NOT_READY), (self.added()[0]["state"], self.added()[0]["said"]))
        self.assertEqual([], self.services.ended, "a session not yet fetched is kept")

        self.services.unpicked.clear()   # picked in Google's tab
        self.press_fetch()
        self.wait()
        self.assertEqual(("done", 2), (self.added()[0]["state"], len(self.queue())))
        self.assertEqual(["picker-1"], self.services.ended, "fetched whole, it is deleted at Google")
        self.press_fetch()
        self.wait()
        self.assertEqual(["picker-1"], self.services.ended, "a done source is not fetched, nor deleted, again")

    def test_a_session_fetched_part_way_is_not_deleted(self):
        account = self.connect("google", "g-1", "wren@example.org")
        self.picks(3)
        self.session(account)
        self.services.unpicked.clear()
        taken, original = [], gather_fetch._Run._take

        def counted(run, *args):
            original(run, *args)
            taken.append(1)
        with mock.patch.object(gather_fetch._Run, "_take", counted):
            gather_fetch.fetch(self.vl.library, self.home.data, self.gathering, lambda: len(taken) >= 2, self.sources()[0])
        self.assertEqual(("stopped", []), (self.added()[0]["state"], self.services.ended))

    def test_a_fetch_told_to_stop_as_it_ends_leaves_the_delete_to_google(self):
        account = self.connect("google", "g-1", "wren@example.org")
        self.picks(2)
        self.session(account)
        self.services.unpicked.clear()
        taken, original = [], gather_fetch._Run._take

        def counted(run, *args):
            original(run, *args)
            taken.append(1)
        with mock.patch.object(gather_fetch._Run, "_take", counted):   # the drain's stop asked as the last item lands
            gather_fetch.fetch(self.vl.library, self.home.data, self.gathering, lambda: len(taken) >= 2, self.sources()[0])
        self.assertEqual(("done", []), (self.added()[0]["state"], self.services.ended),
                         "fetched whole, but the drain waits for no delete: the session runs out at Google")

    def test_a_second_press_before_picking_ends_the_first_session_at_google(self):
        account = self.connect("google", "g-1", "wren@example.org")
        self.session(account)
        self.assertEqual("picker-2", self.session(account)["session"])
        self.assertEqual(["picker-1"], self.services.ended, "the first tab then says its session ended")

    def test_a_second_press_makes_a_new_session_and_starts_the_source_over(self):
        account = self.connect("google", "g-1", "wren@example.org")
        self.picks(2)
        self.session(account)
        self.services.unpicked.clear()
        self.press_fetch()
        self.wait()
        self.assertEqual(2, self.added()[0]["fetched"])
        again = self.session(account)
        self.assertEqual("picker-2", again["session"])
        self.assertEqual([("waiting", 0)], [(s["state"], s["fetched"]) for s in self.added()], "started over, one source")
        self.services.unpicked.clear()
        self.press_fetch()
        self.wait()
        self.assertEqual("picker-2", self.services.sessions[-1], "the new session is the one fetched")
        self.assertEqual(2, len(self.queue()), "what the first session took in is not taken in twice")
        self.assertEqual("picker-2", self.services.ended[-1], "the second fetched whole, deleted")
        self.assertEqual("picker-1", self.services.ended[0], "the first, fetched whole, deleted")

    def test_a_press_while_that_source_is_fetched_starts_it_over_and_ends_the_first_session(self):
        account = self.connect("google", "g-1", "wren@example.org")
        self.session(account)
        gather.write(gather.file_in(self.home.data), lambda conn: gather_review.move_source(
            conn, self.gathering, "google_picker", account,
            dict(gather_review.source(conn, self.gathering, "google_picker", account), state=gather_review.FETCHING),
            "2026-11-22T10:00:00Z"))
        with mock.patch.object(fetch_job.FETCHER, "fetching", return_value=True):
            again = self.session(account)   # the run under way stops at its next item (#5063: never refused)
        self.assertEqual((["picker-1", "picker-2"], ["picker-1"]), (self.services.made, self.services.ended))
        self.assertEqual([("waiting", None, 0)], [(s["state"], s["said"], s["fetched"]) for s in self.added()])
        self.assertEqual("picker-2", gather.read(gather.file_in(self.home.data), lambda conn: gather_review.source(
            conn, self.gathering, "google_picker", account))["session"], again)

    def test_a_session_named_by_hand_that_is_not_a_sessions_shape_is_refused_and_nothing_added(self):
        account = self.connect("google", "g-1", "wren@example.org")
        for where in ("../sessions/x", "picker-1?pageSize=1", "picker 1", "picker-1/mediaItems", "picker%2F1",
                      "a" * (google_picker.MOST_SESSION + 1)):
            with self.subTest(where=where):
                refused = self.post("sources/add", 400, id=self.gathering, source="google_picker", account=account,
                                    session=where)
                self.assertEqual(gatherings.NOT_A_SESSION, refused["error"])
        self.assertEqual(([], []), (self.services.made, self.added()))
        self.post("sources/add", id=self.gathering, source="google_picker", account=account, session="Ab-9_z")
        self.assertEqual(["google_picker"], [s["source"] for s in self.added()], "letters, digits, - and _ are taken")

    def test_an_account_not_connected_or_of_microsoft_is_said_and_google_not_asked(self):
        onedrive = self.connect("microsoft", "m-1", "wren@example.org")
        self.assertEqual(connected_accounts.NOT_CONNECTED, self.session(999, 400)["error"])
        self.assertIn("Google", self.session(onedrive, 400)["error"])
        self.assertEqual(([], []), (self.services.made, self.added()))

    def test_a_connection_to_sign_in_again_is_said_without_signing_the_owner_out(self):
        account = self.connect("google", "g-1", "wren@example.org")
        connected_accounts.refused_by_service(self.home.data, account)
        refused = self.session(account, 409)
        self.assertEqual((True, connected_accounts.REFUSED_SIGN_IN % "Google"), (refused["sign_in_again"], refused["error"]))
        self.assertEqual(([], []), (self.services.made, self.added()))

    def test_a_token_google_refuses_twice_marks_the_connection_to_sign_in_again(self):
        account = self.connect("google", "g-1", "wren@example.org")
        self.services.sessions_refused = True   # Google answers 401 to the token, and to the one refreshed
        refused = self.session(account, 409)
        self.assertEqual((True, connected_accounts.REFUSED_SIGN_IN % "Google"), (refused["sign_in_again"], refused["error"]),
                         "one sentence, as the fetch says it")
        status = next(row["status"] for row in connected_accounts.listed(self.home.data) if row["id"] == account)
        self.assertEqual((gather.NEEDS_SIGN_IN, []), (status, self.added()))

    def test_a_finished_gathering_is_said_and_google_not_asked(self):
        account = self.connect("google", "g-1", "wren@example.org")
        self.post("finish", id=self.gathering)
        self.assertEqual(gatherings.FINISHED, self.session(account, 400)["error"])
        self.assertEqual([], self.services.made)
        self.post("google/session", 404, gathering=self.gathering + 1, account=account)

    def test_a_client_without_the_picker_api_is_said_as_that_not_as_sign_in_again(self):
        account = self.connect("google", "g-1", "wren@example.org")
        self.services.session_status = 403
        refused = self.session(account, 400)
        self.assertEqual(gatherings.NO_PICKER_API, refused["error"])
        self.assertNotIn("sign_in_again", refused)
        self.assertEqual([], self.added())

    def test_a_session_made_but_not_one_to_offer_is_deleted_before_the_503(self):
        account = self.connect("google", "g-1", "wren@example.org")
        self.services.session_left_out = ("pickerUri",)
        self.assertIn(gatherings.NO_SESSION, self.session(account, 503)["error"])
        self.assertEqual((["picker-1"], ["picker-1"], []), (self.services.made, self.services.ended, self.added()))

    def test_google_not_answering_is_a_503_and_nothing_is_added(self):
        account = self.connect("google", "g-1", "wren@example.org")
        self.services.picker_down = True
        reply = self.client.post("/harbour/api/gather/google/session", base_url=LOCAL, headers=SIGNED,
                                 json={"gathering": self.gathering, "account": account})
        self.assertEqual(503, reply.status_code)
        self.assertIn("did not answer", reply.get_json()["error"])
        self.assertEqual([], self.added())


class _Reply:
    status = 200

    def __init__(self, body):
        self.body = body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def read(self, most):
        return self.body[:most]


class ThePickerIsAskedOverTheWire(unittest.TestCase):
    """The real https_json.ask, its opener faked (as tests/test_signing_in_with_google.py fakes it): a session made by a
    JSON POST and deleted by a DELETE, each with the token, at the Picker's own host, the delete within its short wait."""

    def test_a_json_post_makes_it_and_a_delete_ends_it(self):
        sent = []

        def urlopen(asked, timeout):
            sent.append((asked.get_method(), asked.full_url, asked.data, asked.get_header("Content-type"),
                         asked.get_header("Authorization"), timeout))
            return _Reply(b'{"id": "s/1", "mediaItemsSet": false, "pickerUri": "https://photos.example.org/picker/s1", '
                          b'"pollingConfig": {"pollInterval": "5s", "timeoutIn": "1799.5s"}, '
                          b'"expireTime": "2026-11-23T10:00:00.1Z"}' if not sent[1:] else b"{}")
        with mock.patch.object(https_json._OPENER, "open", urlopen):
            status, answer = google_picker.open_session("at-token")
            self.assertEqual((200, ("s/1", "https://photos.example.org/picker/s1", 5.0)),
                             (status, google_picker.session_of(answer)))
            self.assertEqual(200, google_picker.end_session("s/1", "at-token")[0])
        self.assertEqual([("POST", google_picker.SESSIONS, b"{}", "application/json", "Bearer at-token",
                           https_json.TIMEOUT),
                          ("DELETE", google_picker.SESSIONS + "/s%2F1", None, None, "Bearer at-token",
                           google_picker.END_SECONDS)], sent)


class TheReviewPageReadsTheseReplies(AGathering):
    """Each write the Gather page sends, answered by the real route: its page test answers only with these shapes."""

    def test_each_write_reply_is_held_for_the_page(self):
        self.picks(3)
        self.add_picker(self.connect("google", "g-1", "wren@example.org"))
        self.wait()
        first, second, third = [c["id"] for c in self.queue()]
        found = {}
        # the reads' shapes, by their keys alone (the values are this run's): the page test's fake answers with them
        one = self.get("one", id=self.gathering)
        read = self.get("candidates", id=self.gathering, limit=1)
        found["read_keys"] = {"one": sorted(one), "gathering": sorted(one["gathering"]),
                              "contributor": sorted(one["gathering"]["contributors"][0]),
                              "source": sorted(one["gathering"]["added"][0]),
                              "candidates": sorted(read), "candidate": sorted(read["candidates"][0])}
        self.assertEqual(sorted(gather_review.CANDIDATE_KEYS), found["read_keys"]["candidate"])

        def held(name, route, expect=200, **body):
            reply = self.client.post("/harbour/api/gather/" + route, base_url=LOCAL, headers=SIGNED, json=body)
            self.assertEqual(expect, reply.status_code, reply.get_data(as_text=True))
            found[name] = {"status": expect, "reply": reply.get_json()}
            return found[name]["reply"]

        held("decide", "decide", id=self.gathering, candidates=[first, second, 999], status="approved")
        held("describe", "describe", id=self.gathering, candidate=first, tags=["Events/Harbour Day"], title="", caption="")
        held("describe_refused", "describe", 400, id=self.gathering, candidate=first, tags=[], title="The boats" + chr(1))
        held("finish_approved", "finish", 409, id=self.gathering)
        queue = self.runtime.index_queues.of(self.vl.library)
        with mock.patch.object(type(queue), "covering", return_value=True):
            held("import_indexed", "import", 409, id=self.gathering)
        moved = self.folder + " (old)"   # renamed outside TagPup: the import says so, and Choose the folder is refused
        os.rename(self.folder, moved)    # a folder the library does not hold
        held("import_folder_gone", "import", 400, id=self.gathering)
        held("folder_refused", "folder", 400, id=self.gathering, folder=moved)
        os.rename(moved, self.folder)
        pointed = held("folder", "folder", id=self.gathering, folder=self.folder)
        pointed["gathering"] = dict.fromkeys(pointed["gathering"])   # its shape: its folder and times are this run's
        real_place = gather_import._place

        def cut_off(library, gather_path, folder, candidate, *rest):
            if candidate.id == second:
                raise gather_import._Stopped("Its share stopped answering: the import stopped here.")
            return real_place(library, gather_path, folder, candidate, *rest)
        with mock.patch.object(gather_import, "_place", cut_off), \
                mock.patch.object(runtimes, "index_folder", return_value=lambda folder, report: Result()):
            cut = held("import_cut_off", "import", id=self.gathering)
        self.assertEqual(([second], 1), (cut["not_imported"], len(cut["errors"])))
        self.post("decide", id=self.gathering, candidates=[second], status="rejected")
        skipped = held("describe_skipped", "describe", id=self.gathering, candidate=first, tags=[])
        self.assertEqual(0, skipped["changed"])
        account = self.sources()[0][1]
        held("fetch_done", "fetch", id=self.gathering, source="google_picker", account=account)   # done: not queued
        self.post("sources/add", id=self.gathering, source="google_picker", account=account, session="sess-2")
        with mock.patch.object(fetch_job.Fetcher, "ask"):   # picked again: started over, its press queued
            held("fetch", "fetch", id=self.gathering, source="google_picker", account=account)
        self.wait()
        with mock.patch.object(fetch_job.FETCHER, "fetching", return_value=True):
            held("finish_fetching", "finish", 409, id=self.gathering)
        one = self.get("one", id=self.gathering)["gathering"]
        dated = held("dates", "dates", id=self.gathering, window_start=one["window_start"], window_end=one["window_end"],
                     zone=one["zone"])
        dated["gathering"] = dict.fromkeys(dated["gathering"])   # its shape: its folder and times are this run's
        held("dates_refused", "dates", 400, id=self.gathering, window_start=one["window_end"],
             window_end=one["window_start"], zone=one["zone"])
        finished = held("finish", "finish", id=self.gathering)
        self.assertEqual(2, finished["files"])
        finished["bytes"] = 0   # the JPEG encoder's bytes, not the shape: the page test reads its own
        held("decide_finished", "decide", 400, id=self.gathering, candidates=[third], status="pending")
        held("cancel_ended", "cancel", 409, id=self.gathering)   # ended already (another tab): said with how
        pier = self.post("create", folder=self.held_folder("Pier Night"), window_start="2026-11-22T00:00:00Z",
                         window_end="2026-11-23T00:00:00Z", zone="Europe/London", sources=[])["gathering"]["id"]
        held("cancel", "cancel", id=pier)   # an open gathering cancelled, as POST /api/gather/cancel answers it
        text = json.dumps(found, indent=1, sort_keys=True) + "\n"
        page_fixtures.hold_to(self, page_fixtures.path_of("gather_replies.json"), text,
                              "tests.test_a_gathering_fetched_reviewed_and_imported", "the Gather view")


def keywords(path):
    """The tags the file at `path` holds, as the library's own reader reads them."""
    with field_values.opened() as reader:
        raw = reader.whole([path])[0]["raw_metadata"]
    held = raw.get("XMP:Subject") or []
    return sorted({held} if isinstance(held, str) else set(held))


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
        self.picture(self.second, "thumb")   # rejected: its held file kept, for a move back to pending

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
                                     io.BytesIO(corpus.clip_of(next(iter(corpus.SHAPES)))), "VID_0001.mov").details["candidate"]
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
            return mock.patch.object(gatherings.held_clips, "ask", ask)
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
            self.add_picker(google, "sess-2")   # Pick again mid-item: started over, not refused (#5063)
            self.add_onedrive(onedrive, "folder-1")
            go_on.set()
            self.wait()
        self.assertEqual(["IMG_0000.jpg", "IMG_0100.jpg"], sorted(c["original_name"] for c in self.queue()))
        self.assertEqual({"done"}, {source["state"] for source in self.added()})
        self.assertEqual("sess-2", self.services.sessions[-1], "the new session fetched after the run it stopped")


class TheOwnerTagsWhileReviewing(AGathering):

    def setUp(self):
        super().setUp()
        self.picks(2)
        self.add_picker(self.connect("google", "g-1", "wren@example.org"))
        self.wait()
        self.first, self.second = [c["id"] for c in self.queue()]

    def describe(self, expect=200, **body):
        return self.post("describe", expect, id=self.gathering, **body)

    def import_approved(self, changed):
        with mock.patch.object(runtimes, "index_folder", return_value=lambda folder, report: Result()):
            self.assertEqual(changed, self.post("import", id=self.gathering)["changed"])

    def test_its_review_pending_or_approved_lands_with_it(self):
        said = self.describe(candidate=self.first, tags=["Events/Harbour Day", " "], title="The boats",
                             caption="Out past the wall")
        self.assertEqual((1, []), (said["changed"], said["skipped"]))
        self.describe(400, candidate=self.first, tags=["Events/Harbour Day"], title="The boats" + chr(1))
        self.post("decide", id=self.gathering, candidates=[self.first, self.second], status="approved")
        approved = self.describe(candidate=self.second, tags=["People/Wren Ashby"], title="", caption="")
        self.assertEqual(1, approved["changed"], "approved, not yet imported: still the owner's to change")
        shown = {c["id"]: c for c in self.queue()}
        self.assertEqual((["Events/Harbour Day"], "The boats", "Out past the wall"),
                         (shown[self.first]["tags"], shown[self.first]["title"], shown[self.first]["caption"]))
        self.import_approved(2)
        self.assertEqual(["Events/Harbour Day"], keywords(os.path.join(self.folder, "IMG_0000.jpg")))
        self.assertEqual(["People/Wren Ashby"], keywords(os.path.join(self.folder, "IMG_0001.jpg")))
        late = self.describe(candidate=self.second, tags=[])
        self.assertEqual(0, late["changed"], "imported: no longer the review's")
        self.assertIn("pending", late["skipped"][0][1])
        self.post("describe", 404, id=self.gathering + 1, candidate=self.first, tags=[])

    def test_a_field_left_out_is_left_as_it_is(self):
        # The workbench tags a candidate; TagPup's row, whose card was read before, saves its title alone: the tags stay.
        self.describe(candidate=self.first, tags=["Events/Harbour Day"], title="The boats", caption="Out past the wall")
        self.assertEqual(1, self.describe(candidate=self.first, title="Encore")["changed"])
        self.assertEqual(1, self.describe(candidate=self.first, caption="")["changed"])
        shown = {c["id"]: c for c in self.queue()}[self.first]
        self.assertEqual((["Events/Harbour Day"], "Encore", None), (shown["tags"], shown["title"], shown["caption"]))
        self.assertIn("Name what to change", self.describe(400, candidate=self.first)["error"])

    def test_a_tag_given_while_the_import_runs_is_written_until_the_candidate_is_placed(self):
        self.post("decide", id=self.gathering, candidates=[self.first, self.second], status="approved")
        real = gather_import._place
        data, library = self.home.data, self.vl.library

        def tagged_on_the_way(library_, gather_path, folder, candidate, *rest):
            if candidate.id == self.second:   # the first is placed: left; the second is not yet: taken
                left = gatherings.describe(library, data, self.gathering, self.first, ["Events/Late"], "", "")
                taken = gatherings.describe(library, data, self.gathering, self.second, ["People/Wren Ashby"], "", "")
                self.assertEqual((0, 1), (left.changed, taken.changed))
            return real(library_, gather_path, folder, candidate, *rest)
        with mock.patch.object(gather_import, "_place", tagged_on_the_way):
            self.import_approved(2)
        self.assertEqual([], keywords(os.path.join(self.folder, "IMG_0000.jpg")))
        self.assertEqual(["People/Wren Ashby"], keywords(os.path.join(self.folder, "IMG_0001.jpg")))

    def test_a_rejected_one_is_left(self):
        self.post("decide", id=self.gathering, candidates=[self.second], status="rejected")
        self.assertEqual(0, self.describe(candidate=self.second, tags=["Events/Gone"])["changed"])

    def test_a_rejected_one_moved_back_to_pending_is_imported_whole(self):
        self.assertNotIn("released", self.post("decide", id=self.gathering, candidates=[self.second], status="rejected"))
        self.post("decide", id=self.gathering, candidates=[self.second], status="pending")
        self.post("decide", id=self.gathering, candidates=[self.second], status="approved")
        self.import_approved(1)
        self.assertEqual(["IMG_0001.jpg"], sorted(os.listdir(self.folder)))

    def test_another_librarys_rejected_copy_keeps_the_held_file_this_import_shares(self):
        gather_path = gather.file_in(self.home.data)

        def other_library(conn):
            gathering = gather.add_gathering(conn, "other-library.db", "0:Harbour Day", "2026-11-22T00:00:00Z",
                                             "2026-11-23T00:00:00Z", "Europe/London", ["drop"], 0, "2026-12-15T00:00:00Z")
            return gathering, gather.add_contributor(conn, gathering, "Ivo Marsh", "drop", "2026-12-15T00:00:00Z")
        gathering, sender = gather.write(gather_path, other_library)
        same = self.services.files["https://files.example.org/picker/pick-1"]
        taken = gather_import.take_in(gather_path, gathering, sender, "drop", io.BytesIO(same), "IMG_0001.jpg")
        other, held = taken.details["candidate"], taken.details["sha256"]
        self.assertEqual(held, gather.read(gather_path, lambda conn: conn.execute(
            "SELECT held_name FROM candidates WHERE id = ?", (self.second,)).fetchone()[0]), "one held file, shared")
        self.assertTrue(gather.write(gather_path, lambda conn: gather.set_status(conn, other, gather.REJECTED)))
        self.post("decide", id=self.gathering, candidates=[self.second], status="approved")
        self.import_approved(1)
        gather.write(gather_path, lambda conn: gather.set_status(conn, other, gather.PENDING))   # the reject undone
        self.assertTrue(os.path.isfile(holding.path_of(gather_import.holding_folder(gather_path), held)),
                        "the other library's candidate, rejected then pending again, still finds its file")


class Drive(Services):
    """A OneDrive as Microsoft Graph answers it (tagpup.services.sources.onedrive): folders and files by id under a
    root and a Camera Roll, each folder's children a page of `$top` at a time; a download address only where `$select`
    asks for none, as Graph gives one. `down` makes Graph not answer; `refusing` answers every token 401; `answers`
    {item id: status} answers an item that status instead."""

    ROOT, CAMERA = "AAAA!1", "AAAA!2"

    def __init__(self):
        super().__init__()
        self.nodes = {self.ROOT: {"name": "root", "parent": None, "folder": True},
                      self.CAMERA: {"name": "Camera Roll", "parent": "AAAA!3", "folder": True},
                      "AAAA!3": {"name": "Pictures", "parent": self.ROOT, "folder": True}}
        self.asked, self.down, self.refusing, self.made, self.answers = [], False, False, 10, {}

    def folder_in(self, parent, name):
        self.made += 1
        node_id = "AAAA!%d" % self.made
        self.nodes[node_id] = {"name": name, "parent": parent, "folder": True}
        return node_id

    def file_in(self, parent, name, data=b"", taken=None, created="2020-01-01T00:00:00Z", kind="photo"):
        self.made += 1
        node_id = "AAAA!%d" % self.made
        url = "https://files.example.org/onedrive/%s" % node_id
        self.files[url] = data
        self.nodes[node_id] = {"name": name, "parent": parent, "kind": kind, "taken": taken, "created": created,
                               "url": url}
        return node_id

    def _path(self, node_id):
        names = []
        while node_id != self.ROOT:
            names.append(self.nodes[node_id]["name"])
            node_id = self.nodes[node_id]["parent"]
        return "/drive/root:" + "".join("/" + urllib.parse.quote(name) for name in reversed(names))

    def _shown(self, node_id, selected):
        node = self.nodes[node_id]
        shown = {"id": node_id, "name": node["name"], "fileSystemInfo": {"createdDateTime": node.get("created")}}
        if node_id == self.ROOT:
            shown["root"] = {}
        else:
            parent = node["parent"]
            shown["parentReference"] = {"id": parent, "path": self._path(parent)}
        if node.get("folder"):
            shown["folder"] = {"childCount": sum(1 for each in self.nodes.values() if each["parent"] == node_id)}
            return shown
        shown["file"] = {"mimeType": "application/octet-stream"}
        if node["kind"] == "photo":
            shown["image"] = {}
            if node["taken"]:
                shown["photo"] = {"takenDateTime": node["taken"]}
        elif node["kind"] == "video":
            shown["video"] = {}
        if not selected:
            shown["@microsoft.graph.downloadUrl"] = node["url"]
        return shown

    def ask(self, url, form=None, bearer=None, timeout=None, hosts=None):
        if not url.startswith(onedrive.GRAPH + "/me/drive"):
            return super().ask(url, form, bearer, timeout)
        self.asked.append(url)
        if self.down:
            raise Unavailable("graph.microsoft.com did not answer (TimeoutError)")
        if self.refusing or self.tokens.get(bearer, ("",))[0] != "microsoft":
            return 401, {}
        parts = urllib.parse.urlsplit(url)
        query = {key: values[0] for key, values in urllib.parse.parse_qs(parts.query).items()}
        where = parts.path[len("/v1.0/me/drive/"):]
        node_id = (self.ROOT if where.startswith("root") else self.CAMERA if where.startswith("special/cameraroll")
                   else urllib.parse.unquote(where.split("/")[1]))
        if node_id in self.answers:
            return self.answers[node_id], {"error": {"code": "invalidRequest"}}
        if node_id not in self.nodes:
            return 404, {"error": {"code": "itemNotFound"}}
        if not where.endswith("/children"):
            return 200, self._shown(node_id, True)
        children = [each for each, node in self.nodes.items() if node["parent"] == node_id]
        start, top = int(query.get("$skiptoken", 0)), int(query.get("$top", 200))
        answer = {"value": [self._shown(each, "$select" in query) for each in children[start:start + top]]}
        if start + top < len(children):
            answer["@odata.nextLink"] = ("https://" + onedrive.GRAPH_HOST + parts.path + "?" +
                                         urllib.parse.urlencode(dict(query, **{"$skiptoken": start + top})))
        return 200, answer


class AOneDrive(AGathering):
    """A gathering with a Microsoft account connected, its drive the fake Graph above."""

    def setUp(self):
        super().setUp()
        self.services = Drive()
        self.enterContext(mock.patch.object(https_json, "ask", self.services.ask))
        self.enterContext(mock.patch.object(https_json, "download", self.services.download))
        self.account = self.connect("microsoft", "m-1", "wren@example.org")

    def folders(self, expect=200, **query):
        reply = self.client.get("/harbour/api/gather/onedrive/folders", base_url=LOCAL,
                                query_string=dict({"account": self.account}, **query))
        return self.check(reply, expect)


class TheOwnerGathersAFolderTwice(AGathering):

    def test_the_second_create_is_refused_with_the_open_one(self):
        refused = self.post("create", 409, folder=self.folder, window_start="2026-11-22T00:00:00Z",
                            window_end="2026-11-23T00:00:00Z", zone="Europe/London", sources=[])
        self.assertEqual((gatherings.ONE_OPEN, self.gathering), (refused["error"], refused["gathering"]))
        self.assertEqual(1, len(gatherings.listed(self.vl.library, self.home.data)), "one gathering of the folder")


class TheOwnerChoosesAOneDriveFolder(AOneDrive):
    """The folder chooser (/api/gather/onedrive/folders), and what a chosen folder fetches."""

    def test_the_root_is_listed_with_its_folders_and_photos(self):
        drive = self.services
        drive.folder_in(drive.ROOT, "Documents")
        drive.file_in(drive.ROOT, "IMG_0001.jpg")
        drive.file_in(drive.ROOT, "notes.txt", kind="other")
        answer = self.folders(folder="")
        self.assertEqual({"id": drive.ROOT, "name": "root", "path": "/"}, answer["folder"])
        self.assertIsNone(answer["parent"])
        self.assertEqual([("Documents", 0), ("Pictures", 1)],
                         [(each["name"], each["child_count"]) for each in answer["folders"]])
        self.assertEqual((1, False), (answer["photos"], answer["more"]), "the photo counted, the text file not")
        self.assertTrue(all("$select=" in url for url in drive.asked), "only what is shown is asked for")

    def test_a_subfolder_is_listed_with_its_parent(self):
        drive = self.services
        drive.folder_in(drive.CAMERA, "2026")
        drive.file_in(drive.CAMERA, "IMG_0002.jpg")
        drive.file_in(drive.CAMERA, "VID_0003.mp4", kind="video")
        answer = self.folders(folder=drive.CAMERA)
        self.assertEqual({"id": drive.CAMERA, "name": "Camera Roll", "path": "/Pictures/Camera Roll"},
                         answer["folder"])
        self.assertEqual("AAAA!3", answer["parent"])
        self.assertEqual(["2026"], [each["name"] for each in answer["folders"]])
        self.assertEqual(2, answer["photos"], "a photo and a video")
        self.assertEqual(drive.ROOT, self.folders(folder=answer["parent"])["parent"], "up again: the root")

    def test_a_folder_of_hundreds_is_read_page_after_page_up_to_a_thousand(self):
        drive = self.services
        busy = drive.folder_in(drive.ROOT, "Busy")
        for n in range(20):
            drive.folder_in(busy, "Day %02d" % n)
        for n in range(430):
            drive.file_in(busy, "IMG_%04d.jpg" % n)
        answer = self.folders(folder=busy)
        self.assertEqual((20, 430, False), (len(answer["folders"]), answer["photos"], answer["more"]))
        self.assertEqual(3, sum(1 for url in drive.asked if "/children" in url), "450 children: three pages of 200")
        for n in range(430, 1100):
            drive.file_in(busy, "IMG_%04d.jpg" % n)
        answer = self.folders(folder=busy)
        self.assertEqual((980, True), (answer["photos"], answer["more"]), "a thousand read, more said")

    def test_not_connected_or_another_service_is_a_sentence(self):
        reply = self.folders(400, account=999)
        self.assertEqual(connected_accounts.NOT_CONNECTED, reply["error"])
        google = self.connect("google", "g-1", "wren@example.org")
        self.assertEqual(connected_accounts.WRONG_SERVICE % "Microsoft", self.folders(400, account=google)["error"])
        self.assertIn("not a OneDrive folder", self.folders(400, folder="C:\\Pictures\\Harbour Day")["error"])
        self.assertIn("not a OneDrive folder", self.folders(400, folder="../AAAA!2")["error"])

    def test_a_connection_microsoft_refuses_is_marked_to_sign_in_again(self):
        self.services.refusing = True
        reply = self.folders(409, folder="")
        self.assertEqual((connected_accounts.REFUSED_SIGN_IN % "Microsoft", True),
                         (reply["error"], reply["sign_in_again"]), "409, never a 401")
        shown = next(row for row in connected_accounts.listed(self.home.data) if row["id"] == self.account)
        self.assertEqual("needs_sign_in", shown["status"])
        reply = self.folders(409, folder="")
        self.assertIn("needs to be signed in again", reply["error"])
        self.assertTrue(reply["sign_in_again"])

    def test_microsoft_not_answering_is_a_503(self):
        self.services.down = True
        reply = self.client.get("/harbour/api/gather/onedrive/folders", base_url=LOCAL,
                                query_string={"account": self.account, "folder": ""})
        self.assertEqual(503, reply.status_code)
        self.assertIn("did not answer", reply.get_json()["error"])

    def test_a_folder_microsoft_refuses_is_not_found_and_only_a_wait_is_a_503(self):
        drive = self.services
        party = drive.folder_in(drive.ROOT, "Harbour Day shared")
        for status in (400, 403, 404, 405):
            drive.answers[party] = status
            self.assertEqual(onedrive.NOT_THERE, self.folders(404, folder=party)["error"], status)
        drive.answers[party] = 429
        self.assertIn("asked TagPup to wait", self.folders(503, folder=party)["error"])

    def test_a_chosen_folder_fetches_its_own_photos_and_videos_not_its_subfolders(self):
        drive = self.services
        party = drive.folder_in(drive.ROOT, "Harbour Day shared")
        inner = drive.folder_in(party, "More")
        drive.file_in(party, "IMG_0010.jpg", jpeg(self.sent, "a.jpg", (200, 40, 40)), "2026-11-22T10:00:00Z")
        drive.file_in(party, "IMG_0011.jpg", jpeg(self.sent, "b.jpg", (40, 200, 40)), "2026-11-22T16:00:00Z")
        drive.file_in(party, "notes.txt", b"words", kind="other")
        drive.file_in(inner, "IMG_0012.jpg", jpeg(self.sent, "c.jpg", (40, 40, 200)), "2026-11-22T11:00:00Z")
        chosen = self.folders(folder=party)["folder"]["id"]
        self.add_onedrive(self.account, chosen)
        self.wait()
        self.assertEqual(["IMG_0010.jpg", "IMG_0011.jpg"], sorted(c["original_name"] for c in self.queue()),
                         "every photo directly in it; no subfolder, no text file")
        self.assertEqual("done", self.added()[0]["state"])
        self.post("sources/add", 400, id=self.gathering, source="onedrive", account=self.account,
                  folder="C:\\Pictures")


class TheOwnerChoosesAFamilysFolderOfYears(AOneDrive):
    """A folder a family shares holds photos of many years (the owner, 2026-12-18: "Only near the dates"): on an event's
    gathering it brings only those near the event's dates, by the by-date walk's window and margin; on a backfill's
    every one. Graph's time is its takenDateTime, the file's created time where none."""

    #: name: (takenDateTime, createdDateTime, near the window 2026-11-22 widened by onedrive.MARGIN). Two pages of two
    #: and one of two (onedrive.TOP patched to 2): the first page holds two near ones, so a stop after the first goes
    #: on in the page under way.
    DATED = {"THE_DAY.jpg": ("2026-11-22T10:00:00Z", "2020-01-01T00:00:00Z", True),
             "THE_EVE.jpg": ("2026-11-21T20:00:00Z", "2020-01-01T00:00:00Z", True),
             "LAST_YEAR.jpg": ("2025-11-22T10:00:00Z", "2026-11-22T10:00:00Z", False),
             "NO_EXIF_THE_DAY.jpg": (None, "2026-11-22T12:00:00.250Z", True),
             "NEXT_WEEK.jpg": ("2026-11-29T10:00:00Z", "2026-11-29T10:00:00Z", False),
             "NO_EXIF_OLD.jpg": (None, "2024-07-04T12:00:00Z", False)}

    def setUp(self):
        super().setUp()
        self.enterContext(mock.patch.object(onedrive, "TOP", 2))
        drive = self.services
        self.party = drive.folder_in(drive.ROOT, "Family shared")
        for shade, (name, (taken, created, _near)) in zip(range(30, 250, 35), self.DATED.items()):
            drive.file_in(self.party, name, jpeg(self.sent, name, (shade, 80, 80)), taken, created)

    def names(self, gathering):
        return sorted(c["original_name"] for c in self.get("candidates", id=gathering)["candidates"])

    def test_on_an_events_gathering_only_those_near_its_dates_come_and_a_stop_goes_on(self):
        with mock.patch.object(fetch_job.Fetcher, "ask"):
            self.add_onedrive(self.account, self.party)
        taken = []
        original = gather_fetch._Run._take

        def counted(run, *args):
            original(run, *args)
            taken.append(1)
        with mock.patch.object(gather_fetch._Run, "_take", counted):   # stopped after the first, in its page
            gather_fetch.fetch(self.vl.library, self.home.data, self.gathering, lambda: len(taken) >= 1, self.sources()[0])
        self.assertEqual(["THE_DAY.jpg"], self.names(self.gathering))
        self.press_fetch()
        self.wait()
        near = sorted(name for name, (_taken, _created, close) in self.DATED.items() if close)
        self.assertEqual(near, self.names(self.gathering), "near the dates by takenDateTime, else the created time")
        self.assertEqual(len(near), len(self.services.downloads), "nothing else downloaded, nothing twice")
        self.assertEqual(("done", 1), (self.added()[0]["state"], self.added()[0]["seen"]),
                         "the page under way listed again: the one taken skipped as seen")
        queue = {c["original_name"]: c for c in self.queue()}
        self.assertTrue(queue["THE_EVE.jpg"]["out_of_window"], "let in by the margin, shown out of the window")

    def test_on_a_backfill_every_one_comes(self):
        backfill = self.post("create", folder=None, window_start="2026-11-22T00:00:00Z",
                             window_end="2026-11-23T00:00:00Z", zone="Europe/London", sources=[])["gathering"]["id"]
        self.add_onedrive(self.account, self.party, gathering=backfill)
        self.wait()
        self.assertEqual(sorted(self.DATED), self.names(backfill), "a backfill takes the whole folder")
        self.assertEqual([], self.names(self.gathering), "the event's gathering had none of it")


class TheOwnerCountsAOneDriveSourceBeforeFetchingIt(AOneDrive):
    """A source card's count (/api/gather/sources/count; plan gather-redesign, S4, read by V3): how many an added
    OneDrive source holds, walked and narrowed as its Fetch walks it, so the count is what Fetch then brings; nothing
    downloaded and nothing written before it; a source not OneDrive's or not added refused, Microsoft not answering
    said."""

    def count(self, folder, expect=200, **query):
        asked = dict({"id": self.gathering, "source": "onedrive", "account": self.account, "folder": folder}, **query)
        return self.check(self.client.get("/harbour/api/gather/sources/count", base_url=LOCAL, query_string=asked),
                          expect)

    def test_the_count_is_what_its_fetch_then_brings_and_nothing_is_copied_before(self):
        self.enterContext(mock.patch.object(onedrive, "TOP", 2))   # a chosen folder's children, page after page
        drive = self.services
        month = drive.folder_in(drive.folder_in(drive.CAMERA, "2026"), "11")
        shared = drive.folder_in(drive.ROOT, "Family shared")
        shade = iter(range(30, 250, 20))
        for parent, name, taken, created in (
                (drive.CAMERA, "IN_WINDOW.jpg", "2026-11-22T10:00:00Z", None),
                (drive.CAMERA, "LAST_YEAR.jpg", "2025-11-22T10:00:00Z", None),
                (drive.CAMERA, "NO_EXIF.jpg", None, "2026-11-22T15:30:00Z"),
                (month, "IN_A_SUBFOLDER.jpg", "2026-11-22T18:00:00Z", None),
                (month, "NEXT_MONTH.jpg", "2026-12-22T18:00:00Z", None),
                (shared, "THE_DAY.jpg", "2026-11-22T11:00:00Z", None),
                (shared, "YEARS_AGO.jpg", "2019-11-22T11:00:00Z", None),
                (shared, "THE_EVENING.jpg", "2026-11-22T19:00:00Z", None)):
            drive.file_in(parent, name, jpeg(self.sent, name, (next(shade), 90, 90)), taken,
                          created or "2020-01-01T00:00:00Z")
        for folder in ("", shared):
            self.post("sources/add", id=self.gathering, source="onedrive", account=self.account, folder=folder)
        self.assertEqual((3, 2), (self.count("")["count"], self.count(shared)["count"]),
                         "by date: the Camera Roll and its folders near the window; the family's folder near it too")
        self.assertEqual(([], []), (drive.downloads, self.queue()), "nothing copied before its Fetch")
        self.assertEqual(["waiting", "waiting"], [s["state"] for s in self.added()], "nothing written")
        self.press_fetch()
        self.wait()
        self.assertEqual(5, len(self.queue()), "Fetch brought what the counts said")
        self.assertEqual([(0, 3), (0, 2)], [(c["count"], c["held"]["here"]) for c in (self.count(""), self.count(shared))],
                         "those it brought are not offered again: said as this gathering's")

    def test_a_by_date_count_walks_as_its_fetch_does_no_camera_roll_said_and_a_folder_deleted_meanwhile_passed_over(self):
        drive = self.services
        first, second = drive.folder_in(drive.CAMERA, "A"), drive.folder_in(drive.CAMERA, "B")
        for parent, name, shade in ((drive.CAMERA, "ONE.jpg", 40), (first, "TWO.jpg", 90), (second, "FOUR.jpg", 190)):
            drive.file_in(parent, name, jpeg(self.sent, name, (shade, 60, 60)), "2026-11-22T10:00:00Z")
        self.post("sources/add", id=self.gathering, source="onedrive", account=self.account, folder="")
        real, listed = onedrive.listed, []

        def deleting_a_after_the_roll_is_listed(*args):
            found = real(*args)
            if not listed:
                listed.append(1)
                for node in [each for each, node in drive.nodes.items() if each == first or node["parent"] == first]:
                    del drive.nodes[node]   # the owner deletes folder A while the walk is under way
            return found
        with mock.patch.object(onedrive, "listed", deleting_a_after_the_roll_is_listed):
            self.assertEqual(2, self.count("")["count"], "the folder gone, the walk went on to B, as the fetch's")
        del drive.nodes[drive.CAMERA]
        self.assertEqual(gather_fetch.NO_CAMERA_ROLL, self.count("", 404)["error"])

    def test_a_source_not_onedrive_or_not_added_is_refused_and_microsoft_not_answering_is_said(self):
        self.assertEqual(gatherings.NO_SUCH_SOURCE, self.count("", 404)["error"])
        google = self.connect("google", "g-1", "wren@example.org")
        self.post("sources/add", id=self.gathering, source="google_picker", account=google, session="sess-1")
        refused = self.count("", 400, source="google_picker", account=google)
        self.assertEqual(gather_fetch.NOT_COUNTED, refused["error"])
        self.post("sources/add", id=self.gathering, source="onedrive", account=self.account, folder="")
        self.services.down = True
        self.count("", 503)
        self.assertEqual("waiting", [s for s in self.added() if s["source"] == "onedrive"][0]["state"])


class TheOwnerGathersTheirOwnOneDriveByDate(AOneDrive):
    """The default OneDrive source (`folder` ""): the Camera Roll and every folder under it, by the window."""

    def test_those_taken_in_the_window_are_fetched_from_the_camera_roll_and_its_folders(self):
        drive = self.services
        year = drive.folder_in(drive.CAMERA, "2026")
        month = drive.folder_in(year, "11")
        shade = iter(range(30, 250, 20))

        def photo(parent, name, taken=None, created="2020-01-01T00:00:00Z", kind="photo"):
            return drive.file_in(parent, name, jpeg(self.sent, name, (next(shade), 90, 90)), taken, created, kind)
        photo(drive.CAMERA, "IN_WINDOW.jpg", "2026-11-22T10:00:00Z")
        photo(drive.CAMERA, "LAST_YEAR.jpg", "2025-11-22T10:00:00Z")
        photo(drive.CAMERA, "NO_EXIF.jpg", None, created="2026-11-22T15:30:00.250Z")
        photo(drive.CAMERA, "NO_EXIF_OLD.jpg", None, created="2026-10-01T15:30:00Z")
        photo(month, "IN_A_SUBFOLDER.jpg", "2026-11-22T18:00:00Z")
        photo(month, "THE_EVE.jpg", "2026-11-21T20:00:00Z")
        photo(drive.ROOT, "NOT_UNDER_THE_CAMERA_ROLL.jpg", "2026-11-22T10:00:00Z")
        drive.file_in(month, "notes.txt", b"words", created="2026-11-22T10:00:00Z", kind="other")
        self.add_onedrive(self.account, "")
        self.wait()
        queue = {c["original_name"]: c for c in self.queue()}
        self.assertEqual(["IN_A_SUBFOLDER.jpg", "IN_WINDOW.jpg", "NO_EXIF.jpg", "THE_EVE.jpg"], sorted(queue),
                         "in the window, the file time where no takenDateTime, under the Camera Roll only")
        self.assertTrue(queue["THE_EVE.jpg"]["out_of_window"], "let in by the margin, shown out of the window")
        self.assertFalse(queue["IN_WINDOW.jpg"]["out_of_window"])
        self.assertEqual("done", self.added()[0]["state"])
        self.assertEqual(4, len(drive.downloads), "nothing out of the window downloaded")

    def test_a_shared_folder_of_the_same_account_is_a_source_beside_it(self):
        drive = self.services
        shared = drive.folder_in(drive.ROOT, "Harbour Day shared")
        drive.file_in(drive.CAMERA, "MINE.jpg", jpeg(self.sent, "m.jpg", (200, 40, 40)), "2026-11-22T10:00:00Z")
        drive.file_in(shared, "THEIRS.jpg", jpeg(self.sent, "t.jpg", (40, 40, 200)), "2026-11-22T14:00:00Z")
        self.add_onedrive(self.account, "")
        self.wait()
        self.add_onedrive(self.account, shared, folder_name=self.folders(folder=shared)["folder"]["name"])
        self.wait()
        self.assertEqual(["MINE.jpg", "THEIRS.jpg"], sorted(c["original_name"] for c in self.queue()))
        self.assertEqual([("", "", "done"), (shared, "Harbour Day shared", "done")],
                         sorted((s["folder"], s["folder_name"], s["state"]) for s in self.added()))
        self.assertEqual(1, self.post("sources/remove", id=self.gathering, source="onedrive", account=self.account,
                                      folder=shared)["changed"])
        self.assertEqual([""], [s["folder"] for s in self.added()], "the one named removed, the Camera Roll kept")

    def test_a_walk_stopped_in_a_subfolder_goes_on_there(self):
        drive = self.services
        first, second = drive.folder_in(drive.CAMERA, "A"), drive.folder_in(drive.CAMERA, "B")
        for parent, name, shade in ((drive.CAMERA, "ONE.jpg", 40), (first, "TWO.jpg", 90), (first, "THREE.jpg", 140),
                                    (second, "FOUR.jpg", 190)):
            drive.file_in(parent, name, jpeg(self.sent, name, (shade, 60, 60)), "2026-11-22T10:00:00Z")
        with mock.patch.object(fetch_job.Fetcher, "ask"):
            self.add_onedrive(self.account, "")
        taken = []
        original = gather_fetch._Run._take

        def counted(run, *args):
            original(run, *args)
            taken.append(1)
        with mock.patch.object(gather_fetch._Run, "_take", counted):
            gather_fetch.fetch(self.vl.library, self.home.data, self.gathering, lambda: len(taken) >= 2, self.sources()[0])
        listed_before = len(drive.asked)
        self.press_fetch()
        self.wait()
        self.assertEqual(["FOUR.jpg", "ONE.jpg", "THREE.jpg", "TWO.jpg"], sorted(c["original_name"] for c in self.queue()))
        self.assertEqual(4, len(drive.downloads), "nothing downloaded twice")
        again = [url for url in drive.asked[listed_before:] if "/children" in url]
        self.assertNotIn(onedrive.CAMERA_ROLL, again, "the Camera Roll is not listed again")

    def stopped_after(self, items):
        """The by-date source added, its fetch stopped after `items` came in."""
        with mock.patch.object(fetch_job.Fetcher, "ask"):
            self.add_onedrive(self.account, "")
        taken = []
        original = gather_fetch._Run._take

        def counted(run, *args):
            original(run, *args)
            taken.append(1)
        with mock.patch.object(gather_fetch._Run, "_take", counted):
            gather_fetch.fetch(self.vl.library, self.home.data, self.gathering, lambda: len(taken) >= items, self.sources()[0])

    def test_a_subfolder_deleted_after_a_stop_is_passed_over(self):
        drive = self.services
        first, second = drive.folder_in(drive.CAMERA, "A"), drive.folder_in(drive.CAMERA, "B")
        for parent, name, shade in ((drive.CAMERA, "ONE.jpg", 40), (first, "TWO.jpg", 90), (second, "FOUR.jpg", 190)):
            drive.file_in(parent, name, jpeg(self.sent, name, (shade, 60, 60)), "2026-11-22T10:00:00Z")
        self.stopped_after(1)
        for node in [each for each, node in drive.nodes.items() if each == first or node["parent"] == first]:
            del drive.nodes[node]   # the owner deletes folder A in OneDrive
        self.press_fetch()
        self.wait()
        self.assertEqual(["FOUR.jpg", "ONE.jpg"], sorted(c["original_name"] for c in self.queue()))
        self.assertEqual("done", self.added()[0]["state"], "the folder gone, the walk went on to B and ended")

    def test_an_account_with_no_camera_roll_is_told_to_choose_a_folder(self):
        drive = self.services
        del drive.nodes[drive.CAMERA]
        self.add_onedrive(self.account, "")
        self.wait()
        self.assertEqual(("stopped", gather_fetch.NO_CAMERA_ROLL),
                         (self.added()[0]["state"], self.added()[0]["said"]))
        self.assertEqual("This OneDrive account has no Camera Roll: choose a folder instead.", gather_fetch.NO_CAMERA_ROLL)
