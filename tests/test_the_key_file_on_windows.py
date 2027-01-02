"""On Windows, secrets are sealed by a key file too (Integration, I96; docs/plans/linux-install.md, L8w; owner, Q4: "Agree
with key file on both").

What the owner lives through: TagPup updated on their PC, whose connected accounts an older TagPup sealed by DPAPI and
whose sign-in providers file keeps its client secrets plain. Each connected account says it needs to be signed in
again (a DPAPI blob is never given to AES), once, and the admin reconnects it; the providers file is read as it is,
never rewritten on its own, and sealed at its next save. The desktop's key is made by TagPup on first need under
%LOCALAPPDATA%, once, though two processes ask for it at once (one that finds it short as the other writes it waits for
it); a key cut short (not 32 bytes), one given to Users, or a folder where the key should be refuses the connection
before it begins, with the sentence naming the fix. An elevated TagPup's key, owned by Administrators, is its own still.

On a server the key is the installer's: Install-TagPup.ps1 makes <Tools>\\key with rights of its own (Administrators
and SYSTEM full control, the service's account read, no Users), install_app.py --service makes the key in it once and
keeps it on every run after, the ps1's reset of <Tools> passes the folder by and its own run puts a right given since
back, and the host names the key to its server (TAGPUP_KEY). A -NoService rehearsal's key is read by the account
running the installer, whose window the host runs in, never granted to the service. A server whose host names no key
(a host older than the key) is refused with the fix, never given the desktop's; a server's key that grants the server
a write is refused. The ps1's part runs as its own functions, taken from the
script, in a folder of this test's own: the whole installer's runs are tests/server_installer.py's.

Windows only: the key's rights are Windows'. A test's key is its home's (tagpup.config.own_home_environment), never the
owner's %LOCALAPPDATA%. Google and Microsoft are faked in-process (tests/test_connecting_accounts.FakeServices).
Fictional names and example.org only.
"""
import contextlib
import json
import os
import re
import shutil
import sys
import tempfile
import threading
import time
import types
import unittest
import urllib.parse
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import own_home  # noqa: E402
from tagpup import deploy  # noqa: E402
from tagpup.core import processes, sealing  # noqa: E402
from tagpup.deploy import host  # noqa: E402
from tagpup.services import connected_accounts, oauth_clients  # noqa: E402
from tagpup.store import gather  # noqa: E402
from test_connecting_accounts import CLIENTS, LOCAL, SIGNED, Connecting  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
#: The first bytes of every DPAPI blob (its version and provider), as an older TagPup stored a token on Windows.
DPAPI_BLOB = bytes.fromhex("01000000d08c9ddf0115d1118c7a00c04fc297eb")
USERS = "S-1-5-32-545"
SYSTEM, ADMINISTRATORS = sealing.WINDOWS_TRUSTED
ICACLS = os.path.join(os.environ.get("SYSTEMROOT", r"C:\Windows"), "System32", "icacls.exe")
POWERSHELL = os.path.join(os.environ.get("SYSTEMROOT", r"C:\Windows"), "System32", "WindowsPowerShell", "v1.0",
                          "powershell.exe")
INSTALLER = os.path.join(ROOT, "scripts", "Install-TagPup.ps1")
#: What the ps1's key folder is set by, taken from the script as it is: its functions, and the values they read.
FUNCTIONS = ("Say", "Get-Name", "Stop-Install", "Invoke-Program", "New-Security", "Test-Ours", "Set-Tools",
             "Get-KeyReader", "New-KeySecurity", "Set-KeyFolder")
VALUES = ("$Owner = ", "$Trusted = ", "$Granted = ", "$KeyIn, $KeyName = ")


def icacls(*args):
    done = processes.run([ICACLS] + list(args), capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stdout + done.stderr
    return done


@unittest.skipUnless(sys.platform == "win32", "the key's rights are Windows'; off Windows see test_on_linux_a_sealed_value")
class OnTheOwnersPC(Connecting):
    def setUp(self):
        super().setUp()   # its first save of a client makes the home's key
        self.key = os.environ[sealing.KEY_VARIABLE]
        self.assertEqual(os.path.join(self.home.root, sealing.KEY_FOLDER, sealing.KEY_NAME), self.key,
                         "a test's key is its home's, never the owner's")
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
    """The installed app's own: no TAGPUP_KEY, the key under %LOCALAPPDATA% (here a folder of this test's own)."""

    def setUp(self):
        super().setUp()
        local = tempfile.mkdtemp(prefix="tagpup_localappdata_")
        self.addCleanup(shutil.rmtree, local, True)
        self.enterContext(mock.patch.dict(os.environ, {"LOCALAPPDATA": local}))
        del os.environ[sealing.KEY_VARIABLE]
        self.key = sealing.key_file()
        self.assertEqual(os.path.join(local, "TagPup", "key", "tagpup-key"), self.key)

    def test_made_once_though_two_ask_at_once_and_the_other_reads_it(self):
        self.assertFalse(os.path.exists(self.key))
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

    def test_one_that_finds_the_key_short_as_the_other_writes_it_waits_for_it(self):
        self.assertIsNone(sealing.refusal())   # made, with TagPup's own rights
        with open(self.key, "r+b") as handle:   # as the other process left it between its create and its write
            whole = handle.read()
            handle.truncate(0)
        looked = []

        def written(_seconds):   # the other process's write, done while this one waits for it
            looked.append(True)
            with open(self.key, "r+b") as handle:
                handle.write(whole)
        with mock.patch.object(sealing, "time", types.SimpleNamespace(monotonic=time.monotonic, time=time.time,
                                                                       sleep=written)):
            self.assertEqual(whole, sealing._key(), "waited for, never refused with 'remove it'")
        self.assertEqual([True], looked)

    def test_a_short_key_stamped_ahead_of_the_clock_is_waited_for_no_longer_than_one_being_made(self):
        os.makedirs(os.path.dirname(self.key))
        with open(self.key, "wb") as handle:   # a make stopped part way while the PC's clock was ahead
            handle.write(os.urandom(16))
        ahead = time.time() + 3600
        os.utime(self.key, (ahead, ahead))
        clock = [0.0]

        def slept(seconds):
            clock[0] += seconds
            self.assertLess(clock[0], sealing.MAKING_SECONDS + 1, "waiting past the time a make takes")
        with mock.patch.object(sealing, "time", types.SimpleNamespace(monotonic=lambda: clock[0], time=time.time,
                                                                       sleep=slept)):
            self.assertEqual(sealing.WINDOWS_NOT_32_BYTES % self.key, sealing.refusal())

    def test_a_key_cut_short_given_to_users_or_a_folder_refuses_with_its_fix(self):
        os.makedirs(os.path.dirname(self.key))
        with open(self.key, "wb") as handle:   # a make stopped part way, had it written at the key's name
            handle.write(os.urandom(16))
        long_ago = time.time() - 3600   # ... an hour ago: no process is writing it
        os.utime(self.key, (long_ago, long_ago))
        self.assertEqual(sealing.WINDOWS_NOT_32_BYTES % self.key, self.start_refused())
        os.remove(self.key)
        self.assertIsNone(sealing.refusal())   # made again
        icacls(self.key, "/grant", "*%s:R" % USERS)
        self.assertEqual(sealing.WINDOWS_OTHERS % (self.key, USERS), self.start_refused())
        os.remove(self.key)
        os.makedirs(self.key)
        self.assertEqual(sealing.WINDOWS_NOT_A_FILE % self.key, self.start_refused())
        self.assertEqual([], self.stored())


@unittest.skipUnless(sys.platform == "win32", "a server's key on Windows; a container's is its compose secret")
class TheServersKey(unittest.TestCase):
    """A Windows server's key: Install-TagPup.ps1's folder, install_app.py's key, the host's variable."""

    def setUp(self):
        self.home = own_home.for_test(self, prefix="server_key_")
        self.tools = os.path.join(os.path.realpath(self.home.root), "tools")
        self.folder = os.path.join(self.tools, deploy.KEY_FOLDER)
        self.key = os.path.join(self.folder, deploy.KEY_NAME)
        self.service = host.service_sid("TagPup")

    def set_by_the_installer(self, *steps):
        """The ps1's own functions and values, run in PowerShell over this test's tools folder: (what it said, {path:
        (protected, {SID: (rights, inherited)})} of the key's folder and everything in it)."""
        with open(INSTALLER, encoding="utf-8") as handle:
            script = handle.read()
        taken = []
        for start in tuple("function %s" % name for name in FUNCTIONS) + VALUES:   # a value may call one
            found = re.search(r"^%s" % re.escape(start), script, re.M)
            self.assertIsNotNone(found, "the installer's %s moved" % start)
            depth, end = 0, found.start()
            for end in range(found.start(), len(script)):   # to the end of its line, its braces closed
                depth += {"{": 1, "}": -1}.get(script[end], 0)
                if script[end] == "\n" and depth == 0:
                    break
            taken.append(script[found.start():end])
        read = ("foreach ($path in @(@(Get-Item -LiteralPath '%s') + @(Get-ChildItem -LiteralPath '%s' -Force))) {"
                " $acl = Get-Acl -LiteralPath $path.FullName; 'RIGHTS|{0}|{1}' -f $path.FullName, "
                "$acl.AreAccessRulesProtected; foreach ($rule in $acl.GetAccessRules($true, $true, "
                "[Security.Principal.SecurityIdentifier])) { 'RULE|{0}|{1}|{2}|{3}' -f $path.FullName, "
                "$rule.IdentityReference.Value, [int]$rule.FileSystemRights, $rule.IsInherited } }") % (
            self.folder, self.folder)
        run = "\n".join(["$ErrorActionPreference = 'Stop'", "Set-StrictMode -Version 3",
                         "$Tools = '%s'" % self.tools, "$AccountSid = '%s'" % self.service,
                         "$Account = 'NT SERVICE\\TagPup'", "$NoService = $false", "$put = @()"] + taken + list(steps)
                        + [read])
        path = os.path.join(self.home.root, "set-key-folder.ps1")
        with open(path, "w", encoding="utf-8-sig") as handle:
            handle.write(run)
        done = processes.run([POWERSHELL, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", path],
                             capture_output=True, text=True, timeout=120)
        self.assertEqual(0, done.returncode, done.stdout + done.stderr)
        rights = {}
        for line in done.stdout.splitlines():
            kind, _, rest = line.partition("|")
            if kind == "RIGHTS":
                where, protected = rest.rsplit("|", 1)
                rights[where] = (protected == "True", {})
            elif kind == "RULE":
                where, sid, mask, inherited = rest.rsplit("|", 3)
                rights[where][1][sid] = (int(mask), inherited == "True")
        return done.stdout, rights

    def as_the_service(self):
        """The key read as the service reads it: its account this process's, and this test's account (the owner of what
        an unelevated run makes, the ps1's $Owner) standing where an elevated install's Administrators stands."""
        test_account = sealing._me(*sealing._windows())
        stack = contextlib.ExitStack()
        stack.enter_context(mock.patch.dict(os.environ, {sealing.KEY_VARIABLE: self.key}))
        stack.enter_context(mock.patch.object(sealing, "_me", lambda *_: self.service))
        stack.enter_context(mock.patch.object(sealing, "WINDOWS_TRUSTED", sealing.WINDOWS_TRUSTED + (test_account,)))
        return stack

    def test_the_names_are_one_in_the_package_the_host_and_the_installer(self):
        self.assertEqual((sealing.KEY_FOLDER, sealing.KEY_NAME, sealing.KEY_VARIABLE),
                         (deploy.KEY_FOLDER, deploy.KEY_NAME, deploy.KEY_VARIABLE))
        with open(INSTALLER, encoding="utf-8") as handle:
            self.assertIn("$KeyIn, $KeyName = '%s', '%s'" % (deploy.KEY_FOLDER, deploy.KEY_NAME), handle.read())
        machine = types.SimpleNamespace(doors={})
        given = host.environment(os.path.join(self.home.root, "app"), self.home.root, machine, self.tools,
                                 {"SYSTEMROOT": os.environ["SYSTEMROOT"]}, container=False)
        self.assertEqual(self.key, given[sealing.KEY_VARIABLE], "the server reads the installer's key")
        self.assertEqual((deploy.UNDER_HOST, "1"), (sealing.UNDER_HOST, given[sealing.UNDER_HOST]))
        contained = host.environment(os.path.join(self.home.root, "app"), self.home.root, machine, self.tools, {},
                                     container=True)
        self.assertNotIn(sealing.KEY_VARIABLE, contained, "a container's key is its compose secret")
        # The installer's key is made on the base Python, which holds no cryptography: sealing imports it at use.
        done = processes.run([sys.executable, "-I", "-c", "import sys; sys.modules['cryptography'] = None; "
                              "sys.path.insert(0, %r); import tagpup.config; from tagpup.core import sealing; "
                              "print(sealing.put_installers_key.__name__)" % ROOT],
                             capture_output=True, text=True, timeout=60)
        self.assertEqual(("put_installers_key", 0), (done.stdout.strip(), done.returncode), done.stderr)

    def test_the_installer_makes_the_key_once_in_its_own_folder_and_keeps_it_on_every_run_after(self):
        with self.assertRaises(sealing.NoKey) as refused:   # an Install-TagPup.ps1 older than this release ran it
            sealing.put_installers_key(self.key)
        self.assertIn("its folder, which Install-TagPup.ps1 makes, is not there", str(refused.exception))
        said, rights = self.set_by_the_installer("Set-Tools", "Set-KeyFolder")
        self.assertIn("key          %s  (made now" % self.folder, said)
        protected, entries = rights[self.folder][0], dict(rights[self.folder][1])
        self.assertTrue(protected, "the key's folder inherits nothing of <Tools>'")
        self.assertEqual(0x120089, entries.pop(self.service)[0], "the service's account reads it alone")
        self.assertEqual({SYSTEM, ADMINISTRATORS}, {SYSTEM, ADMINISTRATORS} & set(entries))
        self.assertNotIn(USERS, entries)
        self.assertEqual({0x1F01FF}, {mask for mask, _ in entries.values()}, "the ones <Tools> trusts, full control")

        self.assertEqual("made", sealing.put_installers_key(self.key))
        with open(self.key, "rb") as handle:
            made = handle.read()
        self.assertEqual(sealing.KEY_BYTES, len(made))
        with self.as_the_service():
            self.assertEqual(made, sealing._key(), "what the service reads")
        self.assertEqual("kept", sealing.put_installers_key(self.key), "run again: never made anew")

        # A right given since, on the key and on a program: the reset of <Tools> passes the key by, as it is ...
        os.makedirs(os.path.join(self.tools, "gh"))
        planted = os.path.join(self.tools, "gh", "gh.exe")
        with open(planted, "wb") as handle:   # as a run of the installer puts it
            handle.write(b"gh")
        icacls(self.key, "/grant", "*%s:R" % USERS)
        icacls(planted, "/grant", "*%s:F" % USERS)
        with self.as_the_service():
            self.assertEqual(sealing.WINDOWS_OTHERS % (self.key, USERS), sealing.refusal(), "refused meanwhile")
        _, again = self.set_by_the_installer("Set-Tools")
        self.assertEqual(rights[self.folder], again[self.folder], "the key's folder never reset to <Tools>' rights")
        self.assertIn(USERS, again[self.key][1], "the key passed by")
        self.assertNotIn(USERS, icacls(planted).stdout, "every other thing in <Tools> reset")
        # ... and the key's folder, set again, puts it back: its entries the folder's alone.
        said, again = self.set_by_the_installer("Set-KeyFolder")
        self.assertIn("key          %s  (set again" % self.folder, said)
        self.assertEqual(rights[self.folder], again[self.folder])
        self.assertEqual(set(rights[self.folder][1]), set(again[self.key][1]))
        self.assertTrue(all(inherited for _, inherited in again[self.key][1].values()), again[self.key])
        with self.as_the_service():
            self.assertEqual(made, sealing._key(), "the key is never made anew or removed, and read again")

    def test_a_rehearsals_key_is_read_by_the_account_running_the_installer_never_granted_to_the_service(self):
        me = sealing._me(*sealing._windows())   # the account a -NoService run and its host's window run as
        said, rights = self.set_by_the_installer("$NoService = $true", "Set-Tools", "Set-KeyFolder")
        self.assertIn("key          %s  (made now" % self.folder, said)
        entries = rights[self.folder][1]
        self.assertNotIn(self.service, entries, "a rehearsal has no service")
        self.assertIn(me, entries)
        self.assertEqual({SYSTEM, ADMINISTRATORS, me}, set(entries))
        self.assertEqual("made", sealing.put_installers_key(self.key))
        with open(self.key, "rb") as handle:
            made = handle.read()
        # The rehearsal's server, as its host starts it: its own account, no stand-in.
        with mock.patch.dict(os.environ, {sealing.KEY_VARIABLE: self.key, sealing.UNDER_HOST: "1"}):
            self.assertIsNone(sealing.refusal())
            self.assertEqual(made, sealing._key())
        _, again = self.set_by_the_installer("$NoService = $true", "Set-KeyFolder")
        self.assertEqual(rights[self.folder], again[self.folder], "run again, the same rights")

    def test_a_server_whose_host_names_no_key_is_refused_with_the_fix_never_given_the_desktops(self):
        local = os.path.join(self.home.root, "localappdata")
        os.makedirs(local)
        with mock.patch.dict(os.environ, {"LOCALAPPDATA": local, sealing.UNDER_HOST: "1"}):
            os.environ.pop(sealing.KEY_VARIABLE, None)   # a host older than the key: it names none
            self.assertEqual(sealing.WINDOWS_HOST_NAMES_NONE, sealing.refusal())
            with self.assertRaises(sealing.NoKey):
                sealing.seal(b"a token", sealing.CONNECTED_ACCOUNT, "1")
        self.assertEqual([], os.listdir(local), "no second key made in the service's profile")

    def test_a_key_owned_by_another_may_let_tagpup_change_it_on_the_desktop_never_on_a_server(self):
        os.makedirs(self.folder)
        with open(self.key, "wb") as handle:
            handle.write(os.urandom(sealing.KEY_BYTES))
        # Owned by this test's account, standing where an elevated make's Administrators stands; TagPup's account
        # given full control, as `_make` gives it: LOCAL SERVICE stands in for it (icacls names only an account this
        # PC knows, which NT SERVICE\TagPup is not until the service is registered).
        test_account, tagpups = sealing._me(*sealing._windows()), "S-1-5-19"
        icacls(self.key, "/inheritance:r", "/grant:r", "*%s:F" % SYSTEM, "*%s:F" % ADMINISTRATORS,
               "*%s:F" % test_account, "*%s:F" % tagpups)
        with mock.patch.dict(os.environ, {sealing.KEY_VARIABLE: self.key}), \
                mock.patch.object(sealing, "_me", lambda *_: tagpups), \
                mock.patch.object(sealing, "WINDOWS_TRUSTED", sealing.WINDOWS_TRUSTED + (test_account,)):
            with mock.patch.dict(os.environ, {sealing.UNDER_HOST: "0"}):
                self.assertIsNone(sealing.refusal(), "an elevated TagPup's own key, its own still")
            with mock.patch.dict(os.environ, {sealing.UNDER_HOST: "1"}):
                self.assertEqual(sealing.WINDOWS_WRITABLE % self.key, sealing.refusal(),
                                 "the installer's key the server may change")

    def test_a_key_left_short_is_made_again_and_a_folder_at_its_name_is_refused(self):
        os.makedirs(self.folder)
        with open(self.key, "wb") as handle:   # an install stopped part way through its write
            handle.write(os.urandom(5))
        self.assertEqual("made", sealing.put_installers_key(self.key))
        self.assertEqual(sealing.KEY_BYTES, os.path.getsize(self.key))
        os.remove(self.key)
        os.makedirs(self.key)
        with self.assertRaises(sealing.NoKey) as refused:
            sealing.put_installers_key(self.key)
        self.assertEqual(sealing.WINDOWS_NOT_A_FILE % self.key, str(refused.exception))


if __name__ == "__main__":
    unittest.main()
