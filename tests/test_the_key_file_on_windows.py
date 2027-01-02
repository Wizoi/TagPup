"""On Windows, secrets are sealed by a key file too (Integration, I96; docs/plans/linux-install.md, L8w; owner, Q4: "Agree
with key file on both").

What the owner lives through: TagPup updated on their PC, whose connected accounts an older TagPup sealed by DPAPI and
whose sign-in providers file keeps its client secrets plain. Each connected account says it needs to be signed in
again (a DPAPI blob is never given to AES), once, and the admin reconnects it; the providers file is read as it is,
never rewritten on its own, and sealed at its next save. The desktop's key is made by TagPup on first need, once,
though two processes ask for it at once; a key cut short (not 32 bytes), one given to Users, or a folder where the key
should be refuses the connection before it begins, with the sentence naming the fix.

Windows only: the key's rights are Windows'. The key lives where KEY_VARIABLE names, a folder of this test's own
outside its home. Google and Microsoft are faked in-process (tests/test_connecting_accounts.FakeServices). Fictional
names and example.org only.
"""
import json
import os
import shutil
import sys
import tempfile
import threading
import unittest
import urllib.parse
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from tagpup.core import processes, sealing  # noqa: E402
from tagpup.services import connected_accounts, oauth_clients  # noqa: E402
from tagpup.store import gather  # noqa: E402
from test_connecting_accounts import CLIENTS, LOCAL, SIGNED, Connecting  # noqa: E402

#: The first bytes of every DPAPI blob (its version and provider), as an older TagPup stored a token on Windows.
DPAPI_BLOB = bytes.fromhex("01000000d08c9ddf0115d1118c7a00c04fc297eb")
USERS = "S-1-5-32-545"


@unittest.skipUnless(sys.platform == "win32", "the key's rights are Windows'; off Windows see test_on_linux_a_sealed_value")
class OnTheOwnersPC(Connecting):
    def setUp(self):
        self.secrets = tempfile.mkdtemp(prefix="tagpup_key_")   # outside the home, as the desktop's key is
        self.addCleanup(shutil.rmtree, self.secrets, True)
        self.key = os.path.join(self.secrets, "key", "tagpup-key")
        self.enterContext(mock.patch.dict(os.environ, {sealing.KEY_VARIABLE: self.key}))
        super().setUp()
        self.folder = os.path.dirname(self.accounts)

    def stored(self):
        return gather.read(gather.file_in(self.home.data), lambda cursor: [tuple(row) for row in cursor.execute(
            "SELECT id, status FROM connected_accounts ORDER BY id")], [])

    def providers_file(self):
        with open(oauth_clients.file_of(self.folder), encoding="utf-8") as handle:
            return json.load(handle)

    def start_refused(self):
        """The page's Add account, refused: the sentence it is told."""
        reply = self.local.post("/api/connected/start", base_url=LOCAL, headers=SIGNED,
                                json={"service": "google", "next": "/library/workbench/#connected"})
        self.assertEqual(400, reply.status_code, reply.get_data(as_text=True))
        return reply.get_json()["error"]


class TheOwnerReconnectsOnceAfterTheUpdate(OnTheOwnersPC):
    def test_a_token_sealed_by_dpapi_says_sign_in_again_and_a_reconnect_seals_it_by_the_key(self):
        self.connect(self.local, "google", "g-1001", "ada.warden@example.org")
        self.connect(self.local, "google", "g-2002", "ada.at.home@example.org")
        (first, _), (second, _) = self.stored()
        # As an older TagPup left them: each token a DPAPI blob.
        gather.write(gather.file_in(self.home.data), lambda conn: conn.execute(
            "UPDATE connected_accounts SET token = ?", (DPAPI_BLOB + os.urandom(64),)).rowcount)
        for account_id in (first, second):
            with self.assertRaises(connected_accounts.NotUsable):
                connected_accounts.access_token(self.home.data, account_id)
        self.assertEqual([(first, "needs_sign_in"), (second, "needs_sign_in")], self.stored())
        # Signed in again once, the first opens by the key again; the second still says so, nothing else asked.
        url = self.check(self.local.post("/api/connected/sign-in-again", base_url=LOCAL, headers=SIGNED,
                                         json={"id": first, "next": "/"}))["url"]
        asked = {key: values[0] for key, values in urllib.parse.parse_qs(urllib.parse.urlsplit(url).query).items()}
        code = self.services.grant(asked, "google", "g-1001", "ada.warden@example.org")
        self.assertEqual("signed-in-again", self.back(self.local, "google", asked, code)[1])
        self.assertTrue(self.sealed_token(first).startswith(sealing.TAG))
        self.assertIn(connected_accounts.access_token(self.home.data, first), self.services.tokens)
        self.assertEqual([(first, "connected"), (second, "needs_sign_in")], self.stored())

    def test_a_plain_providers_file_is_read_as_it_is_and_sealed_at_its_next_save(self):
        plain = {"version": 1, "providers": {name: {"client_id": client_id, "client_secret": secret}
                                             for name, (client_id, secret) in CLIENTS.items()}}
        with open(oauth_clients.file_of(self.folder), "w", encoding="utf-8") as handle:
            json.dump(plain, handle)
        expected = {name: entry for name, entry in plain["providers"].items()}
        self.assertEqual(expected, oauth_clients.configured(self.folder))
        self.assertTrue(all(entry["secret_set"] for entry in oauth_clients.shown(self.folder).values()))
        self.assertEqual(plain, self.providers_file())   # never written on its own
        self.assertEqual(1, oauth_clients.save(self.folder, "google", CLIENTS["google"][0], "GOCSPX-another-0123",
                                               asker=None, accounts_file=self.accounts).changed)
        kept = self.providers_file()
        self.assertEqual(2, kept["version"])
        for name in CLIENTS:
            self.assertEqual({"client_id", "sealed_secret"}, set(kept["providers"][name]))
        self.assertNotIn(CLIENTS["microsoft"][1], json.dumps(kept))
        self.assertEqual(CLIENTS["microsoft"][1], oauth_clients.configured(self.folder)["microsoft"]["client_secret"])


class TheDesktopsKey(OnTheOwnersPC):
    def test_made_once_though_two_ask_at_once_and_the_other_reads_it(self):
        self.assertTrue(os.path.isfile(self.key))   # made at the first save of a client, in setUp
        os.remove(self.key)
        keys, errors, start = [], [], threading.Barrier(4)

        def ask():
            start.wait()
            try:
                keys.append(sealing._key())
            except Exception as e:   # noqa: BLE001 - said by the assertion below
                errors.append(e)
        asking = [threading.Thread(target=ask) for _ in range(4)]
        for thread in asking:
            thread.start()
        for thread in asking:
            thread.join()
        self.assertEqual([], errors)
        self.assertEqual(4, len(keys))
        self.assertEqual(1, len(set(keys)))
        self.assertEqual(["tagpup-key"], os.listdir(os.path.dirname(self.key)))   # nothing left beside it
        with open(self.key, "rb") as handle:
            self.assertEqual(keys[0], handle.read())

    def test_a_key_cut_short_given_to_users_or_a_folder_refuses_with_its_fix(self):
        os.remove(self.key)
        with open(self.key, "wb") as handle:   # a make stopped part way, had it written at the key's name
            handle.write(os.urandom(16))
        self.assertEqual(sealing.WINDOWS_NOT_32_BYTES % self.key, self.start_refused())
        os.remove(self.key)
        self.assertIsNone(sealing.refusal())   # made again
        done = processes.run([os.path.join(os.environ["SYSTEMROOT"], "System32", "icacls.exe"), self.key, "/grant",
                              "*%s:R" % USERS], capture_output=True, text=True)
        self.assertEqual(0, done.returncode, done.stdout + done.stderr)
        self.assertEqual(sealing.WINDOWS_OTHERS % (self.key, USERS), self.start_refused())
        with self.assertRaises(sealing.NoKey):
            oauth_clients.configured(self.folder)
        os.remove(self.key)
        os.makedirs(self.key)
        self.assertEqual(sealing.WINDOWS_NOT_A_FILE % self.key, self.start_refused())
        self.assertEqual([], self.stored())


if __name__ == "__main__":
    unittest.main()
