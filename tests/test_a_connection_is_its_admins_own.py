"""A connected account is its admin's own (Integration, I58; docs/plans/connections-per-admin.md, C1; #5402).

What the owner lives through: two admins, the owner at this PC and a second raised in Users and signed in at the private
door. The second lists none of the owner's accounts; signing in again, removing, a OneDrive folder looked at or chosen,
a Picker session added or asked for, and Fetch, each naming the owner's connection, answer exactly as for one not
there: Google is never asked to revoke or open a picker, the fetch job is never asked. Opening the owner's gathering
the second admin sees its sources' results, each "another" admin's, named by the owner's display name and never the
account's address: not as its sender, in the queue, nor in the sentence of a source stopped to sign in again; the owner at this PC still sees the account,
lists and fetches through it. An admin lowered or turned off loses their connections once that write is made: revoked at
Google once, the token dropped even when Google does not answer, the owner's untouched; their fetch under way stops at
its next item; a lowering the accounts file refuses (the last admin who can sign in) removes nothing.

Google and Microsoft are faked at tagpup.services.https_json (tests/test_a_gathering_fetched_reviewed_and_imported,
AGathering). A library in a home of its own, Flask's test client at this PC's door and the private remote door.
Fictional names; example.org only.
"""
import os
import sys
import threading
import urllib.parse
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_a_gathering_fetched_reviewed_and_imported import LOCAL, SIGNED, AGathering  # noqa: E402

from tagpup.core.result import Unavailable  # noqa: E402
from tagpup.jobs import gather_fetch as fetch_job  # noqa: E402
from tagpup.services import accounts, connected_accounts, gather_fetch, https_json  # noqa: E402
from tagpup.store import accounts as account_store  # noqa: E402
from tagpup.store import connected_accounts as connection_store  # noqa: E402
from tagpup.store import gather  # noqa: E402
from tagpup.web import app as web  # noqa: E402
from tagpup.web import security  # noqa: E402

NAME = "photos.example.org:8443"
REMOTE = "https://" + NAME
PASSWORD = "a long meadow walk"
ADDRESS = "wren@example.org"
NOT_THERE = 9999


class TwoAdmins(AGathering):
    def setUp(self):
        super().setUp()   # its home's environment first: the private door's name is set in it
        self.enterContext(mock.patch.dict(os.environ, {"TAGPUP_REMOTE_HOSTS": NAME}))
        self.accounts = accounts.file_in(self.home.data)
        self.second = accounts.add_person(self.accounts, "tamsin", "Tamsin Holloway").details["person_id"]
        accounts.accept_invite(self.accounts, accounts.invite(self.accounts, self.second).details["token"], PASSWORD,
                               "test")
        self.assertEqual(1, accounts.set_admin(self.accounts, self.second, True, by=self.admin).changed)
        self.remote = self.signed_in("tamsin")
        self.google = self.connect("google", "g-1", ADDRESS)
        self.onedrive = self.connect("microsoft", "m-1", ADDRESS)
        self.choose(self.onedrive, "")

    def signed_in(self, login):
        made = web.create_app(startup=self.vl.library, runtime=self.runtime, door=security.REMOTE_DOOR)
        made.testing = True
        browser = made.test_client()
        self.check(browser.post("/api/signin", base_url=REMOTE, headers=SIGNED,
                                json={"login": login, "password": PASSWORD}))
        return browser

    def at_the_door(self, method, path, **body):
        """The second admin's request at the private door: (status, reply)."""
        sent = getattr(self.remote, method)
        reply = (sent(path, base_url=REMOTE, headers=SIGNED, json=body) if method == "post"
                 else sent(path, base_url=REMOTE, query_string=body))
        return reply.status_code, reply.get_json()

    def connect_at_the_door(self, account_id, address):
        """The second admin's own Google account connected at the private door."""
        _status, begun = self.at_the_door("post", "/api/connected/start", service="google", next="/harbour/")
        asked = {key: values[0] for key, values in
                 urllib.parse.parse_qs(urllib.parse.urlsplit(begun["url"]).query).items()}
        code = self.services.grant(asked, "google", account_id, address)
        self.remote.get("/api/connected/google/callback", base_url=REMOTE,
                        query_string={"state": asked["state"], "code": code})
        return next(row["id"] for row in connected_accounts.listed(self.home.data, self.second)
                    if row["service_account_id"] == account_id)

    def kept(self, account_id):
        """(status, whether a token is kept) of a connection, as the gather file holds it."""
        return gather.read(gather.file_in(self.home.data), lambda cursor: cursor.execute(
            "SELECT status, token IS NOT NULL FROM connected_accounts WHERE id = ?", (account_id,)).fetchone())

    def events(self, person_id):
        return account_store.read(self.accounts, lambda cursor: [
            (kind, detail) for _at, _who, kind, _address, detail, *_ in account_store.events(cursor, person_id)
            if kind == "connected accounts removed"])


class AnotherAdminsConnectionIsNotThere(TwoAdmins):

    def test_each_route_naming_it_answers_as_for_one_not_there_and_asks_no_service(self):
        self.picks(1)
        self.post("sources/add", id=self.gathering, source="google_picker", account=self.google, session="sess-1")
        self.assertEqual([], self.at_the_door("get", "/api/connected")[1]["accounts"], "none of the owner's listed")
        asks = [("post", "/api/connected/sign-in-again", {"next": "/harbour/"}, "id"),
                ("post", "/api/connected/remove", {}, "id"),
                ("get", "/harbour/api/gather/onedrive/folders", {"folder": ""}, "account"),
                ("post", "/harbour/api/gather/onedrive/choose", {"folder": "", "folder_name": ""}, "account"),
                ("post", "/harbour/api/gather/sources/add", {"id": self.gathering, "source": "google_picker",
                                                             "session": "sess-2"}, "account"),
                ("post", "/harbour/api/gather/google/session", {"gathering": self.gathering}, "account"),
                ("post", "/harbour/api/gather/fetch", {"id": self.gathering, "source": "google_picker"}, "account"),
                ("post", "/harbour/api/gather/fetch", {"id": self.gathering, "source": "onedrive", "again": True},
                 "account")]
        unchosen = self.connect("microsoft", "m-2", ADDRESS)   # its folder still to choose: choose's case
        with mock.patch.object(fetch_job.Fetcher, "ask") as fetched:
            for method, path, body, key in asks:
                theirs = unchosen if path.endswith("/choose") else (
                    self.onedrive if "onedrive" in path or body.get("source") == "onedrive" else self.google)
                with self.subTest(path=path, source=body.get("source")):
                    answered = self.at_the_door(method, path, **body, **{key: theirs})
                    self.assertEqual(self.at_the_door(method, path, **body, **{key: NOT_THERE}), answered)
                    if path == "/api/connected/remove":
                        self.assertEqual((200, 0), (answered[0], answered[1]["changed"]))
                    else:
                        self.assertEqual(400, answered[0], answered[1])
        fetched.assert_not_called()
        self.assertEqual(([], [], []), (self.services.revoked, self.services.made, self.services.listed_with),
                         "Google never asked to revoke, open a picker or list")
        self.assertEqual([("connected", 1)] * 3, [self.kept(each) for each in (self.google, self.onedrive, unchosen)])
        self.assertIsNone(next(row for row in connected_accounts.listed(self.home.data, self.admin)
                               if row["id"] == unchosen)["folder"], "its folder still the owner's to choose")

    def test_the_owners_gathering_shows_their_sources_as_another_admins_and_never_the_account(self):
        self.picks(1)
        self.post("sources/add", id=self.gathering, source="google_picker", account=self.google, session="sess-1")
        self.onedrive_added(self.onedrive, "")
        status, theirs = self.at_the_door("get", "/harbour/api/gather/one", id=self.gathering)
        self.assertEqual(200, status)
        self.assertEqual({("google_picker", "another"), ("onedrive", "another")},
                         {(s["source"], s["connection"]) for s in theirs["gathering"]["added"]})
        self.assertNotIn(ADDRESS, str(theirs), "the account's name is never sent to another admin")
        self.assertEqual({"yours"}, {s["connection"] for s in self.added()}, "the owner's own, at this PC")

        self.assertEqual({self.google, self.onedrive},
                         {row["id"] for row in self.get_connected()}, "the owner still lists theirs")
        self.fetch_source("google_picker", self.google)
        self.wait()
        self.assertEqual(("done", 1), next((s["state"], s["fetched"]) for s in self.added()
                                           if s["source"] == "google_picker"), "and fetches through them")
        self.check(self.client.post("/api/connected/remove", base_url=LOCAL, headers=SIGNED, json={"id": self.onedrive}))
        self.assertEqual("removed", next(s["connection"] for s in self.at_the_door(
            "get", "/harbour/api/gather/one", id=self.gathering)[1]["gathering"]["added"] if s["source"] == "onedrive"))

    def get_connected(self):
        return self.check(self.client.get("/api/connected", base_url=LOCAL))["accounts"]

    def test_an_account_connected_as_the_admins_own_is_named_nowhere_to_another_admin(self):
        own = self.connect("google", "g-9", "ada.warden@example.org", for_name=None)   # whose: the admin's own
        self.picks(1)
        self.add_picker(own)
        self.wait()
        gather.write(gather.file_in(self.home.data), lambda conn: connection_store.needs_sign_in(conn, own))
        self.post("sources/add", id=self.gathering, source="google_picker", account=own, session="sess-2")
        self.fetch_source("google_picker", own)
        self.wait()
        replies = [self.at_the_door("get", "/harbour/api/gather/one", id=self.gathering),
                   self.at_the_door("get", "/harbour/api/gather/candidates", id=self.gathering)]
        self.assertEqual([200, 200], [status for status, _reply in replies])
        self.assertNotIn("ada.warden@example.org", str(replies), "the account's address reaches no other admin")
        theirs = replies[0][1]["gathering"]
        self.assertEqual(["Google account, connected by Ada Warden"],
                         [each["display_name"] for each in theirs["contributors"] if each["account_id"] == own])
        self.assertEqual(["Google account, connected by Ada Warden"],
                         [each["contributor"] for each in replies[1][1]["candidates"]])
        self.assertEqual([("stopped", "Needs signing in again by Ada Warden.")],
                         [(s["state"], s["said"]) for s in theirs["added"] if s["account_id"] == own])
        owners = str([self.get("one", id=self.gathering), self.get("candidates", id=self.gathering)])
        self.assertEqual(3, owners.count("ada.warden@example.org"), "the admin who connected it still sees it: as the "
                         "sender in the contributors and the queue, and in the sentence of the source to sign in again")


class AnAdminLoweredOrTurnedOffLosesTheirConnections(TwoAdmins):

    def lowered(self, path, **body):
        return self.check(self.client.post(path, base_url=LOCAL, headers=SIGNED, json={"person_id": self.second, **body}))

    def test_lowered_their_connection_is_revoked_once_and_removed_the_owners_untouched(self):
        theirs = self.connect_at_the_door("g-2", "tamsin@example.org")
        self.assertEqual([theirs], [row["id"] for row in self.at_the_door("get", "/api/connected")[1]["accounts"]])
        reply = self.lowered("/api/accounts/admin", admin=False)
        self.assertEqual((1, 1), (reply["changed"], reply["connections_removed"]))
        self.assertEqual(("removed", 0), self.kept(theirs), "marked removed, its token dropped")
        self.assertEqual(1, len(self.services.revoked), "Google asked to revoke theirs once")
        self.assertEqual([("connected", 1), ("connected", 1)], [self.kept(self.google), self.kept(self.onedrive)])
        self.assertEqual([("connected accounts removed", "1 removed, by person %d" % self.admin)], self.events(self.second))

    def test_turned_off_does_the_same(self):
        theirs = self.connect_at_the_door("g-2", "tamsin@example.org")
        reply = self.lowered("/api/accounts/disable")
        self.assertEqual((1, 1), (reply["changed"], reply["connections_removed"]))
        self.assertEqual(("removed", 0), self.kept(theirs))
        self.assertEqual(1, len(self.services.revoked))
        self.assertEqual([("connected", 1), ("connected", 1)], [self.kept(self.google), self.kept(self.onedrive)])

    def test_google_not_answering_the_revocation_still_drops_the_token_and_the_event_says_so(self):
        theirs = self.connect_at_the_door("g-2", "tamsin@example.org")
        answer = self.services.ask

        def away(url, form=None, bearer=None, timeout=None, **rest):
            if url == connected_accounts.ENDPOINTS["google"]["revoke"]:
                raise Unavailable("oauth2.googleapis.com did not answer (TimeoutError)")
            return answer(url, form, bearer, timeout, **rest)
        with mock.patch.object(https_json, "ask", away):
            reply = self.lowered("/api/accounts/admin", admin=False)
        self.assertEqual((1, 1), (reply["changed"], reply["connections_removed"]))
        self.assertEqual(("removed", 0), self.kept(theirs), "the lowering stands, the token dropped all the same")
        self.assertEqual([("connected accounts removed", "1 removed, by person %d; the service did not confirm the "
                                                         "revocation of connection %d" % (self.admin, theirs))],
                         self.events(self.second))

    def test_lowered_while_their_fetch_runs_it_stops_at_its_next_item(self):
        theirs = self.connect_at_the_door("g-2", "tamsin@example.org")
        self.picks(3)
        self.assertEqual(200, self.at_the_door("post", "/harbour/api/gather/sources/add", id=self.gathering,
                                               source="google_picker", account=theirs, session="sess-1")[0])
        inside, go_on, original = threading.Event(), threading.Event(), gather_fetch._Run._take
        self.addCleanup(go_on.set)

        def take(run, *args):
            if not inside.is_set():
                inside.set()
                go_on.wait(30)
            original(run, *args)
        with mock.patch.object(gather_fetch._Run, "_take", take):
            self.assertEqual(200, self.at_the_door("post", "/harbour/api/gather/fetch", id=self.gathering,
                                                   source="google_picker", account=theirs)[0])
            self.assertTrue(inside.wait(30))
            self.assertEqual(1, self.lowered("/api/accounts/admin", admin=False)["connections_removed"])
            go_on.set()
            self.wait()
        self.assertEqual([("stopped", gather_fetch.NO_CONNECTION, 1)],
                         [(s["state"], s["said"], s["fetched"]) for s in self.added()],
                         "the item under way kept, nothing more taken")
        self.assertEqual(1, len(self.queue()))

    def test_a_lowering_the_accounts_file_refuses_removes_nothing(self):
        theirs = self.connect_at_the_door("g-2", "tamsin@example.org")
        self.assertEqual(1, accounts.set_admin(self.accounts, self.admin, False, by=self.second).changed)
        self.assertEqual("removed", self.kept(self.google)[0], "the owner lowered: theirs removed")
        refused = accounts.set_admin(self.accounts, self.second, False, by=self.second)
        self.assertEqual(accounts.LAST_ADMIN, refused.refused)
        self.assertEqual(("connected", 1), self.kept(theirs), "refused, nothing removed")
        self.assertEqual(1, len(self.services.revoked), "only the owner's Google connection was revoked")
