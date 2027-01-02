"""On a Linux server, secrets are sealed by the key file (Integration, I92; docs/plans/linux-install.md, L8).

What the owner lives through: TagPup runs in its container on a Linux server with the key given as a compose secret.
The owner sets the Google and Microsoft clients there and connects two Google accounts: every token and client secret
is kept sealed, and a token copied onto the other connection, or a secret onto the other client, opens nothing there.
A sign-in providers file carried over from an older TagPup, its secrets plain, is read as it is, never written on its
own, and sealed at its next save.
A key that is not there, or one TagPup must not trust (a link or a folder, not 32 bytes, readable by others, writable
by TagPup or TagPup running as root, a file lying on its folder's device rather than a secret mounted on its own),
refuses a connection before it begins, with the sentence that names the fix; a token kept is then neither opened nor
marked, and nothing plain is stored, but a connection is still removed, by the admin or with an admin lowered, its
token dropped unrevoked. The key lost and made again, each client shows its id and no secret set until the admin
pastes it again, and a save of one keeps the other as it was, so the first key put back opens it again.

Linux only (GitHub's ubuntu job): the key's modes are POSIX's; Windows' key is tests/test_the_key_file_on_windows.py's. A test
cannot mount a file on its own, so every test but the one of that refusal takes the key's mount as given
(sealing._mounted_alone). Google and Microsoft are faked in-process (tests/test_connecting_accounts.FakeServices).
Fictional names and example.org only.
"""
import base64
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from tagpup.core import sealing  # noqa: E402
from tagpup.services import accounts, connected_accounts, oauth_clients  # noqa: E402
from tagpup.store import gather  # noqa: E402
from test_connecting_accounts import CLIENTS, LOCAL, PASSWORD, SIGNED, Connecting  # noqa: E402

#: The real look at the key's mount, which every other test takes as given.
MOUNTED_ALONE = sealing._mounted_alone


def make_key(folder, mode=0o400, size=sealing.KEY_BYTES):
    """A key as set-up makes one: `size` random bytes at `folder`/tagpup-key, chmod `mode`. Its path."""
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, "tagpup-key")
    with open(path, "wb") as handle:
        handle.write(os.urandom(size))
    os.chmod(path, mode)
    return path


@unittest.skipUnless(sys.platform.startswith("linux"),
                     "the key's modes are POSIX's; Windows' key is test_the_key_file_on_windows's")
class OnALinuxServer(Connecting):
    def setUp(self):
        self.enterContext(mock.patch.object(sealing, "_mounted_alone", lambda found: True))
        self.enterContext(mock.patch.object(sealing, "KEY_FILE", None))
        self.secrets = tempfile.mkdtemp(prefix="tagpup_secrets_")   # outside the home, as the compose secret is
        self.addCleanup(shutil.rmtree, self.secrets, True)
        self.key = None
        self.given_a_key()
        super().setUp()
        self.folder = os.path.dirname(self.accounts)

    def given_a_key(self, **how):
        """A new key where the last one was, made as `how` says."""
        if self.key is not None and os.path.lexists(self.key):
            os.remove(self.key)
        self.key = sealing.KEY_FILE = make_key(self.secrets, **how)

    def stored(self):
        return gather.read(gather.file_in(self.home.data), lambda cursor: [tuple(row) for row in cursor.execute(
            "SELECT id, status, token FROM connected_accounts ORDER BY id")], [])

    def providers_file(self):
        with open(oauth_clients.file_of(self.folder), encoding="utf-8") as handle:
            return json.load(handle)

    def keep_providers_file(self, kept):
        with open(oauth_clients.file_of(self.folder), "w", encoding="utf-8") as handle:
            json.dump(kept, handle)

    def start_refused(self):
        """The page's Add account, refused: the sentence it is told."""
        reply = self.local.post("/api/connected/start", base_url=LOCAL, headers=SIGNED,
                                json={"service": "google", "next": "/library/workbench/#connected"})
        self.assertEqual(400, reply.status_code, reply.get_data(as_text=True))
        return reply.get_json()["error"]


class TheOwnerConnectsAccountsOnTheServer(OnALinuxServer):
    def test_each_token_is_sealed_for_its_connection(self):
        self.assertEqual("connected", self.connect(self.local, "google", "g-1001", "ada.warden@example.org")[1])
        self.assertEqual("connected", self.connect(self.local, "google", "g-2002", "ada.at.home@example.org")[1])
        (first, _, first_token), (second, _, second_token) = self.stored()
        for kept in (first_token, second_token):
            self.assertTrue(kept.startswith(sealing.TAG))
            for issued in self.services.issued:
                self.assertNotIn(issued.encode("ascii"), kept)
        # Two connections sealed with one key: each opens as its own, their nonces apart.
        nonce = slice(len(sealing.TAG), len(sealing.TAG) + sealing.NONCE_BYTES)
        self.assertNotEqual(first_token[nonce], second_token[nonce])
        for account_id in (first, second):
            self.assertIn(connected_accounts.access_token(self.home.data, account_id), self.services.tokens)
        # The first's token copied onto the second opens nothing there: the second is to sign in again.
        gather.write(gather.file_in(self.home.data), lambda conn: conn.execute(
            "UPDATE connected_accounts SET token = ? WHERE id = ?", (first_token, second)).rowcount)
        with self.assertRaises(connected_accounts.NotUsable):
            connected_accounts.access_token(self.home.data, second)
        self.assertEqual([(first, "connected"), (second, "needs_sign_in")], [row[:2] for row in self.stored()])

    def test_with_no_key_nothing_begins_and_a_token_kept_is_neither_opened_nor_marked(self):
        self.connect(self.local, "google", "g-1001", "ada.warden@example.org")
        before = self.stored()
        os.remove(self.key)
        self.assertEqual(sealing.NO_KEY % self.key, self.start_refused())
        with self.assertRaises(sealing.NoKey):
            connected_accounts.access_token(self.home.data, before[0][0])
        self.assertEqual(before, self.stored())

    def test_with_no_key_a_connection_is_still_removed_and_its_token_dropped(self):
        self.connect(self.local, "google", "g-1001", "ada.warden@example.org")
        self.connect(self.local, "google", "g-2002", "ada.at.home@example.org")
        (first, _, _), (second, _, _) = self.stored()
        other = accounts.add_person(self.accounts, "bram", "Bram Okafor").details["person_id"]
        accounts.accept_invite(self.accounts, accounts.invite(self.accounts, other).details["token"], PASSWORD, "test")
        self.assertEqual(1, accounts.set_admin(self.accounts, other, True, by=self.admin).changed)
        os.remove(self.key)
        # The admin's Remove: removed here, not revoked at Google (its token not opened), and said.
        answer = self.check(self.local.post("/api/connected/remove", base_url=LOCAL, headers=SIGNED,
                                            json={"id": first}))
        self.assertEqual((1, False, connected_accounts.NOT_CONFIRMED % "Google"),
                         (answer["changed"], answer["revoked"], answer["said"]))
        # The admin lowered by the other: their connection removed all the same (owner, 2026-12-20).
        lowered = accounts.set_admin(self.accounts, self.admin, False, by=other)
        self.assertEqual((1, 1), (lowered.changed, lowered.details["connections_removed"]))
        self.assertEqual([(first, "removed", None), (second, "removed", None)], self.stored())
        self.assertEqual([], self.services.revoked)

    def test_each_key_tagpup_must_not_trust_refuses_with_its_fix(self):
        os.remove(self.key)
        os.symlink(make_key(os.path.join(self.secrets, "elsewhere")), self.key)
        self.assertEqual(sealing.NOT_A_FILE % self.key, self.start_refused())
        os.remove(self.key)
        os.makedirs(self.key)
        self.assertEqual(sealing.NOT_A_FILE % self.key, self.start_refused())
        os.rmdir(self.key)
        for how, sentence in (({"size": 16}, sealing.NOT_32_BYTES), ({"mode": 0o440}, sealing.READ_BY_OTHERS),
                              ({"mode": 0o404}, sealing.READ_BY_OTHERS), ({"mode": 0o600}, sealing.WRITABLE)):
            self.given_a_key(**how)
            self.assertEqual(sentence % self.key, self.start_refused(), how)
        self.given_a_key()
        with mock.patch.object(os, "geteuid", lambda: 0):
            self.assertEqual(sealing.WRITABLE % self.key, self.start_refused())
        self.assertIsNone(sealing.refusal())
        self.assertEqual([], self.stored())

    def test_a_key_lying_on_its_folders_device_is_refused(self):
        with mock.patch.object(sealing, "_mounted_alone", MOUNTED_ALONE):
            self.assertEqual(sealing.ON_ITS_FOLDER % self.key, self.start_refused())
        self.assertEqual([], self.stored())


class TheProvidersFile(OnALinuxServer):
    EXPECTED = {name: {"client_id": client_id, "client_secret": secret} for name, (client_id, secret) in CLIENTS.items()}

    def test_plain_secrets_are_read_as_they_are_and_sealed_at_the_next_save(self):
        plain = {"version": 1, "providers": self.EXPECTED}
        self.keep_providers_file(plain)   # as an older TagPup kept it
        self.assertEqual(self.EXPECTED, oauth_clients.configured(self.folder))
        self.assertEqual(plain, self.providers_file(), "never written on its own")
        # Saved again: every secret sealed, the other client's too; one copied onto the other client opens nothing
        # there, whose secret is then not set.
        self.assertEqual(1, oauth_clients.save(self.folder, "google", CLIENTS["google"][0], "GOCSPX-another-0123",
                                               asker=None, accounts_file=self.accounts).changed)
        self.assertEqual("GOCSPX-another-0123", oauth_clients.configured(self.folder)["google"]["client_secret"])
        kept = self.providers_file()
        for _client_id, secret in CLIENTS.values():
            self.assertNotIn(secret, json.dumps(kept))
        self.assertEqual(2, kept["version"])
        self.assertEqual({"client_id", "sealed_secret"}, set(kept["providers"]["microsoft"]))
        self.assertEqual(self.EXPECTED["microsoft"], oauth_clients.configured(self.folder)["microsoft"])
        kept["providers"]["microsoft"]["sealed_secret"] = kept["providers"]["google"]["sealed_secret"]
        self.keep_providers_file(kept)
        self.assertEqual({"google"}, set(oauth_clients.configured(self.folder)))
        self.assertEqual({"google": {"client_id": CLIENTS["google"][0], "secret_set": True},
                          "microsoft": {"client_id": CLIENTS["microsoft"][0], "secret_set": False}},
                         oauth_clients.shown(self.folder))

    def test_the_key_made_again_a_save_of_one_client_keeps_the_other(self):
        sealed = self.providers_file()
        backup = os.path.join(self.secrets, "tagpup-key.backup")
        shutil.copy2(self.key, backup)
        self.given_a_key()   # the key lost and made again
        self.assertEqual({name: {"client_id": client_id, "secret_set": False} for name, (client_id, _) in CLIENTS.items()},
                         oauth_clients.shown(self.folder))
        self.assertEqual(1, oauth_clients.save(self.folder, "google", CLIENTS["google"][0], "GOCSPX-pasted-again-4567",
                                               asker=None, accounts_file=self.accounts).changed)
        self.assertEqual({"google": {"client_id": CLIENTS["google"][0], "secret_set": True},
                          "microsoft": {"client_id": CLIENTS["microsoft"][0], "secret_set": False}},
                         oauth_clients.shown(self.folder))
        self.assertEqual(sealed["providers"]["microsoft"], self.providers_file()["providers"]["microsoft"])
        # Removed, Google's client takes nothing of Microsoft's with it either.
        self.assertEqual(1, oauth_clients.remove(self.folder, "google", asker=None, accounts_file=self.accounts).changed)
        self.assertEqual({"microsoft": sealed["providers"]["microsoft"]}, self.providers_file()["providers"])
        # The first key put back (its backup, or a wrong key unmounted): Microsoft's secret opens again.
        os.remove(self.key)
        os.replace(backup, self.key)
        self.assertEqual({"microsoft": self.EXPECTED["microsoft"]}, oauth_clients.configured(self.folder))

    def test_with_no_key_a_plain_file_is_read_and_never_written(self):
        plain = {"version": 1, "providers": self.EXPECTED}
        self.keep_providers_file(plain)
        os.remove(self.key)
        self.assertEqual(self.EXPECTED, oauth_clients.configured(self.folder))   # nothing sealed in it to open
        with self.assertRaises(sealing.NoKey):
            oauth_clients.save(self.folder, "google", CLIENTS["google"][0], "GOCSPX-another-0123", asker=None,
                               accounts_file=self.accounts)
        self.assertEqual(plain, self.providers_file())

    def test_a_windows_seal_is_never_opened_by_the_key(self):
        dpapi_blob = bytes.fromhex("01000000d08c9ddf0115d1118c7a00c04fc297eb") + os.urandom(64)
        with self.assertRaises(sealing.Unsealable):
            sealing.unseal(dpapi_blob, sealing.CONNECTED_ACCOUNT, "1")
        kept = self.providers_file()
        kept["providers"]["google"] = {"client_id": CLIENTS["google"][0],
                                       "sealed_secret": base64.b64encode(dpapi_blob).decode("ascii")}
        self.keep_providers_file(kept)
        self.assertFalse(oauth_clients.shown(self.folder)["google"]["secret_set"])


if __name__ == "__main__":
    unittest.main()
