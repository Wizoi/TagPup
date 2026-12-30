"""I77: the service that runs a release install's server is set up for WinSW, nothing installed
(scripts/install_app.py --service; docs/plans/server-install-and-updates.md, U4).

Into an installed folder of the test's own home holding a version: a dry run writes nothing; --apply copies the host's
files, puts WinSW's exe in place only when its SHA-256 is the pinned one (other bytes refused, nothing written), and
writes WinSW's XML -- the host as the program on the base Python, restarted on failure, its logs rolled by size in the
installed folder, a stop given time for the host to have its server finish -- naming only the paths it was given, and a
by-hand start for a desktop; run again beside the running service, it leaves WinSW's exe there. The host's copy runs on the base Python, isolated, from where the XML says. The owner's own
installed TagPup is refused. A module the service's account left in the host's folder is never imported by the
administrator's run, and a junction made of that folder is refused, nothing written through it. The tools folder it
is given for the programs the host's server runs is recorded for the host (I81), and one a program is not in is refused
with nothing written. No service is installed,
no account made, nothing downloaded.
"""
import hashlib
import json
import os
import shutil
import socket
import subprocess
import sys
import unittest
import _winapi
from xml.etree import ElementTree

TESTS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TESTS)
sys.path.insert(0, TESTS)
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import install_app  # noqa: E402
import own_home  # noqa: E402

sys.path.insert(0, ROOT)
from tagpup import deploy  # noqa: E402
from tagpup.core import processes, serving  # noqa: E402
from tagpup.deploy import host as hosts  # noqa: E402

VERSION = "20261227-101100-aaaaaaaaaaaa"
FAKE_WINSW = b"MZ a stand-in for WinSW's exe"
FAKE_SHA256 = hashlib.sha256(FAKE_WINSW).hexdigest()


def never_download(url, take, hosts=None):
    raise AssertionError("a test downloads nothing: %s" % url)


class TheService(unittest.TestCase):
    def setUp(self):
        self.home = own_home.for_test(self, prefix="service_")
        self.installed = os.path.join(self.home.root, "app")
        code = os.path.join(self.installed, deploy.VERSIONS, VERSION)
        for name in hosts.HOST_FILES:
            os.makedirs(os.path.dirname(os.path.join(code, name)), exist_ok=True)
            shutil.copyfile(os.path.join(ROOT, name), os.path.join(code, name))
        serving.write_current(self.installed, VERSION)
        with open(os.path.join(self.home.root, deploy.MACHINE_FILE), "w", encoding="utf-8") as handle:
            json.dump({"repo": "example-owner/tagpup", "channel": "prerelease", "variant": "cpu"}, handle)
        self.winsw = os.path.join(self.home.root, "WinSW-x64.exe")
        with open(self.winsw, "wb") as handle:
            handle.write(FAKE_WINSW)
        self.said = []
        self.tools = os.path.join(self.home.root, "programs")   # each program in its folder there (the installer's)
        for name, folder in hosts.PROGRAMS:
            os.makedirs(os.path.join(self.tools, folder), exist_ok=True)
            with open(os.path.join(self.tools, folder, name + ".exe"), "wb") as handle:
                handle.write(b"MZ a stand-in for " + name.encode())

    def service(self, apply=True, sha256=FAKE_SHA256, destination=None, winsw=True, tools=None):
        return install_app.install_service(destination or self.installed, self.home.root, sys.executable, 8095,
                                           apply=apply, say=self.said.append, winsw=self.winsw if winsw else None,
                                           sha256=sha256, get=never_download,
                                           tools=self.tools if tools is None else tools)

    def folder(self):
        return os.path.join(self.installed, install_app.SERVICE)

    def test_a_dry_run_writes_nothing(self):
        self.assertEqual(0, self.service(apply=False))
        self.assertFalse(os.path.exists(self.folder()))
        self.assertFalse(os.path.exists(os.path.join(self.installed, hosts.HOST)))

    def test_winsw_of_other_bytes_is_refused_and_nothing_written(self):
        self.assertEqual(1, self.service(sha256=install_app.WINSW_SHA256))
        self.assertIn("is not WinSW v2.15.0", self.said[-1])
        self.assertEqual([], os.listdir(self.folder()), "not even the part downloaded")
        self.assertFalse(os.path.exists(os.path.join(self.installed, hosts.HOST)))

    def test_the_owners_installed_tagpup_is_refused(self):
        self.assertEqual(1, self.service(apply=False, destination=install_app.default_destination()))
        self.assertIn("this user's installed TagPup", self.said[-1])

    def test_the_xml_written_is_what_winsw_reads_and_names_only_what_it_was_given(self):
        self.assertEqual(0, self.service())
        with open(os.path.join(self.folder(), install_app.SERVICE_ID + ".exe"), "rb") as handle:
            self.assertEqual(FAKE_WINSW, handle.read())
        self.assertFalse(hosts.host_differs(os.path.join(self.installed, deploy.VERSIONS, VERSION), self.installed))
        with open(os.path.join(self.folder(), install_app.SERVICE_ID + ".xml"), encoding="utf-8") as handle:
            text = handle.read()
        service = ElementTree.fromstring(text)
        self.assertEqual("service", service.tag)
        self.assertEqual("TagPup", service.findtext("id"))
        self.assertEqual(sys.executable, service.findtext("executable"))
        self.assertEqual(os.path.join(self.installed, hosts.HOST), service.findtext("workingdirectory"))
        self.assertEqual(os.path.join(self.installed, hosts.HOST, VERSION), hosts.host_code(self.installed))
        self.assertEqual(self.folder(), service.findtext("logpath"))
        self.assertEqual({"action": "restart", "delay": "10 sec"}, service.find("onfailure").attrib)
        log = service.find("log")
        self.assertEqual(("roll-by-size", True, True), (log.get("mode"), log.findtext("sizeThreshold").isdigit(),
                                                        log.findtext("keepFiles").isdigit()))
        self.assertGreater(int(service.findtext("stoptimeout").split()[0]), serving.STOP_WAIT)
        self.assertIsNone(service.find("serviceaccount"), "the account is the administrator's to give")
        self.assertEqual(subprocess.list2cmdline(install_app.host_command(sys.executable, self.installed,
                                                                          self.home.root, 8095)[1:]),
                         service.findtext("arguments"))
        for private in (socket.gethostname(), os.environ.get("USERDOMAIN"), "tailnet", ".ts.net"):
            if private:
                self.assertNotIn(private.lower(), text.replace(self.home.root, "<home>").lower())
        with open(os.path.join(self.folder(), install_app.HOST_BY_HAND), encoding="utf-8") as handle:
            self.assertIn(subprocess.list2cmdline(install_app.host_command(sys.executable, self.installed,
                                                                           self.home.root, 8095)), handle.read())

    def test_set_up_again_beside_the_running_service_it_leaves_winsws_exe(self):
        """The exe there is the running service's own image, which Windows will not replace: its pinned bytes are left,
        nothing fetched, and the rest written."""
        self.assertEqual(0, self.service())
        os.remove(os.path.join(self.installed, hosts.HOST, hosts.CODE))
        self.assertEqual(0, self.service(winsw=False))
        self.assertEqual(os.path.join(self.installed, hosts.HOST, VERSION), hosts.host_code(self.installed))

    def test_where_the_servers_programs_are_is_recorded_and_a_program_not_there_refused(self):
        """I81: the tools folder the installer put each program in, the one PATH of the host's server; one a program is
        not in is refused, nothing written (setting its rights is the installer's: the server installer's test)."""
        os.remove(os.path.join(self.tools, "gh", "gh.exe"))
        self.assertEqual(1, self.service())
        self.assertIn("gh.exe is not in %s" % os.path.join(self.tools, "gh"), self.said[-1])
        self.assertTrue(self.said[-1].startswith("Nothing was written"), self.said[-1])
        self.assertFalse(os.path.exists(self.folder()))
        self.assertFalse(os.path.exists(os.path.join(self.installed, hosts.HOST)))
        with open(os.path.join(self.tools, "gh", "gh.exe"), "wb") as handle:
            handle.write(b"MZ gh")
        self.assertEqual(0, self.service())
        self.assertEqual((None, self.tools), hosts.read_tools(self.installed))

    def test_a_module_left_in_the_hosts_folder_is_never_run_by_the_administrators_set_up(self):
        """The service's account may write `host\\`: a module of the standard library's name left beside the host's
        copy, or a junction made of the folder, would run as or write as the administrator."""
        planted = os.path.join(self.installed, hosts.HOST, VERSION, "argparse.py")
        ran = os.path.join(self.home.root, "planted-ran")
        os.makedirs(os.path.dirname(planted))
        with open(planted, "w", encoding="utf-8") as handle:
            handle.write("open(%r, 'w').close()\nfrom importlib import import_module\n" % ran)
        self.assertEqual(0, self.service(), self.said)
        self.assertFalse(os.path.exists(ran), "the module planted was imported by the set-up")
        self.assertEqual(os.path.join(self.installed, hosts.HOST, VERSION), hosts.host_code(self.installed))

        shutil.rmtree(os.path.join(self.installed, hosts.HOST))
        elsewhere = os.path.join(self.home.root, "elsewhere")
        os.makedirs(elsewhere)
        _winapi.CreateJunction(elsewhere, os.path.join(self.installed, hosts.HOST))
        self.assertEqual(1, self.service())
        self.assertIn("is a junction or a link", self.said[-1])
        self.assertEqual([], os.listdir(elsewhere), "nothing written through the junction")

    def test_the_hosts_copy_runs_on_the_base_python_from_where_the_xml_says(self):
        self.assertEqual(0, self.service())
        os.remove(os.path.join(self.home.root, deploy.MACHINE_FILE))   # so the host stops at once, saying why
        python = getattr(sys, "_base_executable", sys.executable)
        done = processes.run(install_app.host_command(python, self.installed, self.home.root, 8095),
                             cwd=os.path.join(self.installed, hosts.HOST), capture_output=True, text=True,
                             timeout=60,
                             env={name: os.environ[name] for name in hosts.FROM_WINDOWS if name in os.environ})
        self.assertEqual(0, done.returncode, done.stderr)
        state = hosts.Host(self.installed, self.home.root, 8095).state()
        self.assertIn("holds no machine.json", state["stopped"])


if __name__ == "__main__":
    unittest.main()
