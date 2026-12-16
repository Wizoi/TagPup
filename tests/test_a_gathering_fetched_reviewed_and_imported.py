"""The owner gathers an event's photos from connected accounts, reviews them and imports the keepers (Integration, I39;
docs/plans/event-gathering.md, F5): a Picker session fetched, stopped half way and fetched again takes nothing in twice;
a token that expires mid-fetch is refreshed and the fetch goes on; two sources sending one photo make one candidate and
a duplicate; a source removed while it is fetched stops after its item, what it took in kept; the owner approves and
imports through the routes, and the photo lands in the event folder with its provenance; the owner sees each
candidate's picture by its id; the tags, title and caption given in review, while pending or approved and up to the
moment its import places it, are what it lands with. A Takeout holding photos the library has already makes them
duplicates of the library's photos, never imported again; a source added while another of the gathering is fetched
is taken, the one being fetched refused. The replies the Gather page reads of each write are held to its page test's
fixture (tests/frontend/fixtures/gather_replies.json; tests/frontend/write-replies.mjs). The owner presses Pick from
Google (G2): a Picker session is made with the connection's token and added as the source, fetched once picked, and
deleted at Google once fetched whole; a second press starts the source over with a new session; a connection not
there, one to sign in again, a finished gathering and Google not answering are each said, and nothing is added.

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
from tagpup.services.sources import google_picker  # noqa: E402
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
        self.post("fetch", id=self.gathering)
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
        self.assertIn("import them", self.post("finish", 400, id=self.gathering)["error"])
        with mock.patch.object(runtimes, "index_folder", return_value=lambda folder, report: Result()):
            self.assertEqual(1, self.post("import", id=self.gathering)["changed"])
        with mock.patch.object(fetch_job.FETCHER, "fetching", return_value=True):
            self.post("finish", 409, id=self.gathering)

        finished = self.post("finish", id=self.gathering)
        self.assertEqual((2, sizes[rejected] + sizes[pending]), (finished["files"], finished["bytes"]))
        folder = gather_import.holding_folder(gather_path)
        self.assertEqual([False, False], [os.path.isfile(holding.path_of(folder, held[each])) for each in (rejected, pending)])
        self.assertIsNotNone(self.get("one", id=self.gathering)["gathering"]["finished_at"])
        self.post("decide", 400, id=self.gathering, candidates=[rejected], status="pending")
        self.post("finish", 400, id=self.gathering)
        self.assertTrue(gather_fetch.fetch(self.vl.library, self.home.data, self.gathering, lambda: False).refused)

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
                          "poll_after": 5.0}, made)
        (bearer, body, own_host), = self.services.made_with
        self.assertEqual(("google", {}, True), (self.services.tokens[bearer][0], body, own_host),
                         "asked with the connection's token, as JSON, at the Picker's own host")
        added = self.added()
        self.assertEqual([("google_picker", account, "waiting", 0)],
                         [(s["source"], s["account_id"], s["state"], s["fetched"]) for s in added])
        self.assertEqual("Wren Ashby", self.get("one", id=self.gathering)["gathering"]["contributors"][0]["display_name"])

        self.post("fetch", id=self.gathering)   # pressed before the person has finished picking
        self.wait()
        self.assertEqual(("waiting", gather_fetch.NOT_READY), (self.added()[0]["state"], self.added()[0]["said"]))
        self.assertEqual([], self.services.ended, "a session not yet fetched is kept")

        self.services.unpicked.clear()   # picked in Google's tab
        self.post("fetch", id=self.gathering)
        self.wait()
        self.assertEqual(("done", 2), (self.added()[0]["state"], len(self.queue())))
        self.assertEqual(["picker-1"], self.services.ended, "fetched whole, it is deleted at Google")
        self.post("fetch", id=self.gathering)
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
            gather_fetch.fetch(self.vl.library, self.home.data, self.gathering, lambda: len(taken) >= 2)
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
            gather_fetch.fetch(self.vl.library, self.home.data, self.gathering, lambda: len(taken) >= 2)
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
        self.post("fetch", id=self.gathering)
        self.wait()
        self.assertEqual(2, self.added()[0]["fetched"])
        again = self.session(account)
        self.assertEqual("picker-2", again["session"])
        self.assertEqual([("waiting", 0)], [(s["state"], s["fetched"]) for s in self.added()], "started over, one source")
        self.services.unpicked.clear()
        self.post("fetch", id=self.gathering)
        self.wait()
        self.assertEqual("picker-2", self.services.sessions[-1], "the new session is the one fetched")
        self.assertEqual(2, len(self.queue()), "what the first session took in is not taken in twice")
        self.assertEqual("picker-2", self.services.ended[-1], "the second fetched whole, deleted")
        self.assertEqual("picker-1", self.services.ended[0], "the first, fetched whole, deleted")

    def test_a_press_while_that_source_is_fetched_leaves_no_session_at_google(self):
        account = self.connect("google", "g-1", "wren@example.org")
        self.session(account)
        gather.write(gather.file_in(self.home.data), lambda conn: gather_review.move_source(
            conn, self.gathering, "google_picker", account,
            dict(gather_review.source(conn, self.gathering, "google_picker", account), state=gather_review.FETCHING),
            "2026-11-22T10:00:00Z"))
        with mock.patch.object(fetch_job.FETCHER, "fetching", return_value=True):
            self.session(account, 409)
        self.assertEqual((["picker-1", "picker-2"], ["picker-2"]), (self.services.made, self.services.ended))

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
        self.assertEqual(gatherings.NO_CONNECTION, self.session(999, 400)["error"])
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
        held("finish_approved", "finish", 400, id=self.gathering)
        queue = self.runtime.index_queues.of(self.vl.library)
        with mock.patch.object(type(queue), "covering", return_value=True):
            held("import_indexed", "import", 409, id=self.gathering)
        real_place = gather_import._place

        def cut_off(library, gather_path, folder, candidate, indexing):
            if candidate.id == second:
                raise gather_import._Stopped("Its share stopped answering: the import stopped here.")
            return real_place(library, gather_path, folder, candidate, indexing)
        with mock.patch.object(gather_import, "_place", cut_off), \
                mock.patch.object(runtimes, "index_folder", return_value=lambda folder, report: Result()):
            cut = held("import_cut_off", "import", id=self.gathering)
        self.assertEqual(([second], 1), (cut["not_imported"], len(cut["errors"])))
        self.post("decide", id=self.gathering, candidates=[second], status="rejected")
        skipped = held("describe_skipped", "describe", id=self.gathering, candidate=first, tags=[])
        self.assertEqual(0, skipped["changed"])
        held("fetch", "fetch", id=self.gathering)
        self.wait()
        with mock.patch.object(fetch_job.FETCHER, "fetching", return_value=True):
            held("finish_fetching", "finish", 409, id=self.gathering)
        finished = held("finish", "finish", id=self.gathering)
        self.assertEqual(2, finished["files"])
        finished["bytes"] = 0   # the JPEG encoder's bytes, not the shape: the page test reads its own
        held("decide_finished", "decide", 400, id=self.gathering, candidates=[third], status="pending")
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

    def test_a_tag_given_while_the_import_runs_is_written_until_the_candidate_is_placed(self):
        self.post("decide", id=self.gathering, candidates=[self.first, self.second], status="approved")
        real = gather_import._place
        data, library = self.home.data, self.vl.library

        def tagged_on_the_way(library_, gather_path, folder, candidate, indexing):
            if candidate.id == self.second:   # the first is placed: left; the second is not yet: taken
                left = gatherings.describe(library, data, self.gathering, self.first, ["Events/Late"], "", "")
                taken = gatherings.describe(library, data, self.gathering, self.second, ["People/Wren Ashby"], "", "")
                self.assertEqual((0, 1), (left.changed, taken.changed))
            return real(library_, gather_path, folder, candidate, indexing)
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
