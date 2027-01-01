"""On a Linux server TagPup runs only as its own user, never root, with no privilege to gain (Integration, I89;
docs/plans/linux-install.md, J1; owner, Q13: "A").

What the owner lives through: TagPup's container is started from a compose file the owner edited by hand, its `user:`
made root and a capability added. The host refuses before it opens anything in the installed folder or starts a
program, and so does an install, with one sentence naming the account it was started as and, for each reason, the
compose file's line that fixes it (`user:`, `no-new-privileges`, `cap_drop`). Started as the compose file gives it,
TagPup's own uid in the photos group, no capability, no new privileges and the runtime's seccomp filter, the installed
folder and the home its own, it runs. The judge reads each fact itself (tagpup.deploy.account.posix_facts: the ids,
prctl, /proc/self/status, the folders' owners), never from the arguments or the environment, and a fact it cannot
read (/proc not mounted, prctl not answering, a folder not there) refuses, never allows.

Each refusal is judged on facts the test gives; one read is of this process's own /proc/self/status, against the
kernel's own NoNewPrivs line. Runs on GitHub's Linux job only; on Windows it skips.
"""
import io
import os
import re
import sys
import unittest
from contextlib import redirect_stdout
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import own_home  # noqa: E402

from tagpup.deploy import account, host  # noqa: E402
from tagpup.deploy import install as installs  # noqa: E402
from tagpup.deploy import release  # noqa: E402

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import install_app  # noqa: E402

#: TagPup's uid and gid as the compose file gives them (the NAS apps' 568:568), and the photos group the owner makes.
TAGPUP, PHOTOS = 568, 1100
#: The version the tools folder's host is.
OWN = "20270101-101000-aaaaaaaaaaaa"


def volume(path, owner=TAGPUP):
    """A folder judged as a named volume of the compose file gives it: `owner`'s, 0755, on the server's own disk."""
    return account.Folder(path, owner, 0o755 if owner is not None else None, "ext4" if owner is not None else None)


def started(**changed):
    """The facts of TagPup started as the compose file gives it, its folders `app` and `home`, changed as `changed`."""
    facts = account.PosixFacts(uids=(TAGPUP,) * 3, gids=(TAGPUP,) * 3, groups=(TAGPUP, PHOTOS), no_new_privs=1,
                               cap_eff=0, cap_bnd=0, seccomp=2, owners=(volume("/app"), volume("/data")),
                               interfaces=("lo", "eth0"), cards=())
    return facts._replace(**changed)


@unittest.skipUnless(sys.platform.startswith("linux"), "a Linux server's ids, capabilities and /proc")
class TheServiceAccountOnLinux(unittest.TestCase):
    def setUp(self):
        self.home = own_home.for_test(self, prefix="account_")
        self.app = os.path.join(self.home.root, "app")
        self.here = os.path.join(self.home.root, "tools", host.HOST)
        os.makedirs(os.path.join(self.here, OWN))
        os.makedirs(self.app)
        with open(os.path.join(self.here, host.CODE), "w", encoding="utf-8") as handle:
            handle.write(OWN)
        self.arguments = ["--installed", self.app, "--home", self.home.root, "--port", "8091", "--tools",
                          os.path.dirname(self.here)]

    def bootstrap(self, facts=None):
        """start.py's judge and what it printed: (the code folder to run, or None refused; the output)."""
        with redirect_stdout(io.StringIO()) as out, mock.patch.object(host.processes, "run") as ran, \
                mock.patch.object(host.processes, "start") as began:
            code = host.bootstrap(self.here, self.arguments, facts=facts)
        self.assertEqual([], ran.mock_calls + began.mock_calls, "no program started")
        return code, out.getvalue()

    def test_started_as_the_compose_file_gives_it_tagpup_runs_and_installs(self):
        self.assertIsNone(account.posix_refusal(started()))
        self.assertEqual((os.path.join(self.here, OWN), ""), self.bootstrap(started()))
        self.assertIsNone(installs.refusal(started()))

    def test_install_apps_early_ask_judges_the_folders_it_installs_into(self):
        """`install_app.py --release`, started as the compose file gives it, is not refused before install()."""
        def read(folders=()):
            return started(owners=tuple(volume(folder) for folder in folders))
        with mock.patch.object(account, "posix_facts", read), redirect_stdout(io.StringIO()) as out:
            install_app.main(["--release", "latest", "--to", self.app, "--home", self.home.root])
        self.assertIn("Nothing was installed", out.getvalue(), "no machine.json here")
        self.assertNotIn("was started as", out.getvalue())

    def test_a_compose_file_edited_to_root_with_a_capability_added_is_refused_naming_each_fix(self):
        edited = started(uids=(0, 0, 0), gids=(0, 0, 0), groups=(0,), cap_eff=0x400, cap_bnd=0x400)
        code, said = self.bootstrap(edited)
        self.assertIsNone(code, "refused: nothing in the installed folder run")
        self.assertIn("Refused: TagPup was started as uid 0, gid 0 (groups 0)", said)
        for fix in ("it is root: the compose file's `user:`", "`cap_drop: [ALL]`, and no `cap_add`"):
            self.assertIn(fix, said)
        self.assertEqual(said.split("Refused: ", 1)[1].strip().rstrip("."), installs.refusal(edited))
        with self.assertRaisesRegex(release.ReleaseRefused, "it is root"):   # before the zip is opened
            installs.install(self.app, self.home.root, os.path.join(self.home.root, "none.zip"), "cpu", facts=edited)

    def test_each_way_out_of_tagpups_own_user_is_refused_with_its_fix(self):
        for case, facts, said in (
                ("root", started(uids=(0, 0, 0)), "it is root: the compose file's `user:` names TagPup's own uid"),
                ("root's gid", started(gids=(0, 0, 0)), "uid, gid or group 0, root's: the compose file's `user:`"),
                ("root's group added", started(groups=(TAGPUP, 0)), "`group_add` name no 0"),
                ("a set-uid program", started(uids=(1000, TAGPUP, TAGPUP)),
                 "real, effective and saved uids differ (1000, 568, 568): it is started as its own user, never "
                 "through a set-uid program"),
                ("new privileges to gain", started(no_new_privs=0), "`security_opt: [no-new-privileges:true]`"),
                ("a capability", started(cap_eff=0x2000), "holds capabilities (CapEff 2000, CapBnd 0): the compose "
                                                          "file's `cap_drop: [ALL]`"),
                ("the bounding set kept", started(cap_bnd=0x1ffffffffff), "(CapEff 0, CapBnd 1ffffffffff)"),
                ("no seccomp filter", started(seccomp=0), "no seccomp filter holds it (Seccomp 0)"),
                ("a strict seccomp mode", started(seccomp=1), "(Seccomp 1)"),
                ("an app volume another's", started(owners=(volume("/app", 1000), volume("/data"))),
                 "/app is owned by uid 1000, not TagPup's: its volume is given to TagPup's uid (chown 568)"),
                ("a home volume root's", started(owners=(volume("/app"), volume("/data", 0))), "/data is owned by uid 0")):
            with self.subTest(case):
                why = account.posix_refusal(facts)
                self.assertIsNotNone(why)
                self.assertTrue(why.startswith("TagPup was started as uid %d, gid %d" % (facts.uids[1],
                                                                                        facts.gids[1])), why)
                self.assertIn(said, why)
                self.assertEqual(0, why.count("; "), "one reason: %s" % why)
                self.assertIsNone(self.bootstrap(facts)[0])
        kept = account.posix_refusal(started(uids=(TAGPUP, TAGPUP, 0)))   # a saved uid of root, kept to go back to
        self.assertIn("a uid, gid or group 0", kept)
        self.assertIn("uids differ (568, 568, 0)", kept)

    def test_a_fact_that_cannot_be_read_refuses(self):
        for case, facts, said in (
                ("/proc not mounted", started(cap_eff=None, cap_bnd=None, seccomp=None),
                 "its capabilities (CapEff and CapBnd of /proc/self/status) could not be read"),
                ("prctl not answering", started(no_new_privs=None), "PR_GET_NO_NEW_PRIVS) could not be read"),
                ("a folder not there", started(owners=(volume("/app", None), volume("/data"))),
                 "the owner of /app could not be read"),
                ("no folder judged", started(owners=()),
                 "the owners of the installed folder and the home could not be read")):
            with self.subTest(case):
                self.assertIn(said, account.posix_refusal(facts))
        with mock.patch.object(account, "PROC_STATUS", os.path.join(self.home.root, "no-proc", "status")):
            read = account.posix_facts((self.app,))
        self.assertEqual((None, None, None), (read.cap_eff, read.cap_bnd, read.seccomp), "none read: none taken as 0")
        self.assertIn("could not be read", account.posix_refusal(read))
        with mock.patch.object(account.ctypes, "CDLL", side_effect=OSError("no libc")):
            self.assertIsNone(account.posix_facts().no_new_privs)
        gone = account.posix_facts((os.path.join(self.home.root, "gone"),))
        self.assertIn("could not be read", account.posix_refusal(gone))

    def test_the_facts_are_this_processs_own_never_the_arguments_or_the_environment(self):
        """One real read: the ids, prctl's answer against the kernel's NoNewPrivs line, the capabilities and seccomp
        mode as /proc/self/status says them, and the folder this test made owned by its euid."""
        with open("/proc/self/status", encoding="ascii") as handle:
            status = handle.read()

        def line(key):
            found = re.search(r"^%s:\s*(\S+)" % key, status, re.MULTILINE)
            return found.group(1) if found else None
        with mock.patch.dict(os.environ, {"TAGPUP_UID": "568", "CapBnd": "0", "SECCOMP": "2"}):
            facts = account.posix_facts((self.app, self.home.root))
        self.assertEqual((os.getresuid(), os.getresgid(), tuple(os.getgroups())), facts[:3])
        if line("NoNewPrivs") is not None:   # the kernel's own line (Linux 4.10 and later) against prctl's answer
            self.assertEqual(int(line("NoNewPrivs")), facts.no_new_privs)
        self.assertEqual((int(line("CapEff"), 16), int(line("CapBnd"), 16), int(line("Seccomp"))),
                         (facts.cap_eff, facts.cap_bnd, facts.seccomp))
        self.assertEqual(((self.app, os.geteuid()), (self.home.root, os.geteuid())),
                         tuple((folder.path, folder.owner) for folder in facts.owners))
        if account.posix_refusal(facts) is None:
            self.skipTest("this process runs as TagPup would: the refusal of a runner is not seen here")
        code, said = self.bootstrap()   # judged on its own read, the arguments naming no fact
        self.assertIsNone(code)
        self.assertIn("Refused: TagPup was started as uid %d" % os.geteuid(), said)


if __name__ == "__main__":
    unittest.main()
