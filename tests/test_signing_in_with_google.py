"""Signing in with Google at the remote door (Integration, I29; docs/plans/passkeys-and-google-sign-in.md, cut 2).

What the family lives through: the owner pastes the Google client's id and secret into the Users view on this PC and
sets a relative's email; the relative taps "Continue with Google", picks their Google account and is signed in, sent
back to where they were. What must fail, back on the sign-in page with one sentence and no session: an email no account
has (it asks for an invite, and the relative may try another account), an unverified email, a token for another
audience, an expired one, a forged signature, a wrong nonce, a state used twice, a state from another browser, a
callback with no ceremony, a disabled person, and the admin at the public door, who signs in there by a passkey alone
(owner, 2026-12-18). A double tap makes two ceremonies of which
the first back wins; a server restarted between the redirect and the way back loses nothing; Google not answering is a
sentence, never a 500; the secret is in no reply and no log record; with no provider set there is no button and the
start route refuses.

Google is faked in-process: its own RSA key, discovery document and keys served by patching the add-on's one fetch
function (tagpup.services.https_json.ask), its token endpoint checking the code, the client's secret and the PKCE
verifier. No network. Each test in a home of its own, through Flask's test client. Fictional names and example.org only.
"""
import base64
import datetime
import hashlib
import hmac
import http.client
import json
import logging
import os
import secrets
import sys
import time
import unittest
import urllib.error
import urllib.parse
import urllib.request
from unittest import mock

import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import own_home  # noqa: E402

from tagpup.core.result import Unavailable  # noqa: E402
from tagpup.runtime import Runtime  # noqa: E402
from tagpup.services import accounts  # noqa: E402
from tagpup.services import libraries as library_actions  # noqa: E402
from tagpup.services import https_json, oauth_clients  # noqa: E402
from tagpup.store import accounts as store  # noqa: E402
from tagpup.web import app as web  # noqa: E402
from tagpup.web import auth, security  # noqa: E402
from tagpup.web.identity import oidc  # noqa: E402

NAME = "photos.example.org:8443"
REMOTE = "https://" + NAME
HOST = "photos.example.org"
SIGNED = {"X-TagPup": "1"}
PASSWORD = "a long meadow walk"
CLIENT_ID = "1234-example.apps.example.org"
SECRET = "GOCSPX-not-a-real-secret-0123456789"
AUTHORIZE = "https://login.example.org/authorize"
TOKEN = "https://login.example.org/token"
KEYS = "https://login.example.org/keys"
START = "/api/signin/oidc/google/start"
CALLBACK = "/api/signin/oidc/google/callback"


def _b64url(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


class FakeGoogle:
    """Google's three addresses, answered in-process: discovery, its keys, and a token endpoint that hands out an ID
    token for a code it granted, checking the client, its secret, the redirect address and the PKCE verifier."""

    def __init__(self):
        self.key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        self.granted = {}
        self.away = False
        public = jwt.algorithms.RSAAlgorithm.to_jwk(self.key.public_key(), as_dict=True)
        self.keys = {"keys": [dict(public, kid="k1", use="sig", alg="RS256")]}

    def ask(self, url, form=None, bearer=None, timeout=None):
        """https_json.ask's answer: (status, the JSON object)."""
        try:
            return 200, self.fetch(url, form)
        except oidc.Refused:
            return 400, {"error": "invalid_grant"}

    def fetch(self, url, form=None):
        if self.away:
            raise Unavailable("login.example.org did not answer (TimeoutError)")
        if url == oidc.ISSUERS["google"] + "/.well-known/openid-configuration":
            return {"issuer": oidc.ISSUERS["google"], "authorization_endpoint": AUTHORIZE, "token_endpoint": TOKEN,
                    "jwks_uri": KEYS}
        if url == KEYS:
            return self.keys
        if url == TOKEN and form is not None:
            grant = self.granted.pop(form.get("code"), None)
            verifier = form.get("code_verifier") or ""
            if (grant is None or form.get("client_secret") != SECRET or form.get("client_id") != CLIENT_ID
                    or form.get("redirect_uri") != grant["redirect_uri"]
                    or _b64url(hashlib.sha256(verifier.encode("ascii")).digest()) != grant["challenge"]):
                raise oidc.Refused("the provider refused the code (400)")
            return {"id_token": grant["token"], "access_token": "unused"}
        raise AssertionError("an address Google does not have: " + url)

    def grant(self, asked, email, signer=None, **claims):
        """The code Google hands back for the authorization request `asked` (its query), the person having chosen the
        account `email`: its ID token as Google makes it, `claims` changing or (None) removing any."""
        now = int(time.time())
        body = {"iss": oidc.ISSUERS["google"], "aud": asked["client_id"], "sub": "1093847561", "email": email,
                "email_verified": True, "nonce": asked["nonce"], "iat": now, "exp": now + 3600, "azp": asked["client_id"]}
        body.update(claims)
        body = {name: value for name, value in body.items() if value is not None}
        code = secrets.token_urlsafe(16)
        self.granted[code] = {"redirect_uri": asked["redirect_uri"], "challenge": asked["code_challenge"],
                              "token": jwt.encode(body, signer or self.key, algorithm="RS256", headers={"kid": "k1"})}
        return code


class GoogleDoor(unittest.TestCase):
    def setUp(self):
        self.home = own_home.for_test(self)
        self.enterContext(mock.patch.dict(os.environ, {"TAGPUP_REMOTE_HOSTS": NAME}))
        self.enterContext(accounts.cheap_hashing_for_tests())
        accounts.forget_limits()
        self.addCleanup(accounts.forget_limits)
        oidc.forget()
        self.addCleanup(oidc.forget)
        self.google = FakeGoogle()
        self.enterContext(mock.patch.object(https_json, "ask", self.google.ask))
        self.accounts = accounts.file_in(self.home.data)
        self.admin = accounts.make_first_admin(self.accounts, "warden", "Ada Warden", PASSWORD,
                                               email="ada.warden@example.org").details["person_id"]
        self.relative = accounts.add_person(self.accounts, "tamsin", "Tamsin Holloway", email="Tamsin.Holloway@Example.org",
                                            grants={"library.db": "viewer"}).details["person_id"]
        library_actions.create(self.home.library("library.db"))
        self.runtime = Runtime()
        self.set_google()

    def app(self, public=False):
        """A server's remote door, as it starts: a second call is the server restarted."""
        made = web.create_app(runtime=self.runtime, door=security.REMOTE_DOOR, public=public)
        made.testing = True
        return made

    def this_pc(self):
        made = web.create_app(runtime=self.runtime, door=security.LOCAL_DOOR)
        made.testing = True
        return made.test_client()

    def set_google(self, client_id=CLIENT_ID, secret=" %s \n" % SECRET):
        """The owner pastes the client's id and secret into the Users view on this PC (the secret with blanks around)."""
        reply = self.this_pc().post("/api/accounts/sign-in-providers", base_url="http://localhost",
                                    json={"provider": "google", "client_id": client_id, "client_secret": secret})
        self.assertEqual(200, reply.status_code, reply.get_json())
        return reply

    def start(self, client, base=REMOTE, **query):
        """The relative taps Continue with Google: where the browser is sent, and Google's authorization request. With
        `invite`, from the welcome page: its form posted, the token in the body, the page's own Origin."""
        invite = query.pop("invite", None)
        reply = (client.get(START, base_url=base, query_string=query) if invite is None
                 else self.from_the_welcome_page(client, invite, base))
        self.assertEqual(302, reply.status_code)
        target = reply.headers["Location"]
        asked = {key: values[0] for key, values in urllib.parse.parse_qs(urllib.parse.urlsplit(target).query).items()}
        return target, asked

    def from_the_welcome_page(self, client, invite, base=REMOTE, origin=None):
        """The welcome page's Continue with Google: a form posted to the start, as a browser sends one."""
        return client.post(START, base_url=base, data={"invite": invite},
                           headers={"Origin": base if origin is None else origin, "Sec-Fetch-Dest": "document"})

    def back(self, client, asked, code, base=REMOTE):
        return client.get(CALLBACK, base_url=base, query_string={"state": asked.get("state"), "code": code})

    def with_google(self, client, email="tamsin.holloway@example.org", base=REMOTE, signer=None, query=None, **claims):
        """The whole round: start, Google's account chosen, back to the callback. The callback's reply."""
        target, asked = self.start(client, base=base, **(query or {}))
        self.assertTrue(target.startswith(AUTHORIZE + "?"), target)
        return self.back(client, asked, self.google.grant(asked, email, signer=signer, **claims), base=base)

    def me(self, client, base=REMOTE):
        return client.get("/api/me", base_url=base)

    def said(self, reply, code="failed"):
        """A refusal: back to the sign-in page saying `code`'s sentence, no session cookie set, nobody signed in."""
        self.assertEqual(302, reply.status_code)
        location = urllib.parse.urlsplit(reply.headers["Location"])
        self.assertEqual("/signin", location.path)
        query = urllib.parse.parse_qs(location.query)
        self.assertEqual([code], query["said"], reply.headers["Location"])
        set_cookies = reply.headers.getlist("Set-Cookie")
        self.assertFalse([c for c in set_cookies if c.startswith(auth.COOKIE + "=") and "Max-Age=0" not in c])
        return query

    def sentence(self, code):
        reply = self.app().test_client().get("/api/signin/providers", base_url=REMOTE,
                                             query_string={"said": code, "by": "google"})
        return reply.get_json()["said"]

    def signed_in_kinds(self, person_id):
        return [detail for _at, _who, kind, _a, detail, *_ in accounts.events(self.accounts, person_id) if kind == "signed in"]


class ARelativeContinuesWithGoogle(GoogleDoor):
    def test_an_invited_email_signs_in_and_goes_back_where_it_was(self):
        browser = self.app().test_client()
        page = browser.get("/api/signin/providers", base_url=REMOTE).get_json()
        self.assertEqual([{"name": "google", "label": "Continue with Google"}], page["providers"])
        target, asked = self.start(browser, next="/library/mobile.html?tab=today", keep="1")
        self.assertEqual(("code", "openid email profile", "S256", CLIENT_ID, REMOTE + CALLBACK),
                         (asked["response_type"], asked["scope"], asked["code_challenge_method"], asked["client_id"],
                          asked["redirect_uri"]), "the redirect address is the configured name the request came by")
        binding = browser.get_cookie(auth.OIDC_COOKIE, domain=HOST)
        self.assertIsNotNone(binding, "the state is bound to this browser")
        reply = self.back(browser, asked, self.google.grant(asked, "TAMSIN.holloway@example.org"))
        self.assertEqual((302, "/library/mobile.html?tab=today"), (reply.status_code, reply.headers["Location"]))
        session = [c for c in reply.headers.getlist("Set-Cookie") if c.startswith(auth.COOKIE + "=")]
        self.assertTrue(session and "Max-Age=" in session[0] and "Secure" in session[0], session)
        self.assertEqual("tamsin", self.me(browser).get_json()["login"])
        self.assertIsNone(browser.get_cookie(auth.OIDC_COOKIE, domain=HOST), "the binding cookie is cleared")
        self.assertEqual(["by google"], self.signed_in_kinds(self.relative))

    def test_the_admin_sets_an_email_at_the_remote_door_and_that_google_account_signs_in(self):
        wren = accounts.add_person(self.accounts, "wren", "Wren Pellow", grants={"library.db": "viewer"})
        admin = self.app().test_client()
        signed = admin.post("/api/signin", base_url=REMOTE, headers=SIGNED, json={"login": "warden", "password": PASSWORD})
        self.assertEqual(200, signed.status_code)
        person = wren.details["person_id"]
        taken = admin.post("/library/api/accounts/email", base_url=REMOTE, headers=SIGNED,
                           json={"person_id": person, "email": "tamsin.holloway@EXAMPLE.org"})
        self.assertEqual((400, accounts.EMAIL_TAKEN), (taken.status_code, taken.get_json()["error"]))
        bad = admin.post("/library/api/accounts/email", base_url=REMOTE, headers=SIGNED, json={"person_id": person, "email": "wren"})
        self.assertEqual((400, accounts.NOT_AN_EMAIL), (bad.status_code, bad.get_json()["error"]))
        made = admin.post("/library/api/accounts/email", base_url=REMOTE, headers=SIGNED,
                          json={"person_id": person, "email": "  Wren.Pellow@Example.org "})
        self.assertEqual((200, 1), (made.status_code, made.get_json()["changed"]))
        again = admin.post("/library/api/accounts/email", base_url=REMOTE, headers=SIGNED,
                           json={"person_id": person, "email": "wren.pellow@example.org"})
        self.assertEqual(0, again.get_json()["changed"], "a write reports what it changed")
        self.assertIn("email changed", [kind for _at, _w, kind, _a, _d, *_ in accounts.events(self.accounts, person)])
        browser = self.app().test_client()
        self.assertEqual(302, self.with_google(browser, email="wren.pellow@example.org").status_code)
        self.assertEqual("wren", self.me(browser).get_json()["login"])

    def test_the_admin_clears_an_email_and_that_google_account_no_longer_signs_in(self):
        """New invite resets the password, passkeys and sessions but leaves the email, so Google still signs them in;
        the admin removes the Google way in by clearing the email, and a second Clear changes nothing."""
        here = self.this_pc()
        accounts.invite(self.accounts, self.relative)
        self.assertEqual(302, self.with_google(self.app().test_client()).status_code, "an invite leaves the email")
        cleared = here.post("/api/accounts/email", base_url="http://localhost", json={"person_id": self.relative, "email": ""})
        self.assertEqual((200, 1), (cleared.status_code, cleared.get_json()["changed"]))
        again = here.post("/api/accounts/email", base_url="http://localhost", json={"person_id": self.relative, "email": " "})
        self.assertEqual((200, 0), (again.status_code, again.get_json()["changed"]), "a write reports what it changed")
        self.assertEqual([None], [p["email"] for p in accounts.people(self.accounts) if p["login"] == "tamsin"])
        self.assertIn("email removed", [kind for _at, _w, kind, _a, _d, *_ in accounts.events(self.accounts, self.relative)])
        self.said(self.with_google(self.app().test_client()), "waiting")

    def test_another_google_account_given_the_address_later_is_refused_until_the_admin_sets_it_again(self):
        """The first Google account that signs in is the person's (Google's `sub`); a different account that comes to
        hold the address later (a recycled or re-assigned one) is refused, until the admin sets the email again."""
        self.assertEqual(302, self.with_google(self.app().test_client()).status_code)
        stranger = self.app().test_client()
        self.said(self.with_google(stranger, sub="2000000001"), "not-invited")
        self.assertEqual(401, self.me(stranger).status_code)
        failed = [d for _at, _w, kind, _a, d, *_ in accounts.events(self.accounts, self.relative) if kind == "failed"]
        self.assertEqual(["google: another google account than the first that signed in"], failed)
        self.assertEqual(302, self.with_google(self.app().test_client()).status_code, "the first account still signs in")
        here = self.this_pc()
        again = here.post("/api/accounts/email", base_url="http://localhost",
                          json={"person_id": self.relative, "email": "tamsin.holloway@example.org"})
        self.assertEqual((200, 1), (again.status_code, again.get_json()["changed"]), "the account it was is forgotten")
        self.assertEqual(0, here.post("/api/accounts/email", base_url="http://localhost", json={
            "person_id": self.relative, "email": "tamsin.holloway@example.org"}).get_json()["changed"])
        newcomer = self.app().test_client()
        self.assertEqual(302, self.with_google(newcomer, sub="2000000001").status_code)
        self.assertEqual("tamsin", self.me(newcomer).get_json()["login"])
        self.said(self.with_google(self.app().test_client()), "not-invited")

    def test_their_own_new_email_in_my_account_forgets_the_google_account_of_the_old_until_the_admin_sets_it(self):
        """A new email of their own is no Google way in by itself (D27 lives the whole of it): the admin sets it."""
        self.assertEqual(302, self.with_google(self.app().test_client()).status_code)
        self.assertEqual("google 1093847561", store.read(self.accounts, lambda cur: store.subject_of(cur, self.relative)))
        store.write(self.accounts, lambda conn: store.set_details(conn, self.relative, "Tamsin Holloway",
                                                                  "tamsin.holloway@example.org"))
        self.assertEqual("google 1093847561", store.read(self.accounts, lambda cur: store.subject_of(cur, self.relative)),
                         "the name alone changed: the account is kept")
        store.write(self.accounts, lambda conn: store.set_details(conn, self.relative, "Tamsin H", "tamsin.h@example.org"))
        self.assertEqual(store.SET_BY_THEMSELVES, store.read(self.accounts, lambda cur: store.subject_of(cur, self.relative)))
        self.said(self.with_google(self.app().test_client(), email="tamsin.h@example.org", sub="2000000001"), "not-invited")
        accounts.set_email(self.accounts, self.relative, "tamsin.h@example.org")
        newcomer = self.app().test_client()
        self.assertEqual(302, self.with_google(newcomer, email="tamsin.h@example.org", sub="2000000001").status_code)

    def test_an_admin_session_twenty_minutes_old_is_asked_to_sign_in_again_to_set_an_email(self):
        """An email set is a way in: an admin's session left open on a shared device must not hand one out. This PC is
        not asked; the event says the domain the email was at, so the admin can tell a change from a typo."""
        start = datetime.datetime.now(datetime.timezone.utc)
        at = lambda minutes: mock.patch.object(accounts, "_now", lambda: start + datetime.timedelta(minutes=minutes))
        admin = self.app().test_client()
        with at(0):
            self.assertEqual(200, admin.post("/api/signin", base_url=REMOTE, headers=SIGNED,
                                             json={"login": "warden", "password": PASSWORD}).status_code)
        body = {"person_id": self.relative, "email": "tamsin@example.net"}
        with at(20):
            late = admin.post("/library/api/accounts/email", base_url=REMOTE, headers=SIGNED, json=body)
        self.assertEqual((409, accounts.SIGN_IN_TO_SET_AN_EMAIL, True),
                         (late.status_code, late.get_json()["error"], late.get_json()["confirm"]))
        self.assertEqual(302, self.with_google(self.app().test_client()).status_code, "nothing was changed")
        with at(9):
            made = admin.post("/library/api/accounts/email", base_url=REMOTE, headers=SIGNED, json=body)
        self.assertEqual((200, 1), (made.status_code, made.get_json()["changed"]))
        with at(30):
            here = self.this_pc().post("/api/accounts/email", base_url="http://localhost",
                                       json={"person_id": self.relative, "email": ""})
        self.assertEqual((200, 1), (here.status_code, here.get_json()["changed"]), "this PC is not asked")
        details = [(kind, d) for _at, _w, kind, _a, d, *_ in accounts.events(self.accounts, self.relative)
                   if kind.startswith("email")]
        self.assertEqual([("email changed", "by person %d, was at example.org" % self.admin),
                          ("email removed", "by person %d, was at example.net" % self.admin)], sorted(details),
                         "this PC acts as the admin (tagpup.web.auth.acting), so its event names them")

    def test_the_wrong_google_account_asks_for_an_invite_and_the_relative_tries_again(self):
        browser = self.app().test_client()
        target, asked = self.start(browser, next="/library/")
        self.assertEqual("select_account", asked["prompt"], "Google offers its account chooser")
        query = self.said(self.back(browser, asked, self.google.grant(asked, "tamsin.at.work@example.org")),
                          "waiting")
        self.assertEqual(["/library/"], query["next"], "the page keeps where to go")
        self.assertEqual(accounts.WAITING, self.sentence("waiting"), "the account no one has asks to join")
        self.assertEqual(401, self.me(browser).status_code)
        self.assertEqual(302, self.with_google(browser).status_code)
        self.assertEqual("tamsin", self.me(browser).get_json()["login"])

    def test_a_double_tap_makes_two_ceremonies_and_the_first_back_wins(self):
        browser = self.app().test_client()
        _t, first = self.start(browser)
        _t, second = self.start(browser)
        self.assertNotEqual(first["state"], second["state"])
        self.assertEqual(302, self.back(browser, second, self.google.grant(second, "tamsin.holloway@example.org")).status_code)
        late = self.back(browser, first, self.google.grant(first, "tamsin.holloway@example.org"))
        self.said(late)
        self.assertEqual("tamsin", self.me(browser).get_json()["login"], "the first sign-in stands")
        self.assertEqual(1, len(self.signed_in_kinds(self.relative)))

    def test_a_restart_between_the_redirect_and_the_way_back_loses_nothing(self):
        browser = self.app().test_client()
        _t, asked = self.start(browser)
        binding = browser.get_cookie(auth.OIDC_COOKIE, domain=HOST).value
        oidc.forget()
        accounts.forget_limits()
        restarted = self.app().test_client()
        restarted.set_cookie(auth.OIDC_COOKIE, binding, domain=HOST)
        reply = self.back(restarted, asked, self.google.grant(asked, "tamsin.holloway@example.org"))
        self.assertEqual(302, reply.status_code)
        self.assertEqual("tamsin", self.me(restarted).get_json()["login"])


class AnOlderAccountsFile(unittest.TestCase):
    @staticmethod
    def of_version(version):
        """The accounts file as the code of `version` made, read and wrote it: before version 7 an event held no door,
        and before version 4 a person no may_share (one who may not share) and no request to join, so none expired."""
        def add_event(conn, at, person_id, kind, address=None, detail=None, keep_after=None, door=None):
            conn.execute("INSERT INTO events (at, person_id, kind, address, detail) VALUES (?, ?, ?, ?, ?)",
                         (at, person_id, kind, address, detail))
        person = "id, login, email, display_name, password_hash, is_admin, disabled_at, 0 AS may_share"
        return mock.patch.multiple(store, SCHEMA_VERSION=version, add_event=add_event,
                                   _PERSON=person if version < 4 else store._PERSON,
                                   expire_askers=(lambda conn, before: 0) if version < 4 else store.expire_askers)


class AVersionTwoAccountsFile(AnOlderAccountsFile):
    def test_the_remote_door_adds_the_provider_account_column_leaving_its_people(self):
        home = own_home.for_test(self)
        self.enterContext(mock.patch.dict(os.environ, {"TAGPUP_REMOTE_HOSTS": NAME}))
        self.enterContext(accounts.cheap_hashing_for_tests())
        path = accounts.file_in(home.data)
        with self.of_version(2):   # the passkeys cut's own making
            accounts.make_first_admin(path, "warden", "Ada Warden", PASSWORD, email="ada.warden@example.org")

        def rows(cur):
            return cur.execute("SELECT id, login, email, display_name, password_hash, is_admin FROM people").fetchall()
        with self.of_version(2):
            before = store.read(path, rows)
        web.create_app(runtime=Runtime(), door=security.REMOTE_DOOR)
        self.assertEqual(before, store.read(path, rows))
        self.assertEqual([None], [person["asked"] for person in accounts.people(path)], "version 4: nobody asking")
        self.assertIsNone(store.read(path, lambda cur: store.subject_of(cur, before[0][0])))
        self.assertIsNone(accounts.upgrade(path), "a second start finds it done")


class AVersionThreeAccountsFile(AnOlderAccountsFile):
    def test_the_remote_door_brings_it_to_version_four_nobody_asking_and_nobody_sharing(self):
        home = own_home.for_test(self)
        self.enterContext(mock.patch.dict(os.environ, {"TAGPUP_REMOTE_HOSTS": NAME}))
        self.enterContext(accounts.cheap_hashing_for_tests())
        path = accounts.file_in(home.data)
        with self.of_version(3):   # the Google cut's own making
            accounts.make_first_admin(path, "warden", "Ada Warden", PASSWORD)
            accounts.add_person(path, "tamsin", "Tamsin Holloway", grants={"library.db": "viewer"})
        web.create_app(runtime=Runtime(), door=security.REMOTE_DOOR)
        rows = store.read(path, lambda cur: cur.execute("SELECT login, asked_at, may_share FROM people ORDER BY id").fetchall())
        self.assertEqual([("warden", None, 0), ("tamsin", None, 0)], rows)
        self.assertEqual(0, accounts.asking(path))


class _Reply:
    status = 200

    def __init__(self, body=b"{}", error=None):
        self.body, self.error = body, error

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def read(self, most):
        if self.error:
            raise self.error
        return self.body[:most]


class GooglesAnswerIsReadWithCare(unittest.TestCase):
    """The one way to Google (oidc._fetch over https_json.ask), urllib's urlopen faked: only https is asked, an answer past the cap or not
    a JSON object is Unavailable, a code refused is Refused, and a connection cut mid-answer is Unavailable, never a
    500."""

    def fetch(self, reply=None, raises=None, url="https://login.example.org/token", form=None):
        def urlopen(asked, timeout):
            if raises:
                raise raises
            return reply
        with mock.patch.object(https_json._OPENER, "open", urlopen):
            return oidc._fetch(url, form)

    def test_each_answer_and_failure(self):
        self.assertEqual({"a": 1}, self.fetch(_Reply(b'{"a": 1}')))
        with self.assertRaisesRegex(Unavailable, "only https"):
            self.fetch(_Reply(), url="http://login.example.org/token")
        with self.assertRaisesRegex(Unavailable, "not a JSON object"):
            self.fetch(_Reply(b"[" * (https_json.MOST_BYTES + 2)))
        with self.assertRaisesRegex(Unavailable, "not a JSON object"):
            self.fetch(_Reply(b"[1]"))
        refused = urllib.error.HTTPError("https://login.example.org/token", 400, "Bad Request", {}, None)
        with self.assertRaises(oidc.Refused):
            self.fetch(raises=refused, form={"code": "x"})
        with self.assertRaisesRegex(Unavailable, "did not answer"):
            self.fetch(raises=urllib.error.URLError("no route"))
        with self.assertRaisesRegex(Unavailable, "did not answer"):
            self.fetch(_Reply(error=http.client.IncompleteRead(b"{")))
        with self.assertRaisesRegex(Unavailable, "did not answer"):
            self.fetch(raises=http.client.RemoteDisconnected("closed"))
        moved = urllib.error.HTTPError("https://login.example.org/keys", 302, "Found", {}, None)
        with self.assertRaisesRegex(Unavailable, "answered 302"):
            self.fetch(raises=moved, url="https://login.example.org/keys")

    def test_a_redirect_is_never_followed(self):
        asked = urllib.request.Request("https://login.example.org/token", data=b"code=x")
        for status in (301, 302, 303, 307, 308):
            sent_on = https_json._NoRedirect().redirect_request(asked, None, status, "Moved", {},
                                                                "https://elsewhere.example.org/")
            self.assertIsNone(sent_on, status)
        self.assertTrue(any(isinstance(handler, https_json._NoRedirect) for handler in https_json._OPENER.handlers))


class WhatGoogleSaysMustCheckOut(GoogleDoor):
    def refused(self, code="failed", why=None, **round_trip):
        browser = self.app().test_client()
        self.said(self.with_google(browser, **round_trip), code)
        self.assertEqual(401, self.me(browser).status_code)
        if why:
            failed = [d for _at, _w, kind, _a, d, *_ in accounts.events(self.accounts) if kind == "failed"]
            self.assertTrue(failed and why in failed[-1], failed)

    def test_an_unverified_email_is_refused(self):
        self.refused(why="no verified email", email_verified=False)

    def test_a_token_for_another_audience_is_refused(self):
        self.refused(why="InvalidAudienceError", aud="someone-elses-client.apps.example.org", azp=None)

    def test_an_expired_token_is_refused(self):
        self.refused(why="ExpiredSignatureError", iat=int(time.time()) - 7200, exp=int(time.time()) - 3600)

    def test_a_forged_signature_is_refused(self):
        forger = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        self.refused(why="InvalidSignatureError", signer=forger)

    def test_a_wrong_nonce_is_refused(self):
        self.refused(why="nonce", nonce="a-nonce-of-another-ceremony")

    def test_another_issuer_is_refused(self):
        self.refused(why="InvalidIssuerError", iss="https://login.example.org")

    def with_token(self, make):
        """The whole round, Google's ID token replaced by `make(claims, public_pem)`: a token as a forger makes it."""
        browser = self.app().test_client()
        _t, asked = self.start(browser)
        code = self.google.grant(asked, "tamsin.holloway@example.org")
        claims = jwt.decode(self.google.granted[code]["token"], options={"verify_signature": False})
        public = self.google.key.public_key().public_bytes(serialization.Encoding.PEM,
                                                            serialization.PublicFormat.SubjectPublicKeyInfo)
        self.google.granted[code]["token"] = make(claims, public)
        return browser, self.back(browser, asked, code)

    def test_an_unsigned_token_and_one_signed_with_the_public_key_as_a_secret_are_refused(self):
        def unsigned(claims, _public):
            return jwt.encode(claims, None, algorithm="none", headers={"kid": "k1"})

        def hs256_with_the_public_key(claims, public):
            head = _b64url(json.dumps({"alg": "HS256", "typ": "JWT", "kid": "k1"}).encode())
            body = _b64url(json.dumps(claims).encode())
            signature = hmac.new(public, ("%s.%s" % (head, body)).encode(), hashlib.sha256).digest()
            return "%s.%s.%s" % (head, body, _b64url(signature))
        for make in (unsigned, hs256_with_the_public_key):
            browser, reply = self.with_token(make)
            self.said(reply)
            self.assertEqual(401, self.me(browser).status_code, make.__name__)

    def test_a_token_for_another_party_is_refused_whatever_its_audience(self):
        self.refused(why="another party", aud=[CLIENT_ID, "other.apps.example.org"], azp="other.apps.example.org")
        self.refused(why="another party", azp="other.apps.example.org")

    def test_googles_bare_issuer_is_accepted(self):
        browser = self.app().test_client()
        self.assertEqual(302, self.with_google(browser, iss="accounts.google.com").status_code)
        self.assertEqual("tamsin", self.me(browser).get_json()["login"])

    def test_the_binding_cookie_is_a_host_cookie(self):
        reply = self.app().test_client().get(START, base_url=REMOTE)
        cookie = [c for c in reply.headers.getlist("Set-Cookie") if c.startswith(auth.OIDC_COOKIE + "=")]
        self.assertEqual(1, len(cookie), cookie)
        flags = [part.strip().lower() for part in cookie[0].split(";")[1:]]
        for flag in ("secure", "httponly", "path=/", "samesite=lax"):
            self.assertIn(flag, flags)
        self.assertFalse([f for f in flags if f.startswith("domain=")], "a __Host- cookie names no domain")

    def test_the_failures_count_against_the_address(self):
        for _ in range(accounts.ADDRESS_LIMIT.failures):
            self.with_google(self.app().test_client(), email="stranger@example.org")
        browser = self.app().test_client()
        self.said(browser.get(START, base_url=REMOTE), "failed")
        self.assertEqual(401, self.me(browser).status_code, "locked out: even the right account waits")


class TheStateIsOneBrowsersOnce(GoogleDoor):
    def test_a_state_used_twice_is_refused(self):
        browser = self.app().test_client()
        _t, asked = self.start(browser)
        code = self.google.grant(asked, "tamsin.holloway@example.org")
        self.assertEqual(302, self.back(browser, asked, code).status_code)
        thief = self.app().test_client()
        thief.set_cookie(auth.OIDC_COOKIE, "A" * 43, domain=HOST)
        self.said(self.back(thief, asked, self.google.grant(asked, "tamsin.holloway@example.org")))
        self.assertEqual(401, self.me(thief).status_code)

    def test_a_state_from_another_browser_is_refused_with_or_without_a_cookie(self):
        victim = self.app().test_client()
        _t, asked = self.start(victim)
        _t, other_asked = self.start(victim)
        for cookie in (None, "B" * 43):
            other = self.app().test_client()
            if cookie:
                other.set_cookie(auth.OIDC_COOKIE, cookie, domain=HOST)
            pending = asked if cookie is None else other_asked
            self.said(self.back(other, pending, self.google.grant(pending, "tamsin.holloway@example.org")))
            self.assertEqual(401, self.me(other).status_code)
        failed = [d for _at, _w, kind, _a, d, *_ in accounts.events(self.accounts) if kind == "failed"]
        self.assertEqual(["google: another browser's ceremony"], failed, "with no cookie nothing is asked or written")
        self.assertEqual(302, self.back(victim, asked, self.google.grant(asked, "tamsin.holloway@example.org")).status_code,
                         "the cookieless callback spent nothing of the victim's ceremony")

    def test_a_callback_with_no_ceremony_is_refused(self):
        browser = self.app().test_client()
        browser.set_cookie(auth.OIDC_COOKIE, "C" * 43, domain=HOST)
        self.said(browser.get(CALLBACK, base_url=REMOTE, query_string={"state": "made-up", "code": "made-up"}))
        self.said(browser.get(CALLBACK, base_url=REMOTE))
        self.assertEqual(401, self.me(browser).status_code)

    def test_another_sites_images_lock_nobody_out(self):
        """A page elsewhere puts <img> tags to the callback and the start in a visitor's browser: no cookie of ours
        goes with them (SameSite=Lax) and the browser says they are images, so nothing is counted against the
        address, nothing is written, and the visitor's own Google sign-in and the admin's password still work."""
        browser = self.app().test_client()
        image = {"Sec-Fetch-Dest": "image", "Sec-Fetch-Site": "cross-site"}
        for _ in range(accounts.ADDRESS_LIMIT.failures + 3):
            self.assertNotEqual(302, browser.get(CALLBACK, base_url=REMOTE, query_string={"state": "x"},
                                                 headers=image).status_code)
            self.said(browser.get(CALLBACK, base_url=REMOTE, query_string={"state": "x", "code": "y"}))
        for _ in range(accounts.BEGUN_LIMIT.failures + 3):
            reply = browser.get(START, base_url=REMOTE, headers=image)
            self.assertFalse(reply.headers.get("Location", "").startswith(AUTHORIZE), "an image begins nothing")
        self.assertEqual([], [d for _at, _w, kind, _a, d, *_ in accounts.events(self.accounts) if kind == "failed"])
        _t, asked = self.start(browser)
        bound = browser.get(CALLBACK, base_url=REMOTE, headers=image,
                            query_string={"state": asked["state"], "code": self.google.grant(asked, "x@example.org")})
        self.assertNotEqual(302, bound.status_code, "an image is refused even with the cookie")
        self.assertIsNotNone(browser.get_cookie(auth.OIDC_COOKIE, domain=HOST), "and the binding cookie is kept")
        reply = self.back(browser, asked, self.google.grant(asked, "tamsin.holloway@example.org"))
        self.assertEqual(302, reply.status_code, "the ceremony was not spent by the image")
        self.assertEqual("tamsin", self.me(browser).get_json()["login"])
        admin = self.app().test_client()
        self.assertEqual(200, admin.post("/api/signin", base_url=REMOTE, headers=SIGNED,
                                         json={"login": "warden", "password": PASSWORD}).status_code)

    def test_a_person_who_cancels_at_google_is_back_on_the_sign_in_page(self):
        browser = self.app().test_client()
        _t, asked = self.start(browser)
        reply = browser.get(CALLBACK, base_url=REMOTE, query_string={"state": asked["state"], "error": "access_denied"})
        self.said(reply)
        self.assertEqual("That Google sign-in did not go through. Try again, or use another way in.", self.sentence("failed"),
                         "no password was typed, so the password's sentence is not said")


class WhoMayNotComeInThisWay(GoogleDoor):
    POND = "https://pond.example.org"

    def test_the_admin_is_refused_at_the_public_door_and_signs_in_at_the_remote_door(self):
        """The owner taps Continue with Google at the family address: back on the sign-in page told to use a passkey,
        nobody signed in; a relative's Google account signs them in there; the owner's signs in at the private one."""
        self.enterContext(mock.patch.dict(os.environ, {"TAGPUP_REMOTE_HOSTS": NAME + ", pond.example.org"}))
        pond = self.app(public=True).test_client()
        target, asked = self.start(pond, base=self.POND)
        self.assertEqual(self.POND + CALLBACK, asked["redirect_uri"], "each door's own name")
        self.said(self.back(pond, asked, self.google.grant(asked, "ada.warden@example.org"), base=self.POND),
                  "passkey-only")
        self.assertEqual(accounts.ADMIN_BY_PASSKEY, self.sentence("passkey-only"))
        self.assertEqual(401, self.me(pond, base=self.POND).status_code)
        last = accounts.events(self.accounts, self.admin)[-1]
        self.assertEqual(("failed", "the admin, by google", accounts.PUBLIC_DOOR), (last[2], last[4], last[5]))
        relative = self.app(public=True).test_client()
        self.assertEqual(302, self.with_google(relative, base=self.POND).status_code)
        self.assertEqual("tamsin", self.me(relative, base=self.POND).get_json()["login"])
        private = self.app().test_client()
        self.assertEqual(302, self.with_google(private, email="ada.warden@example.org").status_code)
        me = self.me(private).get_json()
        self.assertEqual((True, False), (me["admin"], me["capped"]))
        self.assertEqual(200, private.get("/library/api/accounts", base_url=REMOTE).status_code)

    def test_a_disabled_person_is_refused(self):
        accounts.disable(self.accounts, self.relative)
        browser = self.app().test_client()
        self.said(self.with_google(browser), "turned-away")
        self.assertEqual(401, self.me(browser).status_code)


class AStrangerAsksToJoin(GoogleDoor):
    """docs/plans/ask-to-join-with-google.md: the owner sends the family address to a relative, who taps Continue with
    Google; the relative is asked to wait, the owner sees them in Users on this PC and lets them in. A stranger does the
    same and is turned away; asking again makes no second row."""
    ROWAN = "rowan.pike+photos@example.org"

    def asker(self):
        return [p for p in accounts.people(self.accounts) if p["email"] == self.ROWAN]

    def test_a_relative_asks_and_the_admin_lets_them_in(self):
        browser = self.app().test_client()
        self.said(self.with_google(browser, email=self.ROWAN, name="Rowan Pike"), "waiting")
        self.assertEqual(accounts.WAITING, self.sentence("waiting"))
        [person] = self.asker()
        self.assertEqual(("rowan.pikephotos", "Rowan Pike", {}, False), (person["login"], person["display_name"],
                                                                        person["grants"], person["has_password"]))
        self.assertIsNotNone(person["asked"])
        here = self.this_pc()
        self.assertEqual(1, accounts.asking(self.accounts))
        self.said(self.with_google(browser, email=self.ROWAN), "waiting")
        self.assertEqual(1, len(self.asker()), "asking again makes no second row")
        body = {"person_id": person["id"], "grants": {"library.db": "viewer"}}
        let = here.post("/api/accounts/let-in", base_url="http://localhost", json=body)
        self.assertEqual((200, 1), (let.status_code, let.get_json()["changed"]))
        again = here.post("/api/accounts/let-in", base_url="http://localhost", json=body)
        self.assertEqual(0, again.get_json()["changed"], "a second press changes nothing")
        self.assertEqual(0, accounts.asking(self.accounts))
        self.assertEqual(302, self.with_google(browser, email=self.ROWAN).status_code)
        self.assertEqual(("rowan.pikephotos", {"library.db": "viewer"}),
                         tuple(self.me(browser).get_json()[k] for k in ("login", "roles")))
        kinds = [kind for _at, _w, kind, _a, _d, *_ in accounts.events(self.accounts, person["id"])]
        self.assertEqual(["asked to join", "let in", "signed in"], kinds)

    def test_a_stranger_turned_away_is_told_so_and_asking_again_makes_no_row(self):
        self.said(self.with_google(self.app().test_client(), email=self.ROWAN), "waiting")
        [person] = self.asker()
        here = self.this_pc()
        self.assertEqual(200, here.post("/api/accounts/disable", base_url="http://localhost",
                                        json={"person_id": person["id"]}).status_code)
        self.said(self.with_google(self.app().test_client(), email=self.ROWAN), "turned-away")
        self.assertEqual(accounts.TURNED_AWAY, self.sentence("turned-away"))
        self.assertEqual(1, len(self.asker()))

    def test_the_admin_turns_a_relative_away_by_mistake_and_lets_them_in_after_all(self):
        """Turn away is undone by Let in, in its one write: the turn away and the asking both end."""
        browser = self.app().test_client()
        self.said(self.with_google(browser, email=self.ROWAN), "waiting")
        [person] = self.asker()
        here = self.this_pc()
        here.post("/api/accounts/disable", base_url="http://localhost", json={"person_id": person["id"]})
        body = {"person_id": person["id"], "grants": {"library.db": "viewer"}}
        let = here.post("/api/accounts/let-in", base_url="http://localhost", json=body)
        self.assertEqual((200, 1), (let.status_code, let.get_json()["changed"]))
        [person] = self.asker()
        self.assertEqual((None, None, {"library.db": "viewer"}), (person["asked"], person["disabled"], person["grants"]))
        self.assertEqual(0, here.post("/api/accounts/let-in", base_url="http://localhost", json=body).get_json()["changed"])
        self.assertEqual(302, self.with_google(browser, email=self.ROWAN).status_code)
        self.assertEqual({"library.db": "viewer"}, self.me(browser).get_json()["roles"])

    def test_a_library_granted_one_who_asks_ends_their_asking(self):
        """The Users table's grant (set_grant) on one asking is a let in by another way: they no longer ask, so what
        needs attention stops counting them and Remove no longer reaches them."""
        self.said(self.with_google(self.app().test_client(), email=self.ROWAN), "waiting")
        [person] = self.asker()
        here = self.this_pc()
        granted = here.post("/api/accounts/grant", base_url="http://localhost",
                            json={"person_id": person["id"], "library": "library.db", "role": "viewer"})
        self.assertEqual((200, 1), (granted.status_code, granted.get_json()["changed"]))
        self.assertIsNone(self.asker()[0]["asked"])
        self.assertEqual(0, accounts.asking(self.accounts))

    def test_the_admin_removes_a_turned_away_stranger_who_then_asks_again_as_new(self):
        """Remove deletes the request with every row of theirs, so the privacy page's 'until the admin removes them'
        holds; the event names only the email's domain; a second press changes nothing; asking again is a fresh
        request."""
        self.said(self.with_google(self.app().test_client(), email=self.ROWAN), "waiting")
        [person] = self.asker()
        here = self.this_pc()
        accounts.invite(self.accounts, person["id"])   # an invite of theirs, removed with them
        here.post("/api/accounts/disable", base_url="http://localhost", json={"person_id": person["id"]})
        body = {"person_id": person["id"]}
        removed = here.post("/api/accounts/remove-request", base_url="http://localhost", json=body)
        self.assertEqual((200, 1), (removed.status_code, removed.get_json()["changed"]))
        self.assertEqual([], self.asker())

        def theirs(cur):
            return [cur.execute("SELECT COUNT(*) FROM %s WHERE person_id = ?" % table, (person["id"],)).fetchone()[0]
                    for table in ("sessions", "invites", "ceremonies", "passkeys", "grants")]
        self.assertEqual([0] * 5, store.read(self.accounts, theirs))
        [(kind, detail)] = [(k, d) for _at, _w, k, _a, d, *_ in accounts.events(self.accounts, person["id"])
                            if k == "request removed"]
        self.assertTrue(detail.startswith("was at example.org, "), detail)
        self.assertNotIn("rowan", detail)
        self.assertEqual(0, here.post("/api/accounts/remove-request", base_url="http://localhost",
                                      json=body).get_json()["changed"], "a second press changes nothing")
        self.assertEqual(0, here.post("/api/accounts/let-in", base_url="http://localhost", json=dict(
            body, grants={"library.db": "viewer"})).get_json()["changed"], "Let in after Remove changes nothing")
        self.said(self.with_google(self.app().test_client(), email=self.ROWAN), "waiting")
        [again] = self.asker()
        self.assertNotEqual(person["id"], again["id"])
        self.assertEqual((None, True), (again["disabled"], again["asked"] is not None))

    def test_remove_reaches_only_a_request_never_one_let_in_nor_an_admin(self):
        self.said(self.with_google(self.app().test_client(), email=self.ROWAN), "waiting")
        [person] = self.asker()
        here = self.this_pc()
        here.post("/api/accounts/let-in", base_url="http://localhost",
                  json={"person_id": person["id"], "grants": {"library.db": "viewer"}})
        before = accounts.people(self.accounts)
        for who in (person["id"], self.relative, self.admin):
            with self.subTest(who=who):
                refused = here.post("/api/accounts/remove-request", base_url="http://localhost", json={"person_id": who})
                self.assertEqual((400, accounts.NOT_A_REQUEST), (refused.status_code, refused.get_json()["error"]))
        self.assertEqual(before, accounts.people(self.accounts), "nothing deleted")

    def test_two_callbacks_of_one_new_account_make_one_request(self):
        first, second = self.app().test_client(), self.app().test_client()
        _t, one = self.start(first)
        _t, two = self.start(second)
        self.said(self.back(first, one, self.google.grant(one, self.ROWAN)), "waiting")
        self.said(self.back(second, two, self.google.grant(two, self.ROWAN)), "waiting")
        self.assertEqual(1, len(self.asker()))

    def test_a_stranger_cannot_fill_the_list(self):
        self.enterContext(mock.patch.object(accounts, "ASKING_LIMIT", 2))
        for n in (0, 1, 9):   # each from an address of its own: the list holds the third, not the address's count
            browser = self.app().test_client()
            browser.environ_base["HTTP_X_FORWARDED_FOR"] = "203.0.113.%d" % n
            self.said(self.with_google(browser, email="caller%d@example.net" % n, sub=str(n)), "full" if n == 9 else "waiting")
        self.assertEqual(4, len(accounts.people(self.accounts)), "the admin, the relative and two asking")

    def test_no_library_no_session_by_any_way_in(self):
        """A person the admin made with no library sets their password from the invite and is told so, not let into
        an empty app; the same by their password, until a library is granted."""
        made = accounts.add_person(self.accounts, "wren", "Wren Pellow").details["person_id"]
        token = accounts.invite(self.accounts, made).details["token"]
        browser = self.app().test_client()
        welcomed = browser.post("/api/welcome", base_url=REMOTE, headers=SIGNED, json={"token": token, "password": PASSWORD})
        self.assertEqual((400, accounts.NO_ACCESS), (welcomed.status_code, welcomed.get_json()["error"]))
        signed = browser.post("/api/signin", base_url=REMOTE, headers=SIGNED, json={"login": "wren", "password": PASSWORD})
        self.assertEqual((400, accounts.NO_ACCESS), (signed.status_code, signed.get_json()["error"]))
        self.assertEqual(401, self.me(browser).status_code)
        accounts.set_grant(self.accounts, made, "library.db", accounts.VIEWER)
        self.assertEqual(200, browser.post("/api/signin", base_url=REMOTE, headers=SIGNED,
                                           json={"login": "wren", "password": PASSWORD}).status_code)


class AnInviteAcceptedWithGoogle(GoogleDoor):
    """The invite's welcome page offers Continue with Google: the invite is the authority, so the Google account and its
    verified email are bound to the invited person, whatever email the admin typed, and the invite is spent."""

    def setUp(self):
        super().setUp()
        self.wren = accounts.add_person(self.accounts, "wren", "Wren Pellow", grants={"library.db": "viewer"}).details["person_id"]
        self.token = accounts.invite(self.accounts, self.wren).details["token"]

    def test_the_invited_person_continues_with_google_and_is_in(self):
        browser = self.app().test_client()
        self.assertEqual(302, self.with_google(browser, email="Wren.At.Home@example.org", query={"invite": self.token}).status_code)
        self.assertEqual("wren", self.me(browser).get_json()["login"])
        self.assertEqual(["wren.at.home@example.org"], [p["email"] for p in accounts.people(self.accounts) if p["id"] == self.wren])
        self.said(self.from_the_welcome_page(self.app().test_client(), self.token), "invite-gone")
        self.assertEqual(302, self.with_google(self.app().test_client(), email="wren.at.home@example.org").status_code,
                         "Google signs them in again by the email it bound")

    def test_an_invite_starts_only_from_the_welcome_pages_own_form(self):
        """Another site's link or form naming the invite begins nothing: a GET with it, a POST with another Origin, a
        POST with none. The invite is left to its person."""
        def ceremonies(cur):
            return cur.execute("SELECT COUNT(*) FROM ceremonies").fetchone()[0]
        browser = self.app().test_client()
        tries = {"a link": browser.get(START, base_url=REMOTE, query_string={"invite": self.token}),
                 "another site's form": self.from_the_welcome_page(browser, self.token, origin="https://evil.example.net"),
                 "a form of no site": browser.post(START, base_url=REMOTE, data={"invite": self.token}),
                 "another site's page with the header": browser.post(
                     START, base_url=REMOTE, data={"invite": self.token}, headers=dict(SIGNED, Origin="https://evil.example.net"))}
        for what, reply in tries.items():
            with self.subTest(what=what):
                self.assertEqual(403, reply.status_code)
                self.assertFalse([c for c in reply.headers.getlist("Set-Cookie") if c.startswith(auth.OIDC_COOKIE)])
        self.assertEqual(0, store.read(self.accounts, ceremonies), "nothing begun")
        self.assertEqual(302, self.with_google(browser, email="wren@example.org", query={"invite": self.token}).status_code)
        self.assertEqual("wren", self.me(browser).get_json()["login"])

    def test_two_browsers_with_one_invite_let_one_in(self):
        first, second = self.app().test_client(), self.app().test_client()
        _t, one = self.start(first, invite=self.token)
        _t, two = self.start(second, invite=self.token)
        self.assertEqual(302, self.back(first, one, self.google.grant(one, "wren@example.org")).status_code)
        self.said(self.back(second, two, self.google.grant(two, "wren.other@example.org", sub="77")), "invite-gone")
        self.assertEqual(401, self.me(second).status_code)

    def test_an_email_someone_else_has_is_refused_and_the_invite_kept(self):
        browser = self.app().test_client()
        self.said(self.with_google(browser, query={"invite": self.token}), "email-taken")
        self.assertEqual(accounts.EMAIL_TAKEN, self.sentence("email-taken"))
        self.assertEqual(302, self.with_google(browser, email="wren@example.org", query={"invite": self.token}).status_code)


class TheProviderAndItsSecret(GoogleDoor):
    def test_google_not_answering_is_a_sentence_never_a_500(self):
        browser = self.app().test_client()
        self.google.away = True
        self.said(browser.get(START, base_url=REMOTE), "away")
        self.google.away = False
        oidc.forget()   # oidc.AWAY_KEPT on: Google is asked again
        _t, asked = self.start(browser)
        code = self.google.grant(asked, "tamsin.holloway@example.org")
        self.google.away = True
        self.said(self.back(browser, asked, code), "away")
        self.assertEqual("Google did not answer just now. Try again in a minute.", self.sentence("away"))

    def test_google_away_is_asked_once_in_a_while_and_only_within_the_limits(self):
        asked = []
        ask = self.google.ask
        self.enterContext(mock.patch.object(https_json, "ask", lambda url, form=None, bearer=None, timeout=None: (
            asked.append(url), ask(url, form))[1]))
        self.google.away = True
        browser = self.app().test_client()
        for _ in range(3):
            self.said(browser.get(START, base_url=REMOTE), "away")
        self.assertEqual(1, len(asked), "a Google that did not answer is not asked again at every tap")
        oidc.forget()
        self.google.away = False
        stranger = {"X-Forwarded-For": "203.0.113.9"}
        for _ in range(accounts.BEGUN_LIMIT.failures):
            browser.get(START, base_url=REMOTE, headers=stranger)
        oidc.forget()
        asked.clear()
        self.said(browser.get(START, base_url=REMOTE, headers=stranger), "failed")
        self.assertEqual([], asked, "past the limits, Google is not asked")

    def test_the_secret_is_in_no_reply_and_no_log_record(self):
        records = []
        handler = logging.Handler(logging.DEBUG)
        handler.emit = records.append
        root = logging.getLogger()
        root.addHandler(handler)
        self.addCleanup(root.removeHandler, handler)
        level = root.level
        root.setLevel(logging.DEBUG)
        self.addCleanup(root.setLevel, level)
        self.enterContext(mock.patch.object(web, "SLOW_REQUEST_SECONDS", 0))   # every request logged as slow
        here = self.this_pc()
        replies = [self.set_google(), here.get("/api/accounts/sign-in-providers", base_url="http://localhost"),
                   self.set_google(secret=""),
                   here.post("/api/accounts/sign-in-providers", base_url="http://localhost",
                             json={"provider": "google", "client_id": "two words", "client_secret": SECRET})]
        shown = replies[1].get_json()
        self.assertEqual({"google": {"client_id": CLIENT_ID, "secret_set": True}}, shown["providers"])
        self.assertEqual([REMOTE + CALLBACK], shown["redirect_uris"])
        self.assertEqual(0, replies[2].get_json()["changed"], "an empty secret keeps the one set")
        self.assertEqual(400, replies[3].status_code)
        browser = self.app().test_client()
        replies.append(self.with_google(browser))
        replies.append(self.with_google(self.app().test_client(), email="stranger@example.org"))
        oidc.forget()
        self.google.away = True
        replies.append(self.app().test_client().get(START, base_url=REMOTE))
        for reply in replies:
            self.assertNotIn(SECRET, reply.get_data(as_text=True))
            self.assertNotIn(SECRET, str(reply.headers))
        self.assertTrue(records)
        self.assertEqual([], [r.getMessage() for r in records if SECRET in r.getMessage()])
        self.assertTrue([r for r in records if CALLBACK in r.getMessage()], "the slow callback was logged")
        self.assertEqual([], [r.getMessage() for r in records if "state=" in r.getMessage() or "code=" in r.getMessage()],
                         "no log holds the callback's code or state")
        with open(accounts.file_in(self.home.data), "rb") as handle:
            self.assertNotIn(SECRET.encode("ascii"), handle.read(), "the secret is not in the accounts file")

    def test_the_settings_are_this_pcs_and_the_admins_at_the_private_door_and_never_say_the_secret(self):
        """DECISIONS 2026-12-20: the admin signed in at the private door reads and sets them as this PC does (a recent
        sign-in asked for a write: tests/test_the_remote_door.py); a save with no client ID changes nothing."""
        browser = self.app().test_client()
        browser.post("/api/signin", base_url=REMOTE, headers=SIGNED, json={"login": "warden", "password": PASSWORD})
        reply = browser.post("/library/api/accounts/sign-in-providers", base_url=REMOTE, headers=SIGNED,
                             json={"provider": "google"})
        self.assertEqual(400, reply.status_code, "the save's own refusal, not the door's")
        reply = browser.get("/library/api/accounts/sign-in-providers", base_url=REMOTE)
        self.assertEqual((200, CLIENT_ID), (reply.status_code, reply.get_json()["providers"]["google"]["client_id"]))
        self.assertNotIn(SECRET, reply.get_data(as_text=True))
        self.assertEqual(CLIENT_ID, oidc.configured(os.path.dirname(self.accounts))["google"]["client_id"])

    def test_with_no_provider_set_there_is_no_button_and_the_start_refuses(self):
        removed = self.this_pc().post("/api/accounts/sign-in-providers/remove", base_url="http://localhost",
                                      json={"provider": "google"})
        self.assertEqual((1, {}), (removed.get_json()["changed"], removed.get_json()["providers"]))
        self.assertEqual({}, oidc.configured(os.path.dirname(self.accounts)))
        browser = self.app().test_client()
        self.assertEqual([], browser.get("/api/signin/providers", base_url=REMOTE).get_json()["providers"])
        self.said(browser.get(START, base_url=REMOTE))
        self.assertIsNone(browser.get_cookie(auth.OIDC_COOKIE, domain=HOST))

    def test_the_file_is_made_only_by_the_save(self):
        folder = os.path.dirname(self.accounts)
        os.remove(oauth_clients.file_of(folder))
        self.app().test_client().get("/api/signin/providers", base_url=REMOTE)
        self.this_pc().get("/api/accounts/sign-in-providers", base_url="http://localhost")
        self.assertFalse(os.path.exists(oauth_clients.file_of(folder)))

    def test_a_stranger_begins_only_the_limit_of_ceremonies(self):
        browser = self.app().test_client()
        headers = {"X-Forwarded-For": "203.0.113.9"}
        went = [browser.get(START, base_url=REMOTE, headers=headers).headers["Location"].startswith(AUTHORIZE)
                for _ in range(accounts.BEGUN_LIMIT.failures + 5)]
        self.assertEqual([True] * accounts.BEGUN_LIMIT.failures + [False] * 5, went)

    def test_next_is_a_path_of_this_site_only(self):
        for asked in ("//elsewhere.example.org/", "https://elsewhere.example.org/", "/\\elsewhere.example.org"):
            browser = self.app().test_client()
            reply = self.with_google(browser, query={"next": asked})
            self.assertEqual("/", reply.headers["Location"], asked)


if __name__ == "__main__":
    unittest.main()
