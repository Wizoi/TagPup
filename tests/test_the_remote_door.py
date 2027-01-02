"""The remote door: family sign in at a port of its own that a proxy on this PC forwards to, and see only what their
role and their grants allow; the owner's own door is as it was (Integration, I12; docs/plans/logins-roles-and-public-
access.md, cut 3a). Each test in a home of its own, through Flask's test client at https://photos.example.org.
The admin signed in at the private door has this PC's powers, but its desktop (DECISIONS 2026-12-20).
"""
import datetime
import glob
import ipaddress
import json
import os
import re
import sys
import unittest
from unittest import mock

from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import face_rows  # noqa: E402
import own_home  # noqa: E402
import photo_rows  # noqa: E402

from tagpup import launcher, logs  # noqa: E402
from tagpup.core import serving  # noqa: E402
from tagpup.core.library import Library  # noqa: E402
from tagpup.runtime import Runtime  # noqa: E402
from tagpup.services import accounts  # noqa: E402
from tagpup.services import libraries as library_actions  # noqa: E402
from tagpup.services import oauth_clients  # noqa: E402
from tagpup.services import roots as roots_service  # noqa: E402
from tagpup.services import settings as library_settings  # noqa: E402
from tagpup.services.sources import google_picker  # noqa: E402
from tagpup.store import accounts as accounts_store  # noqa: E402
from tagpup.store import db  # noqa: E402
from tagpup.web import app as web  # noqa: E402
from tagpup.web import auth, security  # noqa: E402
from tagpup.web.lifecycle import Lifecycle  # noqa: E402
import tagpup_web  # noqa: E402
from tagpup import config  # noqa: E402
from test_signing_in_with_a_passkey import admin_by_passkey, confirmed  # noqa: E402

HOST = "photos.example.org"
REMOTE = "https://" + HOST
PASSWORD = "a long meadow walk"
SIGNED = {"X-TagPup": "1"}


def at_the_door(name):
    """The path a door page's relative `name` asks for: a page at the door's root (`/help`) names `./` for the root."""
    return "/" + (name[2:] if name.startswith("./") else name)


class RemoteDoor(unittest.TestCase):
    def setUp(self):
        self.home = own_home.for_test(self)
        environ = mock.patch.dict(os.environ, {"TAGPUP_REMOTE_HOSTS": HOST})
        environ.start()
        self.addCleanup(environ.stop)
        cheap = accounts.cheap_hashing_for_tests()
        cheap.__enter__()
        self.addCleanup(cheap.__exit__, None, None, None)
        accounts.forget_limits()
        for name in ("library.db", "meadow.db"):
            library_actions.create(self.home.library(name))
        self.library = Library(self.home.library("library.db"))
        self.photo = os.path.join(self.home.root, "lake.jpg")
        Image.new("RGB", (60, 30)).save(self.photo)
        conn = db.connect(self.library.path)
        try:
            self.photo_id = photo_rows.add_read(conn, self.photo, {})
            conn.commit()
        finally:
            conn.close()
        self.accounts = accounts.file_in(self.home.data)
        self.admin = accounts.make_first_admin(self.accounts, "warden", "Ada Warden", PASSWORD).details["person_id"]
        self.viewer = self.person("wren", {"library.db": accounts.VIEWER})
        self.runtime = Runtime()

    def person(self, login, grants):
        made = accounts.add_person(self.accounts, login, login.title() + " Holloway", grants=grants)
        token = accounts.invite(self.accounts, made.details["person_id"]).details["token"]
        accounts.accept_invite(self.accounts, token, PASSWORD, "test")
        return made.details["person_id"]

    def app(self, door=security.REMOTE_DOOR, lifecycle=None, public=False):
        made = web.create_app(startup=self.library, runtime=self.runtime, door=door, lifecycle=lifecycle, public=public)
        made.testing = True
        return made

    def signed_in(self, login="wren", app=None, keep=False):
        client = (app or self.app()).test_client()
        reply = client.post("/api/signin", base_url=REMOTE, headers=SIGNED,
                            json={"login": login, "password": PASSWORD, "keep": keep})
        self.assertEqual(200, reply.status_code, reply.get_data(as_text=True))
        return client, reply

    def capped_admin(self):
        """The admin's phone at the public door, signed in there the one way the admin may be: by a passkey (owner,
        2026-12-18), added at the private address first (one name for both doors here). A contributor everywhere."""
        return admin_by_passkey(self.signed_in("warden")[0], self.app(public=True).test_client(), REMOTE)

    @staticmethod
    def get(client, path, **kwargs):
        return client.get(path, base_url=REMOTE, **kwargs)


class AProxyAtTheWrongDoor(RemoteDoor):
    def test_a_proxy_pointed_at_the_local_door_with_a_remote_host_is_refused(self):
        reply = self.app(security.LOCAL_DOOR).test_client().get("/library/api/tags", base_url=REMOTE)
        self.assertEqual(403, reply.status_code)
        self.assertIn(b"Invalid Host", reply.data)

    def test_the_local_door_is_as_it_was(self):
        client = self.app(security.LOCAL_DOOR).test_client()
        reply = client.get("/library/api/tags")
        self.assertEqual(200, reply.status_code)
        for header, value in auth.HARDENING:   # the browser's rules, as at the remote doors
            self.assertEqual(value, reply.headers.get(header), header)
        self.assertEqual(404, client.post("/api/signin", json={"login": "wren", "password": PASSWORD}).status_code)
        self.assertEqual(200, client.get("/library/api/photo-file", query_string={"path": self.photo}).status_code)

    def test_a_remote_host_the_deployment_did_not_name_is_refused_and_reads_no_accounts(self):
        with mock.patch.object(accounts, "session") as session:
            reply = self.app().test_client().get("/library/api/tags", base_url="https://elsewhere.example.org")
        self.assertEqual(403, reply.status_code)
        session.assert_not_called()


class OnlyTheDoorsOwnProxySaysWhoAsks(RemoteDoor):
    """The client's address is what the door's own proxy says it is, and no one else's word: the sign-in limits and the
    events are put under it (I137)."""

    def failed_from(self, peer, forwarded, app=None):
        (app or self.app()).test_client().post(
            "/api/signin", base_url=REMOTE, headers={**SIGNED, "X-Forwarded-For": forwarded},
            environ_base={"REMOTE_ADDR": peer}, json={"login": "wren", "password": "a wrong guess"})
        return accounts.events(self.accounts, self.viewer)[-1][3]

    def test_a_forged_forwarded_for_from_a_peer_that_is_not_the_proxy_is_never_read(self):
        self.assertEqual("203.0.113.5", self.failed_from("127.0.0.1", "192.0.2.1, 203.0.113.5"),
                         "the proxy on this PC appends the client's address: its word is read")
        self.assertEqual("198.51.100.7", self.failed_from("198.51.100.7", "203.0.113.6"),
                         "any other peer is put under its own address, never the one it chose")


class AContainersDoorsTakeOnlyTheirOwnSidecar(RemoteDoor):
    """The owner's server in a container, TagPup in a network of its own (the owner's "a" on L9's B-7/B-11, DECISIONS
    2027-01-01): the owner's phone on the tailnet opens TagPup through the Tailscale sidecar, a relative's through the
    Funnel sidecar, while another container on the network, or a process on the machine Docker runs on, connects to
    TagPup's address directly. The remote door takes its Tailscale sidecar alone and the public door its Funnel sidecar
    alone: any other peer is refused in a sentence before anything it sent is read, its forged X-Forwarded-For above all;
    this PC's door keeps refusing a proxy's headers and a remote name (I137)."""

    NETWORK = ipaddress.ip_network(serving.CONTAINER_NETWORK)
    #: The machine Docker runs on (the network's gateway), another container on the network, and TagPup's own loopback.
    STRANGERS = (str(NETWORK[1]), str(NETWORK[99]), "127.0.0.1")
    PHONE = "100.101.102.103"

    def setUp(self):
        super().setUp()
        self.enterContext(mock.patch.dict(os.environ, {serving.CONTAINER: "1"}))
        self.counted = self.enterContext(mock.patch.object(logs.REFUSALS_COUNTED, "count"))

    def ask(self, peer, public=False, forwarded="203.0.113.9"):
        """A sign-in at the remote door (the public door: `public`) from `peer`, carrying `forwarded`."""
        return self.app(public=public).test_client().post(
            "/api/signin", base_url=REMOTE, headers={**SIGNED, "X-Forwarded-For": forwarded},
            environ_base={"REMOTE_ADDR": peer}, json={"login": "wren", "password": PASSWORD})

    def test_the_phone_signs_in_through_the_tailscale_sidecar_and_is_put_under_its_own_address(self):
        reply = self.ask(serving.TAILNET_SIDECAR, forwarded=self.PHONE)
        self.assertEqual(200, reply.status_code, reply.get_data(as_text=True))
        self.assertEqual((self.PHONE, security.REMOTE_DOOR), accounts.events(self.accounts, self.viewer)[-1][3:6:2])
        reply = self.ask(serving.FUNNEL_SIDECAR, public=True, forwarded=self.PHONE)
        self.assertEqual(200, reply.status_code, reply.get_data(as_text=True))
        self.assertEqual((self.PHONE, accounts.PUBLIC_DOOR), accounts.events(self.accounts, self.viewer)[-1][3:6:2])

    def test_any_other_peer_is_refused_at_both_doors_reads_no_accounts_and_is_counted_under_its_own_address(self):
        cases = [(peer, public) for peer in self.STRANGERS for public in (False, True)]
        cases += [(serving.FUNNEL_SIDECAR, False), (serving.TAILNET_SIDECAR, True)]   # each sidecar at the other door
        before = accounts.events(self.accounts, self.viewer)
        for peer, public in cases:
            with self.subTest(peer=peer, public=public):
                self.counted.reset_mock()
                with mock.patch.object(accounts, "session") as session, \
                        mock.patch.object(accounts, "is_there") as is_there:
                    reply = self.ask(peer, public=public)
                self.assertEqual((403, auth.NOT_ITS_PROXY), (reply.status_code, reply.get_data(as_text=True)))
                session.assert_not_called()
                is_there.assert_not_called()
                self.assertNotIn("Set-Cookie", reply.headers)
                ((_words, code, rule, address), _kwargs), = self.counted.call_args_list
                self.assertEqual((403, "not_its_proxy", peer), (code, rule, address), "never the forged 203.0.113.9")
        self.assertEqual(before, accounts.events(self.accounts, self.viewer), "no sign-in was tried")

    def test_this_pcs_door_still_refuses_a_remote_name_and_a_proxys_headers(self):
        local = self.app(security.LOCAL_DOOR).test_client()
        reply = local.get("/library/api/tags", base_url=REMOTE)
        self.assertEqual(403, reply.status_code)
        self.assertIn(b"Invalid Host", reply.data)
        self.assertEqual(200, local.get("/library/api/photo-file", query_string={"path": self.photo}).status_code)
        self.assertNotEqual(200, local.get("/library/api/photo-file", query_string={"path": self.photo},
                                           headers={"X-Forwarded-For": self.PHONE}).status_code)


class TheBrowsersRules(RemoteDoor):
    """What a browser is told to refuse, spelled here and not read from auth.HARDENING, so a rule taken out of it or
    widened turns this red: a hostile page framing the library to take the owner's clicks (scenario 11), a script
    injected into a page run by it (scenario 12)."""

    def policy_of(self, reply):
        """{directive: [its sources]} of the reply's Content-Security-Policy."""
        said = reply.headers.get("Content-Security-Policy", "")
        return {words[0]: words[1:] for words in (part.split() for part in said.split(";")) if words}

    def test_every_door_forbids_a_frame_a_foreign_script_eval_and_a_guessed_type(self):
        answers = {
            "this PC's door": self.app(security.LOCAL_DOOR).test_client().get("/library/api/tags"),
            "the private door, signed in": self.get(self.signed_in()[0], "/library/mobile.html"),
            "the private door, a stranger": self.get(self.app().test_client(), "/signin"),
            "the public door, a link no one made": self.get(self.app(public=True).test_client(), "/s/no-such-link"),
        }
        for door, reply in answers.items():
            with self.subTest(door):
                self.assertEqual("DENY", reply.headers.get("X-Frame-Options"))
                self.assertEqual("no-referrer", reply.headers.get("Referrer-Policy"))
                self.assertEqual("nosniff", reply.headers.get("X-Content-Type-Options"))
                policy = self.policy_of(reply)
                for directive, sources in (("default-src", ["'self'"]), ("object-src", ["'none'"]),
                                           ("frame-ancestors", ["'none'"]), ("form-action", ["'self'"]),
                                           ("base-uri", ["'self'"])):
                    self.assertEqual(sources, policy.get(directive), directive)
                self.assertNotIn("script-src", policy, "a page's scripts are default-src's: its own alone")
                for directive, sources in policy.items():
                    self.assertNotIn("'unsafe-eval'", sources, directive)
                    self.assertNotIn("*", sources, directive)
                    if directive != "style-src":
                        self.assertNotIn("'unsafe-inline'", sources, directive)


class AStranger(RemoteDoor):
    def test_a_forged_identity_header_is_ignored(self):
        client = self.app().test_client()
        for header in ({"Tailscale-User-Login": "warden"}, {"Cf-Access-Authenticated-User-Email": "warden@example.org"}):
            with self.subTest(header=header):
                reply = self.get(client, "/library/api/tags", headers=header)
                self.assertEqual((401, auth.SIGN_IN_FIRST), (reply.status_code, reply.get_json()["error"]))

    def test_a_page_goes_to_sign_in_keeping_its_address_and_the_sign_in_page_answers(self):
        client = self.app().test_client()
        reply = self.get(client, "/library/mobile.html", query_string={"tab": "today"})
        self.assertEqual(302, reply.status_code)
        self.assertEqual("/signin?next=%2Flibrary%2Fmobile.html%3Ftab%3Dtoday", reply.headers["Location"])
        for path in ("/signin", "/welcome", "/about", "/privacy", "/terms", "/help", "/signin/signin.js", "/common/api.js", "/common/theme.css"):
            with self.subTest(path=path):
                self.assertEqual(200, self.get(client, path).status_code)

    def test_a_library_is_not_there_for_a_stranger_even_under_a_public_path(self):
        reply = self.get(self.app().test_client(), "/library/common/api.js")
        self.assertEqual((404, b"There is no library called library"), (reply.status_code, reply.data))

    def test_a_change_without_the_pages_header_is_refused(self):
        client = self.app().test_client()
        reply = client.post("/api/signin", base_url=REMOTE, json={"login": "wren", "password": PASSWORD})
        self.assertEqual((403, auth.NOT_FROM_A_PAGE), (reply.status_code, reply.get_json()["error"]))
        reply = client.post("/api/signin", base_url=REMOTE, headers={**SIGNED, "Origin": "https://evil.example.org"},
                            json={"login": "wren", "password": PASSWORD})
        self.assertEqual(403, reply.status_code)
        self.assertNotIn("Set-Cookie", reply.headers)

    def test_the_accounts_file_missing_is_503_never_open(self):
        client, _ = self.signed_in()
        os.remove(self.accounts)
        for asked in (client, self.app().test_client()):
            for path in ("/library/api/tags", "/signin"):
                reply = self.get(asked, path)
                self.assertEqual(503, reply.status_code, path)
                self.assertEqual(auth.UNAVAILABLE, reply.get_json()["error"])


class AViewer(RemoteDoor):
    def test_sees_the_grid_and_a_photo_by_id_and_nothing_else(self):
        client, signed = self.signed_in()
        cookie = signed.headers["Set-Cookie"]
        for part in ("__Host-tagpup=", "Secure", "HttpOnly", "SameSite=Lax", "Path=/"):
            self.assertIn(part, cookie)
        self.assertNotIn("Expires", cookie, "a session cookie unless kept")
        self.assertEqual(["library"], self.get(client, "/api/databases").get_json()["databases"])
        self.assertEqual({"library.db": "viewer"}, self.get(client, "/api/me").get_json()["roles"])
        for path in ("/library/api/tags", "/library/api/people", "/library/api/library/photo?id=%d" % self.photo_id, "/library/mobile.html"):
            with self.subTest(path=path):
                self.assertEqual(200, self.get(client, path).status_code, path)
        photo = self.get(client, "/library/api/photo-file", query_string={"id": self.photo_id})
        self.assertEqual((200, "image/jpeg"), (photo.status_code, photo.mimetype))
        for header, value in auth.HARDENING:
            self.assertEqual(value, photo.headers[header])
        ungranted, unknown = self.get(client, "/meadow/api/tags"), self.get(client, "/nowhere/api/tags")
        self.assertEqual((404, b"There is no library called meadow"), (ungranted.status_code, ungranted.data))
        self.assertEqual(404, unknown.status_code)
        self.assertEqual((403, auth.NOT_YOUR_ROLE), (self.get(client, "/library/api/history").status_code,
                                                   self.get(client, "/library/api/history").get_json()["error"]))
        by_path = self.get(client, "/library/api/photo-file", query_string={"path": self.photo})
        self.assertEqual(403, by_path.status_code)
        self.assertEqual(403, self.get(client, "/api/tags").status_code, "a library is named")
        hide = client.post("/library/api/today/hide", base_url=REMOTE, headers=SIGNED, json={"id": self.photo_id})
        self.assertEqual((403, auth.NOT_YOUR_ROLE), (hide.status_code, hide.get_json()["error"]))
        hidden = self.get(client, "/library/api/today/hidden")
        self.assertEqual((403, auth.NOT_YOUR_ROLE), (hidden.status_code, hidden.get_json()["error"]),
                         "what the admin hid, and who, is the admin's")

    def test_cannot_list_a_folder_of_the_pc_by_its_path(self):
        client, _ = self.signed_in()
        self.person("tern", {"library.db": accounts.CONTRIBUTOR})
        contributor, _ = self.signed_in("tern")
        for folder in (self.home.data, os.path.join(self.home.data, "accounts")):
            with self.subTest(folder=folder):
                reply = self.get(client, "/library/api/library/folder-children", query_string={"path": folder})
                self.assertEqual((403, auth.NOT_YOUR_ROLE), (reply.status_code, reply.get_json()["error"]),
                                 "the folders under a root are a contributor's")
                reply = self.get(contributor, "/library/api/library/folder-children", query_string={"path": folder})
                self.assertEqual((403, auth.OUTSIDE_ROOTS), (reply.status_code, reply.get_json()["error"]),
                                 "a library with no roots offers only the folders it holds")
        held = self.get(client, "/library/api/folder/scan", query_string={"path": self.home.root})
        self.assertEqual((403, auth.NOT_YOUR_ROLE), (held.status_code, held.get_json()["error"]),
                         "a folder opened from the disk is a contributor's: its listing names the hidden tag's files too")

    def test_a_scanner_posting_a_list_to_sign_in_is_refused_not_a_crash(self):
        client = self.app().test_client()
        for route in ("/api/signin", "/api/welcome"):
            with self.subTest(route=route):
                reply = client.post(route, base_url=REMOTE, headers=SIGNED, json=[1])
                self.assertLess(reply.status_code, 500, reply.get_data(as_text=True))
                self.assertFalse(reply.get_json()["success"])

    def test_is_signed_out_at_their_next_request_once_the_admin_disables_them(self):
        client, _ = self.signed_in()
        self.assertEqual(200, self.get(client, "/library/api/tags").status_code)
        self.assertEqual(1, accounts.disable(self.accounts, self.viewer, by=self.admin).changed)
        self.assertEqual(401, self.get(client, "/library/api/tags").status_code)

    def test_two_tabs_one_signs_out_the_other_is_401(self):
        first, signed = self.signed_in()
        second = self.app().test_client()
        second.set_cookie(auth.COOKIE, first.get_cookie(auth.COOKIE, domain=HOST).value, domain=HOST, secure=True)
        self.assertEqual(200, self.get(second, "/library/api/tags").status_code)
        out = first.post("/api/signout", base_url=REMOTE, headers=SIGNED)
        self.assertEqual((200, 1), (out.status_code, out.get_json()["changed"]))
        self.assertEqual(401, self.get(second, "/library/api/tags").status_code)

    def test_a_rapid_sign_in_out_and_in_leaves_one_session_that_works(self):
        client, _ = self.signed_in()
        old = client.get_cookie(auth.COOKIE, domain=HOST).value
        client.post("/api/signout", base_url=REMOTE, headers=SIGNED)
        self.signed_in(app=None)
        again, _ = self.signed_in()
        self.assertEqual(200, self.get(again, "/library/api/tags").status_code)
        stale = self.app().test_client()
        stale.set_cookie(auth.COOKIE, old, domain=HOST, secure=True)
        self.assertEqual(401, self.get(stale, "/library/api/tags").status_code)

    def test_a_server_update_keeps_them_signed_in(self):
        client, _ = self.signed_in(keep=True)
        token = client.get_cookie(auth.COOKIE, domain=HOST).value
        after = self.app().test_client()   # the new version's app, on the same home
        after.set_cookie(auth.COOKIE, token, domain=HOST, secure=True)
        self.assertEqual(200, self.get(after, "/library/api/tags").status_code)

    def test_a_burst_of_fifty_thumbnails_hashes_nothing_and_reads_the_accounts_once_each(self):
        client, _ = self.signed_in()
        hashed, reads = [], []
        real_scrypt, real_read = accounts._scrypt, accounts_store.read
        with mock.patch.object(accounts, "_scrypt", side_effect=lambda *a: hashed.append(1) or real_scrypt(*a)), \
                mock.patch.object(accounts_store, "read", side_effect=lambda *a: reads.append(1) or real_read(*a)):
            for _ in range(50):
                reply = self.get(client, "/library/api/photo-file", query_string={"id": self.photo_id, "size": 300})
                self.assertEqual(200, reply.status_code)
        self.assertEqual((0, 50), (len(hashed), len(reads)))

    def test_accepts_an_invite_and_is_signed_in(self):
        made = accounts.add_person(self.accounts, "finch", "Finch Holloway", grants={"meadow.db": accounts.VIEWER})
        token = accounts.invite(self.accounts, made.details["person_id"]).details["token"]
        client = self.app().test_client()
        reply = client.post("/api/welcome", base_url=REMOTE, headers=SIGNED, json={"token": token, "password": PASSWORD})
        self.assertEqual(200, reply.status_code, reply.get_data(as_text=True))
        self.assertEqual(200, self.get(client, "/meadow/api/tags").status_code)
        again = client.post("/api/welcome", base_url=REMOTE, headers=SIGNED, json={"token": token, "password": PASSWORD})
        self.assertEqual(accounts.INVITE_GONE, again.get_json()["error"])


class ThePagesAskWhatTheRoleMayDo(RemoteDoor):
    """GET /api/me says what the role in the URL's library reaches, by NEEDS's levels (web/common/me.js hides the rest)."""

    def test_each_role_in_the_librarys_url_and_under_no_library(self):
        self.person("robin", {"library.db": accounts.CONTRIBUTOR, "meadow.db": accounts.VIEWER})
        for login, path, role, can in (
                ("wren", "/library/api/me", "viewer", ["view"]),
                ("robin", "/library/api/me", "contributor", ["view", "contribute"]),
                ("robin", "/meadow/api/me", "viewer", ["view"]),
                ("warden", "/meadow/api/me", "admin", ["view", "contribute", "admin", "share"]),
                ("wren", "/api/me", None, [])):
            with self.subTest(login=login, path=path):
                client, _ = self.signed_in(login)
                said = self.get(client, path).get_json()
                self.assertEqual((role, can, False), (said["role"], said["can"], said["this_pc"]))
                self.assertEqual(path.split("/")[1] + ".db" if role else None, said["library"])

    def test_what_each_capability_names_is_what_the_door_lets_that_role_do(self):
        client, _ = self.signed_in("wren")
        self.assertNotIn(auth.CONTRIBUTE, self.get(client, "/library/api/me").get_json()["can"])
        refused = client.post("/library/api/photos/write", base_url=REMOTE, headers=SIGNED, json={})
        self.assertEqual((403, auth.NOT_YOUR_ROLE), (refused.status_code, refused.get_json()["error"]))
        self.assertEqual(auth.CONTRIBUTE, auth.NEEDS[("/api/photos/write", "POST")])

    def test_a_contributor_cannot_open_a_google_picker_and_google_is_not_asked(self):
        """Pick from Google is the admin's (auth.NEEDS): a contributor's signed press at the private door is refused
        before the route runs, so no Picker session is made with the admin's connection."""
        self.person("robin", {"library.db": accounts.CONTRIBUTOR})
        client, _ = self.signed_in("robin")
        with mock.patch.object(google_picker, "open_session") as opened:
            refused = client.post("/library/api/gather/google/session", base_url=REMOTE, headers=SIGNED,
                                  json={"gathering": 1, "account": 1})
        self.assertEqual((403, auth.NOT_YOUR_ROLE), (refused.status_code, refused.get_json()["error"]))
        opened.assert_not_called()
        self.assertEqual(auth.ADMIN, auth.NEEDS[("/api/gather/google/session", "POST")])

    def test_this_pc_may_do_everything_with_no_sign_in_under_a_library_or_none(self):
        client = self.app(security.LOCAL_DOOR).test_client()
        for path in ("/library/api/me", "/api/me"):
            with self.subTest(path=path):
                reply = client.get(path)
                self.assertEqual(200, reply.status_code, reply.get_data(as_text=True))
                said = reply.get_json()
                self.assertEqual((True, "admin", list(auth.CAPABILITIES)), (said["this_pc"], said["role"], said["can"]))
        self.assertEqual("library.db", client.get("/library/api/me").get_json()["library"])
        self.assertEqual(200, client.get("/library/faces/").status_code, "the Faces page, at this PC's door")

    def test_the_faces_page_opens_for_a_contributor_and_not_a_viewer(self):
        """The Faces page names and excludes faces: its files are a contributor's, as the workbench's are (auth.NEEDS), so a
        viewer is not handed a page every request of which would be refused."""
        self.person("robin", {"library.db": accounts.CONTRIBUTOR})
        contributor, _ = self.signed_in("robin")
        viewer, _ = self.signed_in("wren")
        for path in ("/library/faces/", "/library/faces/main.js", "/library/faces/style.css",
                     "/library/faces/common/theme.css"):
            with self.subTest(path=path):
                self.assertEqual(200, self.get(contributor, path).status_code)
                self.assertEqual(403, self.get(viewer, path).status_code)
        self.assertIn(b"<title>TagPup - Faces</title>", self.get(contributor, "/library/faces/").data)

    def test_the_faces_page_naming_no_library_goes_to_choose_one_for_the_admin_alone(self):
        """/faces/ naming no library is a contributor's rule (auth.LIBRARY_FREE), asked of the libraries the person holds:
        the admin goes to the page that chooses one; a viewer, a contributor and one granted only another library hold
        no library in which it is theirs, so are refused rather than handed a page that would choose for them."""
        self.person("robin", {"library.db": accounts.CONTRIBUTOR})
        self.person("finch", {"meadow.db": accounts.VIEWER})
        for login, status in (("wren", 403), ("robin", 403), ("finch", 403), ("warden", 302)):
            client, _ = self.signed_in(login)
            for path in ("/faces/", "/faces/main.js", "/faces/style.css"):
                with self.subTest(login=login, path=path):
                    reply = self.get(client, path)
                    self.assertEqual(status, reply.status_code, reply.get_data(as_text=True)[:200])
                    if status == 302:
                        self.assertEqual("/", reply.headers["Location"])


class TheFacesPageAtTheRemoteDoor(RemoteDoor):
    """A contributor on the Faces page sees its photos: each face list and a photo's details carry the photo's id, the one
    name a photo is asked for by at the remote door (a path is this PC's browser's alone, #4293)."""

    def setUp(self):
        super().setUp()
        self.harbour = os.path.join(self.home.root, "harbour.jpg")
        Image.new("RGB", (80, 60)).save(self.harbour)
        conn = db.connect(self.library.path)
        try:
            # A second photo, so the first's id is not the answer by chance; face ids no photo has.
            self.harbour_id = photo_rows.add_read(conn, self.harbour, {})
            face_rows.add_face(conn, self.harbour, box=(5, 5, 30, 30), id=41)
            face_rows.add_face(conn, self.harbour, box=(40, 5, 70, 30), id=42, name="Rowan Thackeray", name_source="manual")
            face_rows.add_face(conn, self.harbour, box=(5, 35, 30, 55), id=43, excluded=1, excluded_reason="a poster")
            conn.commit()
        finally:
            conn.close()
        self.assertNotEqual(self.photo_id, self.harbour_id)
        self.person("robin", {"library.db": accounts.CONTRIBUTOR})

    def test_each_face_list_names_its_photo_by_id_and_the_photo_is_served_by_it(self):
        client, _ = self.signed_in("robin")
        rowan = self.get(client, "/library/api/people-with-counts").get_json()
        rowan_id = next(each["person"]["id"] for each in rowan if each["name"] == "Rowan Thackeray")
        lists = {
            "grid": ("/library/api/unmatched-faces/person-matches", {"name": "Unknown Faces"}, 41),
            "person": ("/library/api/person-faces", {"person_id": rowan_id, "limit": -1}, 42),
            "excluded": ("/library/api/faces/excluded", {}, 43),
        }
        for kind, (route, query, face_id) in lists.items():
            with self.subTest(kind=kind):
                reply = self.get(client, route, query_string=query)
                self.assertEqual(200, reply.status_code, reply.get_data(as_text=True))
                face = next(each for each in reply.get_json()["faces"] if each["id"] == face_id)
                self.assertEqual(self.harbour_id, face["photo_id"])
                photo = self.get(client, "/library/api/photo-file",
                                 query_string={"id": face["photo_id"], "size": 512, "stored": 1})
                self.assertEqual((200, "image/jpeg"), (photo.status_code, photo.mimetype))
                by_path = self.get(client, "/library/api/photo-file",
                                   query_string={"path": face["photo_path"], "size": 512, "stored": 1})
                self.assertEqual(403, by_path.status_code, "a path is this PC's browser's alone")

    def test_a_photos_details_carry_its_id_and_its_file_is_served_by_it(self):
        client, _ = self.signed_in("robin")
        details = self.get(client, "/library/api/photo-details", query_string={"path": self.harbour})
        self.assertEqual(200, details.status_code, details.get_data(as_text=True))
        answer = details.get_json()
        self.assertEqual(self.harbour_id, answer["id"])
        self.assertEqual([41, 42, 43], sorted(face["id"] for face in answer["faces"]))
        photo = self.get(client, "/library/api/photo-file", query_string={"id": answer["id"], "size": 1024, "stored": 1})
        self.assertEqual((200, "image/jpeg"), (photo.status_code, photo.mimetype))
        # Kept by nothing: neither the proxy nor its edge hands the stored pixels to the next who asks (#4293).
        self.assertEqual("private, no-store", photo.headers.get("Cache-Control"))
        crop = self.get(client, "/library/api/face-crop", query_string={"id": 41})
        self.assertEqual((200, "private, no-store"), (crop.status_code, crop.headers.get("Cache-Control")))

    def test_at_this_pcs_own_door_a_file_with_no_row_still_opens_by_its_path(self):
        loose = os.path.join(self.home.root, "loose.jpg")
        Image.new("RGB", (20, 20)).save(loose)
        client = self.app(door=security.LOCAL_DOOR).test_client()
        details = client.get("/library/api/photo-details", query_string={"path": loose}).get_json()
        self.assertIsNone(details["id"], "no row, no id: the page asks by its path")
        photo = client.get("/library/api/photo-file", query_string={"path": loose, "size": 1024, "stored": 1})
        self.assertEqual(200, photo.status_code)


class InALibraryWithARoot(RemoteDoor):
    """The library's photos under a root, as the owner's are; a folder beside it the library does not hold."""

    def setUp(self):
        super().setUp()
        self.pictures = os.path.join(self.home.root, "pictures")
        self.beside = os.path.join(self.home.root, "beside")
        for folder in (os.path.join(self.pictures, "harbour"), self.beside):
            os.makedirs(folder)
        self.attic = os.path.join(self.pictures, "attic")
        os.makedirs(self.attic)
        self.inside = os.path.join(self.pictures, "harbour", "boat.jpg")
        self.outside = os.path.join(self.beside, "kite.jpg")
        self.unheld = os.path.join(self.attic, "trunk.jpg")
        for path in (self.inside, self.outside, self.unheld):
            Image.new("RGB", (40, 30)).save(path)
        conn = db.connect(self.library.path)
        try:
            photo_rows.add_read(conn, self.inside, {})
            conn.commit()
        finally:
            conn.close()
        machine = roots_service.Machine(config.machine_roots, config.add_machine_root, config.machine_roots_path)
        made = roots_service.set_root(self.library, "pictures", self.pictures, machine, apply=True)
        self.assertIsNone(made.refused, made.refused)
        self.contributor = self.person("tern", {"library.db": accounts.CONTRIBUTOR})

    def bytes_of(self, *files):
        return [(os.path.getmtime(path), os.path.getsize(path)) for path in files]

    def test_a_contributor_opens_the_librarys_folders_and_no_other_and_a_viewer_none(self):
        """A contributor's Folders tab is the library's roots alone; the folders on disk, and a folder opened from it, are no
        viewer's (auth.NEEDS): a folder's name says what it holds, the hidden tag's photos among them."""
        viewer, _ = self.signed_in()
        client, _ = self.signed_in("tern")
        roots = self.get(client, "/library/api/library/folder-children")
        self.assertEqual(200, roots.status_code, roots.get_data(as_text=True))
        refused = self.get(viewer, "/library/api/library/folder-children")
        self.assertEqual((403, auth.NOT_YOUR_ROLE), (refused.status_code, refused.get_json()["error"]))
        for folder in (self.pictures, os.path.join(self.pictures, "harbour")):
            with self.subTest(folder=folder):
                self.assertEqual(200, self.get(client, "/library/api/library/folder-children",
                                               query_string={"path": folder}).status_code)
                for route in ("/library/api/library/folder-children", "/library/api/folder/scan"):
                    reply = self.get(viewer, route, query_string={"path": folder})
                    self.assertEqual((403, auth.NOT_YOUR_ROLE), (reply.status_code, reply.get_json()["error"]))
        for folder in (self.beside, self.home.data, os.path.join(self.pictures, "..", "beside")):
            with self.subTest(folder=folder):
                reply = self.get(client, "/library/api/library/folder-children", query_string={"path": folder})
                self.assertEqual((403, auth.OUTSIDE_ROOTS), (reply.status_code, reply.get_json()["error"]))

    def test_a_viewer_changes_nothing(self):
        client, _ = self.signed_in()
        write = client.post("/library/api/photos/write", base_url=REMOTE, headers=SIGNED,
                            json={"op": "tags", "group": "t", "changes": {self.inside: {"id": None, "add": ["Harbour"]}}})
        self.assertEqual((403, auth.NOT_YOUR_ROLE), (write.status_code, write.get_json()["error"]))

    def test_a_contributor_tags_the_librarys_photos_and_no_file_it_does_not_hold(self):
        """Under the root or beside it: a file the library holds no row for would be changed with no journal to undo it."""
        client, _ = self.signed_in("tern")
        before = self.bytes_of(self.outside, self.unheld)
        for changes in ({self.outside: {"id": None, "add": ["Kite"]}}, {self.unheld: {"id": None, "add": ["Attic"]}},
                        {self.inside: {"id": None, "add": ["Kite"]}, self.outside: {"id": None, "add": ["Kite"]}}):
            with self.subTest(changes=list(changes)):
                write = client.post("/library/api/photos/write", base_url=REMOTE, headers=SIGNED,
                                    json={"op": "tags", "group": "t", "changes": changes})
                self.assertEqual((403, auth.NOT_HELD), (write.status_code, write.get_json()["error"]))
        for selected in ([self.outside], [self.unheld]):
            with self.subTest(selected=selected):
                bulk = client.post("/library/api/library/bulk-edit", base_url=REMOTE, headers=SIGNED,
                                   json={"op": "tags", "selection": {"paths": selected}, "params": {"add": ["Kite"]}})
                self.assertEqual((403, auth.NOT_HELD), (bulk.status_code, bulk.get_json()["error"]))
        self.assertEqual(before, self.bytes_of(self.outside, self.unheld), "the files are as they were")
        for op in ("delete", "shift", "anything else", ["tags"], {"op": "tags"}, None):
            with self.subTest(op=op):
                reply = client.post("/library/api/library/bulk-edit", base_url=REMOTE, headers=SIGNED,
                                    json={"op": op, "selection": {"ids": [self.photo_id]}, "params": {}})
                self.assertEqual((403, auth.NOT_YOUR_ROLE), (reply.status_code, reply.get_json()["error"]))
        # The admin's alone: a delete, the settings, and TagPup's bin, whose Empty removes for good what could be put back.
        for method, path, body in (("POST", "/library/api/photo/delete", {}), ("GET", "/library/api/settings", None),
                                   ("GET", "/library/api/deleted", None),
                                   ("POST", "/library/api/deleted/empty", {"all": True, "seen": "0" * 32})):
            with self.subTest(path=path):
                reply = client.open(path, method=method, base_url=REMOTE, headers=SIGNED, json=body)
                self.assertEqual(403, reply.status_code, reply.get_data(as_text=True))

    def test_a_contributor_follows_suggest_and_the_index_in_a_folder_the_library_holds(self):
        client, _ = self.signed_in("tern")
        harbour = os.path.join(self.pictures, "harbour")
        for route in ("/library/api/folder/suggest-status", "/library/api/folder/index-status"):
            with self.subTest(route=route):
                reply = self.get(client, route, query_string={"path": harbour})
                self.assertNotEqual(403, reply.status_code, reply.get_data(as_text=True))

    def test_a_viewer_sees_no_folder_the_owner_ignored_and_every_row_of_a_view(self):
        ignored = library_settings.ignore_folder(self.library, self.attic)
        self.assertIsNone(ignored.refused, ignored.refused)
        client, _ = self.signed_in()
        contributor, _ = self.signed_in("tern")
        for route, why in (("/library/api/folder/scan", auth.NOT_HELD), ("/library/api/folder/membership", auth.NOT_HELD),
                           ("/library/api/library/folder-children", auth.OUTSIDE_ROOTS)):
            with self.subTest(route=route):
                reply = self.get(client, route, query_string={"path": self.attic})
                self.assertEqual((403, auth.NOT_YOUR_ROLE), (reply.status_code, reply.get_json()["error"]))
                reply = self.get(contributor, route, query_string={"path": self.attic})
                self.assertEqual((403, why), (reply.status_code, reply.get_json()["error"]))
        rows = self.get(client, "/library/api/library/ids", query_string={"kind": "folder", "folder": self.home.root})
        self.assertEqual(200, rows.status_code, "a view's folder is a source of the library's rows, outside the roots too")

    def test_the_admin_is_not_held_to_the_roots(self):
        client, _ = self.signed_in("warden")
        reply = self.get(client, "/library/api/library/folder-children", query_string={"path": self.beside})
        self.assertEqual(200, reply.status_code, reply.get_data(as_text=True))


class AnyoneAtThePublicName(RemoteDoor):
    def test_is_told_no_version_and_every_answer_is_hardened_the_drains_too(self):
        lifecycle = Lifecycle(version="20261211-120000-abcdef12", runtime=self.runtime)
        app = self.app(lifecycle=lifecycle)
        stranger = app.test_client()
        answers = [self.get(stranger, "/library/api/tags"), self.get(stranger, "/signin"),
                   stranger.get("/signin", base_url="https://elsewhere.example.org")]
        client, signed = self.signed_in(app=app)
        told = self.get(client, "/library/api/tags")
        self.assertEqual(lifecycle.version, told.headers.get(launcher.VERSION_HEADER),
                         "a person signed in is told, so an open page sees an update")
        for answer in answers + [signed, told]:
            answer.close()   # a reply not yet closed is a request in flight, which a drain waits for
        self.assertTrue(lifecycle.drain(seconds=5, lease=60)["drained"])
        self.addCleanup(lifecycle.resume)
        answers.append(self.get(stranger, "/library/api/tags"))
        self.assertEqual([401, 200, 403, 503], [answer.status_code for answer in answers])
        for answer in answers:
            with self.subTest(status=answer.status_code):
                self.assertNotIn(launcher.VERSION_HEADER, answer.headers)
                for header, value in auth.HARDENING:
                    self.assertEqual(value, answer.headers.get(header))

    def test_scanning_the_public_name_does_not_hold_up_an_update(self):
        lifecycle = Lifecycle(version="20261211-120000-abcdef12", runtime=self.runtime)
        app = self.app(lifecycle=lifecycle)
        for path in ("/library/api/tags", "/signin", "/wp-login.php"):
            self.get(app.test_client(), path)
        self.assertTrue(lifecycle.drain(seconds=5, quiet=15, lease=60)["drained"])
        lifecycle.resume()
        client, _ = self.signed_in(app=app)
        self.get(client, "/library/api/tags")
        self.assertFalse(lifecycle.drain(seconds=5, quiet=15, lease=60)["drained"], "a family member is using it")


class OneNameTwoPorts(unittest.TestCase):
    """A proxy that gives this PC one name (tailscale serve) answers the local door at the name and the remote door at
    the name with a port: TAGPUP_REMOTE_HOSTS names the port, and each door refuses the other's."""

    def test_the_remote_door_is_the_name_at_its_port_and_the_local_door_refuses_it(self):
        with mock.patch.dict(os.environ, {"TAGPUP_ALLOWED_HOSTS": "pc.example-tailnet.ts.net",
                                          "TAGPUP_REMOTE_HOSTS": "pc.example-tailnet.ts.net:8443"}):
            self.assertEqual([], security.both_doors())
            remote = security.hosts_of(security.REMOTE_DOOR)
            self.assertIsNone(security.refusal("pc.example-tailnet.ts.net:8443", "https://pc.example-tailnet.ts.net:8443", remote))
            self.assertIsNotNone(security.refusal("pc.example-tailnet.ts.net", None, remote))
            self.assertIsNotNone(security.refusal("pc.example-tailnet.ts.net:9443", None, remote))
            local = security.hosts_of(security.LOCAL_DOOR)
            barred = security.barred_at(security.LOCAL_DOOR)
            self.assertIsNone(security.refusal("pc.example-tailnet.ts.net", "https://pc.example-tailnet.ts.net", local, barred))
            self.assertIsNotNone(security.refusal("pc.example-tailnet.ts.net:8443", None, local, barred))
            self.assertIsNotNone(security.refusal("pc.example-tailnet.ts.net", "https://pc.example-tailnet.ts.net:8443", local,
                                                  barred))

    def test_this_pcs_own_name_at_any_port_is_never_the_remote_doors(self):
        with mock.patch.dict(os.environ, {"TAGPUP_ALLOWED_HOSTS": "", "TAGPUP_REMOTE_HOSTS": "localhost:9443"}):
            self.assertEqual(["localhost:9443"], security.both_doors())


class ThePublicDoor(RemoteDoor):
    """The port a proxy open to the internet forwards to (Tailscale Funnel, a tunnel): family sign in as at the remote
    door, and the admin signs in by a passkey alone, as a contributor at every door, with no admin power (owner,
    2026-12-12 and 2026-12-18)."""

    def public(self):
        return self.app(public=True)

    def test_family_sign_in_and_see_their_library_and_the_session_says_the_public_door(self):
        client, _ = self.signed_in("wren", app=self.public())
        self.assertEqual(200, self.get(client, "/library/api/tags").status_code)
        last = accounts.events(self.accounts, self.viewer)[-1]
        self.assertEqual(("signed in", "by password", accounts.PUBLIC_DOOR), (last[2], last[4], last[5]))

    def test_a_stranger_at_the_internet_door_sees_each_page_whole_and_no_photo(self):
        """The door's pages load every file they name (style, fonts, the pup, the mark) before anyone signs in, and none of
        those is a photo or a library's: the picture there is drawn (web/common/icons/welcome-pup.svg)."""
        client = self.public().test_client()
        for page in ("/signin", "/welcome", "/about"):
            html = self.get(client, page).get_data(as_text=True)
            named = re.findall(r'(?:href|src)="([^"#:]+)"', html)
            self.assertIn("common/icons/welcome-pup.svg", named, page)
            for name in named:
                with self.subTest(page=page, name=name):
                    path = at_the_door(name)
                    self.assertFalse(path.startswith(("/api/", "/library/")), "a door page loads a library's file")
                    self.assertEqual(200, self.get(client, path).status_code)

    def test_the_help_answers_at_every_door_signed_out_and_in_and_each_file_it_names_answers_there(self):
        """A clip that will not play links to /help#video-will-not-play from both pages, at whichever door they were
        opened (docs/plans/video-help.md): this PC's (8090), the private (8091) and the public (8092), the same text
        signed out and in, never kept by the browser (an update while its tab is open), and every link and style on it
        answering at that door. `./` is the door's own page: the library at this PC's door, sign in at a remote door."""
        local = self.app(security.LOCAL_DOOR)
        doors = (("this PC's, signed out", local.test_client(), "http://localhost"),
                 ("the private, signed out", self.app().test_client(), REMOTE),
                 ("the private, signed in", self.signed_in("wren")[0], REMOTE),
                 ("the public, signed out", self.public().test_client(), REMOTE),
                 ("the public, signed in", self.signed_in("wren", app=self.public())[0], REMOTE))
        for door, client, base in doors:
            with self.subTest(door=door):
                reply = client.get("/help", base_url=base)
                self.assertEqual(200, reply.status_code)
                self.assertIn("no-store", reply.headers["Cache-Control"])
                html = reply.get_data(as_text=True)
                self.assertIn('id="video-will-not-play"', html)
                self.assertIn('id="passkey-will-not-save"', html)
                self.assertIn("Preferred service", html)
                self.assertIn("Use graphics acceleration when available", html)
                named = re.findall(r'(?:href|src)="([^"#:]+)"', html)
                self.assertIn("signin/signin.css", named)
                self.assertIn("./", named)
                for name in named:
                    with self.subTest(door=door, name=name):
                        self.assertEqual(200, client.get(at_the_door(name), base_url=base, follow_redirects=True).status_code)
        self.assertEqual(404, local.test_client().get("/about").status_code, "about, privacy and terms stay at the remote doors")

    def test_a_person_with_a_passkey_problem_follows_a_pages_link_to_its_entry(self):
        """Each page that makes or uses a passkey links to /help#<id> in a new tab that keeps the page (a phone link's page
        and its token stay), and the id is one help.html holds; the third-party test site is opened without a referrer
        (docs/plans/passkey-help.md)."""
        help_page = self.get(self.public().test_client(), "/help").get_data(as_text=True)
        self.assertIn('href="https://webauthn.io" target="_blank" rel="noopener noreferrer"', help_page)
        signed, _ = self.signed_in("wren")
        pages = (("/signin", self.public().test_client()), ("/welcome?token=abc", self.public().test_client()),
                 ("/passkeys", signed), ("/add-phone?token=abc", self.public().test_client()))
        for path, client in pages:
            with self.subTest(page=path):
                reply = self.get(client, path)
                self.assertEqual(200, reply.status_code)
                html = reply.get_data(as_text=True)
                links = re.findall(r'<a href="help#([^"]+)" target="_blank" rel="noopener noreferrer">Having trouble with a passkey\?</a>', html)
                self.assertEqual(["passkey-will-not-save"], links)
                self.assertIn('id="%s"' % links[0], help_page)

    def test_the_help_does_not_send_a_viewer_to_a_phone_link_only_the_admin_has(self):
        """The help answers every viewer and contributor at the public door, whose My account has no Add a phone."""
        text = " ".join(self.get(self.public().test_client(), "/help").get_data(as_text=True).split())
        self.assertIn("(the admin's; anyone else adds a passkey on Your passkeys at the address they use)", text)

    def test_a_stranger_reads_what_the_site_is_and_keeps_without_signing_in(self):
        """The homepage and privacy policy a sign-in provider asks a published app for, at the internet's door."""
        client = self.public().test_client()
        for path, words in (("/about", b"by invitation only"), ("/privacy", b"What is kept about you"),
                            ("/terms", b"Terms of use"), ("/help", b"asked to join")):
            with self.subTest(path=path):
                reply = self.get(client, path)
                self.assertEqual(200, reply.status_code)
                self.assertIn(words, reply.data)

    def test_the_admin_signs_in_as_a_contributor_in_every_library_and_is_told_so(self):
        client = self.capped_admin()
        me = self.get(client, "/meadow/api/me").get_json()
        self.assertEqual((False, True, accounts.CONTRIBUTOR), (me["admin"], me["capped"], me["role"]))
        self.assertEqual(["library", "meadow"], self.get(client, "/api/databases").get_json()["databases"])
        self.assertTrue(self.get(client, "/api/account").get_json()["capped"])

    def test_the_admin_here_can_do_nothing_only_the_admin_may(self):
        client = self.capped_admin()
        for path in ("/library/api/accounts", "/library/api/settings", "/library/api/folder/indexed"):
            with self.subTest(path=path):
                self.assertEqual(403, self.get(client, path).status_code)
        self.assertEqual(1, accounts.disable(self.accounts, self.viewer).changed)
        for write in ("invite", "enable"):   # one turned off is not turned on from here
            with self.subTest(write=write):
                reply = client.post("/library/api/accounts/" + write, base_url=REMOTE, headers=SIGNED,
                                    json={"person_id": self.viewer})
                self.assertEqual(403, reply.status_code)
        self.assertTrue(next(p for p in accounts.people(self.accounts) if p["id"] == self.viewer)["disabled"])
        reply = client.post("/library/api/library/bulk-edit", base_url=REMOTE, headers=SIGNED, json={"op": "delete"})
        self.assertEqual(403, reply.status_code)

    def test_the_admins_session_from_the_private_address_is_a_contributors_here_and_the_admins_there(self):
        # A browser sends a name's cookie to every port of it: the tailnet's :8443 and Funnel's :443 alike.
        private, _ = self.signed_in("warden")
        public = self.public().test_client()
        public.set_cookie(auth.COOKIE, private.get_cookie(auth.COOKIE, domain=HOST).value, domain=HOST)
        self.assertEqual(403, self.get(public, "/library/api/accounts").status_code)
        self.assertEqual(accounts.CONTRIBUTOR, self.get(public, "/library/api/me").get_json()["role"])
        self.assertEqual(200, self.get(private, "/library/api/accounts").status_code)
        self.assertFalse(self.get(private, "/api/account").get_json()["capped"])

    def test_the_admins_session_opened_at_the_public_door_stays_capped_at_the_private_address(self):
        """The admin signs in on their phone at the family address; a proxy forwarding either name, or one name for both
        ports, brings that cookie to the private address: it is still a contributor's there, never the admin's."""
        public = self.capped_admin()
        private = self.app().test_client()
        private.set_cookie(auth.COOKIE, public.get_cookie(auth.COOKIE, domain=HOST).value, domain=HOST)
        me = self.get(private, "/library/api/me").get_json()
        self.assertEqual((False, True, accounts.CONTRIBUTOR), (me["admin"], me["capped"], me["role"]))
        self.assertEqual(403, self.get(private, "/library/api/accounts").status_code)
        self.assertTrue(self.get(private, "/api/account").get_json()["capped"])
        # A session opened at the private address is the admin's there.
        own, _ = self.signed_in("warden")
        me = self.get(own, "/library/api/me").get_json()
        self.assertEqual((True, False, accounts.ADMIN), (me["admin"], me["capped"], me["role"]))
        self.assertEqual(200, self.get(own, "/library/api/accounts").status_code)

    def test_the_admin_signed_in_here_adds_no_passkey_which_would_be_the_admins_uncapped_elsewhere(self):
        public = self.capped_admin()
        for path in ("/api/passkeys/options", "/api/passkeys/add"):
            with self.subTest(path=path):
                reply = public.post(path, base_url=REMOTE, headers=SIGNED, json={})
                said = reply.get_json()
                self.assertEqual((400, accounts.ADD_PASSKEY_AT_THE_PRIVATE_ADDRESS), (reply.status_code, said["error"]))
        own = confirmed(self.signed_in("warden")[0])
        reply = own.post("/api/passkeys/options", base_url=REMOTE, headers=SIGNED, json={})
        self.assertEqual(200, reply.status_code, "at the private address the admin, confirmed, begins one")

    def test_the_admins_password_here_is_refused_with_a_sentence_and_never_checked(self):
        """The owner on their phone at the family address types their password: told to use a passkey, no session;
        a wrong password is told the same (it is never checked here), and a relative's password signs them in."""
        public = self.public().test_client()
        for password in (PASSWORD, "a wrong guess"):
            with self.subTest(password=password):
                reply = public.post("/api/signin", base_url=REMOTE, headers=SIGNED,
                                    json={"login": "warden", "password": password})
                self.assertEqual((400, accounts.ADMIN_BY_PASSKEY), (reply.status_code, reply.get_json()["error"]))
                self.assertNotIn("Set-Cookie", reply.headers)
        self.assertEqual(401, self.get(public, "/library/api/me").status_code)
        last = accounts.events(self.accounts, self.admin)[-1]
        self.assertEqual(("failed", "the admin, by password", accounts.PUBLIC_DOOR), (last[2], last[4], last[5]))
        self.signed_in("wren", app=self.public())
        self.signed_in("warden")   # at the private address, as ever

    def test_strangers_typing_the_admins_login_on_the_internet_lock_the_admin_out_of_neither_door(self):
        public = self.public().test_client()
        for n in range(accounts.ACCOUNT_LIMIT.failures + 1):
            public.post("/api/signin", base_url=REMOTE, headers={**SIGNED, "X-Forwarded-For": "203.0.113.%d" % n},
                        json={"login": "warden", "password": "a wrong guess %d" % n})
        self.signed_in("warden")
        self.capped_admin()   # nor their passkey at the public door

    def test_an_admins_invite_link_is_the_private_address_and_a_familys_the_public_one(self):
        # The public name declared (security.private_hosts: never guessed from which name carries a port).
        names = {"TAGPUP_REMOTE_HOSTS": HOST + "," + HOST + ":8443", "TAGPUP_PUBLIC_HOST": HOST}
        with mock.patch.dict(os.environ, names):
            client = self.app(security.LOCAL_DOOR).test_client()
            admin = client.post("/api/accounts/invite", json={"person_id": self.admin}).get_json()
            family = client.post("/api/accounts/invite", json={"person_id": self.viewer}).get_json()
        self.assertTrue(admin["link"].startswith("https://%s:8443/welcome#" % HOST), admin)
        self.assertTrue(family["link"].startswith("https://%s/welcome#" % HOST), family)

    def test_only_a_remote_door_is_made_public(self):
        with self.assertRaises(ValueError):
            web.create_app(startup=self.library, runtime=self.runtime, door=security.LOCAL_DOOR, public=True)


class AServerStart(unittest.TestCase):
    def test_with_a_name_for_both_doors_starts_nothing_and_says_which(self):
        own_home.for_test(self)
        said = []
        with mock.patch.dict(os.environ, {"TAGPUP_ALLOWED_HOSTS": "Pond.example.org",
                                          "TAGPUP_REMOTE_HOSTS": "photos.example.org, pond.example.org",
                                          "TAGPUP_WEB_RELOADED": "1"}), \
                mock.patch.object(tagpup_web.logs, "to_file", return_value="(no log file)"), \
                mock.patch.object(tagpup_web, "tell", side_effect=said.append), \
                mock.patch.object(tagpup_web.web, "bind_all") as bind_all, \
                mock.patch.object(tagpup_web.launcher, "make_way") as make_way, \
                mock.patch.object(tagpup_web.runtimes, "retire_run_logs"), \
                mock.patch.object(tagpup_web.library_actions, "bring_up_to_date_in_background"), \
                mock.patch.object(tagpup_web.runtimes, "background"), \
                mock.patch.object(tagpup_web.web, "create_app"), \
                mock.patch.object(tagpup_web.web, "serve"):
            code = tagpup_web.main(["--tagpup-port", "7"])
        self.assertEqual(2, code)
        bind_all.assert_not_called()
        make_way.assert_not_called()
        self.assertIn("pond.example.org", said[0])


class AServerStartWithARemoteName(unittest.TestCase):
    def test_binds_the_remote_door_and_the_public_door_beside_it(self):
        own_home.for_test(self)
        with mock.patch.dict(os.environ, {"TAGPUP_REMOTE_HOSTS": "photos.example.org", "TAGPUP_WEB_RELOADED": "1"}), \
                mock.patch.object(tagpup_web.logs, "to_file", return_value="(no log file)"), \
                mock.patch.object(tagpup_web, "tell"), \
                mock.patch.object(tagpup_web.web, "bind_all") as bind_all, \
                mock.patch.object(tagpup_web.launcher, "make_way", return_value=None), \
                mock.patch.object(tagpup_web.runtimes, "retire_run_logs"), \
                mock.patch.object(tagpup_web.runtimes, "settle_on_a_thread"), \
                mock.patch.object(tagpup_web.library_actions, "bring_up_to_date_in_background"), \
                mock.patch.object(tagpup_web.runtimes, "background"), \
                mock.patch.object(tagpup_web.tagpup_config, "ffmpeg_problem", return_value=None), \
                mock.patch.object(tagpup_web.web, "create_app") as create_app, \
                mock.patch.object(tagpup_web.web, "serve"):
            tagpup_web.main(["--tagpup-port", "7", "--open", "none"])
        self.assertEqual([tagpup_web.REMOTE_PORT, tagpup_web.PUBLIC_PORT], bind_all.call_args.kwargs["remote"])
        made = {(call.kwargs.get("door"), call.kwargs.get("public", False)) for call in create_app.call_args_list}
        self.assertEqual({(None, False), (security.REMOTE_DOOR, False), (security.REMOTE_DOOR, True)}, made)

    def test_on_a_domain_controller_binds_the_local_and_remote_doors_alone(self):
        """Owner, linux-install Q14: on a domain controller only the tailnet door opens. A machine.json naming only
        TAGPUP_REMOTE_HOSTS passes the host's check; the server started there binds the local and the remote port
        and no public door's, and makes no public app, so a Funnel pointed at the public port finds nothing."""
        own_home.for_test(self)
        with mock.patch.dict(os.environ, {"TAGPUP_REMOTE_HOSTS": "photos.example.org", "TAGPUP_WEB_RELOADED": "1"}), \
                mock.patch.object(tagpup_web.deploy, "domain_controller", return_value=True), \
                mock.patch.object(tagpup_web.logs, "to_file", return_value="(no log file)"), \
                mock.patch.object(tagpup_web, "tell"), \
                mock.patch.object(tagpup_web.web, "bind_all") as bind_all, \
                mock.patch.object(tagpup_web.launcher, "make_way", return_value=None), \
                mock.patch.object(tagpup_web.runtimes, "retire_run_logs"), \
                mock.patch.object(tagpup_web.runtimes, "settle_on_a_thread"), \
                mock.patch.object(tagpup_web.library_actions, "bring_up_to_date_in_background"), \
                mock.patch.object(tagpup_web.runtimes, "background"), \
                mock.patch.object(tagpup_web.tagpup_config, "ffmpeg_problem", return_value=None), \
                mock.patch.object(tagpup_web.web, "create_app") as create_app, \
                mock.patch.object(tagpup_web.web, "serve"):
            tagpup_web.main(["--tagpup-port", "7", "--open", "none"])
        self.assertEqual(([7], {"remote": [tagpup_web.REMOTE_PORT]}), (bind_all.call_args.args[0], bind_all.call_args.kwargs))
        made = {(call.kwargs.get("door"), call.kwargs.get("public", False)) for call in create_app.call_args_list}
        self.assertEqual({(None, False), (security.REMOTE_DOOR, False)}, made)


class WhateverTheRole(RemoteDoor):
    def test_what_is_this_pcs_alone_is_refused_at_the_remote_door(self):
        client, _ = self.signed_in("warden")
        self.assertEqual(200, self.get(client, "/meadow/api/tags").status_code, "the admin sees every library")
        for method, path in (("POST", "/api/server/drain"), ("POST", "/api/accounts/first-admin"),
                             ("POST", "/library/api/name-faces/start"), ("POST", "/library/api/browse-folder"),
                             ("POST", "/library/api/photo/open"), ("POST", "/library/api/photo/open-explorer"),
                             ("GET", "/library/api/autocomplete-folder")):
            with self.subTest(path=path):
                reply = client.open(path, method=method, base_url=REMOTE, headers=SIGNED)
                self.assertEqual(403, reply.status_code)
                self.assertEqual(security.this_pc_only(path.replace("/library", "", 1)), reply.get_json()["error"])

    def test_only_the_admin_makes_a_library_and_each_is_offered_only_the_libraries_it_holds(self):
        """Making a library is the admin's at the private door as at this PC (DECISIONS 2026-12-20): a viewer and a
        contributor are refused by their role, nothing made; the picker offers a person their grants only, the admin every
        library."""
        self.person("tern", {"library.db": accounts.CONTRIBUTOR, "meadow.db": accounts.VIEWER})
        offered = {"wren": ["library"], "tern": ["library", "meadow"], "warden": ["library", "meadow"]}
        for login, libraries in offered.items():
            client, _ = self.signed_in(login)
            with self.subTest(login=login):
                self.assertEqual(libraries, self.get(client, "/api/databases").get_json()["databases"])
                made = client.post("/api/databases/create", base_url=REMOTE, headers=SIGNED, json={"db_name": "harbour"})
                if login == "warden":
                    self.assertEqual((200, "harbour"), (made.status_code, made.get_json()["db_name"]))
                else:
                    self.assertEqual((403, auth.NOT_YOUR_ROLE), (made.status_code, made.get_json()["error"]))
                    self.assertFalse(os.path.exists(self.home.library("harbour.db")))
        self.assertTrue(os.path.exists(self.home.library("harbour.db")))

    def test_today_of_a_library_with_no_photo_of_the_day_is_its_empty_state_not_a_failure(self):
        """The page draws the reply's fallback ("No photo in this library has a date."): a JSON 200 at the remote door."""
        client, _ = self.signed_in("wren")
        reply = client.get("/library/api/today", base_url=REMOTE, headers=SIGNED,
                           query_string={"md": "12-11", "year": "2026", "scope": "day"})
        self.assertEqual((200, "none"), (reply.status_code, reply.get_json()["fallback"]["shown"]))

    def test_every_route_is_classified_for_roles(self):
        """A route added to the app is in auth.NEEDS or refused by door whoever asks; else it fails here."""
        unclassified = sorted(
            (rule.rule, method) for app in (self.app(), self.app(public=True)) for rule in app.url_map.iter_rules()
            for method in rule.methods - {"HEAD", "OPTIONS"}
            if (rule.rule, method) not in auth.NEEDS and not security.refused_by_door(rule.rule))
        self.assertEqual([], unclassified)
        self.assertEqual([], sorted(key for key in auth.BY_OP if key not in auth.NEEDS))

    def test_the_table_names_routes_there_are_and_nothing_this_pcs_alone(self):
        rules = {(rule.rule, method) for app in (self.app(), self.app(public=True)) for rule in app.url_map.iter_rules()
                 for method in rule.methods}
        self.assertEqual([], sorted(key for key in auth.NEEDS if key not in rules))
        # The first admin's making is this PC's alone but for a container's claim by the setup code (security.setup_claim).
        self.assertEqual([], sorted(rule for rule, _method in auth.NEEDS
                                    if security.refused_by_door(rule) and rule != security.FIRST_ADMIN))
        self.assertTrue(auth.LIBRARY_FREE <= {rule for rule, _method in auth.NEEDS})


#: What this PC's own door does that the admin signed in at the private door does too (security.SIGNED_IN_MAY's,
#: DECISIONS 2026-12-20), each a path and every route under it; the roots are asked in the library the URL names.
THE_ADMINS_OF_THIS_PC = ("/activity", "/api/activity", "/api/roots", "/api/databases/create",
                         "/api/accounts/sign-in-providers", "/api/connected/clients")
IN_A_LIBRARY = ("/api/roots",)


def _under(rule, prefixes):
    return any(rule == prefix or rule.startswith(prefix + "/") for prefix in prefixes)


class TheAdminAtThePrivateDoor(RemoteDoor):
    """The owner on the laptop or phone on the tailnet, signed in as the admin at the private address, opens Status from
    the rail and sees what this PC's own door shows; a family member there is refused by role, and the admin capped at
    the public door, or a session opened there, is refused at either remote door."""

    def reached(self, app):
        """`app` with each route under THE_ADMINS_OF_THIS_PC answering "reached" when the door lets the request in, and
        those routes' (rule, method, path) as a request names them."""
        asked = []
        for rule in app.url_map.iter_rules():
            if _under(rule.rule, THE_ADMINS_OF_THIS_PC):
                app.view_functions[rule.endpoint] = lambda **_: "reached"
                path = ("/library" if _under(rule.rule, IN_A_LIBRARY) else "") + re.sub(r"<[^>]+>", "x", rule.rule)
                asked += [(rule.rule, method, path) for method in sorted(rule.methods - {"HEAD", "OPTIONS"})]
        return asked

    def test_reaches_every_route_this_pc_shares_with_it_and_a_viewer_or_contributor_none(self):
        self.person("robin", {"library.db": accounts.CONTRIBUTOR})
        app = self.app()
        asked = self.reached(app)
        self.assertEqual(set(THE_ADMINS_OF_THIS_PC), {prefix for prefix in THE_ADMINS_OF_THIS_PC
                                                      if any(_under(rule, (prefix,)) for rule, _m, _p in asked)})
        self.assertIn(("/api/activity/resources", "GET", "/api/activity/resources"), asked, "RH8's, classified")
        admin = self.signed_in("warden", app=app)[0]
        family = [self.signed_in(login, app=app)[0] for login in ("wren", "robin")]
        for rule, method, path in asked:
            with self.subTest(rule=rule, method=method):
                self.assertIsNone(security.refused_by_door(rule))
                self.assertEqual(auth.ADMIN, auth.need_of(rule, method))
                reply = admin.open(path, method=method, base_url=REMOTE, headers=SIGNED, json={})
                self.assertEqual((200, "reached"), (reply.status_code, reply.get_data(as_text=True)))
                for client in family:
                    reply = client.open(path, method=method, base_url=REMOTE, headers=SIGNED, json={})
                    self.assertEqual((403, auth.NOT_YOUR_ROLE), (reply.status_code, reply.get_json()["error"]))

    def test_the_status_page_and_its_reads_answer_the_admin_as_at_this_pc(self):
        client, _ = self.signed_in("warden")
        page = self.get(client, "/activity/")
        self.assertEqual(200, page.status_code)
        self.assertIn(b"<title>", page.data)
        for path in ("/api/activity/now", "/api/activity/server", "/api/activity/resources"):
            with self.subTest(path=path):
                reply = self.get(client, path)
                self.assertEqual(200, reply.status_code, reply.get_data(as_text=True)[:300])
        self.assertEqual(200, self.get(client, "/library/api/roots").status_code)

    def test_a_status_page_left_open_at_the_private_door_does_not_hold_up_an_update(self):
        """It only watches (lifecycle.WATCHING), as at this PC: its polls leave the update its quiet moment."""
        lifecycle = Lifecycle(version="20261220-120000-abcdef12", runtime=self.runtime)
        app = self.app(lifecycle=lifecycle)
        client, signed = self.signed_in("warden", app=app)
        signed.close()
        for path in ("/activity/", "/api/activity/now", "/api/activity/server"):
            self.get(client, path).close()
        self.assertTrue(lifecycle.drain(seconds=5, quiet=15, lease=60)["drained"], "a watching page held it up")
        lifecycle.resume()

    def test_at_the_public_door_the_status_page_and_roots_are_not_there_and_the_rest_refuse_the_capped_admin(self):
        public = self.capped_admin()
        for path in ("/activity/", "/api/activity/now", "/api/activity/resources", "/library/api/roots"):
            with self.subTest(path=path):
                self.assertEqual(404, self.get(public, path).status_code)
        # A session opened at the public door, sent to the private address: capped there too.
        private = self.app().test_client()
        private.set_cookie(auth.COOKIE, public.get_cookie(auth.COOKIE, domain=HOST).value, domain=HOST)
        for client in (public, private):
            for path in ("/api/databases/create", "/api/accounts/sign-in-providers"):
                with self.subTest(client=client is public, path=path):
                    reply = client.post(path, base_url=REMOTE, headers=SIGNED, json={})
                    self.assertEqual((403, auth.NOT_YOUR_ROLE), (reply.status_code, reply.get_json()["error"]))
        for path in ("/activity/", "/api/activity/now", "/library/api/roots", "/api/connected/clients"):
            with self.subTest(path=path):
                self.assertEqual(403, self.get(private, path).status_code)

    def test_the_google_client_is_set_only_in_the_ten_minutes_after_a_sign_in_and_this_pc_is_not_asked(self):
        """Which Google sign-ins are taken is a way in: a session left open on a shared device must not change it, by
        the Users view's providers or by Settings' Connected accounts, which keep the same client (one writer,
        oauth_clients.save and remove, asks it). Microsoft's client is no way in and is not asked."""
        start = datetime.datetime.now(datetime.timezone.utc)
        at = lambda minutes: mock.patch.object(accounts, "_now", lambda: start + datetime.timedelta(minutes=minutes))
        admin = self.app().test_client()
        with at(0):
            self.assertEqual(200, admin.post("/api/signin", base_url=REMOTE, headers=SIGNED,
                                             json={"login": "warden", "password": PASSWORD}).status_code)
        client = {"client_id": "family.apps.example", "client_secret": "a-pasted-secret"}
        google = dict(client, provider="google")
        writes = (("/api/accounts/sign-in-providers/remove", {"provider": "google"}),
                  ("/api/accounts/sign-in-providers", google),
                  ("/api/connected/clients/remove", {"service": "google"}),
                  ("/api/connected/clients", dict(client, service="google")))
        here = self.app(security.LOCAL_DOOR).test_client()
        self.assertEqual(1, here.post("/api/connected/clients", json=dict(client, service="google"))
                         .get_json()["changed"], "set on this PC first, so a late remove would change something")
        with at(20):
            for path, body in writes:
                with self.subTest(path=path):
                    late = admin.post(path, base_url=REMOTE, headers=SIGNED, json=body)
                    self.assertEqual((409, oauth_clients.SIGN_IN_TO_SET_GOOGLE, True),
                                     (late.status_code, late.get_json()["error"], late.get_json()["confirm"]))
            self.assertEqual({"google": {"client_id": "family.apps.example", "secret_set": True}},
                             self.get(admin, "/api/accounts/sign-in-providers").get_json()["providers"],
                             "nothing was changed; reading them asks no recent sign-in")
            microsoft = admin.post("/api/connected/clients", base_url=REMOTE, headers=SIGNED,
                                   json={"service": "microsoft", "client_id": "0f1e2d3c-4b5a-6978-8a9b-0c1d2e3f4a5b",
                                         "client_secret": "a-pasted-secret"})
            self.assertEqual((200, 1), (microsoft.status_code, microsoft.get_json()["changed"]))
        with at(9):
            for path, body in writes:
                with self.subTest(path=path, at=9):
                    made = admin.post(path, base_url=REMOTE, headers=SIGNED, json=body)
                    self.assertEqual((200, 1), (made.status_code, made.get_json()["changed"]))
        self.assertEqual(1, here.post("/api/connected/clients/remove", json={"service": "google"})
                         .get_json()["changed"])
        self.assertEqual(1, here.post("/api/accounts/sign-in-providers", json=google).get_json()["changed"])


WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")
#: Each page file naming 'this-pc' (web/common/me.js: this PC's own door, its desktop), with the route the remote door
#: refuses whoever asks that its control calls, or None for a control that calls no route.
THIS_PC_CONTROLS = {
    "common/folder-manager.js": "/api/browse-folder",
    "common/new-library.js": "/api/browse-folder",
    "common/roots-dialog.js": "/api/browse-folder",
    "tagpup/gathering-folders.js": "/api/browse-folder",
    "tagpup/photo.js": "/api/photo/open",
    "tagpup/photo-path.js": "/api/photo/open",   # the file name, offered as clickable only where it opens
    "tagpup/index.html": "/api/photo/open-explorer",   # Show in File Explorer; the call is grid.js's
    "common/photo-menu.js": None,   # Copy file path: this PC's path, of no use to another browser
}
#: Each page module calling a route the remote door refuses whoever asks, with the page file its 'this-pc' is in; or,
#: for the first admin, why no 'this-pc' is needed.
REFUSED_CALLS = {
    ("common/folder-manager.js", "/api/browse-folder"): "common/folder-manager.js",
    ("common/new-library.js", "/api/browse-folder"): "common/new-library.js",
    ("common/roots-dialog.js", "/api/browse-folder"): "common/roots-dialog.js",
    ("tagpup/gathering-folders.js", "/api/browse-folder"): "tagpup/gathering-folders.js",
    ("tagpup/photo.js", "/api/photo/open"): "tagpup/photo.js",
    ("tagpup/grid.js", "/api/photo/open-explorer"): "tagpup/index.html",
}
FIRST_ADMIN = {("workbench/users.js", "/api/accounts/first-admin"):
               "asked only when /api/accounts says first_admin, which only the local door says",
               ("signin/signin.js", "/api/accounts/first-admin"):
               "the setup code's claim at the private address, in a container only (security.setup_claim)"}
THIS_PC_NAMED = re.compile(r"""['"]this-pc['"]""")
ROUTE_NAMED = re.compile(r"""['"`](/api/[^'"`?\s$]+)""")


def _page_files(*suffixes):
    for path in sorted(glob.glob(os.path.join(WEB, "**", "*"), recursive=True)):
        if path.endswith(suffixes) and os.path.isfile(path):
            with open(path, encoding="utf-8") as handle:
                yield os.path.relpath(path, WEB).replace(os.sep, "/"), handle.read()


class ThisPcIsTheDesktops(unittest.TestCase):
    """The pages' two capabilities keep one meaning each (web/common/me.js): a control for a route the admin signed in
    at the private door may use names 'admin'; 'this-pc' names only a control that works this PC's desktop, which the
    remote door refuses whoever asks. A 'this-pc' on an admin's control, or a call of the desktop with no 'this-pc'
    before it, fails here."""

    def test_each_this_pc_control_calls_what_the_remote_door_refuses_whoever_asks(self):
        named = {name for name, text in _page_files(".js", ".html") if THIS_PC_NAMED.search(text)}
        self.assertEqual(sorted(set(THIS_PC_CONTROLS) | {"common/me.js"}), sorted(named))
        for name, route in THIS_PC_CONTROLS.items():
            with self.subTest(name=name):
                self.assertTrue(route is None or security.refused_by_door(route), route)

    def test_each_call_the_remote_door_refuses_has_its_this_pc(self):
        calls = {(name, route) for name, text in _page_files(".js") for route in ROUTE_NAMED.findall(text)
                 if security.refused_by_door(route)}
        self.assertEqual(sorted(set(REFUSED_CALLS) | set(FIRST_ADMIN)), sorted(calls))
        files = dict(_page_files(".js", ".html"))
        for (name, route), where in REFUSED_CALLS.items():
            with self.subTest(name=name, route=route):
                self.assertRegex(files[where], THIS_PC_NAMED)


class ABodyTooLarge(RemoteDoor):
    """#4463: the remote door reads a body of at most app.MOST_REMOTE_BODY; a bulk edit of 5,000 photos by paths as long
    as the largest library's longest (733 KB, counted 2026-12-12) is still read. The server takes in at most
    app.MOST_BODY on either door, refused by Waitress before it is spooled."""

    HUGE = json.dumps({"seen": [1] * (web.MOST_REMOTE_BODY // 2)})

    def post(self, client, path, body, **kwargs):
        return client.post(path, headers=SIGNED, data=body, content_type="application/json", **kwargs)

    def test_a_body_over_the_limit_is_413_and_the_largest_real_one_is_read(self):
        self.person("tern", {"library.db": accounts.CONTRIBUTOR})
        client, _ = self.signed_in("tern")
        self.assertEqual(413, self.post(client, "/library/api/usage", self.HUGE, base_url=REMOTE).status_code)
        longest = os.path.join(self.home.root, "Holiday " * 22, "x" * 30)
        bulk = json.dumps({"op": "tags", "selection": {"paths": ["%s%04d.jpg" % (longest, n) for n in range(5000)]},
                           "params": {"add": ["Lake"]}})
        self.assertGreater(len(bulk), 733_000)
        reply = self.post(client, "/library/api/library/bulk-edit", bulk, base_url=REMOTE)
        self.assertNotIn(reply.status_code, (413, 500), reply.get_data(as_text=True))

    def test_the_server_takes_in_no_body_over_its_limit_on_either_door(self):
        with mock.patch.object(web.waitress, "create_server") as created:
            web.server({8090: self.app(door=security.LOCAL_DOOR)}, sockets=[])
        self.assertEqual(64 * 1024 * 1024, created.call_args.kwargs["max_request_body_size"])
        self.assertGreater(web.MOST_BODY, web.MOST_REMOTE_BODY)

    def test_this_pcs_own_door_reads_past_the_remote_doors_limit(self):
        local = self.app(door=security.LOCAL_DOOR).test_client()
        self.assertNotEqual(413, self.post(local, "/library/api/usage", self.HUGE).status_code)

if __name__ == "__main__":
    unittest.main()
