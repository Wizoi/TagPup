"""Signing in with a passkey at the remote door (Integration, I27; docs/plans/passkeys-and-google-sign-in.md, cut 1).

What the family lives through: the owner invites a relative by link, the relative taps "Use a passkey" on their phone
and is signed in with no password, and later signs in on that phone, in a fresh browser, with Face ID; a person signed
in adds a passkey from the rail's menu, lists and removes their own. What must fail, with accounts.FAILED's sentence:
a disabled person's passkey, a ceremony answered twice (a double tap), an answer signed for another origin or relying
party, an expired ceremony, one person's passkey offered as another's, a cloned authenticator's count. The admin's
passkey, or invite by passkey, at the public door signs in capped: a contributor there, no admin route answered (owner,
2026-12-12). Two tabs' ceremonies at once both work, a server restarted between the options and the answer loses nothing, and an accounts file of
version 1 is brought to version 2 as the remote door starts, its people, passwords and sessions as they were.

The phone is a software authenticator made here with `cryptography` (P-256, the "none" attestation an iPhone sends), its
answers checked by the product's own py_webauthn; the deployment's one remote name carries its port, as the live one
does. Each test in a home of its own, through Flask's test client. Fictional names only.
"""
import base64
import datetime
import hashlib
import json
import os
import secrets
import struct
import sys
import unittest
from unittest import mock

import cbor2
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import own_home  # noqa: E402

from tagpup.core.result import Unavailable  # noqa: E402
from tagpup.runtime import Runtime  # noqa: E402
from tagpup.services import accounts  # noqa: E402
from tagpup.services import libraries as library_actions  # noqa: E402
from tagpup.store import accounts as store  # noqa: E402
from tagpup.web import app as web  # noqa: E402
from test_signing_in_with_google import AnOlderAccountsFile  # noqa: E402
from tagpup.web import auth, security  # noqa: E402

NAME = "photos.example.org:8443"
REMOTE = "https://" + NAME
RP_ID = "photos.example.org"
SIGNED = {"X-TagPup": "1"}
PASSWORD = "a long meadow walk"


def _b64url(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _unb64(text):
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


class Phone:
    """A software authenticator: one P-256 passkey per relying party it is asked to make, discoverable, its user
    verified. `synced` keeps the sign count at 0, as an iPhone's iCloud Keychain does; else it counts up."""

    def __init__(self, origin=REMOTE, synced=True):
        self.origin, self.synced = origin, synced
        self.key = ec.generate_private_key(ec.SECP256R1())
        self.credential_id = secrets.token_bytes(16)
        self.handle = b"999"   # a passkey this site never made names nobody it knows
        self.count = 0

    def _auth_data(self, rp_id, flags, attested=b""):
        return hashlib.sha256(rp_id.encode()).digest() + bytes([flags]) + struct.pack(">I", self.count) + attested

    def _client_data(self, kind, challenge, origin):
        return json.dumps({"type": kind, "challenge": challenge, "origin": origin or self.origin,
                           "crossOrigin": False}).encode()

    def create(self, options, origin=None, rp_id=None):
        """navigator.credentials.create()'s answer to the server's options, as the page sends it."""
        self.handle = _unb64(options["user"]["id"])
        numbers = self.key.public_key().public_numbers()
        cose = cbor2.dumps({1: 2, 3: -7, -1: 1, -2: numbers.x.to_bytes(32, "big"), -3: numbers.y.to_bytes(32, "big")})
        attested = bytes(16) + struct.pack(">H", len(self.credential_id)) + self.credential_id + cose
        flags = 0x01 | 0x04 | 0x40 | (0x18 if self.synced else 0)
        auth_data = self._auth_data(rp_id or options["rp"]["id"], flags, attested)
        client_data = self._client_data("webauthn.create", options["challenge"], origin)
        attestation = cbor2.dumps({"fmt": "none", "attStmt": {}, "authData": auth_data})
        return {"id": _b64url(self.credential_id), "rawId": _b64url(self.credential_id), "type": "public-key",
                "response": {"clientDataJSON": _b64url(client_data), "attestationObject": _b64url(attestation),
                             "transports": ["internal"]},
                "clientExtensionResults": {}, "authenticatorAttachment": "platform"}

    def get(self, options, origin=None, rp_id=None, handle=None):
        """navigator.credentials.get()'s answer to the server's options: its passkey, signed."""
        if not self.synced:
            self.count += 1
        flags = 0x01 | 0x04 | (0x18 if self.synced else 0)
        auth_data = self._auth_data(rp_id or options["rpId"], flags)
        client_data = self._client_data("webauthn.get", options["challenge"], origin)
        signature = self.key.sign(auth_data + hashlib.sha256(client_data).digest(), ec.ECDSA(hashes.SHA256()))
        return {"id": _b64url(self.credential_id), "rawId": _b64url(self.credential_id), "type": "public-key",
                "response": {"clientDataJSON": _b64url(client_data), "authenticatorData": _b64url(auth_data),
                             "signature": _b64url(signature), "userHandle": _b64url(handle or self.handle)},
                "clientExtensionResults": {}, "authenticatorAttachment": "platform"}


def confirmed(client, base=REMOTE, password=PASSWORD):
    """`client`'s session confirmed it's them by `password`, as the page's box does before a passkey is added or removed
    (accounts._passkeys_proven: a sign-in alone is no confirm). Raises when refused."""
    reply = client.post("/api/account/confirm", base_url=base, headers=SIGNED, json={"password": password})
    if reply.status_code != 200:
        raise AssertionError("the confirm: %s" % reply.get_data(as_text=True))
    return client


def confirmed_by_passkey(client, phone, base=REMOTE):
    """`client`'s session confirmed it's them by `phone`'s passkey of the private address, as the box's Use a passkey
    does. Raises when refused."""
    began = client.post("/api/account/confirm/passkey/options", base_url=base, headers=SIGNED, json={}).get_json()
    reply = client.post("/api/account/confirm/passkey", base_url=base, headers=SIGNED,
                        json={"ceremony": began.get("ceremony"), "credential": phone.get(began["options"])})
    if reply.status_code != 200:
        raise AssertionError("the confirm by passkey: %s" % reply.get_data(as_text=True))
    return client


def admin_by_passkey(private, public, base, password=PASSWORD):
    """`public`, a browser at the public door, signed in as the admin the one way the admin may be there: by a
    passkey (owner, 2026-12-18), which `private`, the admin's session at the private door under the same name `base`,
    adds first, confirming it's them by `password`. Raises when either step is refused."""
    phone = Phone(origin=base)
    confirmed(private, base, password)
    began = private.post("/api/passkeys/options", base_url=base, headers=SIGNED, json={}).get_json()
    added = private.post("/api/passkeys/add", base_url=base, headers=SIGNED, json={
        "ceremony": began.get("ceremony"), "credential": phone.create(began["options"]), "name": "Phone"})
    asked = public.post("/api/signin/passkey/options", base_url=base, headers=SIGNED, json={}).get_json()
    reply = public.post("/api/signin/passkey", base_url=base, headers=SIGNED,
                        json={"ceremony": asked["ceremony"], "credential": phone.get(asked["options"])})
    if (added.status_code, reply.status_code) != (200, 200):
        raise AssertionError("the admin's passkey: %s, %s" % (added.get_data(as_text=True), reply.get_data(as_text=True)))
    return public


class PasskeyDoor(unittest.TestCase):
    def setUp(self):
        self.home = own_home.for_test(self)
        self.enterContext(mock.patch.dict(os.environ, {"TAGPUP_REMOTE_HOSTS": NAME}))
        self.enterContext(accounts.cheap_hashing_for_tests())
        accounts.forget_limits()
        self.addCleanup(accounts.forget_limits)
        self.accounts = accounts.file_in(self.home.data)
        self.admin = accounts.make_first_admin(self.accounts, "warden", "Ada Warden", PASSWORD).details["person_id"]
        self.runtime = Runtime()

    def app(self):
        """A server's remote door, as it starts: a second call is the server restarted."""
        made = web.create_app(runtime=self.runtime, door=security.REMOTE_DOOR)
        made.testing = True
        return made

    def browser(self, app=None):
        return (app or self.app()).test_client()

    def post(self, client, route, body=None):
        reply = client.post(route, base_url=REMOTE, headers=SIGNED, json=body or {})
        return reply.status_code, reply.get_json()

    def invited(self, login="tamsin"):
        made = accounts.add_person(self.accounts, login, login.title() + " Holloway", grants={"library.db": "viewer"})
        return made.details["person_id"], accounts.invite(self.accounts, made.details["person_id"]).details["token"]

    def welcome(self, client, token, phone, name="iPhone"):
        status, began = self.post(client, "/api/welcome/passkey/options", {"token": token})
        self.assertEqual(200, status, began)
        return self.post(client, "/api/welcome/passkey", {"token": token, "ceremony": began["ceremony"],
                                                          "credential": phone.create(began["options"]), "name": name})

    def sign_in(self, client, phone, **answer):
        status, began = self.post(client, "/api/signin/passkey/options")
        self.assertEqual(200, status, began)
        return self.post(client, "/api/signin/passkey",
                         {"ceremony": began["ceremony"], "credential": phone.get(began["options"], **answer)})

    def signed_in_with_password(self, login):
        """A browser signed in as `login` that confirmed it's them since, as one adding a passkey has."""
        client = self.browser()
        status, said = self.post(client, "/api/signin", {"login": login, "password": PASSWORD})
        self.assertEqual(200, status, said)
        return confirmed(client)

    def me(self, client):
        return client.get("/api/me", base_url=REMOTE)

    def refused(self, answer):
        status, said = answer
        self.assertEqual(400, status, said)
        self.assertEqual(accounts.FAILED, said["error"])


class TheRelativeInvitedByLink(PasskeyDoor):
    def test_a_relative_accepts_the_invite_with_a_passkey_then_signs_in_on_that_phone_with_face_id(self):
        person, token = self.invited()
        phone = Phone()
        status, said = self.welcome(self.browser(), token, phone)
        self.assertEqual(200, status, said)
        listed = {row["id"]: row for row in accounts.people(self.accounts)}
        self.assertEqual((False, 1), (listed[person]["has_password"], listed[person]["passkeys"]),
                         "accepted with a passkey, the person has no password and one passkey")
        # Later, a fresh browser on that phone, the server restarted since: Face ID alone signs them in.
        fresh = self.browser()
        status, said = self.sign_in(fresh, phone)
        self.assertEqual(200, status, said)
        self.assertIsNotNone(fresh.get_cookie("__Host-tagpup", domain=RP_ID), "the session's cookie is set")
        self.assertEqual("tamsin", self.me(fresh).get_json()["login"])
        status, _said = self.sign_in(self.browser(), phone)
        self.assertEqual(200, status, "a synced passkey's count stays 0, and 0 after 0 signs in")
        kinds = [(kind, detail) for _at, _who, kind, _address, detail, *_ in accounts.events(self.accounts, person)]
        self.assertIn(("passkey added", "iPhone, from an invite"), kinds)
        self.assertEqual(["by passkey"] * 3, [detail for kind, detail in kinds if kind == "signed in"])

    def test_the_invite_accepted_by_passkey_cannot_be_accepted_again(self):
        _person, token = self.invited()
        self.assertEqual(200, self.welcome(self.browser(), token, Phone())[0])
        status, said = self.post(self.browser(), "/api/welcome/passkey/options", {"token": token})
        self.assertEqual((400, accounts.INVITE_GONE), (status, said["error"]))
        status, said = self.post(self.browser(), "/api/welcome", {"token": token, "password": "another meadow walk"})
        self.assertEqual((400, accounts.INVITE_GONE), (status, said["error"]))

    def test_a_double_tap_on_use_a_passkey_makes_two_ceremonies_and_the_second_answer_of_one_is_refused(self):
        _person, token = self.invited()
        client, phone = self.browser(), Phone()
        _s, first = self.post(client, "/api/welcome/passkey/options", {"token": token})
        _s, second = self.post(client, "/api/welcome/passkey/options", {"token": token})
        answer = {"token": token, "ceremony": first["ceremony"], "credential": phone.create(first["options"])}
        self.assertEqual(200, self.post(client, "/api/welcome/passkey", answer)[0])
        self.refused(self.post(client, "/api/welcome/passkey", answer))
        status, said = self.post(client, "/api/welcome/passkey", {"token": token, "ceremony": second["ceremony"],
                                                                  "credential": Phone().create(second["options"])})
        self.assertEqual((400, accounts.INVITE_GONE), (status, said["error"]))


class APersonAddsTheirOwnPasskeys(PasskeyDoor):
    def setUp(self):
        super().setUp()
        self.person, token = self.invited("rowena")
        accounts.accept_invite(self.accounts, token, PASSWORD, "test")

    def add(self, client, phone, name="iPhone"):
        status, began = self.post(client, "/api/passkeys/options")
        self.assertEqual(200, status, began)
        return self.post(client, "/api/passkeys/add", {"ceremony": began["ceremony"],
                                                       "credential": phone.create(began["options"]), "name": name})

    def test_a_phone_registers_then_signs_in_on_a_fresh_browser_after_a_restart(self):
        signed = self.signed_in_with_password("rowena")
        phone = Phone()
        status, began = self.post(signed, "/api/passkeys/options")
        self.assertEqual(RP_ID, began["options"]["rp"]["id"], "the relying party is the remote name without its port")
        self.assertEqual("required", began["options"]["authenticatorSelection"]["residentKey"])
        self.assertEqual("required", began["options"]["authenticatorSelection"]["userVerification"])
        restarted = self.browser(self.app())   # the server restarted between the options and the answer
        restarted.set_cookie("__Host-tagpup", signed.get_cookie("__Host-tagpup", domain=RP_ID).value, domain=RP_ID)
        status, said = self.post(restarted, "/api/passkeys/add", {"ceremony": began["ceremony"],
                                                                  "credential": phone.create(began["options"]),
                                                                  "name": "Rowena's iPhone"})
        self.assertEqual((200, 1), (status, said["changed"]), said)
        listed = signed.get("/api/passkeys", base_url=REMOTE).get_json()["passkeys"]
        self.assertEqual(["Rowena's iPhone"], [row["name"] for row in listed])
        fresh = self.browser()
        status, began = self.post(fresh, "/api/signin/passkey/options")
        self.assertNotIn("allowCredentials", {key for key, value in began["options"].items() if value},
                         "a discoverable passkey: no login typed, no credential named")
        self.assertEqual("required", began["options"]["userVerification"])
        status, said = self.post(fresh, "/api/signin/passkey", {"ceremony": began["ceremony"],
                                                                "credential": phone.get(began["options"])})
        self.assertEqual(200, status, said)
        self.assertEqual("rowena", self.me(fresh).get_json()["login"])

    def test_the_owner_twenty_minutes_after_signing_in_is_asked_to_confirm_before_adding_a_passkey(self):
        """A session stolen (or left open) must not add a passkey, which Sign out everywhere would leave behind: asked
        409 `confirm`, with the ways the owner may confirm by (the page's box), never 401 (the pages' sign-out); a
        confirm counts for ten minutes."""
        start = datetime.datetime.now(datetime.timezone.utc)
        at = lambda minutes: mock.patch.object(accounts, "_now", lambda: start + datetime.timedelta(minutes=minutes))
        with at(0):
            owner = self.signed_in_with_password("warden")
        with at(20):
            status, said = self.post(owner, "/api/passkeys/options")
        self.assertEqual((409, accounts.CONFIRM_TO_ADD_A_PASSKEY, True, ["password"]),
                         (status, said["error"], said["confirm"], said["ways"]))
        with at(9):
            status, began = self.post(owner, "/api/passkeys/options")
        self.assertEqual(200, status, "nine minutes after confirming, a passkey may be begun")
        with at(11):
            status, said = self.post(owner, "/api/passkeys/add", {"ceremony": began["ceremony"],
                                                                  "credential": Phone().create(began["options"])})
        self.assertEqual((409, accounts.CONFIRM_TO_ADD_A_PASSKEY), (status, said["error"]),
                         "and must be answered within ten")
        self.assertEqual([], accounts.passkeys_of(self.accounts, self.admin))
        with at(20):
            again = self.signed_in_with_password("warden")
            self.assertEqual(200, self.add(again, Phone())[0], "confirmed again, the owner adds one")
        self.assertEqual(1, len(accounts.passkeys_of(self.accounts, self.admin)))

    def test_a_person_lists_and_removes_only_their_own_and_never_their_last_way_in(self):
        signed = self.signed_in_with_password("rowena")
        self.assertEqual(200, self.add(signed, Phone())[0])
        other, token = self.invited("odile")
        odile, odiles = self.browser(), Phone()
        self.assertEqual(200, self.welcome(odile, token, odiles)[0])
        theirs = accounts.passkeys_of(self.accounts, other)[0]["id"]
        self.assertEqual((200, 0), (lambda s, r: (s, r["changed"]))(*self.post(signed, "/api/passkeys/remove",
                                                                                 {"id": theirs})))
        self.assertEqual(1, len(accounts.passkeys_of(self.accounts, other)), "another's passkey is not removed")
        mine = accounts.passkeys_of(self.accounts, self.person)[0]["id"]
        self.assertEqual(1, self.post(signed, "/api/passkeys/remove", {"id": mine})[1]["changed"])
        self.assertEqual([], accounts.passkeys_of(self.accounts, self.person))
        # A person with no password keeps their last passkey.
        refused = self.post(confirmed_by_passkey(odile, odiles), "/api/passkeys/remove", {"id": theirs})
        self.assertEqual((400, accounts.LAST_WAY_IN), (refused[0], refused[1]["error"]))
        kinds = [kind for _at, _who, kind, _a, _d, *_ in accounts.events(self.accounts, self.person)]
        self.assertEqual(["passkey added", "passkey removed"], [kind for kind in kinds if kind.startswith("passkey")])

    def test_a_new_invite_removes_the_persons_passkeys_so_a_lost_phone_no_longer_signs_in(self):
        phone = Phone()
        self.add(self.signed_in_with_password("rowena"), phone)
        accounts.invite(self.accounts, self.person)
        self.assertEqual([], accounts.passkeys_of(self.accounts, self.person))
        self.refused(self.sign_in(self.browser(), phone))

    def test_two_tabs_ceremonies_at_once_both_work(self):
        phone = Phone()
        self.add(self.signed_in_with_password("rowena"), phone)
        first, second = self.browser(), self.browser()
        _s, one = self.post(first, "/api/signin/passkey/options")
        _s, two = self.post(second, "/api/signin/passkey/options")
        answer_two, answer_one = phone.get(two["options"]), phone.get(one["options"])
        self.assertEqual(200, self.post(second, "/api/signin/passkey", {"ceremony": two["ceremony"],
                                                                         "credential": answer_two})[0])
        self.assertEqual(200, self.post(first, "/api/signin/passkey", {"ceremony": one["ceremony"],
                                                                        "credential": answer_one})[0])

    def test_a_challenge_answered_twice_is_refused(self):
        phone = Phone()
        self.add(self.signed_in_with_password("rowena"), phone)
        client = self.browser()
        _s, began = self.post(client, "/api/signin/passkey/options")
        answer = {"ceremony": began["ceremony"], "credential": phone.get(began["options"])}
        self.assertEqual(200, self.post(client, "/api/signin/passkey", answer)[0])
        self.refused(self.post(self.browser(), "/api/signin/passkey", answer))
        _s, again = self.post(client, "/api/signin/passkey/options")
        self.refused(self.post(client, "/api/signin/passkey", {"ceremony": again["ceremony"],
                                                               "credential": answer["credential"]}))

    def test_an_answer_for_another_origin_or_relying_party_is_refused(self):
        phone = Phone()
        self.add(self.signed_in_with_password("rowena"), phone)
        self.refused(self.sign_in(self.browser(), phone, origin="https://photos.example.org.evil.example"))
        self.refused(self.sign_in(self.browser(), phone, origin="https://photos.example.org"))
        self.refused(self.sign_in(self.browser(), phone, rp_id="evil.example"))
        self.assertEqual(200, self.sign_in(self.browser(), phone)[0])
        status, began = self.post(self.signed_in_with_password("rowena"), "/api/passkeys/options")
        status, said = self.post(self.signed_in_with_password("rowena"), "/api/passkeys/add",
                                 {"ceremony": began["ceremony"],
                                  "credential": Phone(origin="https://evil.example").create(began["options"])})
        self.assertEqual((400, accounts.PASSKEY_NOT_ADDED), (status, said["error"]),
                         "adding a passkey says its own sentence, not the sign-in's")

    def test_the_relying_party_is_the_configured_name_the_request_came_by(self):
        named = "photos.example.org, photos.example.org:8443, pond.example.org:443"
        with mock.patch.dict(os.environ, {"TAGPUP_REMOTE_HOSTS": named}):
            party = auth.relying_party("photos.example.org:8443")
            pond = auth.relying_party("pond.example.org:443")
        self.assertEqual((RP_ID, ("https://photos.example.org", "https://photos.example.org:8443")),
                         (party.id, party.origins), "the name with and without its port is one site")
        self.assertEqual(("pond.example.org", ("https://pond.example.org",)), (pond.id, pond.origins))
        reply = self.browser().post("/api/signin/passkey/options", base_url="https://elsewhere.example.org",
                                    headers=SIGNED, json={})
        self.assertEqual(403, reply.status_code, "a Host not named is refused by the door before any ceremony")

    def test_an_expired_ceremony_is_refused(self):
        phone = Phone()
        self.add(self.signed_in_with_password("rowena"), phone)
        client = self.browser()
        _s, began = self.post(client, "/api/signin/passkey/options")
        later = datetime.datetime.now(datetime.timezone.utc) + accounts.CEREMONY_LIFETIME + datetime.timedelta(seconds=5)
        with mock.patch.object(accounts, "_now", lambda: later):
            self.refused(self.post(client, "/api/signin/passkey", {"ceremony": began["ceremony"],
                                                                   "credential": phone.get(began["options"])}))

    def test_a_disabled_persons_passkey_fails(self):
        phone = Phone()
        self.add(self.signed_in_with_password("rowena"), phone)
        accounts.disable(self.accounts, self.person)
        self.refused(self.sign_in(self.browser(), phone))
        failed = [detail for _at, _w, kind, _a, detail, *_ in accounts.events(self.accounts, self.person) if kind == "failed"]
        self.assertEqual(["passkey: disabled"], failed)

    def test_one_persons_passkey_cannot_sign_in_as_another(self):
        phone = Phone()
        self.add(self.signed_in_with_password("rowena"), phone)
        self.refused(self.sign_in(self.browser(), phone, handle=str(self.admin).encode()))
        self.refused(self.sign_in(self.browser(), Phone()))   # a passkey this site never made

    def test_a_cloned_counting_authenticator_is_refused(self):
        phone = Phone(synced=False)
        self.add(self.signed_in_with_password("rowena"), phone)
        self.assertEqual(200, self.sign_in(self.browser(), phone)[0])
        phone.count -= 1   # its clone, one use behind
        self.refused(self.sign_in(self.browser(), phone))

    def test_unknown_passkeys_count_against_the_address(self):
        stranger = self.browser()
        for _attempt in range(accounts.ADDRESS_LIMIT.failures):
            self.refused(self.sign_in(stranger, Phone()))
        status, said = self.post(stranger, "/api/signin/passkey/options")
        self.assertEqual((400, accounts.FAILED), (status, said["error"]), "the address is locked out")


class AStrangerAskingForOptions(PasskeyDoor):
    """Each passkey options request before a sign-in writes a ceremony row: one address, or many, cannot fill the file."""
    def from_(self, client, route, address, body=None):
        reply = client.post(route, base_url=REMOTE, headers={**SIGNED, "X-Forwarded-For": address}, json=body or {})
        return reply.status_code, reply.get_json()

    def pending(self):
        return store.read(self.accounts, lambda cur: cur.execute(
            "SELECT COUNT(*) FROM ceremonies WHERE used_at IS NULL").fetchone()[0])

    def test_three_hundred_requests_from_one_address_begin_only_its_limit(self):
        client = self.browser()
        answers = [self.from_(client, "/api/signin/passkey/options", "203.0.113.7") for _ in range(300)]
        self.assertEqual([200] * accounts.BEGUN_LIMIT.failures, [status for status, _ in answers[:30]])
        self.assertEqual({(400, accounts.BUSY)}, {(status, said["error"]) for status, said in answers[30:]})
        answers = [self.from_(client, "/api/welcome/passkey/options", "203.0.113.7", {"token": "x"}) for _ in range(3)]
        self.assertEqual({(400, accounts.BUSY)}, {(s, said["error"]) for s, said in answers}, "the invite's too")
        self.assertEqual(30, self.pending(), "nothing written past the limit")
        self.assertEqual(200, self.from_(client, "/api/signin/passkey/options", "198.51.100.4")[0],
                         "a relative at another address still begins one")

    def test_many_addresses_fill_no_more_than_the_pending_cap_and_expired_ones_make_room(self):
        self.enterContext(mock.patch.object(accounts, "PENDING_CEREMONIES", 40))   # the cap's rule, in fewer requests
        client = self.browser()
        statuses = [self.from_(client, "/api/signin/passkey/options", "10.0.%d.%d" % divmod(n, 250))[0]
                    for n in range(accounts.PENDING_CEREMONIES + 20)]
        self.assertEqual([200] * accounts.PENDING_CEREMONIES + [400] * 20, statuses)
        self.assertEqual(accounts.PENDING_CEREMONIES, self.pending())
        signed_in = self.signed_in_with_password("warden")
        self.assertEqual(200, self.post(signed_in, "/api/passkeys/options")[0],
                         "a signed-in person's own ceremony is held apart from the cap of those of no person")
        self.assertEqual(accounts.PENDING_CEREMONIES + 1, self.pending())
        later = datetime.datetime.now(datetime.timezone.utc) + accounts.CEREMONY_LIFETIME + datetime.timedelta(seconds=5)
        with mock.patch.object(accounts, "_now", lambda: later):
            self.assertEqual(200, self.from_(client, "/api/signin/passkey/options", "198.51.100.4")[0])
        self.assertEqual(1, self.pending(), "the expired ones were removed as the next was begun")


class ThePublicDoorAndItsOwnName(PasskeyDoor):
    """The admin reaches the remote door at photos.example.org:8443; family the public door at pond.example.org."""
    POND = "https://pond.example.org"

    def setUp(self):
        super().setUp()
        self.enterContext(mock.patch.dict(os.environ, {"TAGPUP_REMOTE_HOSTS": NAME + ", pond.example.org"}))
        library_actions.create(self.home.library("library.db"))   # an admin's route names a library

    def public(self):
        made = web.create_app(runtime=self.runtime, door=security.REMOTE_DOOR, public=True)
        made.testing = True
        return made.test_client()

    def at_pond(self, client, route, body=None):
        reply = client.post(route, base_url=self.POND, headers=SIGNED, json=body or {})
        return reply.status_code, reply.get_json()

    def capped_at_pond(self, client):
        """The admin's session at the public door: a contributor, told so, and no admin route answers it."""
        me = client.get("/api/me", base_url=self.POND).get_json()
        self.assertEqual((False, True), (me["admin"], me["capped"]))
        self.assertEqual(403, client.get("/library/api/accounts", base_url=self.POND).status_code)

    def test_an_admins_passkey_signs_in_capped_at_the_public_door_and_as_the_admin_at_the_remote_door(self):
        """The owner on their phone at the family address signs in with Face ID: contributor powers only there."""
        admin = self.signed_in_with_password("warden")
        _s, began = self.post(admin, "/api/passkeys/options")
        phone = Phone(origin=self.POND)
        laptop = Phone()
        self.assertEqual(200, self.post(admin, "/api/passkeys/add", {"ceremony": began["ceremony"],
                                                                     "credential": laptop.create(began["options"])})[0])
        private = self.browser()
        self.assertEqual(200, self.sign_in(private, laptop)[0], "the admin's passkey at the remote door")
        me = self.me(private).get_json()
        self.assertEqual((True, False), (me["admin"], me["capped"]))
        self.assertEqual(200, private.get("/library/api/accounts", base_url=REMOTE).status_code)
        # The same key, as if made for the public door's name: signed in there, as a contributor.
        phone.key, phone.credential_id, phone.handle = laptop.key, laptop.credential_id, laptop.handle
        client = self.public()
        _s, asked = self.at_pond(client, "/api/signin/passkey/options")
        status, said = self.at_pond(client, "/api/signin/passkey", {"ceremony": asked["ceremony"],
                                                                     "credential": phone.get(asked["options"])})
        self.assertEqual(200, status, said)
        self.capped_at_pond(client)

    def test_an_admins_invite_accepted_with_a_passkey_at_the_public_door_signs_in_capped(self):
        token = accounts.invite(self.accounts, self.admin).details["token"]
        client, phone = self.public(), Phone(origin=self.POND)
        status, began = self.at_pond(client, "/api/welcome/passkey/options", {"token": token})
        self.assertEqual(200, status, began)
        status, said = self.at_pond(client, "/api/welcome/passkey", {
            "token": token, "ceremony": began["ceremony"], "credential": phone.create(began["options"])})
        self.assertEqual(200, status, said)
        self.capped_at_pond(client)

    def test_a_passkey_made_for_one_doors_name_is_refused_at_the_other(self):
        person, token = self.invited()
        client, phone = self.public(), Phone(origin=self.POND)
        _s, began = self.at_pond(client, "/api/welcome/passkey/options", {"token": token})
        self.assertEqual("pond.example.org", began["options"]["rp"]["id"])
        self.assertEqual(200, self.at_pond(client, "/api/welcome/passkey", {
            "token": token, "ceremony": began["ceremony"], "credential": phone.create(began["options"])})[0])
        _s, asked = self.at_pond(self.public(), "/api/signin/passkey/options")
        self.assertEqual(200, self.at_pond(self.public(), "/api/signin/passkey", {
            "ceremony": asked["ceremony"], "credential": phone.get(asked["options"])})[0], "at its own door it signs in")
        # At the remote door, the assertion made for the public door's name: refused.
        self.refused(self.sign_in(self.browser(), phone, rp_id="pond.example.org", origin=self.POND))


class AVersionOneAccountsFile(AnOlderAccountsFile):
    def test_the_remote_door_upgrades_a_version_one_file_leaving_its_people_passwords_and_sessions(self):
        home = own_home.for_test(self)
        self.enterContext(mock.patch.dict(os.environ, {"TAGPUP_REMOTE_HOSTS": NAME}))
        self.enterContext(accounts.cheap_hashing_for_tests())
        path = accounts.file_in(home.data)
        with self.of_version(1):   # the version-1 code's own making
            accounts.make_first_admin(path, "warden", "Ada Warden", PASSWORD)
            made = accounts.add_person(path, "tamsin", "Tamsin Holloway",
                                       grants={"library.db": "viewer"}).details["person_id"]
            hashed = accounts.hash_password(PASSWORD)
            store.write(path, lambda conn: store.set_password(conn, made, hashed, "2026-12-11T09:00:00Z"))
            tokens = [accounts.sign_in(path, login, PASSWORD, "remote").details["token"]
                      for login in ("warden", "tamsin", "tamsin")]

        def rows(cur):
            return (cur.execute("SELECT id, login, password_hash, password_changed_at FROM people ORDER BY id").fetchall(),
                    cur.execute("SELECT token_hash, person_id, expires_at FROM sessions ORDER BY token_hash").fetchall())
        with self.of_version(1):
            before = store.read(path, rows)
        with self.assertRaises(Unavailable):
            accounts.people(path)   # read() asks for the current version
        web.create_app(runtime=Runtime())   # this PC's door alone, no remote door bound
        self.assertEqual(before, store.read(path, rows))
        self.assertEqual(["warden", "tamsin", "tamsin"], [accounts.session(path, token).login for token in tokens])
        self.assertEqual(200, web.create_app(runtime=Runtime(), door=security.REMOTE_DOOR).test_client().post(
            "/api/signin", base_url=REMOTE, headers=SIGNED, json={"login": "tamsin", "password": PASSWORD}).status_code)
        self.assertIsNone(accounts.upgrade(path), "a second start finds it done")


if __name__ == "__main__":
    unittest.main()
