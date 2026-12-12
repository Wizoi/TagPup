"""Managing who may sign in, from the workbench's Users view (Integration, I26; docs/plans/logins-roles-and-public-
access.md, cut 4): the owner makes the admin account on this PC, then adds family with a role per library and hands
each a one-time link; a link opened twice works once; two admins adding one login at once make one; the last admin
cannot be disabled; a library renamed leaves a grant naming none, shown as such; an accounts file that cannot be read
is 503, never as if nobody had an account. Each test in a home of its own, through Flask's test client. Fictional names.
"""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import own_home  # noqa: E402

from tagpup.core.library import Library  # noqa: E402
from tagpup.runtime import Runtime  # noqa: E402
from tagpup.services import accounts  # noqa: E402
from tagpup.services import libraries as library_actions  # noqa: E402
from tagpup.web import app as web  # noqa: E402
from tagpup.web import security  # noqa: E402

HOST = "photos.example.org"
REMOTE = "https://" + HOST
LOCAL = "http://localhost:8090"
PASSWORD = "a long meadow walk"
SIGNED = {"X-TagPup": "1"}
#: Where the proxy says a request came from (the rightmost X-Forwarded-For entry).
AWAY = {"X-TagPup": "1", "X-Forwarded-For": "203.0.113.9"}


class ManagingWhoSignsIn(unittest.TestCase):
    def setUp(self):
        self.home = own_home.for_test(self)
        environ = mock.patch.dict(os.environ, {"TAGPUP_REMOTE_HOSTS": HOST})
        environ.start()
        self.addCleanup(environ.stop)
        cheap = accounts.cheap_hashing_for_tests()
        cheap.__enter__()
        self.addCleanup(cheap.__exit__, None, None, None)
        accounts.forget_limits()
        self.addCleanup(accounts.forget_limits)
        for name in ("library.db", "meadow.db"):
            library_actions.create(self.home.library(name))
        self.library = Library(self.home.library("library.db"))
        self.accounts = accounts.file_in(self.home.data)
        self.runtime = Runtime()

    def app(self, door):
        made = web.create_app(startup=self.library, runtime=self.runtime, door=door)
        made.testing = True
        return made.test_client()

    def local(self):
        return self.app(security.LOCAL_DOOR)

    def first_admin(self):
        reply = self.local().post("/api/accounts/first-admin", base_url=LOCAL,
                                  json={"login": "Warden", "display_name": "Ada Warden", "password": PASSWORD})
        self.assertEqual(200, reply.status_code, reply.get_data(as_text=True))
        return reply.get_json()["person_id"]

    def signed_in(self, login="warden"):
        client = self.app(security.REMOTE_DOOR)
        reply = client.post("/api/signin", base_url=REMOTE, headers=AWAY, json={"login": login, "password": PASSWORD})
        self.assertEqual(200, reply.status_code, reply.get_data(as_text=True))
        return client

    def welcome(self, link, password=PASSWORD):
        token = link.split("#", 1)[1]
        return self.app(security.REMOTE_DOOR).post("/api/welcome", base_url=REMOTE, headers=SIGNED,
                                                   json={"token": token, "password": password})

    def listed(self, client=None, base=LOCAL, prefix=""):
        reply = (client or self.local()).get(prefix + "/api/accounts", base_url=base)
        self.assertEqual(200, reply.status_code, reply.get_data(as_text=True))
        return reply.get_json()

    def test_the_owner_makes_the_admin_account_on_this_pc_once(self):
        empty = self.listed()
        self.assertEqual(([], True), (empty["people"], empty["first_admin"]))
        self.assertEqual([], self.local().get("/api/accounts/events", base_url=LOCAL).get_json()["events"])
        self.assertFalse(os.path.exists(self.accounts), "listing nobody makes no file")
        elsewhere = self.local().get("/api/accounts", base_url=LOCAL, environ_base={"REMOTE_ADDR": "192.168.1.20"})
        self.assertEqual(403, elsewhere.status_code, "at the local door the accounts are this PC's alone")
        self.first_admin()
        again = self.local().post("/api/accounts/first-admin", base_url=LOCAL,
                                  json={"login": "tamsin", "display_name": "Tamsin Reed", "password": PASSWORD})
        self.assertEqual(400, again.status_code)
        listed = self.listed()
        self.assertFalse(listed["first_admin"])
        self.assertEqual([("warden", True, True)], [(p["login"], p["admin"], p["has_password"]) for p in listed["people"]])

    def test_the_admin_account_is_never_made_at_the_remote_door(self):
        asked = {"login": "mallory", "display_name": "Mallory Vane", "password": PASSWORD}
        reply = self.app(security.REMOTE_DOOR).post("/library/api/accounts/first-admin", base_url=REMOTE, headers=SIGNED,
                                                    json=asked)
        self.assertEqual(503, reply.status_code, "no accounts file: the remote door is closed, never open")
        self.assertFalse(os.path.exists(self.accounts))
        self.first_admin()
        reply = self.signed_in().post("/library/api/accounts/first-admin", base_url=REMOTE, headers=AWAY, json=asked)
        self.assertEqual(403, reply.status_code, "this PC's alone, whatever the role")
        self.assertEqual(["warden"], [p["login"] for p in self.listed()["people"]])

    def test_family_is_added_with_a_role_and_a_link_that_works_once(self):
        admin = self.first_admin()
        client = self.signed_in()
        reply = client.post("/library/api/accounts/add", base_url=REMOTE, headers=AWAY,
                            json={"login": "Wren", "display_name": "Wren Holloway", "email": "wren@example.org",
                                  "grants": {"meadow.db": "viewer"}})
        self.assertEqual(200, reply.status_code, reply.get_data(as_text=True))
        added = reply.get_json()
        self.assertTrue(added["link"].startswith(REMOTE + "/welcome#"), "the token in the fragment only")
        self.assertIsNone(added["note"])
        self.assertEqual(200, self.welcome(added["link"]).status_code)
        self.assertEqual(400, self.welcome(added["link"], "another long walk").status_code, "a link works once")
        wren = next(p for p in self.listed(client, REMOTE, "/library")["people"] if p["login"] == "wren")
        self.assertEqual(("wren@example.org", [{"library": "meadow.db", "role": "viewer", "name": "meadow"}], False),
                         (wren["email"], wren["grants"], wren["admin"]))
        self.assertIsNotNone(wren["last_seen"], "a welcome signs them in")
        added_event = [e for e in accounts.events(self.accounts, wren["id"]) if e[2] == "added"][0]
        self.assertEqual(("203.0.113.9", "by person %d" % admin), (added_event[3], added_event[4]))
        events = client.get("/library/api/accounts/events", base_url=REMOTE).get_json()["events"]
        self.assertEqual("signed in", events[0]["kind"], "the newest first")

    def test_with_no_remote_name_the_link_is_its_path_and_says_so(self):
        self.first_admin()
        with mock.patch.dict(os.environ, {"TAGPUP_REMOTE_HOSTS": ""}):
            reply = self.local().post("/api/accounts/add", base_url=LOCAL,
                                      json={"login": "wren", "display_name": "Wren Holloway"})
        added = reply.get_json()
        self.assertTrue(added["link"].startswith("/welcome#"))
        self.assertIn("TAGPUP_REMOTE_HOSTS", added["note"])

    def test_two_admins_adding_one_login_make_one_person(self):
        self.first_admin()
        asked = {"display_name": "Wren Holloway", "grants": {"library.db": "contributor"}}
        first = self.local().post("/api/accounts/add", base_url=LOCAL, json={"login": "wren", **asked})
        second = self.local().post("/api/accounts/add", base_url=LOCAL, json={"login": "WREN", **asked})
        self.assertEqual((200, 400), (first.status_code, second.status_code))
        self.assertIn("someone's already", second.get_json()["error"])
        self.assertEqual(["warden", "wren"], [p["login"] for p in self.listed()["people"]])

    def test_the_last_admin_who_can_sign_in_is_not_disabled(self):
        admin = self.first_admin()
        client = self.signed_in()
        refused = client.post("/library/api/accounts/disable", base_url=REMOTE, headers=AWAY, json={"person_id": admin})
        self.assertEqual(400, refused.status_code)
        self.assertEqual(accounts.LAST_ADMIN, refused.get_json()["error"])
        second = accounts.add_person(self.accounts, "tamsin", "Tamsin Reed", is_admin=True).details["person_id"]
        refused = client.post("/library/api/accounts/disable", base_url=REMOTE, headers=AWAY, json={"person_id": admin})
        self.assertEqual(400, refused.status_code, "an admin invited and not yet signed in cannot sign in")
        accounts.accept_invite(self.accounts, accounts.invite(self.accounts, second).details["token"], PASSWORD, "test")
        done = client.post("/library/api/accounts/disable", base_url=REMOTE, headers=AWAY, json={"person_id": admin})
        self.assertEqual((200, 1), (done.status_code, done.get_json()["changed"]))
        self.assertEqual(401, client.get("/library/api/accounts", base_url=REMOTE).status_code, "their session ended")

    def test_a_role_changed_taken_away_and_signed_out_everywhere(self):
        self.first_admin()
        wren = accounts.add_person(self.accounts, "wren", "Wren Holloway",
                                   grants={"library.db": "viewer"}).details["person_id"]
        accounts.accept_invite(self.accounts, accounts.invite(self.accounts, wren).details["token"], PASSWORD, "test")
        theirs = self.signed_in("wren")
        self.assertEqual(403, theirs.get("/library/api/accounts", base_url=REMOTE).status_code, "a viewer is refused")
        local = self.local()
        changed = local.post("/api/accounts/grant", base_url=LOCAL,
                             json={"person_id": wren, "library": "library.db", "role": "contributor"})
        self.assertEqual(1, changed.get_json()["changed"])
        local.post("/api/accounts/grant", base_url=LOCAL, json={"person_id": wren, "library": "meadow.db", "role": None})
        ended = local.post("/api/accounts/sign-out-everywhere", base_url=LOCAL, json={"person_id": wren})
        self.assertEqual(2, ended.get_json()["changed"], "the welcome's session and the sign-in's")
        self.assertEqual(401, theirs.get("/library/api/me", base_url=REMOTE).status_code)
        self.assertEqual(400, local.post("/api/accounts/disable", base_url=LOCAL, json={"person_id": "wren"}).status_code)

    def test_a_grant_of_a_library_renamed_names_no_library(self):
        self.first_admin()
        accounts.add_person(self.accounts, "wren", "Wren Holloway", grants={"meadow.db": "viewer", "orchard.db": "viewer"})
        wren = next(p for p in self.listed()["people"] if p["login"] == "wren")
        self.assertEqual([("meadow.db", "meadow"), ("orchard.db", None)],
                         [(g["library"], g["name"]) for g in wren["grants"]])
        self.assertEqual(["library", "meadow"], [lib["name"] for lib in self.listed()["libraries"]])

    def test_a_login_locked_by_failures_is_shown_locked(self):
        self.first_admin()
        door = self.app(security.REMOTE_DOOR)
        for _ in range(accounts.ACCOUNT_LIMIT.failures):
            door.post("/api/signin", base_url=REMOTE, headers=AWAY, json={"login": "warden", "password": "not the one!"})
        self.assertTrue(self.listed()["people"][0]["locked"])

    def test_no_one_but_the_admin_reaches_the_accounts_at_the_remote_door(self):
        self.first_admin()
        admin = self.signed_in()
        clients = {}
        for login, role in (("tern", "contributor"), ("wren", "viewer")):
            added = admin.post("/library/api/accounts/add", base_url=REMOTE, headers=AWAY,
                               json={"login": login, "display_name": login.title(), "grants": {"library.db": role}})
            self.assertEqual(200, added.status_code, added.get_data(as_text=True))
            self.assertEqual(200, self.welcome(added.get_json()["link"]).status_code)
            clients[login] = self.signed_in(login)
        before = self.listed()
        for login, client in clients.items():
            for method, path in (("get", ""), ("get", "/events"), ("post", "/add"), ("post", "/invite"),
                                 ("post", "/grant"), ("post", "/disable"), ("post", "/sign-out-everywhere"),
                                 ("post", "/first-admin"), ("post", "/let-in"), ("post", "/remove-request")):
                with self.subTest(login=login, path=path, method=method):
                    sent = getattr(client, method)("/library/api/accounts" + path, base_url=REMOTE, headers=AWAY,
                                                   **({"json": {"login": "mallory", "person_id": 1}}
                                                      if method == "post" else {}))
                    self.assertEqual(403, sent.status_code)
        self.assertEqual(before, self.listed(), "the accounts file is as it was")

    def test_the_tailnet_is_this_pc_so_the_accounts_answer_a_tailnet_host_at_the_local_door(self):
        """DECISIONS 2026-12-11: `tailscale serve` connects from this PC's address with its own Host, and is answered."""
        self.first_admin()
        with mock.patch.dict(os.environ, {"TAGPUP_ALLOWED_HOSTS": "phone.tailnet.example"}):
            reply = self.local().get("/api/accounts", base_url="http://phone.tailnet.example:8090",
                                     headers={"X-Forwarded-For": "100.64.0.7"})
        self.assertEqual(200, reply.status_code, reply.get_data(as_text=True))
        self.assertEqual(["warden"], [p["login"] for p in reply.get_json()["people"]])

    def test_an_accounts_file_that_cannot_be_read_is_503_never_nobody(self):
        os.makedirs(os.path.dirname(self.accounts))
        with open(self.accounts, "wb") as handle:
            handle.write(b"this is not a database, only words" * 100)
        for path in ("/api/accounts", "/api/accounts/events"):
            reply = self.local().get(path, base_url=LOCAL)
            self.assertEqual(503, reply.status_code, path)
            self.assertFalse(reply.get_json()["success"])
        added = self.local().post("/api/accounts/add", base_url=LOCAL, json={"login": "wren", "display_name": "Wren"})
        self.assertEqual(503, added.status_code)


if __name__ == "__main__":
    unittest.main()
