"""Managing who may sign in, from the workbench's Users view (Integration, I26; docs/plans/logins-roles-and-public-
access.md, cut 4): the owner makes the admin account on this PC, then adds family with a role per library and hands
each a one-time link; a link opened twice works once; two admins adding one login at once make one; the last admin
cannot be disabled; a library renamed leaves a grant naming none, shown as such; an accounts file that cannot be read
is 503, never as if nobody had an account. An admin makes another person an admin, or takes it away (owner, 2026-12-19):
the person signs in again as what they now are, the public door still asking a passkey of an admin; the last admin who
can sign in is never lowered, not even by two admins lowering each other at once; nobody but the admin at the private
address may press it. Each test in a home of its own, through Flask's test client. Fictional names.
"""
import os
import sys
import threading
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import own_home  # noqa: E402
from test_signing_in_with_a_passkey import admin_by_passkey  # noqa: E402

from tagpup.core.library import Library  # noqa: E402
from tagpup.runtime import Runtime  # noqa: E402
from tagpup.services import accounts  # noqa: E402
from tagpup.services import libraries as library_actions  # noqa: E402
from tagpup.store import accounts as store  # noqa: E402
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

    def test_a_person_turned_off_and_on_again_signs_in_with_the_password_they_had(self):
        """D18: each write answers the person as they are after it, which is what their page is drawn from."""
        warden = self.first_admin()
        wren = self.family("wren", {"library.db": "viewer"})
        client, theirs = self.signed_in(), self.signed_in("wren")

        def ask(what, **body):
            reply = client.post("/library/api/accounts/" + what, base_url=REMOTE, headers=AWAY, json={"person_id": wren, **body})
            return reply.status_code, reply.get_json()
        _status, granted = ask("grant", library="meadow.db", role="contributor")
        self.assertEqual({"library": "viewer", "meadow": "contributor"},
                         {g["name"]: g["role"] for g in granted["person"]["grants"]})
        self.assertTrue(granted["sessions"], "where they are signed in, beside them")
        _status, off = ask("disable")
        self.assertEqual((1, True, []), (off["changed"], bool(off["person"]["disabled"]), off["sessions"]))
        self.assertEqual(401, theirs.get("/library/api/me", base_url=REMOTE).status_code)
        for changed in (1, 0):   # the second press, or another admin's
            status, on = ask("enable")
            self.assertEqual((200, changed, None, []), (status, on["changed"], on["person"]["disabled"], on["sessions"]))
        self.assertEqual(401, theirs.get("/library/api/me", base_url=REMOTE).status_code, "the ended session stays ended")
        self.assertEqual(200, self.signed_in("wren").get("/library/api/me", base_url=REMOTE).status_code)
        self.assertEqual(["by person %d" % warden],
                         [e[4] for e in accounts.events(self.accounts, wren) if e[2] == "turned on"])

    def test_one_turned_away_while_asking_is_let_in_not_turned_on(self):
        self.first_admin()
        asked = store.write(self.accounts, lambda conn: store.add_person(
            conn, "rowan", "rowan@example.org", "Rowan Pike", False, accounts._text(accounts._now()),
            subject="google 7"))
        here = self.local()
        here.post("/api/accounts/disable", base_url=LOCAL, json={"person_id": asked})
        refused = here.post("/api/accounts/enable", base_url=LOCAL, json={"person_id": asked})
        self.assertEqual((400, accounts.LET_IN_FIRST), (refused.status_code, refused.get_json()["error"]))
        gone = here.post("/api/accounts/remove-request", base_url=LOCAL, json={"person_id": asked}).get_json()
        self.assertEqual((1, None, []), (gone["changed"], gone["person"], gone["sessions"]), "removed: no one to draw")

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
        self.signed_in()   # from AWAY: an address of the admin's own, where a lock keeps them out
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

    # --- the Admin switch (owner, 2026-12-19) ---

    def admin_switch(self, client, person_id, admin, base=REMOTE, prefix="/library", headers=AWAY):
        return client.post(prefix + "/api/accounts/admin", base_url=base, headers=headers,
                           json={"person_id": person_id, "admin": admin})

    def family(self, login, grants, admin=False):
        """A person added through the route and welcomed with PASSWORD, as the invite's link is opened: their id."""
        added = self.local().post("/api/accounts/add", base_url=LOCAL, json={
            "login": login, "display_name": login.title() + " Holloway", "grants": grants, "admin": admin})
        self.assertEqual(200, added.status_code, added.get_data(as_text=True))
        self.assertEqual(200, self.welcome(added.get_json()["link"]).status_code)
        return added.get_json()["person_id"]

    def admins(self):
        return sorted(p["login"] for p in self.listed()["people"] if p["admin"])

    def test_an_admin_raises_another_who_reaches_the_accounts_after_signing_in_again(self):
        warden = self.first_admin()
        wren = self.family("wren", {"library.db": "contributor"})
        theirs = self.signed_in("wren")
        self.assertEqual(403, theirs.get("/library/api/accounts", base_url=REMOTE).status_code, "a contributor")
        raised = self.admin_switch(self.signed_in(), wren, True)
        self.assertEqual((200, 1), (raised.status_code, raised.get_json()["changed"]), raised.get_data(as_text=True))
        self.assertEqual(401, theirs.get("/library/api/me", base_url=REMOTE).status_code, "their sessions ended")
        again = self.signed_in("wren")
        self.assertEqual(200, again.get("/library/api/accounts", base_url=REMOTE).status_code, "an admin now")
        self.assertEqual(200, again.get("/meadow/api/me", base_url=REMOTE).status_code, "every library, granted or not")
        self.assertEqual(["warden", "wren"], self.admins())
        made = [e for e in accounts.events(self.accounts, wren) if e[2] == "made admin"]
        self.assertEqual([("203.0.113.9", "by person %d, 2 sessions ended" % warden)], [(e[3], e[4]) for e in made],
                         "the welcome's session and the sign-in's")
        twice = self.admin_switch(self.signed_in(), wren, True)
        self.assertEqual((200, 0), (twice.status_code, twice.get_json()["changed"]), "a second press changes nothing")
        public_app = web.create_app(startup=self.library, runtime=self.runtime, door=security.REMOTE_DOOR, public=True)
        public_app.testing = True
        refused = public_app.test_client().post("/api/signin", base_url=REMOTE, headers=AWAY,
                                                json={"login": "wren", "password": PASSWORD})
        self.assertEqual(accounts.ADMIN_BY_PASSKEY, refused.get_json()["error"],
                         "an admin made so comes in at the public door by a passkey alone (DECISIONS 2026-12-18)")
        lowered = self.admin_switch(self.local(), wren, False, base=LOCAL, prefix="", headers={})
        self.assertEqual((200, 1), (lowered.status_code, lowered.get_json()["changed"]))
        self.assertEqual(401, again.get("/library/api/me", base_url=REMOTE).status_code, "signed out as they are lowered")
        back = self.signed_in("wren")
        self.assertEqual(403, back.get("/library/api/accounts", base_url=REMOTE).status_code, "a contributor again")
        self.assertEqual(404, back.get("/meadow/api/me", base_url=REMOTE).status_code, "their own libraries again")

    def test_one_turned_off_or_asking_to_join_is_not_raised(self):
        self.first_admin()
        local = lambda person_id: self.admin_switch(self.local(), person_id, True, base=LOCAL, prefix="", headers={})  # noqa: E731
        tern = self.family("tern", {"library.db": "viewer"})
        self.local().post("/api/accounts/disable", base_url=LOCAL, json={"person_id": tern})
        refused = local(tern)
        self.assertEqual((400, accounts.DISABLED), (refused.status_code, refused.get_json()["error"]))
        accounts._ask_to_join(self.accounts, "google", "Google", {}, "rowan.pike@example.org", "Rowan Pike",
                              "google 1078", "203.0.113.9", security.REMOTE_DOOR, False)
        [rowan] = [p["id"] for p in self.listed()["people"] if p["asked"]]
        refused = local(rowan)
        self.assertEqual((400, accounts.LET_IN_FIRST), (refused.status_code, refused.get_json()["error"]))
        self.assertTrue(accounts.let_in(self.accounts, rowan, {"library.db": "viewer"}).changed)
        self.assertEqual(1, local(rowan).get_json()["changed"], "let in, then raised")
        self.assertEqual(["rowan.pike", "warden"], self.admins())

    def test_an_admins_invite_names_the_private_address_never_the_declared_public_one(self):
        self.first_admin()
        names = {"TAGPUP_REMOTE_HOSTS": "family.example.org,pc.tailnet.example", "TAGPUP_PUBLIC_HOST": "family.example.org"}
        with mock.patch.dict(os.environ, names):
            admin = self.local().post("/api/accounts/add", base_url=LOCAL,
                                      json={"login": "tamsin", "display_name": "Tamsin Reed", "admin": True})
            family = self.local().post("/api/accounts/add", base_url=LOCAL,
                                       json={"login": "wren", "display_name": "Wren Holloway"})
        self.assertTrue(admin.get_json()["link"].startswith("https://pc.tailnet.example/welcome#"), admin.get_json())
        self.assertTrue(family.get_json()["link"].startswith("https://family.example.org/welcome#"), family.get_json())

    def test_one_added_as_an_admin_is_an_admin_and_a_switch_that_is_not_true_or_false_is_refused(self):
        warden = self.first_admin()
        tamsin = self.family("tamsin", {}, admin=True)
        self.assertEqual(["tamsin", "warden"], self.admins())
        added = [e for e in accounts.events(self.accounts, tamsin) if e[2] == "added"]
        self.assertEqual(["admin by person %d" % warden], [e[4] for e in added], "this PC acts as its owner")
        for wrong in ("yes", 1, None):
            with self.subTest(wrong=wrong):
                reply = self.local().post("/api/accounts/add", base_url=LOCAL,
                                          json={"login": "wren", "display_name": "Wren Holloway", "admin": wrong})
                self.assertEqual(400, reply.status_code)
                reply = self.admin_switch(self.local(), warden, wrong, base=LOCAL, prefix="", headers={})
                self.assertEqual(400, reply.status_code)
        self.assertEqual(["tamsin", "warden"], [p["login"] for p in self.listed()["people"]])

    def test_the_last_admin_who_can_sign_in_is_never_lowered(self):
        warden = self.first_admin()
        client = self.signed_in()
        for door, sent in (("remote", lambda: self.admin_switch(client, warden, False)),
                           ("local", lambda: self.admin_switch(self.local(), warden, False, base=LOCAL, prefix="",
                                                               headers={}))):
            with self.subTest(door=door):
                refused = sent()
                self.assertEqual((400, accounts.LAST_ADMIN), (refused.status_code, refused.get_json()["error"]))
        tamsin = accounts.add_person(self.accounts, "tamsin", "Tamsin Reed", is_admin=True).details["person_id"]
        refused = self.admin_switch(client, warden, False)
        self.assertEqual(400, refused.status_code, "an admin invited and not yet signed in cannot sign in")
        accounts.accept_invite(self.accounts, accounts.invite(self.accounts, tamsin).details["token"], PASSWORD, "test")
        lowered = self.admin_switch(client, warden, False)
        self.assertEqual((200, 1), (lowered.status_code, lowered.get_json()["changed"]), "lowering oneself, another left")
        self.assertEqual(401, client.get("/library/api/accounts", base_url=REMOTE).status_code, "signed out of admin")
        refused = self.admin_switch(self.local(), tamsin, False, base=LOCAL, prefix="", headers={})
        self.assertEqual((400, accounts.LAST_ADMIN), (refused.status_code, refused.get_json()["error"]))
        self.assertEqual(["tamsin"], self.admins())

    def test_two_admins_lowering_each_other_at_once_leave_one(self):
        """Each asks whether another admin can sign in, then writes: asked inside the write's transaction, the second
        asks only once the first has written, so it is refused; asked before it, both would pass and none be left."""
        warden = self.first_admin()
        tamsin = self.family("tamsin", {}, admin=True)
        real, main = store.admins_who_sign_in, threading.current_thread()
        second_asked, overlapped, answers = threading.Event(), [], {}
        other = threading.Thread(target=lambda: answers.setdefault(
            "second", accounts.set_admin(self.accounts, warden, False, by=tamsin)))

        def asked(conn, but):
            if threading.current_thread() is not main:
                second_asked.set()
            elif not other.is_alive() and "second" not in answers and not overlapped:
                other.start()
                overlapped.append(second_asked.wait(0.5))
            return real(conn, but)
        with mock.patch.object(store, "admins_who_sign_in", asked):
            first = accounts.set_admin(self.accounts, tamsin, False, by=warden)
            other.join(10)
        self.assertEqual([False], overlapped, "the second did not ask while the first's write was open")
        self.assertEqual((1, None, 0, accounts.LAST_ADMIN), (first.changed, first.refused, answers["second"].changed,
                                                             answers["second"].refused))
        self.assertEqual(["warden"], self.admins())

    def test_no_one_but_the_admin_at_the_private_address_presses_the_admin_switch(self):
        self.first_admin()
        wren = self.family("wren", {"library.db": "contributor"})
        refused = self.admin_switch(self.signed_in("wren"), wren, True)
        self.assertEqual(403, refused.status_code, "a contributor raises nobody, themselves least")
        public_app = web.create_app(startup=self.library, runtime=self.runtime, door=security.REMOTE_DOOR, public=True)
        public_app.testing = True
        capped = admin_by_passkey(self.signed_in(), public_app.test_client(), REMOTE)
        refused = self.admin_switch(capped, wren, True)
        self.assertEqual(403, refused.status_code, "the admin at the public door is a contributor there")
        from_away = self.local().post("/api/accounts/admin", base_url=LOCAL, json={"person_id": wren, "admin": True},
                                      environ_base={"REMOTE_ADDR": "192.168.1.20"})
        self.assertEqual(403, from_away.status_code, "the local door answers this PC alone")
        self.assertEqual(["warden"], self.admins(), "nobody was raised")
        self.assertEqual([], [e for e in accounts.events(self.accounts, wren) if e[2] == "made admin"])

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
