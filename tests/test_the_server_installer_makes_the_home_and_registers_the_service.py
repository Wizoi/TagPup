"""I88: the installer makes the home and its app folder once, empty, protected, granting Administrators, SYSTEM and
NT SERVICE\\TagPup Modify (on each folder itself without Delete) and no one else, as read back; run again both are left
as they are, said, a right given since (Explorer's Continue) said, and a junction the service's account put in the home
keeps its target's rights and stamps (P-S13, observed). A home or an app folder that is a junction, one under a
junction, and a home holding what the installer did not make are refused, nothing granted and no service registered;
one made empty by hand is made again. The service is registered through the service manager (sc.exe, a stand-in here)
as NT SERVICE\\TagPup on demand, WinSW's exe quoted its program, SeChangeNotifyPrivilege alone set and read back, only
then automatic; run again it is read and left; one left on demand with the default privileges (a run ended part way)
is completed, never set automatic first; one changed to LocalSystem, or automatic with more privileges, stops the run,
changing nothing of it. A service left automatic is started and its state read back until RUNNING, one running left
running, once its home holds machine.json (the run that made the home, and any run before the owner copies it in: not
started, said); one whose start is refused or that does not reach RUNNING is said as an install in place whose service
is not running, naming `sc.exe query TagPup` and WinSW's log, never a success line nor "Nothing was installed". On
GitHub's elevated runner alone, the real service manager holds the account, the quoted program and the one privilege,
and the service is removed. Every run writes the tools folder's trust folder whole, its rights the tools folder's (#6848);
one whose gh gives no trust root stops, said, the files before kept.

On a domain controller (owner, Q2: "A"; the domain role and the domain's answer for the gMSA are stand-ins too) the
owner installs with the gMSA they made by the guide: the home grants it, the XML names its SID, the service is
registered as it, and the run says the 'Log on as a service' step. Refused before anything is written: no
-ServiceAccount, -NoService, -ServiceAccount off a domain controller, and a gMSA with a service principal name, any
delegation, a group, or that this computer may not use, each reason with its command; run again naming another
account, the run stops, changing nothing of the service.

The installer, its release and its stand-ins are server_installer's (`Installer`): the
service manager is its stand-in (SC), never System32's sc.exe, but on GitHub's elevated runner alone.
"""
import ctypes
import functools
import hashlib
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import unittest
import zipfile
from ctypes import wintypes
from unittest import mock
from xml.etree import ElementTree

TESTS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, TESTS)
from server_installer import (COMPUTER, GMSA, REPO, TRUST_ROOT, Installer, junction, kernel32,  # noqa: E402
                              owned_by_administrators, powershell, stamps, write_bytes)
import install_app  # noqa: E402  (scripts/ is on the path once the installer's test module is imported)

from tagpup import deploy  # noqa: E402
from tagpup.core import processes  # noqa: E402
from tagpup.deploy import attestation, release  # noqa: E402
from tagpup.deploy import host as hosts  # noqa: E402

#: NT SERVICE\TagPup's SID, and the rights the home and its app folder are made with, as SDDL: the service's account
#: Modify on the folder itself without Delete, and inherit-only on what is beneath; Administrators' and SYSTEM's whole.
ACCOUNT = hosts.service_sid(install_app.SERVICE_ID)
HOME_ACES = {"(A;OICI;FA;;;SY)", "(A;OICI;FA;;;BA)", "(A;;0x1201bf;;;%s)" % ACCOUNT, "(A;OICIIO;0x1301bf;;;%s)" % ACCOUNT}


@functools.lru_cache(maxsize=None)
def running_account_as_sddl():
    """The account running this as SDDL spells it: Windows writes some by an alias, the built-in Administrator
    (GitHub's runner) as LA, so Windows is asked rather than the alias guessed."""
    done = powershell("$sid = [Security.Principal.WindowsIdentity]::GetCurrent().User.Value; "
                      "(New-Object Security.AccessControl.RawSecurityDescriptor('D:(A;;FA;;;' + $sid + ')'))"
                      ".GetSddlForm('Access')")
    assert done.returncode == 0, done.stderr
    return re.fullmatch(r"D:\(A;;FA;;;([^;)]+)\)", done.stdout.strip()).group(1)


class TheServiceAndItsHome(Installer):
    def assert_made_with_the_services_rights(self, rights):
        """The home's and the app folder's own rights, read back: protected, HOME_ACES and, for an installer not run as
        administrator (this PC; the built-in Administrator too, GitHub's runner: `owned_by_administrators`), the
        account that ran it."""
        for path in ("", os.sep + "app"):
            sddl = rights[path].split("|")[1]
            self.assertTrue(sddl.startswith("D:P("), "protected: %s" % sddl)
            others = set(re.findall(r"\([^)]*\)", sddl)) - HOME_ACES
            self.assertTrue(HOME_ACES <= set(re.findall(r"\([^)]*\)", sddl)), sddl)
            if owned_by_administrators():
                self.assertEqual(set(), others, "no one else")
            else:
                self.assertEqual(1, len(others), sddl)
                self.assertEqual("(A;OICI;FA;;;%s)" % running_account_as_sddl(), others.pop(),
                                 "the account that ran it, alone")

    def test_on_a_machine_whose_module_path_holds_other_modules_each_read_of_rights_is_powershells_own(self):
        """GitHub's runner holds hundreds of modules on PSModulePath, and a PowerShell looks through them for its first
        cmdlet outside its core: each of the tests' own reads took 30-40 s there in the pool, and this file ran past the
        test layer's 600 s (run 52842004570, #6187). A module first on the path exporting Get-Acl and New-Object, as a
        runner's could, is never the one run: every PowerShell the tests start sees Windows PowerShell's own modules."""
        planted = os.path.join(self.root, "modules", "Planted")
        os.makedirs(planted)
        write_bytes(os.path.join(planted, "Planted.psm1"), b"function Get-Acl { throw 'the planted Get-Acl ran' }\r\n"
                                                           b"function New-Object { throw 'the planted New-Object ran' }\r\n")
        write_bytes(os.path.join(planted, "Planted.psd1"), b"@{ ModuleVersion = '1.0'; RootModule = 'Planted.psm1'; "
                                                           b"FunctionsToExport = @('Get-Acl', 'New-Object') }\r\n")
        path = os.pathsep.join([os.path.dirname(planted), os.environ.get("PSModulePath", "")])
        asked = (running_account_as_sddl, owned_by_administrators)
        before = self.rights(self.root), [ask() for ask in asked]
        with mock.patch.dict(os.environ, PSModulePath=path):
            self.assertEqual(before, (self.rights(self.root), [ask.__wrapped__() for ask in asked]))

    def test_the_home_and_its_app_folder_are_made_once_granting_the_services_account_alone(self):
        """I88 (D-3, P-S11, P-S12, P-S13): made empty with their rights, read back; what the service's account makes in
        them inherits its Modify; run again, a home it filled, holding a junction to a canary folder, is left as it is
        and the canary's rights and stamps are unchanged: the grant was given as the folder was made, and never after.
        A right someone gave since is said and left, with the command that takes it away, which reaches nothing through
        the junction. Its inheritance turned on again, the home holding files is refused, nothing changed, what differs
        said with the command that puts it back; put back, it is left as it is. The service account's entries taken
        away (Explorer's Security tab), it is still said as this installer's, with the command that grants them."""
        self.machine()
        code, said = self.run_installer(*self.given())
        self.assertEqual(0, code, said)
        rights = self.rights(self.tagpup_home)
        self.assert_made_with_the_services_rights(rights)
        for name, folder in (("home       ", self.tagpup_home), ("app folder ", self.app)):
            self.assertIn("%s  %s  (made now, empty: Administrators, SYSTEM" % (name, folder), said)
        os.makedirs(os.path.join(self.app, "versions"))
        write_bytes(os.path.join(self.tagpup_home, deploy.MACHINE_FILE), b"{}\n")
        self.assertIn("(A;OICIID;0x1301bf;;;%s)" % ACCOUNT, self.rights(self.app)[os.sep + "versions"],
                      "what is made beneath inherits the account's Modify, Delete with it")

        canary = os.path.join(self.root, "canary")
        os.makedirs(canary)
        write_bytes(os.path.join(canary, "photo.jpg"), b"a photo")
        junction(os.path.join(self.tagpup_home, "linked"), canary)
        before, held = self.rights(canary), stamps(canary)
        code, said = self.run_installer(*self.given())
        self.assertEqual(0, code, said)
        for name, folder in (("home       ", self.tagpup_home), ("app folder ", self.app)):
            self.assertIn("%s  %s  (made by this installer, its rights as it made them: left as it is)" % (name, folder),
                          said)
        again = self.rights(self.tagpup_home)
        self.assertEqual({path: rights[path] for path in ("", os.sep + "app")},
                         {path: again[path] for path in ("", os.sep + "app")}, "left as it is")
        self.assertEqual((before, held), (self.rights(canary), stamps(canary)), "nothing reached through the junction")

        def icacls(*args):
            done = processes.run(["icacls", self.tagpup_home] + list(args), capture_output=True, text=True, timeout=60,
                                 stdin=subprocess.DEVNULL)
            self.assertEqual(0, done.returncode, done.stdout)
        icacls("/grant", "*S-1-5-11:(OI)(CI)(RX)")   # as Explorer's Continue gives the account that opens it
        code, said = self.run_installer(*self.given())
        self.assertEqual(0, code, said)
        self.assertIn("left as it is; it also grants (A;OICI;0x1200a9;;;AU), given since", said)
        self.assertIn("(A;OICI;0x1200a9;;;AU)", self.rights(self.tagpup_home)[""], "said, not taken away")
        named = re.search(r'icacls "%s" (/remove:g \S+) takes it away, on the folder itself alone, never /T'
                          % re.escape(self.tagpup_home), said)
        self.assertEqual("/remove:g *S-1-5-11", named and named.group(1), said)
        before, held = self.rights(canary), stamps(canary)
        icacls(*named.group(1).split())
        self.assertNotIn("AU)", self.rights(self.tagpup_home)[""], "taken away")
        self.assertEqual((before, held), (self.rights(canary), stamps(canary)), "nothing reached through the junction")

        icacls("/inheritance:e")   # Explorer's "Enable inheritance", on a home holding machine.json
        held = self.rights(self.tagpup_home)
        code, said = self.run_installer(*self.given())
        self.assertEqual(1, code, said)
        named = re.search(r'%s \(home\) was made by this installer and holds files, but it inherits the folder above\'s '
                          r'rights \(icacls "%s" (/inheritance:r) puts it back\): nothing is granted or changed on it here'
                          % (re.escape(self.tagpup_home), re.escape(self.tagpup_home)), said)
        self.assertTrue(named, said)
        self.assertEqual(held, self.rights(self.tagpup_home), "nothing changed")
        icacls(named.group(1))
        code, said = self.run_installer(*self.given())
        self.assertEqual(0, code, said)
        self.assertIn("home         %s  (made by this installer, its rights as it made them: left as it is)"
                      % self.tagpup_home, said)

        def set_rights(folder, sddl):
            done = powershell(set_dacl.format(folder, sddl))
            self.assertEqual(0, done.returncode, done.stderr)
        set_dacl = ("$acl = Get-Acl -LiteralPath '{0}'; $acl.SetSecurityDescriptorSddlForm('{1}', 'Access'); "
                    "[IO.Directory]::SetAccessControl('{0}', $acl)")
        dacl = self.rights(self.tagpup_home)[""].split("|")[1]
        # Both entries of NT SERVICE\TagPup removed, as in Explorer's Security tab (icacls maps no SID of a service not
        # registered, as on this PC, so the DACL is written without them).
        set_rights(self.tagpup_home, re.sub(r"\([^)]*;%s\)" % ACCOUNT, "", dacl))
        held = self.rights(self.tagpup_home)
        self.assertNotIn(ACCOUNT, held[""])
        code, said = self.run_installer(*self.given())
        self.assertEqual(1, code, said)
        named = re.search(r'%s \(home\) was made by this installer and holds files, but it no longer grants .*? '
                          r'\(icacls "%s" /grant ((?:"[^"]+" ?)+) puts it back\): nothing is granted or changed on it here'
                          % (re.escape(self.tagpup_home), re.escape(self.tagpup_home)), said)
        self.assertTrue(named, said)
        self.assertEqual(held, self.rights(self.tagpup_home), "nothing changed")
        # The command named, run with a registered service's SID in the account's place: the two entries as made.
        other, stand = hosts.service_sid("Spooler"), os.path.join(self.root, "granted")
        os.makedirs(stand)
        grants = [each.replace(ACCOUNT, other) for each in re.findall(r'"([^"]+)"', named.group(1))]
        done = processes.run(["icacls", stand, "/grant"] + grants, capture_output=True, text=True, timeout=60,
                             stdin=subprocess.DEVNULL)
        self.assertEqual(0, done.returncode, done.stdout)
        self.assertEqual({each.replace(ACCOUNT, other) for each in HOME_ACES if ACCOUNT in each},
                         {each for each in re.findall(r"\([^)]*\)", self.rights(stand)[""]) if other in each})
        set_rights(self.tagpup_home, dacl)
        code, said = self.run_installer(*self.given())
        self.assertEqual(0, code, said)
        self.assertIn("home         %s  (made by this installer, its rights as it made them: left as it is"
                      % self.tagpup_home, said)
        self.assertEqual((before, ["photo.jpg"]), (self.rights(canary), os.listdir(canary)))

    def test_a_home_that_is_a_link_or_holds_what_the_installer_did_not_make_is_refused_nothing_granted(self):
        """I88 (D-3, P-S11, P-S12): the home a junction, under one, or holding files it did not make (the move's data
        drive holding a TagPup folder, inheriting the drive's rights): refused before anything is downloaded, its rights
        unchanged, no service registered. One made empty by hand is made again; then its app folder made a junction is
        refused. A home in <Tools>, <Tools> itself, one <Tools> is in, or one on a subst drive: refused before anything
        is made, <Tools>' rights unchanged."""
        self.machine()
        canary, real = os.path.join(self.root, "canary"), os.path.join(self.root, "real")
        for folder in (canary, real):
            os.makedirs(folder)
        write_bytes(os.path.join(canary, "photo.jpg"), b"a photo")
        before = self.rights(canary)
        junction(self.tagpup_home, canary)
        code, said = self.run_installer(*self.given())
        self.assert_refused_before_the_release_ran(code, said, "%s (home) is a junction or a link" % self.tagpup_home)
        os.rmdir(self.tagpup_home)   # the junction, not its target
        link = os.path.join(self.root, "link")
        junction(link, real)
        code, said = self.run_installer(command=self.command(*self.given(), home=os.path.join(link, "home")))
        self.assert_refused_before_the_release_ran(code, said, "%s, above %s, is a junction or a link"
                                                   % (link, os.path.join(link, "home")))
        os.makedirs(self.tagpup_home)
        write_bytes(os.path.join(self.tagpup_home, deploy.MACHINE_FILE), b"{}\n")
        held = self.rights(self.tagpup_home)
        code, said = self.run_installer(*self.given())
        self.assert_refused_before_the_release_ran(code, said, "%s (home) holds files and was not made by this installer"
                                                   % self.tagpup_home)
        self.assertEqual(held, self.rights(self.tagpup_home), "nothing granted")
        self.assertEqual((before, ["photo.jpg"], []), (self.rights(canary), os.listdir(canary), os.listdir(real)))
        self.assertNotIn("create", [args[0] for args in self.logged(self.sc_log)], "no service registered")

        os.remove(os.path.join(self.tagpup_home, deploy.MACHINE_FILE))
        k = kernel32()   # a window open in it: GENERIC_READ, sharing read and write, not delete; a folder's handle
        handle = k.CreateFileW(self.tagpup_home, 0x80000000, 3, None, 3, 0x02000000, None)
        self.assertNotEqual(wintypes.HANDLE(-1).value, handle, ctypes.get_last_error())
        try:
            code, said = self.run_installer(*self.given())
        finally:
            k.CloseHandle(handle)
        self.assertEqual(1, code, said)
        self.assertIn("installed: %s (home) is not as this installer makes it (" % self.tagpup_home, said)
        self.assertIn("and could not be removed to be made again: ", said)
        self.assertEqual({"": held[""]}, self.rights(self.tagpup_home), "nothing granted")
        code, said = self.run_installer(*self.given())
        self.assertEqual(0, code, said)
        self.assertIn("home         %s  (made now, empty: " % self.tagpup_home, said, "an empty one made again")
        self.assert_made_with_the_services_rights(self.rights(self.tagpup_home))
        os.rmdir(self.app)
        junction(self.app, canary)
        code, said = self.run_installer(*self.given())
        self.assertEqual(1, code, said)
        self.assertIn("installed: %s (app folder) is a junction or a link" % self.app, said)
        self.assertEqual(before, self.rights(canary))

        tools = self.rights(self.tools)
        for home in (os.path.join(self.tools, "home"), self.tools.upper(), self.root):
            with self.subTest(home=home):
                code, said = self.run_installer(command=self.command(*self.given(), home=home))
                self.assertEqual(1, code, said)
                self.assertIn("Nothing was installed: the home %s (-TagPupHome) and %s (-Tools) are one in the other"
                              % (home, self.tools), said)
                self.assertEqual((tools, False), (self.rights(self.tools), os.path.exists(os.path.join(self.tools, "home"))),
                                 "nothing made, no right changed")
        letter = next(each + ":" for each in "TUVWXYZ" if not os.path.exists(each + ":\\"))
        done = processes.run(["subst", letter, real], capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
        self.assertEqual(0, done.returncode, done.stdout)
        self.addCleanup(processes.run, ["subst", letter, "/D"], capture_output=True, timeout=60,
                        stdin=subprocess.DEVNULL)
        code, said = self.run_installer(command=self.command(*self.given(), home=letter + "\\home"))
        self.assertEqual(1, code, said)
        self.assertIn("Nothing was installed: %s\\home (-TagPupHome) is not on a disk of this machine's own" % letter, said)
        self.assertEqual(([], tools), (os.listdir(real), self.rights(self.tools)), "nothing made, no right changed")

    def test_the_service_is_registered_on_demand_its_privilege_read_back_then_automatic(self):
        """I88 (D-4, D-10, P-S6, P-S14): created as NT SERVICE\\TagPup on demand, its program quoted; its privilege set;
        both read back; only then automatic, restarted on failure as WinSW's XML says, set last. Run again: read and
        left. One a run ended part way (before its privilege, before automatic, before its restart) is completed by the
        next, never set automatic first; one an administrator disabled, or set on demand since, is left as it is, said; one changed to
        LocalSystem, or automatic holding the default privileges, stops the run before <Tools> is set, nothing of it
        changed and nothing run."""
        self.machine()
        code, said = self.run_installer(*self.given())
        self.assertEqual(0, code, said)
        read = ["qc", "qfailure", "qprivs"]
        calls = [args[0] for args in self.logged(self.sc_log)]
        self.assertEqual(["qc", "qc", "create"] + read + ["privs"] + read + ["config"] + read + ["failure"] + read,
                         calls, "read first; on demand, its privilege read back, then automatic; not started: its "
                         "home was made now")
        not_started = ("started      TagPup  (not: %s holds no machine.json, and its host would stop at once for want "
                       "of it. Copy machine_roots.json and the libraries into %s and machine.json the last, then "
                       % (self.tagpup_home, self.tagpup_home))
        self.assertIn(not_started, said)
        created = self.logged(self.sc_log)[2]
        self.assertEqual(["create", "TagPup", "binPath=", '"%s"' % self.exe(), "obj=", "NT SERVICE\\TagPup", "start=",
                          "demand", "DisplayName=", "TagPup"], created, "never LocalSystem, not for a moment")
        self.assertEqual(["privs", "TagPup", "SeChangeNotifyPrivilege"], self.logged(self.sc_log)[6])
        self.assertEqual(["config", "TagPup", "start=", "delayed-auto"], self.logged(self.sc_log)[10])
        self.assertEqual(self.registered(), self.service())
        # What WinSW's own install applied from its XML, which nothing runs now: the service manager is given the same.
        xml = ElementTree.parse(self.xml()).getroot()
        seconds = {"sec": 1, "min": 60, "hour": 3600}
        delay, unit = xml.find("onfailure").get("delay").split()
        reset, per = xml.find("resetfailure").text.split()
        self.assertEqual(("restart", "restart/%d" % (int(delay) * seconds[unit] * 1000), str(int(reset) * seconds[per])),
                         (xml.find("onfailure").get("action"), self.service()["failure"]["actions"],
                          self.service()["failure"]["reset"]), "the XML's restart and the service manager's, one")
        self.assertEqual(("Automatic", "true", "delayed-auto"),
                         (xml.find("startmode").text, xml.find("delayedAutoStart").text, self.logged(self.sc_log)[10][3]))

        # Run again before the owner copied machine.json in (the first run stopped after the home was made, or the
        # not-started line's "run this again"): the home was there before this run and still holds none.
        os.remove(self.sc_log)
        code, said = self.run_installer(*self.given())
        self.assertEqual(0, code, said)
        self.assertEqual([[verb, "TagPup"] for verb in read] * 2, self.logged(self.sc_log), "read, left, not started")
        self.assertIn(not_started, said)
        self.assertNotIn("started      TagPup  (STATE", said)
        self.assertEqual(1, self.state())

        self.copy_machine_json()
        self.sc(state=4, start=2)   # started by the owner since, as registered
        os.remove(self.sc_log)
        code, said = self.run_installer(*self.given())
        self.assertEqual(0, code, said)
        left = [[verb, "TagPup"] for verb in read] * 2
        started = [["start", "TagPup"], ["query", "TagPup"]]
        self.assertEqual(left + started, self.logged(self.sc_log), "read, left as it is, its state read back")
        self.assertIn("started      TagPup  (STATE 4 RUNNING, read back from the service manager: running already, "
                      "left running)", said)

        completed = "automatic: completed now: left unfinished by a run that ended part way)"
        # Registered by a run that ended before its privilege was set; its start pending for two reads.
        self.sc(start=3, privileges=[], failure=None, pending=2)
        os.remove(self.sc_log)
        code, said = self.run_installer(*self.given())
        self.assertEqual(0, code, said)
        self.assertEqual(["qc"] + read[1:] + read + ["privs"] + read + ["config"] + read + ["failure"] + read
                         + ["start"] + ["query"] * 3, [args[0] for args in self.logged(self.sc_log)],
                         "its privilege first, then automatic, then started, read while START_PENDING")
        self.assertIn(completed, said)
        self.assertIn("started      TagPup  (STATE 4 RUNNING, read back from the service manager)", said)
        self.assertRegex(said, r"port +\d+  \(nothing answers yet: the host takes %s from the drop as it starts now "
                         r"\(this run started it\) only when it is newer" % re.escape(self.version))
        self.assertEqual((self.registered(), 4), (self.service(), self.state()))

        for verb, stopped in (("config", {"start": 3, "failure": None}), ("failure", {"start": 2, "failure": None})):
            with self.subTest("a run stopped where the service manager refused %s, then run again" % verb):
                self.sc(start=3, privileges=[], failure=None)
                self.refuse(verb)
                code, said = self.run_installer(*self.given())
                self.assertEqual(1, code, said)
                self.assertEqual(dict(self.registered(), **stopped), self.service(), "stopped part way")
                self.refuse(None)
                code, said = self.run_installer(*self.given())
                self.assertEqual(0, code, said)
                self.assertIn(completed, said)
                self.assertEqual(self.registered(), self.service(), "automatic, and restarted on failure")

        for case, start, sc_said in (("disabled", 4, "4 DISABLED"), ("on demand, by hand", 3, "3 DEMAND_START")):
            with self.subTest(case):
                self.sc(start=start)   # an administrator's `sc config TagPup start= disabled` (or demand)
                os.remove(self.sc_log)
                code, said = self.run_installer(*self.given())
                self.assertEqual(0, code, said)
                self.assertIn("START_TYPE %s as it was set: left as it is, never set automatic here, nor started"
                              % sc_said, said)
                self.assertEqual(left, self.logged(self.sc_log), "nothing set, nothing started")
                self.assertEqual(dict(self.registered(), start=start), self.service())

        for case, changed, why in (
                ("LocalSystem", {"account": "LocalSystem"}, "runs as LocalSystem, not NT SERVICE\\TagPup"),
                ("another program", {"image": self.exe()}, "runs %s, not \"%s\"" % (self.exe(), self.exe())),
                ("the default privileges", {"privileges": []},
                 "starts automatically holding an account's default privileges, not SeChangeNotifyPrivilege alone")):
            with self.subTest(case):
                self.sc(**changed)
                for log in (self.sc_log, self.gh_log, self.uv_log, self.py_log):
                    if os.path.exists(log):
                        os.remove(log)
                code, said = self.run_installer(*self.given())
                self.assertEqual(1, code, said)
                self.assertIn("Nothing was installed: the service TagPup %s: this run changes nothing of it" % why, said)
                self.assertEqual([[verb, "TagPup"] for verb in read], self.logged(self.sc_log), "nothing set")
                self.assertEqual(dict(self.registered(), **changed), self.service())
                self.assertEqual(([], [], False), (self.logged(self.gh_log), self.logged(self.uv_log), self.ran_python()),
                                 "stopped before <Tools> was set: gh, uv and the release's code never ran")

    def test_on_a_domain_controller_the_service_runs_as_the_gmsa_named_and_one_that_could_widen_is_refused(self):
        """I88 on a domain controller: the owner installs with the gMSA made by the guide (the module's doc)."""
        self.machine()
        self.controller()
        for case, args, why in (
                ("no -ServiceAccount", (), "this machine is a domain controller, where NT SERVICE\\TagPup would reach "
                 "the network as the controller's own computer account: name the group-managed service account"),
                ("-NoService", ("-ServiceAccount", "tagpup-svc", "-NoService", "-To", self.app),
                 "this machine is a domain controller, where the host never runs in a window (-NoService)")):
            with self.subTest(case):
                code, said = self.run_installer(*self.given(*args))
                self.assert_refused_before_the_release_ran(code, said, why)
        self.controller(Class="user", Spns=["HTTP/tagpup.example.test"], Unconstrained=True, Transition=True,
                        DelegatesTo=["cifs/files.example.test"], ActedFor=True,
                        Groups=["CN=Some Group,CN=Users,DC=example,DC=test"], PrimaryGroup=513,
                        Retrievers=[COMPUTER, "CN=Domain Computers,CN=Users,DC=example,DC=test"], Usable=False)
        code, said = self.run_installer(*self.given("-ServiceAccount", "tagpup-svc"))
        self.assert_refused_before_the_release_ran(code, said, "the service account tagpup-svc (-ServiceAccount) is "
                                                   "refused: it is a user, not a group-managed service account")
        for fix in ("Set-ADServiceAccount -Identity tagpup-svc -Clear servicePrincipalName",
                    "Set-ADAccountControl -Identity tagpup-svc -TrustedForDelegation $false",
                    "Set-ADAccountControl -Identity tagpup-svc -TrustedToAuthForDelegation $false",
                    "Set-ADServiceAccount -Identity tagpup-svc -Clear msDS-AllowedToDelegateTo",
                    "Set-ADServiceAccount -Identity tagpup-svc -PrincipalsAllowedToDelegateToAccount $null",
                    "Remove-ADGroupMember -Identity 'CN=Some Group,CN=Users,DC=example,DC=test' -Members '%s'"
                    % GMSA["Sid"],
                    "this computer may not use it (Test-ADServiceAccount): Set-ADServiceAccount -Identity tagpup-svc "
                    "-PrincipalsAllowedToRetrieveManagedPassword",
                    "its primary group is not Domain Computers (primaryGroupID 513): Add-ADGroupMember -Identity "
                    "'Domain Computers' -Members '%s'; Set-ADServiceAccount -Identity tagpup-svc -Replace "
                    "@{primaryGroupID=515}" % GMSA["Sid"],
                    "accounts other than this computer may read its password, and so act as it (CN=Domain "
                    "Computers,CN=Users,DC=example,DC=test): Set-ADServiceAccount -Identity tagpup-svc "
                    "-PrincipalsAllowedToRetrieveManagedPassword"):
            self.assertIn(fix, said)
        self.controller(on=False)
        code, said = self.run_installer(*self.given("-ServiceAccount", "tagpup-svc"))
        self.assert_refused_before_the_release_ran(code, said, "-ServiceAccount names a domain controller's "
                                                   "group-managed service account, and this machine is not one")
        self.assertEqual([], self.logged(self.sc_log), "nothing asked of the service manager")

        self.controller()
        # A release made before a domain controller's install, given (or GitHub's latest while the one that can is a
        # prerelease): said before it is dropped, never argparse's usage line from its install_app.py.
        code, said = self.run_installer("-Release", self.older_release(), "-WinSW", self.winsw, "-Port",
                                        self.given()[5], "-ServiceAccount", "tagpup-svc")
        self.assertEqual(1, code, said)
        self.assertIn("release %s is older than a domain controller's install: its install_app.py cannot name the "
                      "group-managed service account in the service's XML (--account)" % self.version, said)
        self.assertNotIn("unrecognized arguments", said)
        self.assertFalse(os.path.exists(self.drop()), "not dropped")

        code, said = self.run_installer(*self.given("-ServiceAccount", "tagpup-svc"))
        self.assertEqual(0, code, said)
        self.assertIn("account      %s (%s)  (the group-managed service account, on this domain controller: %s needs "
                      "'Log on as a service' in the Default Domain Controllers Policy" % (GMSA["Name"], GMSA["Sid"],
                                                                                           GMSA["Name"]), said)
        self.assertIn("define it with each of them kept, NT SERVICE\\ALL SERVICES among them, and %s added, or every "
                      "service running as one of them no longer starts" % GMSA["Name"], said,
                      "a right the policy defines replaces the controller's own list")
        created = [args for args in self.logged(self.sc_log) if args[0] == "create"]
        self.assertEqual([["create", "TagPup", "binPath=", '"%s"' % self.exe(), "obj=", GMSA["Name"], "start=", "demand",
                           "DisplayName=", "TagPup"]], created, "as the gMSA, no password: the domain keeps it")
        self.assertEqual(dict(self.registered(), account=GMSA["Name"]), self.service())
        rights = self.rights(self.tagpup_home)
        for path in ("", os.sep + "app"):
            self.assertIn("(A;;0x1201bf;;;%s)" % GMSA["Sid"], rights[path], "the gMSA granted, as the virtual account")
            self.assertNotIn(ACCOUNT, rights[path], "the virtual account never")
        arguments = ElementTree.parse(self.xml()).getroot().findtext("arguments")
        self.assertIn(subprocess.list2cmdline(["--service-sid", GMSA["Sid"]]), arguments)

        # Two at once, or the owner's second try: run again naming another gMSA. Stopped, the service as it was.
        self.controller(Name="EXAMPLE\\other-svc$", Sid="S-1-5-21-1444444444-1555555555-1666666666-1106")
        os.remove(self.sc_log)
        code, said = self.run_installer(*self.given("-ServiceAccount", "other-svc"))
        self.assertEqual(1, code, said)
        self.assertIn("the service TagPup runs as %s, not EXAMPLE\\other-svc$: this run changes nothing of it"
                      % GMSA["Name"], said)
        self.assertEqual({"qc", "qfailure", "qprivs"}, {args[0] for args in self.logged(self.sc_log)}, "read alone")
        self.assertEqual(dict(self.registered(), account=GMSA["Name"]), self.service())

    def test_each_run_writes_the_trust_folder_whole_and_a_trust_root_not_given_keeps_the_old(self):
        """#6848 (the owner's answers 1 and 3): every run writes <Tools>\\trust, the trust root the tools folder's gh gives (by
        its full path, with an empty config folder of its own, outside the trust folder) and the signer file naming the
        repository and its release workflow, their rights the tools folder's, never protected. A first run whose gh
        gives no trust root (Sigstore not reached) makes no trust folder, so the server still verifies online (no trust
        folder yet); a first run cut short leaves its staged folder, which the next removes; a later run renames each
        file into place over a part a run cut short left, and one whose gh gives nothing stops, said, the files there
        before kept whole."""
        self.machine()
        trust = os.path.join(self.tools, deploy.TRUST)
        self.gh(trust_root=None)
        code, said = self.run_installer(*self.given())
        self.assertEqual(1, code, said)
        self.assertFalse(os.path.lexists(trust), "a first run that got no trust root makes no trust folder")
        self.assertIsNone(attestation.trust_in(self.tools), "no trust folder yet: updates verified online, as before")
        self.assertIn("The trust root was not written, the trust folder left as it was", said)
        self.assertIn("did not answer", said, "gh's own reason")
        self.assertEqual([], [name for name in os.listdir(self.tools) if name.startswith(deploy.TRUST)])

        staged = trust + install_app.PART   # a first run cut short between its two files
        os.makedirs(staged)
        open(os.path.join(staged, attestation.TRUST_ROOT), "w").close()
        self.gh()
        code, said = self.run_installer(*self.given())
        self.assertEqual(0, code, said)
        self.assertEqual(sorted([attestation.TRUST_ROOT, attestation.SIGNER]), sorted(os.listdir(trust)),
                         "each file whole, no part left")
        self.assertFalse(os.path.lexists(staged), "the staged folder a run cut short left, removed")
        with open(os.path.join(trust, attestation.TRUST_ROOT), encoding="utf-8") as handle:
            self.assertEqual(TRUST_ROOT, handle.read().strip())
        with open(os.path.join(trust, attestation.SIGNER), encoding="utf-8") as handle:
            self.assertEqual({"repo": REPO, "signer": REPO + "/" + attestation.SIGNER_WORKFLOW}, json.load(handle))
        (_first, _config, _held), (ran, config, held) = self.logged(self.trusts)
        self.assertEqual((os.path.normcase(os.path.join(self.tools, "gh", "gh.exe")), []),
                         (os.path.normcase(ran), held), "the tools folder's gh, no account's config")
        self.assertFalse(os.path.normcase(config).startswith(os.path.normcase(self.tools)), config)
        self.assertFalse(os.path.lexists(config), "its config folder removed")
        for path, rights in self.rights(trust).items():
            sddl = rights.split("|")[1]
            self.assertFalse(sddl.startswith("D:P"), "%s inherits the tools folder's rights: %s" % (path or trust, sddl))
            self.assertIn("ID;", sddl, path or trust)

        left = os.path.join(trust, attestation.TRUST_ROOT + install_app.PART)   # a later run cut short
        with open(left, "w", encoding="utf-8") as handle:
            handle.write("{")
        newer = TRUST_ROOT.replace("stand-in", "rotated")
        self.gh(trust_root=newer)
        code, said = self.run_installer(*self.given())
        self.assertEqual(0, code, said)
        self.assertEqual(sorted([attestation.TRUST_ROOT, attestation.SIGNER]), sorted(os.listdir(trust)),
                         "the part a run cut short, written over and renamed: none gathers")
        def held_now():
            return {name: pathlib.Path(trust, name).read_bytes() for name in (attestation.TRUST_ROOT, attestation.SIGNER)}
        before = held_now()
        self.assertEqual(newer, before[attestation.TRUST_ROOT].decode("utf-8").strip())

        self.gh(trust_root=None)
        code, said = self.run_installer(*self.given())
        self.assertEqual(1, code, said)
        self.assertIn("The trust root was not written, the trust folder left as it was", said)
        self.assertEqual(sorted([attestation.TRUST_ROOT, attestation.SIGNER]), sorted(os.listdir(trust)))
        self.assertEqual(before, held_now(), "the files there before, kept")

    def older_release(self):
        """This release's zip as a release made before a domain controller's install was: its install_app.py takes no
        --account-sid; under its version's name, its SHA256SUMS and its bundle beside it, as a release publishes them."""
        folder = os.path.join(self.root, "older")
        os.makedirs(folder, exist_ok=True)
        older = os.path.join(folder, os.path.basename(self.zip))
        with zipfile.ZipFile(self.zip) as source, zipfile.ZipFile(older, "w") as made:
            for item in source.infolist():
                data = source.read(item)
                if item.filename == "scripts/install_app.py":
                    self.assertIn(b'"--account-sid"', data)
                    data = data.replace(b'"--account-sid"', b'"--service-account-sid"')
                made.writestr(item, data)
        with open(older, "rb") as handle:
            digest = hashlib.sha256(handle.read()).hexdigest()
        with open(os.path.join(folder, release.SUMS), "w", encoding="utf-8", newline="\n") as handle:
            handle.write("%s  %s\n" % (digest, os.path.basename(older)))
        shutil.copyfile(self.bundle, os.path.join(folder, os.path.basename(self.bundle)))
        return older

    def test_a_service_refused_its_start_or_not_reaching_running_is_said_never_a_success(self):
        """I88 (the owner's repair run on a fresh server): the service manager refuses the start (a domain controller's
        account without the right to log on as a service answers so), or the service ends at once (WinSW would not
        run, its host stopped): the run stops naming `sc.exe query TagPup` and WinSW's log folder, no success line, and
        says what is in place (every file, the service automatic), never "Nothing was installed"."""
        self.machine()
        code, said = self.run_installer(*self.given())   # the home made now: registered, not started
        self.assertEqual(0, code, said)
        self.assertNotIn(["start", "TagPup"], self.logged(self.sc_log))
        self.copy_machine_json()
        look = ("\" query TagPup says its state, and WinSW's log in %s says why" % self.log_folder())
        for case, given, why in (
                ("its host ended at once", {"starts_to": 1},
                 "the service TagPup was started and did not reach RUNNING (STATE 1 STOPPED): "),
                ("its start refused", {"refuse": "start"},
                 "the service manager did not start TagPup (sc start, exit 5): Access is denied. ")):
            with self.subTest(case):
                self.sc(start=2, **given)
                code, said = self.run_installer(*self.given())
                self.assertEqual(1, code, said)
                self.assertRegex(said, "Installed, not running: " + re.escape(why + '"') + r'[^"]*\\sc\.exe'
                                 + re.escape(look + ". Every file is in place and TagPup is registered automatic: "
                                             "mend that, then "))
                self.assertNotIn("was installed", said)
                self.assertNotIn("started      TagPup  (STATE", said, "no success line")
                self.assertEqual(self.registered(), self.service(), "the service as registered, nothing else set")

    @unittest.skipUnless(os.environ.get("GITHUB_ACTIONS") == "true" and ctypes.windll.shell32.IsUserAnAdmin(),
                         "registers a service with Windows: GitHub's elevated runner alone, never this PC")
    def test_the_service_manager_holds_the_account_the_quoted_program_and_the_one_privilege(self):
        """I88 (P-S14): the attached installer, the real sc.exe: the service registered as NT SERVICE\\TagPup, its
        program quoted, SeChangeNotifyPrivilege alone, automatic; then removed."""
        sc = os.path.join(os.environ.get("SYSTEMROOT", r"C:\Windows"), "System32", "sc.exe")

        def asked(*args):
            done = processes.run([sc] + list(args), capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
            return done.returncode, done.stdout
        self.assertEqual(1060, asked("qc", "TagPup")[0], "no TagPup service on the runner before")
        self.addCleanup(asked, "delete", "TagPup")
        self.machine()
        code, said = self.run_installer(command=self.command(*self.given(), installer=self.attached))
        self.assertEqual(0, code, said)
        code, qc = asked("qc", "TagPup")
        self.assertEqual(0, code, qc)
        self.assertRegex(qc, r"(?m)^\s*SERVICE_START_NAME\s*:\s*NT SERVICE\\TagPup\s*$")
        self.assertRegex(qc, r"(?m)^\s*BINARY_PATH_NAME\s*:\s*%s\s*$" % re.escape('"%s"' % self.exe()))
        self.assertRegex(qc, r"(?m)^\s*START_TYPE\s*:\s*2\b")
        code, privileges = asked("qprivs", "TagPup")
        self.assertEqual(0, code, privileges)
        self.assertEqual(["SeChangeNotifyPrivilege"], re.findall(r"\bSe[A-Za-z]+Privilege\b", privileges))
        self.assert_made_with_the_services_rights(self.rights(self.tagpup_home))


if __name__ == "__main__":
    unittest.main()
