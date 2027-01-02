"""Connecting a family's Google Photos and OneDrive accounts (Integration, I38; docs/plans/event-gathering.md, G1).

What the owner lives through: the owner sets the Google and Microsoft clients on this PC, then adds their own two
Google accounts and a relative's OneDrive, each by picking the account at the service and allowing it to read; a
relative who has no TagPup account is named by typing. Signing one in again with another account is refused and keeps
what was there; a token revoked at the service turns the connection to "needs sign in" when a source next asks for one;
removing one revokes it at Google and drops the token (Microsoft offers no revocation, which is said). A callback
replayed with a used state stores nothing. The public door answers none of it, and the clients are this PC's alone.
No reply ever carries a token, a code or a secret.

Google and Microsoft are faked in-process at the one HTTPS function (tagpup.services.https_json.ask):
their token endpoints check the code, the client, its secret, the redirect address and the PKCE verifier; their
"who is this" endpoints answer for the token. No network. Tokens are sealed by the real key file, the home's own. Each test in a home of
its own, through Flask's test client. Fictional names and example.org only.
"""
import base64
import hashlib
import logging
import os
import re
import secrets
import sys
import unittest
import urllib.parse
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import own_home  # noqa: E402

from tagpup.runtime import Runtime  # noqa: E402
from tagpup.services import accounts, connected_accounts, https_json  # noqa: E402
from tagpup.services import libraries as library_actions  # noqa: E402
from tagpup.store import gather  # noqa: E402
from tagpup.web import app as web  # noqa: E402
from tagpup.web import connected_routes, security  # noqa: E402
from test_signing_in_with_a_passkey import admin_by_passkey  # noqa: E402

NAME = "photos.example.org:8443"
REMOTE = "https://" + NAME
PUBLIC_NAME = "pond.example.org"
PUBLIC = "https://" + PUBLIC_NAME
LOCAL = "http://localhost:8090"
SIGNED = {"X-TagPup": "1"}
PASSWORD = "a long meadow walk"
CLIENTS = {"google": ("1234-example.apps.example.org", "GOCSPX-not-a-real-secret-0123456789"),
           "microsoft": ("5b9f0c1e-0000-4000-8000-00000000abcd", "ms~not-a-real-secret-9876543210")}
ENDPOINTS = connected_accounts.ENDPOINTS


def _b64url(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


class FakeServices:
    """Google's and Microsoft's token, who-is-this and revocation endpoints, answered in-process."""

    def __init__(self):
        self.granted = {}     # code -> what it was granted for
        self.tokens = {}      # access token -> (service, account id, address)
        self.refreshes = {}   # refresh token -> (service, account id, address)
        self.revoked = []     # tokens revoked at Google
        self.issued = []      # every token and code handed out: none may appear in a reply
        self.scope_left_out = False
        self.revocation_refused = False

    def grant(self, asked, service, account_id, address):
        """The code the service hands back for the authorization request `asked`, the person having picked the account
        `account_id` (shown as `address`) and allowed reading."""
        code = "code-" + secrets.token_urlsafe(12)
        self.issued.append(code)
        self.granted[code] = {"service": service, "redirect_uri": asked["redirect_uri"],
                              "challenge": asked["code_challenge"], "client_id": asked["client_id"],
                              "account": (account_id, address), "scope": asked["scope"]}
        return code

    def _tokens(self, service, account, refresh=True, scope=""):
        access = "at-" + secrets.token_urlsafe(16)
        answer = {"access_token": access, "expires_in": 3599, "token_type": "Bearer", "scope": scope}
        self.tokens[access] = (service, *account)
        self.issued.append(access)
        if refresh:
            answer["refresh_token"] = "rt-" + secrets.token_urlsafe(16)
            self.refreshes[answer["refresh_token"]] = (service, *account)
            self.issued.append(answer["refresh_token"])
        return answer

    def ask(self, url, form=None, bearer=None, timeout=None):
        service = next(name for name, places in ENDPOINTS.items() if url in places.values())
        places = ENDPOINTS[service]
        client_id, secret = CLIENTS[service]
        if url == places["token"] and form["grant_type"] == "authorization_code":
            grant = self.granted.pop(form.get("code"), None)
            verifier = form.get("code_verifier") or ""
            if (grant is None or grant["service"] != service or form.get("client_id") != client_id
                    or form.get("client_secret") != secret or form.get("redirect_uri") != grant["redirect_uri"]
                    or _b64url(hashlib.sha256(verifier.encode("ascii")).digest()) != grant["challenge"]):
                return 400, {"error": "invalid_grant"}
            scope = grant["scope"]
            if self.scope_left_out:
                scope = " ".join(part for part in scope.split() if part != connected_accounts.PICKER_SCOPE)
            return 200, self._tokens(service, grant["account"], scope=scope)
        if url == places["token"] and form["grant_type"] == "refresh_token":
            held = self.refreshes.get(form.get("refresh_token"))
            if held is None or form.get("client_secret") != secret:
                return 400, {"error": "invalid_grant", "error_description": "Token has been expired or revoked."}
            return 200, self._tokens(service, held[1:], refresh=service == "microsoft")
        if url == places["me"]:
            held = self.tokens.get(bearer)
            if held is None:
                return 401, {}
            if service == "google":
                return 200, {"sub": held[1], "email": held[2], "email_verified": True}
            return 200, {"id": held[1], "userPrincipalName": held[2], "displayName": "Someone"}
        if url == places["revoke"]:
            token = form.get("token")
            self.revoked.append(token)
            if self.revocation_refused:
                return 400, {"error": "invalid_request"}
            held = self.refreshes.pop(token, None) or self.tokens.pop(token, None)
            return (200, {}) if held else (400, {"error": "invalid_token"})
        raise AssertionError("an address the service does not have: " + url)

    def revoke_everything_of(self, account_id):
        """The person revokes TagPup's access at the service's own page."""
        for kept in (self.tokens, self.refreshes):
            for token in [token for token, held in kept.items() if held[1] == account_id]:
                del kept[token]


class Connecting(unittest.TestCase):
    def setUp(self):
        self.home = own_home.for_test(self)
        self.enterContext(mock.patch.dict(os.environ, {"TAGPUP_REMOTE_HOSTS": NAME + "," + PUBLIC_NAME,
                                                       "TAGPUP_PUBLIC_HOST": PUBLIC_NAME}))
        self.enterContext(accounts.cheap_hashing_for_tests())
        accounts.forget_limits()
        self.addCleanup(accounts.forget_limits)
        connected_accounts.forget()
        self.addCleanup(connected_accounts.forget)
        self.services = FakeServices()
        self.enterContext(mock.patch.object(https_json, "ask", self.services.ask))
        self.accounts = accounts.file_in(self.home.data)
        self.admin = accounts.make_first_admin(self.accounts, "warden", "Ada Warden", PASSWORD,
                                               email="ada.warden@example.org").details["person_id"]
        self.relative = accounts.add_person(self.accounts, "tamsin", "Tamsin Holloway",
                                            grants={"library.db": "viewer"}).details["person_id"]
        library_actions.create(self.home.library("library.db"))
        self.runtime = Runtime()
        self.replies = []
        self.local = self.client()
        for service, (client_id, secret) in CLIENTS.items():
            self.check(self.local.post("/api/connected/clients", base_url=LOCAL, json={
                "service": service, "client_id": client_id, "client_secret": " %s \n" % secret}))

    def client(self, door=security.LOCAL_DOOR, public=False):
        made = web.create_app(runtime=self.runtime, door=door, public=public)
        made.testing = True
        browser = made.test_client()
        replies = self.replies
        original = browser.open

        def kept(*args, **kwargs):
            reply = original(*args, **kwargs)
            replies.append(reply)
            return reply
        browser.open = kept
        return browser

    def check(self, reply, status=200):
        self.assertEqual(status, reply.status_code, reply.get_data(as_text=True))
        return reply.get_json()

    def signed_in_remote(self, public=False):
        """The admin signed in at the private door, or at the public one by a passkey (the one way the admin is
        there), added at the private door under the public door's name (each door admits every configured name)."""
        browser = self.client(security.REMOTE_DOOR)
        base = PUBLIC if public else REMOTE
        self.check(browser.post("/api/signin", base_url=base, headers=SIGNED,
                                json={"login": "warden", "password": PASSWORD}))
        return admin_by_passkey(browser, self.client(security.REMOTE_DOOR, public=True), base) if public else browser

    def start(self, browser, base=LOCAL, **body):
        """The page's Add account: where the browser is sent, and the authorization request's query."""
        url = self.check(browser.post("/api/connected/start", base_url=base, headers=SIGNED,
                                      json={"next": "/library/workbench/#connected", **body}))["url"]
        return url, {key: values[0] for key, values in urllib.parse.parse_qs(urllib.parse.urlsplit(url).query).items()}

    def back(self, browser, service, asked, code, base=LOCAL):
        """The service sends the browser back: where it is sent on, and the `connected` code it carries."""
        reply = browser.get("/api/connected/%s/callback" % service, base_url=base,
                            query_string={"state": asked["state"], "code": code})
        self.assertEqual(302, reply.status_code, reply.get_data(as_text=True))
        location = urllib.parse.urlsplit(reply.headers["Location"])
        return location.path, urllib.parse.parse_qs(location.query)["connected"][0]

    def connect(self, browser, service, account_id, address, base=LOCAL, **body):
        _url, asked = self.start(browser, base=base, service=service, **body)
        return self.back(browser, service, asked, self.services.grant(asked, service, account_id, address), base)

    def listed(self, browser=None, base=LOCAL):
        return self.check((browser or self.local).get("/api/connected", base_url=base))["accounts"]

    def sealed_token(self, account_id):
        return gather.read(gather.file_in(self.home.data),
                           lambda cursor: cursor.execute("SELECT token FROM connected_accounts WHERE id = ?",
                                                         (account_id,)).fetchone()[0])

    def tearDown(self):
        secrets_known = [secret for _client_id, secret in CLIENTS.values()] + self.services.issued
        for reply in self.replies:
            seen = reply.get_data(as_text=True) + str(reply.headers)
            for secret in secrets_known:
                self.assertNotIn(secret, seen, "a reply carries a token, a code or a secret")


class TheOwnerConnectsAccounts(Connecting):
    def test_a_wrong_microsoft_client_id_is_refused_then_the_right_one_saves(self):
        value, guid = "ms~" + "x" * 37, "0f1e2d3c-4b5a-4978-8a9b-0c1d2e3f4a5b"
        refused = self.check(self.local.post("/api/connected/clients", base_url=LOCAL, json={
            "service": "microsoft", "client_id": value, "client_secret": CLIENTS["microsoft"][1]}), 400)
        self.assertIn("GUID", refused["error"])
        self.assertIn("secret", refused["error"])
        kept = self.check(self.local.get("/api/connected/clients", base_url=LOCAL))
        self.assertEqual(CLIENTS["microsoft"][0], kept["clients"]["microsoft"]["client_id"], "the old one is kept")
        saved = self.check(self.local.post("/api/connected/clients", base_url=LOCAL, json={
            "service": "microsoft", "client_id": " %s\n" % guid.upper(), "client_secret": ""}))
        self.assertEqual(1, saved["changed"])
        self.assertEqual(guid.upper(), saved["clients"]["microsoft"]["client_id"])

    def test_two_google_accounts_of_one_admin_are_two_connections(self):
        url, asked = self.start(self.local, service="google")
        self.assertTrue(url.startswith(ENDPOINTS["google"]["authorize"] + "?"))
        self.assertEqual(("offline", "S256", LOCAL + "/api/connected/google/callback"),
                         (asked["access_type"], asked["code_challenge_method"], asked["redirect_uri"]))
        self.assertIn(connected_accounts.PICKER_SCOPE, asked["scope"].split())
        code = self.services.grant(asked, "google", "g-1001", "ada.warden@example.org")
        self.assertEqual(("/library/workbench/", "connected"), self.back(self.local, "google", asked, code))
        self.assertEqual(("/library/workbench/", "connected"),
                         self.connect(self.local, "google", "g-2002", "ada.at.home@example.org"))
        rows = self.listed()
        self.assertEqual([("google", "g-1001", "ada.warden@example.org", self.admin, None, "connected"),
                          ("google", "g-2002", "ada.at.home@example.org", self.admin, None, "connected")],
                         [(r["service"], r["service_account_id"], r["account_name"], r["for_person_id"], r["for_name"],
                           r["status"]) for r in rows])
        self.assertEqual({self.admin}, {r["owner_person_id"] for r in rows})
        self.assertNotIn("token", rows[0])
        said = self.check(self.local.get("/api/connected", base_url=LOCAL,
                                         query_string={"said": "connected", "service": "google"}))["said"]
        self.assertEqual("The Google account is connected.", said)
        # The same account added again is that connection signed in again, not a second row.
        self.assertEqual("already-connected", self.connect(self.local, "google", "g-1001", "ada.warden@example.org")[1])
        self.assertEqual(2, len(self.listed()))
        # A source is given a token of each.
        for row in rows:
            self.assertIn(connected_accounts.access_token(self.home.data, row["id"]), self.services.tokens)

    def test_a_relatives_accounts_are_connected_by_the_admin_signed_in_at_the_private_door(self):
        browser = self.signed_in_remote()
        self.assertEqual("connected", self.connect(browser, "microsoft", "ms-77", "tamsin@example.org", base=REMOTE,
                                                   for_name="Tamsin Holloway")[1])
        self.assertEqual("connected", self.connect(browser, "google", "g-88", "grandpa.holloway@example.org",
                                                   base=REMOTE, for_name="  Grandpa Holloway ")[1])
        rows = self.listed(browser, REMOTE)
        self.assertEqual([("google", None, "Grandpa Holloway"), ("microsoft", None, "Tamsin Holloway")],
                         [(r["service"], r["for_person_id"], r["for_name"]) for r in rows])
        self.assertEqual({self.admin}, {r["owner_person_id"] for r in rows})
        # The redirect address was this door's own.
        _url, asked = self.start(browser, base=REMOTE, service="microsoft")
        self.assertEqual(REMOTE + "/api/connected/microsoft/callback", asked["redirect_uri"])
        self.assertEqual("Files.Read offline_access User.Read", asked["scope"])
        self.assertTrue(_url.startswith("https://login.microsoftonline.com/consumers/"), "personal accounts only")
        # A typed name must be a name.
        reply = browser.post("/api/connected/start", base_url=REMOTE, headers=SIGNED,
                             json={"service": "google", "for_name": " "})
        self.assertEqual((400, connected_accounts.NOT_A_NAME), (reply.status_code, reply.get_json()["error"]))

    def test_a_connection_is_never_made_for_a_person_by_id(self):
        """No page sends for_person_id; one sent anyway is not a way to write a connection for someone."""
        self.connect(self.local, "google", "g-1001", "ada.warden@example.org", for_person_id=self.relative)
        self.assertEqual([self.admin], [r["for_person_id"] for r in self.listed()])

    def test_signing_in_again_with_another_account_is_refused_and_keeps_the_connection(self):
        self.connect(self.local, "google", "g-1001", "ada.warden@example.org")
        row = self.listed()[0]
        kept = self.sealed_token(row["id"])
        _url, asked = self.start_again(row["id"])
        self.assertEqual("ada.warden@example.org", asked["login_hint"])
        code = self.services.grant(asked, "google", "g-9999", "someone.else@example.org")
        self.assertEqual("different-account", self.back(self.local, "google", asked, code)[1])
        self.assertEqual(kept, self.sealed_token(row["id"]))
        self.assertEqual([row], self.listed())
        said = connected_accounts.said("different-account", "google")
        self.assertTrue(said.startswith("That was a different Google account."), said)
        # The same account back is signed in again.
        _url, asked = self.start_again(row["id"])
        code = self.services.grant(asked, "google", "g-1001", "ada.warden@example.org")
        self.assertEqual("signed-in-again", self.back(self.local, "google", asked, code)[1])
        self.assertNotEqual(kept, self.sealed_token(row["id"]))

    def start_again(self, account_id):
        url = self.check(self.local.post("/api/connected/sign-in-again", base_url=LOCAL, headers=SIGNED,
                                         json={"id": account_id, "next": "/"}))["url"]
        return url, {key: values[0] for key, values in urllib.parse.parse_qs(urllib.parse.urlsplit(url).query).items()}

    def test_a_token_revoked_at_the_service_needs_signing_in_again(self):
        self.connect(self.local, "google", "g-1001", "ada.warden@example.org")
        account_id = self.listed()[0]["id"]
        self.services.revoke_everything_of("g-1001")
        with mock.patch.object(connected_accounts.time, "time", return_value=4102444800.0):   # past its expiry
            with self.assertRaises(connected_accounts.NotUsable) as told:
                connected_accounts.access_token(self.home.data, account_id)
        self.assertEqual("The Google account ada.warden@example.org needs to be signed in again.", str(told.exception))
        self.assertEqual("needs_sign_in", self.listed()[0]["status"])
        with self.assertRaises(connected_accounts.NotUsable):   # asked again: said again, the service not asked
            connected_accounts.access_token(self.home.data, account_id)
        _url, asked = self.start_again(account_id)
        code = self.services.grant(asked, "google", "g-1001", "ada.warden@example.org")
        self.assertEqual("signed-in-again", self.back(self.local, "google", asked, code)[1])
        self.assertEqual("connected", self.listed()[0]["status"])

    def test_a_connection_refused_or_gone_is_set_right_in_your_accounts(self):
        """Settings lists no account since C2: a sentence sending the owner to set a connection right names Your accounts,
        the gear on a gathering's Select step, and never the Connected accounts that holds only the clients. The two
        sentences are the one spelling every reader says (gatherings, gather_fetch, sources/onedrive), each pinned there."""
        for sentence in (connected_accounts.NOT_CONNECTED, connected_accounts.REFUSED_SIGN_IN % "Google"):
            self.assertIn("in Your accounts, the gear on a gathering's Select step", sentence)
            self.assertNotIn("Connected accounts", sentence)

    def test_a_token_near_its_expiry_is_refreshed_and_the_refreshed_one_kept(self):
        self.connect(self.local, "microsoft", "ms-77", "tamsin@example.org", for_name="Tamsin Holloway")
        account_id = self.listed()[0]["id"]
        first = connected_accounts.access_token(self.home.data, account_id)
        self.assertIsNotNone(self.listed()[0]["last_used_at"])
        with mock.patch.object(connected_accounts.time, "time", return_value=4102444800.0):
            refreshed = connected_accounts.access_token(self.home.data, account_id)
        self.assertNotEqual(first, refreshed)
        self.assertEqual(refreshed, connected_accounts.access_token(self.home.data, account_id), "the refreshed one kept")

    def test_removing_revokes_at_google_and_drops_the_token(self):
        self.connect(self.local, "google", "g-1001", "ada.warden@example.org")
        self.connect(self.local, "microsoft", "ms-77", "tamsin@example.org", for_name="Tamsin Holloway")
        google, microsoft = self.listed()
        answer = self.check(self.local.post("/api/connected/remove", base_url=LOCAL, headers=SIGNED,
                                            json={"id": google["id"]}))
        self.assertEqual((1, True, None), (answer["changed"], answer["revoked"], answer["said"]))
        self.assertEqual(1, len(self.services.revoked))
        self.assertTrue(self.services.revoked[0].startswith("rt-"), "the refresh token, which ends the grant")
        self.assertIsNone(self.sealed_token(google["id"]))
        self.assertEqual([microsoft["id"]], [row["id"] for row in self.listed()])
        with self.assertRaises(connected_accounts.NotFound):
            connected_accounts.access_token(self.home.data, google["id"])
        # Microsoft offers no revocation: removed here, and said.
        answer = self.check(self.local.post("/api/connected/remove", base_url=LOCAL, headers=SIGNED,
                                            json={"id": microsoft["id"]}))
        self.assertEqual((1, False), (answer["changed"], answer["revoked"]))
        self.assertTrue(answer["said"].startswith("Removed. Microsoft offers no way"), answer["said"])
        self.assertEqual(1, len(self.services.revoked))
        self.assertEqual([], self.listed())
        # A second press changes nothing.
        self.assertEqual(0, self.check(self.local.post("/api/connected/remove", base_url=LOCAL, headers=SIGNED,
                                                       json={"id": microsoft["id"]}))["changed"])
        # The same account connected again is a new connection.
        self.assertEqual("connected", self.connect(self.local, "google", "g-1001", "ada.warden@example.org")[1])

    def test_a_revocation_google_refused_says_where_to_end_it(self):
        self.connect(self.local, "google", "g-1001", "ada.warden@example.org")
        self.services.revocation_refused = True
        answer = self.check(self.local.post("/api/connected/remove", base_url=LOCAL, headers=SIGNED,
                                            json={"id": self.listed()[0]["id"]}))
        self.assertEqual((1, False, connected_accounts.NOT_CONFIRMED % "Google"),
                         (answer["changed"], answer["revoked"], answer["said"]))
        self.assertIn("remove TagPup from the account's app permissions", answer["said"])

    def test_google_not_answering_the_revocation_removes_nothing(self):
        self.connect(self.local, "google", "g-1001", "ada.warden@example.org")
        account_id = self.listed()[0]["id"]

        def away(url, form=None, bearer=None, timeout=None):
            raise connected_accounts.Unavailable("oauth2.googleapis.com did not answer (TimeoutError)")
        with mock.patch.object(https_json, "ask", away):
            reply = self.local.post("/api/connected/remove", base_url=LOCAL, headers=SIGNED, json={"id": account_id})
        self.assertEqual((400, connected_accounts.AWAY % "Google"), (reply.status_code, reply.get_json()["error"]))
        self.assertEqual("connected", self.listed()[0]["status"])

    def test_a_state_used_once_and_a_callback_replayed_stores_nothing(self):
        _url, asked = self.start(self.local, service="google")
        code = self.services.grant(asked, "google", "g-1001", "ada.warden@example.org")
        self.assertEqual("connected", self.back(self.local, "google", asked, code)[1])
        again = self.services.grant(asked, "google", "g-3003", "another@example.org")
        self.assertEqual("expired", self.back(self.local, "google", asked, again)[1])
        self.assertEqual(["g-1001"], [row["service_account_id"] for row in self.listed()])
        # With no ceremony to name its page, the browser goes to Sign-in and doors, which says it; not to "/".
        location = urllib.parse.urlsplit(self.local.get("/api/connected/google/callback", base_url=LOCAL, query_string={
            "state": asked["state"], "code": again}).headers["Location"])
        self.assertEqual(("/workbench/", "admin/people/signin", ["expired"]),
                         (location.path, location.fragment, urllib.parse.parse_qs(location.query)["connected"]))
        # One past its time goes back to the page that began it.
        _url, asked = self.start(self.local, service="google")
        code = self.services.grant(asked, "google", "g-5005", "fifth@example.org")
        later = connected_accounts.time.monotonic() + connected_accounts.CEREMONY_SECONDS + 1
        with mock.patch.object(connected_accounts.time, "monotonic", return_value=later):
            self.assertEqual(("/library/workbench/", "expired"), self.back(self.local, "google", asked, code))
        # One begun for Google is not finished at Microsoft's callback, and is used up by trying.
        _url, asked = self.start(self.local, service="google")
        code = self.services.grant(asked, "google", "g-4004", "fourth@example.org")
        self.assertEqual("failed", self.back(self.local, "microsoft", asked, code)[1])
        self.assertEqual("expired", self.back(self.local, "google", asked, code)[1])
        # Cancelled at the service: nothing stored.
        _url, asked = self.start(self.local, service="google")
        reply = self.local.get("/api/connected/google/callback", base_url=LOCAL,
                               query_string={"state": asked["state"], "error": "access_denied"})
        self.assertIn("connected=cancelled", reply.headers["Location"])
        self.assertEqual(1, len(self.listed()))

    def test_a_connection_begun_before_the_update_comes_back_to_the_old_address(self):
        """I68: Settings was `#settings` when the owner pressed Add account; the page the service returns to is the one
        that began it, whatever its address was then (the workbench's table sends it on to Admin's tab)."""
        _url, asked = self.start(self.local, service="google", next="/library/workbench/#settings")
        code = self.services.grant(asked, "google", "g-7007", "old.address@example.org")
        reply = self.local.get("/api/connected/google/callback", base_url=LOCAL,
                               query_string={"state": asked["state"], "code": code})
        location = urllib.parse.urlsplit(reply.headers["Location"])
        self.assertEqual(("/library/workbench/", "settings"), (location.path, location.fragment))

    def test_a_hostile_next_comes_back_as_a_path_of_this_site(self):
        for hostile in ("//elsewhere.example.org/", "https://elsewhere.example.org/", "/\\elsewhere.example.org"):
            with self.subTest(next=hostile):
                url = self.check(self.local.post("/api/connected/start", base_url=LOCAL, headers=SIGNED,
                                                 json={"service": "google", "next": hostile}))["url"]
                asked = {key: values[0] for key, values in urllib.parse.parse_qs(urllib.parse.urlsplit(url).query).items()}
                code = self.services.grant(asked, "google", "g-1001", "ada.warden@example.org")
                reply = self.local.get("/api/connected/google/callback", base_url=LOCAL,
                                       query_string={"state": asked["state"], "code": code})
                self.assertTrue(reply.headers["Location"].startswith("/?connected="), reply.headers["Location"])

    def test_a_callback_finished_by_another_admins_session_stores_nothing(self):
        other = accounts.add_person(self.accounts, "rook", "Rook Pemberly", is_admin=True).details["person_id"]
        token = accounts.invite(self.accounts, other).details["token"]
        accounts.accept_invite(self.accounts, token, PASSWORD, "test")
        warden = self.signed_in_remote()
        rook = self.client(security.REMOTE_DOOR)
        self.check(rook.post("/api/signin", base_url=REMOTE, headers=SIGNED, json={"login": "rook", "password": PASSWORD}))
        _url, asked = self.start(warden, base=REMOTE, service="google")
        code = self.services.grant(asked, "google", "g-1001", "ada.warden@example.org")
        self.assertEqual("failed", self.back(rook, "google", asked, code, base=REMOTE)[1])
        self.assertEqual([], self.listed())

    def test_this_pcs_door_reached_by_another_name_begins_nothing(self):
        self.enterContext(mock.patch.dict(os.environ, {"TAGPUP_ALLOWED_HOSTS": "pc.example-tailnet.ts.net"}))
        # The list says so before anything is pressed, and the sentence the start would answer.
        listed = self.check(self.local.get("/api/connected", base_url="http://pc.example-tailnet.ts.net:8090"))
        self.assertEqual((False, connected_routes.NO_ADDRESS), (listed["can_return"], listed["no_address"]))
        self.assertTrue(self.check(self.local.get("/api/connected", base_url=LOCAL))["can_return"])
        for route, body in (("/api/connected/start", {"service": "google"}), ("/api/connected/sign-in-again", {"id": 1})):
            reply = self.local.post(route, base_url="http://pc.example-tailnet.ts.net:8090", headers=SIGNED, json=body)
            self.assertEqual((400, connected_routes.NO_ADDRESS), (reply.status_code, reply.get_json()["error"]), route)

    def test_the_settings_page_offers_the_services_the_routes_connect(self):
        """The pages' services (web/common/connected-back.js SERVICES) are the routes' own, in their order."""
        with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web", "common",
                               "connected-back.js"), encoding="utf-8") as page:
            text = page.read()
        block = text[text.index("export const SERVICES"):text.index("]);", text.index("export const SERVICES"))]
        self.assertEqual(list(connected_accounts.SERVICES), re.findall(r"\{ id: '(\w+)'", block))

    def test_the_request_log_holds_no_state_or_code(self):
        records = []
        handler = logging.Handler(logging.DEBUG)
        handler.emit = records.append
        root = logging.getLogger()
        root.addHandler(handler)
        self.addCleanup(root.removeHandler, handler)
        self.enterContext(mock.patch.object(web, "SLOW_REQUEST_SECONDS", 0))   # every request logged as slow
        _url, asked = self.start(self.local, service="google")
        code = self.services.grant(asked, "google", "g-1001", "ada.warden@example.org")
        self.assertEqual("connected", self.back(self.local, "google", asked, code)[1])
        logged = [record.getMessage() for record in records]
        self.assertTrue([line for line in logged if "/api/connected/google/callback" in line], "the callback was logged")
        self.assertEqual([], [line for line in logged if asked["state"] in line or code in line])

    def test_google_photos_left_unticked_is_refused(self):
        self.services.scope_left_out = True
        self.assertEqual("no-photos", self.connect(self.local, "google", "g-1001", "ada.warden@example.org")[1])
        self.assertEqual([], self.listed())


class TheDoors(Connecting):
    ROUTES = (("GET", "/api/connected"), ("POST", "/api/connected/start"), ("POST", "/api/connected/sign-in-again"),
              ("POST", "/api/connected/remove"), ("GET", "/api/connected/google/callback"),
              ("GET", "/api/connected/clients"), ("POST", "/api/connected/clients"),
              ("POST", "/api/connected/clients/remove"))

    def test_the_public_door_answers_no_route_even_to_the_admin(self):
        self.connect(self.local, "google", "g-1001", "ada.warden@example.org")
        signed = self.signed_in_remote(public=True)
        stranger = self.client(security.REMOTE_DOOR, public=True)
        for browser in (signed, stranger):
            for method, route in self.ROUTES:
                for path in (route, "/library" + route):
                    with self.subTest(route=path, signed=browser is signed):
                        reply = browser.open(path, method=method, base_url=PUBLIC, headers=SIGNED,
                                             json={"service": "google", "id": 1} if method == "POST" else None)
                        self.assertIn(reply.status_code, (401, 403, 404), reply.get_data(as_text=True))
                        self.assertNotIn("g-1001", reply.get_data(as_text=True))
        self.assertEqual(1, len(self.listed()), "nothing removed")

    def test_the_clients_are_this_pcs_and_the_admins_at_the_private_door_and_the_secret_never_sent_back(self):
        """DECISIONS 2026-12-20: the admin signed in at the private door sets a service's client as this PC does."""
        browser = self.signed_in_remote()
        away = browser.get("/api/connected/clients", base_url=REMOTE)
        self.assertEqual(200, away.status_code, away.get_data(as_text=True))
        self.assertNotIn(CLIENTS["microsoft"][1], away.get_data(as_text=True))
        refused = browser.post("/api/connected/clients", base_url=REMOTE, headers=SIGNED, json={"service": "microsoft"})
        self.assertEqual(400, refused.status_code, "the service's own refusal, not the door's")
        shown = self.check(self.local.get("/api/connected/clients", base_url=LOCAL))
        self.assertEqual({"google": {"client_id": CLIENTS["google"][0], "secret_set": True},
                          "microsoft": {"client_id": CLIENTS["microsoft"][0], "secret_set": True}}, shown["clients"])
        self.assertEqual([LOCAL + "/api/connected/microsoft/callback", REMOTE + "/api/connected/microsoft/callback"],
                         shown["redirect_uris"]["microsoft"], "the public door's address is not offered")
        # Microsoft's client is never a sign-in.
        offered = self.client(security.REMOTE_DOOR).get("/api/signin/providers", base_url=REMOTE).get_json()
        self.assertEqual(["google"], [entry["name"] for entry in offered["providers"]])
        # Cleared: a connection cannot begin, and says what to set.
        removed = self.check(self.local.post("/api/connected/clients/remove", base_url=LOCAL, headers=SIGNED,
                                             json={"service": "microsoft"}))
        self.assertEqual((1, ["google"]), (removed["changed"], sorted(removed["clients"])))
        reply = self.local.post("/api/connected/start", base_url=LOCAL, headers=SIGNED, json={"service": "microsoft"})
        self.assertEqual((400, "Set the Microsoft client on this PC first."),
                         (reply.status_code, reply.get_json()["error"]))

    def test_a_signed_in_relative_who_is_not_the_admin_is_refused(self):
        token = accounts.invite(self.accounts, self.relative).details["token"]
        accounts.accept_invite(self.accounts, token, PASSWORD, "test")
        browser = self.client(security.REMOTE_DOOR)
        self.check(browser.post("/api/signin", base_url=REMOTE, headers=SIGNED,
                                json={"login": "tamsin", "password": PASSWORD}))
        for method, route in self.ROUTES[:5]:
            reply = browser.open("/library" + route, method=method, base_url=REMOTE, headers=SIGNED,
                                 json={"service": "google"} if method == "POST" else None)
            self.assertEqual(403, reply.status_code, route)


if __name__ == "__main__":
    unittest.main()
