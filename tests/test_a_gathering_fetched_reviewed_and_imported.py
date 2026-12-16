"""The owner gathers an event's photos from connected accounts, reviews them and imports the keepers (Integration, I39;
docs/plans/event-gathering.md, F5): a Picker session fetched, stopped half way and fetched again takes nothing in twice;
a token that expires mid-fetch is refreshed and the fetch goes on; two sources sending one photo make one candidate and
a duplicate; a source removed while it is fetched stops after its item, what it took in kept; the owner approves and
imports through the routes, and the photo lands in the event folder with its provenance; the tags, title and caption
given a pending one in review are what it lands with, and an approved one's are not changed under its import.

Google and Microsoft are faked at tagpup.services.https_json (`ask` and `download`), the accounts connected through the
real connect flow (tests/test_connecting_accounts.FakeServices). A library in a home of its own, Flask's test client;
the fetch runs on the job's own thread, waited for. Fictional names and example.org only.
"""
import io
import os
import sys
import unittest
import urllib.parse
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import photo_rows  # noqa: E402
from test_connecting_accounts import CLIENTS, FakeServices  # noqa: E402
from view_library import ViewLibrary, make_jpeg  # noqa: E402

from tagpup import runtime as runtimes  # noqa: E402
from tagpup.core.result import Result  # noqa: E402
from tagpup.jobs import gather_fetch as fetch_job  # noqa: E402
from tagpup.runtime import Runtime  # noqa: E402
from tagpup.services import accounts, connected_accounts, gather_fetch, https_json  # noqa: E402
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


class TheOwnerTagsAPendingOneBeforeImport(AGathering):

    def test_its_review_lands_with_it_and_an_approved_ones_is_left(self):
        account = self.connect("google", "g-1", "wren@example.org")
        self.picks(2)
        self.add_picker(account)
        self.wait()
        first, second = [c["id"] for c in self.queue()]
        said = self.post("describe", id=self.gathering, candidate=first, tags=["Events/Harbour Day", " "],
                         title="The boats", caption="Out past the wall")
        self.assertEqual((1, []), (said["changed"], said["skipped"]))
        self.post("describe", 400, id=self.gathering, candidate=first, tags=["Events/Harbour Day"], title="The boats" + chr(1))
        self.post("decide", id=self.gathering, candidates=[first, second], status="approved")
        late = self.post("describe", id=self.gathering, candidate=second, tags=["Events/Late"], title="", caption="")
        self.assertEqual(0, late["changed"], "an approved one's import reads its review when it begins")
        self.assertIn("pending", late["skipped"][0][1])
        shown = {c["id"]: c for c in self.queue()}
        self.assertEqual((["Events/Harbour Day"], "The boats", "Out past the wall"),
                         (shown[first]["tags"], shown[first]["title"], shown[first]["caption"]))
        self.assertEqual(([], None), (shown[second]["tags"], shown[second]["title"]))
        self.post("describe", 404, id=self.gathering + 1, candidate=first, tags=[])
