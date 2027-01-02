"""I77: the service that runs a release install's server is set up for WinSW in the tools folder, nothing installed
(scripts/install_app.py --service; docs/plans/server-install-and-updates.md, U4 and "The service installs itself").

Into a tools folder of the test's own home holding the programs its server runs: a dry run writes nothing; --apply puts
the host's bootstrap (start.py and the host's files) in <tools>\\host, WinSW's exe in <tools>\\service only when its
SHA-256 is the pinned one (other bytes refused, nothing written), and WinSW's XML beside it -- the host as the program
on the base Python, run in <tools>\\host, restarted on failure, its logs rolled by size in the installed folder, a stop
given time for the host to have its server finish, the repository, the channel and the SID of the service's own
account -- naming only the paths it was given; run again beside the running service, it leaves WinSW's exe there. The
installed folder and the home are only named: given absent, neither exists afterwards. The owner's own installed
TagPup is refused. A tools folder a program is not in is refused with nothing written (I81). No service is
installed, no account made, nothing downloaded, and no text a release ships tells an administrator to run WinSW's
install.

I84: the service's account is named by the SID Windows gives NT SERVICE\\TagPup; the XML's command, run as it says by
an account that is not the service's, is refused before anything in the installed folder is made. On a domain
controller the XML names the gMSA the installer read from the domain (--account, --account-sid, both or neither, a
domain account's SID, never a rehearsal's), its SID the one the host runs as.
"""
import functools
import hashlib
import os
import re
import socket
import subprocess
import sys
import unittest
from unittest import mock
from xml.etree import ElementTree

TESTS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TESTS)
sys.path.insert(0, TESTS)
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import code_snapshot  # noqa: E402
import install_app  # noqa: E402
import own_home  # noqa: E402

sys.path.insert(0, ROOT)
from tagpup.core import processes, serving  # noqa: E402
from tagpup import deploy  # noqa: E402
from tagpup.deploy import host as hosts  # noqa: E402

VERSION = "20261227-101100-aaaaaaaaaaaa"
FAKE_WINSW = b"MZ a stand-in for WinSW's exe"
FAKE_SHA256 = hashlib.sha256(FAKE_WINSW).hexdigest()
REPO = "example-owner/tagpup"
#: As `sc.exe showsid` printed them on 2026-12-29: NT SERVICE\TagPup's SID, and NT SERVICE\TrustedInstaller's.
TAGPUP_SID = "S-1-5-80-3199705602-2397356259-3658175422-271674979-2736414741"
TRUSTED_INSTALLER_SID = "S-1-5-80-956008885-3418522649-1831038044-1853292631-2271478464"
#: A text that tells someone to run WinSW's own install (an exe's `install` command): WinSW run so as an
#: administrator writes its log where the service's account writes.
EXE_INSTALL = re.compile(r"\.exe\W{0,2}\s+install\b", re.I)


def never_download(url, take, hosts=None):
    raise AssertionError("a test downloads nothing: %s" % url)


class TheService(unittest.TestCase):
    def setUp(self):
        self.home = own_home.for_test(self, prefix="service_")
        self.installed = os.path.join(self.home.root, "app")   # the service's account's: never made here
        self.winsw = os.path.join(self.home.root, "WinSW-x64.exe")
        with open(self.winsw, "wb") as handle:
            handle.write(FAKE_WINSW)
        self.said = []
        self.tools = os.path.join(self.home.root, "programs")   # each program in its folder there (the installer's)
        for name, folder in hosts.PROGRAMS:
            os.makedirs(os.path.join(self.tools, folder), exist_ok=True)
            with open(os.path.join(self.tools, folder, name + ".exe"), "wb") as handle:
                handle.write(b"MZ a stand-in for " + name.encode())
        run, gh = processes.run, os.path.join(self.tools, "gh", "gh.exe")

        def trusted_root(args, **kwargs):   # the stand-in gh gives a trust root; any other program runs
            if args[0] == gh:
                return subprocess.CompletedProcess(args, 0, "{}\n", "")
            return run(args, **kwargs)
        patched = mock.patch.object(processes, "run", trusted_root)
        patched.start()
        self.addCleanup(patched.stop)

    def service(self, apply=True, sha256=FAKE_SHA256, destination=None, winsw=True, tools=None):
        return install_app.install_service(destination or self.installed, self.home.root, sys.executable, 8095,
                                           apply=apply, say=self.said.append, winsw=self.winsw if winsw else None,
                                           sha256=sha256, get=never_download,
                                           tools=self.tools if tools is None else tools, repo=REPO,
                                           channel="prerelease", name=VERSION)

    def folder(self):
        return os.path.join(self.tools, install_app.SERVICE)

    def command(self, python=sys.executable):
        return install_app.host_command(python, self.tools, self.installed, self.home.root, 8095, REPO, "prerelease")

    def assert_written_nowhere_else(self):
        self.assertFalse(os.path.exists(self.installed), "nothing in the installed folder: the service's account's")

    def test_a_dry_run_writes_nothing(self):
        self.assertEqual(0, self.service(apply=False))
        self.assertFalse(os.path.exists(self.folder()))
        self.assertFalse(os.path.exists(os.path.join(self.tools, hosts.HOST)))
        self.assert_written_nowhere_else()

    def test_winsw_of_other_bytes_is_refused_and_nothing_written(self):
        self.assertEqual(1, self.service(sha256=install_app.WINSW_SHA256))
        self.assertIn("is not WinSW v2.15.0", self.said[-1])
        self.assertEqual([], os.listdir(self.folder()), "not even the part downloaded")
        self.assertFalse(os.path.exists(os.path.join(self.tools, hosts.HOST)))
        self.assert_written_nowhere_else()

    def test_the_owners_installed_tagpup_is_refused(self):
        self.assertEqual(1, self.service(apply=False, destination=install_app.default_destination()))
        self.assertIn("this user's installed TagPup", self.said[-1])

    def test_the_xml_written_is_what_winsw_reads_and_names_only_what_it_was_given(self):
        self.assertEqual(0, self.service())
        with open(os.path.join(self.folder(), install_app.SERVICE_ID + ".exe"), "rb") as handle:
            self.assertEqual(FAKE_WINSW, handle.read())
        here = os.path.join(self.tools, hosts.HOST)
        self.assertEqual((VERSION, os.path.join(here, VERSION)), hosts.host_in(here), "the bootstrap's own host")
        self.assertEqual((None, hosts.HOST_FILES), hosts.host_files(os.path.join(here, VERSION)), "it runs where it is")
        self.assertFalse(hosts.host_differs(ROOT, os.path.join(here, VERSION)), "the release's host")
        with open(os.path.join(here, hosts.START), encoding="utf-8") as handle:
            self.assertEqual(hosts.START_PY, handle.read())
        with open(os.path.join(self.folder(), install_app.SERVICE_ID + ".xml"), encoding="utf-8") as handle:
            text = handle.read()
        service = ElementTree.fromstring(text)
        self.assertEqual("service", service.tag)
        self.assertEqual("TagPup", service.findtext("id"))
        self.assertEqual(sys.executable, service.findtext("executable"))
        self.assertEqual(here, service.findtext("workingdirectory"), "in the tools folder: at a first start nothing "
                                                                     "of the installed folder exists")
        self.assertEqual(os.path.join(self.installed, install_app.SERVICE), service.findtext("logpath"))
        self.assertEqual({"action": "restart", "delay": "10 sec"}, service.find("onfailure").attrib)
        log = service.find("log")
        self.assertEqual(("roll-by-size", True, True), (log.get("mode"), log.findtext("sizeThreshold").isdigit(),
                                                        log.findtext("keepFiles").isdigit()))
        self.assertGreater(int(service.findtext("stoptimeout").split()[0]), serving.STOP_WAIT)
        self.assertIsNone(service.find("serviceaccount"), "the account is the service manager's, never WinSW's")
        command = self.command()
        self.assertEqual(subprocess.list2cmdline(command[1:]), service.findtext("arguments"))
        self.assertEqual([sys.executable, "-E", "-s", os.path.join(here, hosts.START), "--installed", self.installed,
                          "--home", self.home.root, "--port", "8095", "--tools", self.tools, "--service-sid",
                          TAGPUP_SID, "--repo", REPO, "--channel", "prerelease"], command)
        for private in (socket.gethostname(), os.environ.get("USERDOMAIN"), "tailnet", ".ts.net"):
            if private:
                self.assertNotIn(private.lower(), text.replace(self.home.root, "<home>").lower())
        self.assertEqual(["host", "service", deploy.TRUST],
                         sorted(set(os.listdir(self.tools)) - {"uv.exe", "gh", "ffmpeg"}))
        self.assertIn("says why in WinSW's log there (%s)" % os.path.join(self.installed, install_app.SERVICE),
                      self.said[-1], "where a service that stops at once is read")
        self.assertIn("this command does not check it", self.said[-1], "the tools folder's rights are the ps1's to set")
        self.assert_written_nowhere_else()

    def test_on_a_domain_controller_the_xml_names_the_gmsa_the_installer_read(self):
        """I84 on a domain controller (owner, Q2: "A"): Install-TagPup.ps1 -ServiceAccount hands the gMSA's name and SID
        over; the XML's host runs as that SID alone, and what names it otherwise writes nothing."""
        name, sid = "EXAMPLE\\tagpup-svc$", "S-1-5-21-1444444444-1555555555-1666666666-1105"
        given = functools.partial(install_app.install_service, sha256=FAKE_SHA256, get=never_download, name=VERSION)

        def main(*more):
            printed = []
            with mock.patch.object(install_app, "install_service", given), \
                    mock.patch("builtins.print", lambda line, **_kw: printed.append(line)):
                code = install_app.main(["--service", "--to", self.installed, "--home", self.home.root, "--port",
                                         "8095", "--tools", self.tools, "--winsw", self.winsw, "--repo", REPO,
                                         "--apply", *more])
            return code, printed
        for case, more, said in (
                ("--account alone", ("--account", name), "--account and --account-sid name the gMSA together"),
                ("--account-sid alone", ("--account-sid", sid), "--account and --account-sid name the gMSA together"),
                ("a virtual account's SID", ("--account", name, "--account-sid", TAGPUP_SID),
                 "--account-sid %s is not a domain account's SID" % TAGPUP_SID),
                ("a rehearsal's", ("--account", name, "--account-sid", sid, "--no-service"),
                 "a -NoService rehearsal runs no service")):
            with self.subTest(case):
                code, printed = main(*more)
                self.assertEqual(1, code, printed)
                self.assertIn(said, printed[-1])
                self.assertTrue(printed[-1].startswith("Nothing was written"), printed[-1])
                self.assertFalse(os.path.exists(self.folder()))
        code, printed = main("--account", name, "--account-sid", sid)
        self.assertEqual(0, code, printed)
        self.assertIn("account      %s (%s): the one account the host runs as, the group-managed service account of "
                      "this domain controller" % (name, sid), printed)
        self.assertIn("its account %s and its program" % name, printed[-1])
        with open(os.path.join(self.folder(), install_app.SERVICE_ID + ".xml"), encoding="utf-8") as handle:
            arguments = ElementTree.fromstring(handle.read()).findtext("arguments")
        self.assertIn(subprocess.list2cmdline(["--service-sid", sid]), arguments)
        self.assertNotIn(TAGPUP_SID, arguments)

    def test_the_services_account_is_named_by_the_sid_windows_gives_it(self):
        """I84: NT SERVICE\\<name>'s SID, derived as Windows derives it (sc.exe showsid)."""
        self.assertEqual(TAGPUP_SID, hosts.service_sid(install_app.SERVICE_ID))
        self.assertEqual(TRUSTED_INSTALLER_SID, hosts.service_sid("TrustedInstaller"))
        self.assertEqual(TAGPUP_SID, hosts.service_sid("tagpup"), "a service's name is in capitals")

    def test_set_up_again_beside_the_running_service_it_leaves_winsws_exe(self):
        """The exe there is the running service's own image, which Windows will not replace: its pinned bytes are left,
        nothing fetched, and the rest written."""
        self.assertEqual(0, self.service())
        here = os.path.join(self.tools, hosts.HOST)
        os.remove(os.path.join(here, hosts.CODE))
        self.assertEqual(0, self.service(winsw=False))
        self.assertEqual((VERSION, os.path.join(here, VERSION)), hosts.host_in(here))

    def test_a_tools_folder_a_program_is_not_in_is_refused_and_nothing_written(self):
        """I81: the tools folder the installer put each program in, the one PATH of the host's server, named in the XML;
        one a program is not in is refused, nothing written (setting its rights is the installer's: the server
        installer's test)."""
        os.remove(os.path.join(self.tools, "gh", "gh.exe"))
        self.assertEqual(1, self.service())
        self.assertIn("gh.exe is not in %s" % os.path.join(self.tools, "gh"), self.said[-1])
        self.assertTrue(self.said[-1].startswith("Nothing was written"), self.said[-1])
        self.assertFalse(os.path.exists(self.folder()))
        self.assertFalse(os.path.exists(os.path.join(self.tools, hosts.HOST)))
        with open(os.path.join(self.tools, "gh", "gh.exe"), "wb") as handle:
            handle.write(b"MZ gh")
        self.assertEqual(0, self.service())
        with open(os.path.join(self.folder(), install_app.SERVICE_ID + ".xml"), encoding="utf-8") as handle:
            self.assertIn(subprocess.list2cmdline(["--tools", self.tools]),
                          ElementTree.fromstring(handle.read()).findtext("arguments"))

    def test_set_up_with_the_installed_folder_and_the_home_absent_it_makes_neither(self):
        """An administrator's run reads, locks and writes nothing under either: the service's account writes both."""
        absent = os.path.join(self.home.root, "absent")
        app, home = os.path.join(absent, "app"), os.path.join(absent, "home")
        # The release's VERSION.txt and WinSW's pinned bytes, which a checkout and a test have not.
        given = functools.partial(install_app.install_service, sha256=FAKE_SHA256, get=never_download, name=VERSION)
        with mock.patch.object(install_app, "install_service", given), mock.patch("builtins.print"):
            code = install_app.main(["--service", "--to", app, "--home", home, "--port", "8095", "--tools",
                                     self.tools, "--winsw", self.winsw, "--repo", REPO, "--apply"])
        self.assertEqual(0, code)
        self.assertFalse(os.path.exists(absent), "neither made")
        with open(os.path.join(self.folder(), install_app.SERVICE_ID + ".xml"), encoding="utf-8") as handle:
            arguments = ElementTree.fromstring(handle.read()).findtext("arguments")
        self.assertIn(subprocess.list2cmdline(["--installed", app, "--home", home]), arguments)

    def test_the_xmls_command_run_by_another_account_is_refused_making_nothing(self):
        """I84: the host's copy, run on the base Python as the XML says from where it says, by this test's account (not
        the service's): refused before anything in the installed folder is opened, with an exit WinSW does not
        restart."""
        self.assertEqual(0, self.service())
        python = getattr(sys, "_base_executable", sys.executable)
        done = processes.run(self.command(python), cwd=os.path.join(self.tools, hosts.HOST), capture_output=True,
                             text=True, timeout=60,
                             env={name: os.environ[name] for name in hosts.FROM_WINDOWS if name in os.environ})
        self.assertEqual(0, done.returncode, done.stderr)
        self.assertIn("Refused: TagPup's host was started as", done.stdout)
        self.assertIn("runs only as the service's own account (%s)" % TAGPUP_SID, done.stdout)
        self.assert_written_nowhere_else()

    def test_the_host_module_started_by_hand_does_nothing(self):
        """The account is judged by start.py alone, so the host module run as a program (-m, from the code folder an
        administrator would pick) is no second way in: no host runs, nothing made in the installed folder."""
        self.assertEqual(0, self.service())
        code = os.path.join(self.tools, hosts.HOST, VERSION)
        python = getattr(sys, "_base_executable", sys.executable)
        done = processes.run([python, "-B", "-m", "tagpup.deploy.host"] + self.command(python)[4:], cwd=code,
                             capture_output=True, text=True, timeout=60,
                             env={name: os.environ[name] for name in hosts.FROM_WINDOWS if name in os.environ})
        self.assertEqual((0, ""), (done.returncode, done.stdout), done.stderr)
        self.assert_written_nowhere_else()

    def test_no_text_a_release_ships_tells_an_administrator_to_run_winsws_install(self):
        """WinSW run as an administrator writes its log in the installed folder, which the service's account writes:
        the service is registered with the service manager, never by `<exe> install`."""
        self.assertEqual(0, self.service())
        self.assertEqual([], [line for line in self.said if EXE_INSTALL.search(line)])
        found = []
        for name in code_snapshot.FOLDERS + code_snapshot.LAUNCHERS:
            top = os.path.join(ROOT, name)
            for folder, _dirs, names in os.walk(top) if os.path.isdir(top) else [(ROOT, [], [name])]:
                for each in names:
                    if each.endswith((".py", ".ps1", ".cmd", ".js", ".html", ".md", ".txt")):
                        with open(os.path.join(folder, each), encoding="utf-8", errors="replace") as handle:
                            if EXE_INSTALL.search(handle.read()):
                                found.append(os.path.relpath(os.path.join(folder, each), ROOT))
        self.assertEqual([], found)


if __name__ == "__main__":
    unittest.main()
