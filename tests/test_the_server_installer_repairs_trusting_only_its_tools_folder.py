"""I81: the tools folder is set administrators-only on every run, a second run changing nothing and a right added there
since taken away; one the installer did not make is refused before anything runs, an empty one made by hand taken, and
so is one under a folder another account may change, a junction or a subst drive; gh and ffmpeg are unpacked from
their pinned zips into folders made anew, never taken from a folder anyone may write (a DLL beside it neither), and a
download that fails or differs stops it before anything runs, saying what it put. A zip given (-Ffmpeg, -Release) is
copied into the run's own folder, administrators-only, and only the copy read: one swapped for another as soon as the
installer has closed it has nothing of it unpacked or run.

I87: the installer, run as an administrator, writes, removes and opens nothing under the home or the app folder, which
the service's account may write: run with -NoService, the home and -To absent, they stay absent, and run again with
each a junction to a canary folder, the canary's listing and stamps are unchanged and none of its files opened; -To
for a service install, a -Repo carrying a flag and a -Channel that is none stop it before anything is downloaded; what
answers on -Port (a redirect, a page, 10 MB, terminal escapes, silence) is asked over loopback and decides nothing, the
same exit and none of its bytes printed; a drop a run left half made is made anew, and every other drop removed; the
rehearsal's mark and its host command are written by a -NoService run alone and removed by a service install.

The installer, its release and its stand-ins are server_installer's (`Installer`); what answers on -Port is
test_the_server_installer_runs_once_from_a_verified_release's.
"""
import glob
import os
import re
import shutil
import subprocess
import sys
import threading
import unittest
import unittest.mock
import zipfile
from xml.etree import ElementTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from server_installer import (  # noqa: E402
    FFMPEG_ENTRIES,
    FFMPEG_VERSION,
    GH_VERSION,
    Installer,
    OLDER,
    PLANTED,
    ROOT,
    RUN_SECONDS,
    SC_LINE,
    _INSTALLER,
    broken,
    junction,
    let_go,
    oplock,
    owned_by_administrators,
    pinned_zip,
    powershell,
    read_bytes,
    stamps,
    standin,
    swap_once_read,
    tree,
    write_bytes,
)
import install_app  # noqa: E402
from free_port import free_port  # noqa: E402
from tagpup import config, deploy  # noqa: E402
from tagpup.core import processes  # noqa: E402
from tagpup.deploy import release  # noqa: E402
from tagpup.deploy import host as hosts  # noqa: E402


class TheInstallRepairs(Installer):
    def test_the_tools_folder_is_set_administrators_only_on_every_run_and_a_second_run_changes_nothing(self):
        """I81: the owner an administrator's PowerShell gives (Administrators; the test's own account here), its root
        protected; run again nothing changes, the drop's neither; a right someone added beneath it since is taken
        away."""
        self.machine()
        args = self.given()
        self.assertEqual(0, self.run_installer(*args)[0])
        first, files = self.rights(self.tools), self.files(self.tools)
        owner, sddl = first[""].split("|")
        self.assertRegex(sddl, r"^D:P(\(A;OICI;(FA|0x1200a9);;;[^)]+\)){3,4}$", "protected: its own rights alone")
        for who, what in (("SY", "FA"), ("BA", "FA"), ("BU", "0x1200a9")):
            self.assertIn("(A;OICI;%s;;;%s)" % (what, who), sddl)
        for path in (os.path.join("gh", "gh.exe"), "uv.exe", os.path.join("ffmpeg", "ffmpeg.exe"),
                     os.path.relpath(self.python, self.tools),
                     os.path.relpath(os.path.join(self.drop(), deploy.ZIP % self.version), self.tools)):
            self.assertRegex(first[os.sep + path], r"^%s\|D:(\(A;[A-Z]*ID;[^)]+\)){3,4}$" % re.escape(owner),
                             "%s: the owner's, inheriting the root's rights alone, none of its own" % path)
        code, said = self.run_installer(*args)
        self.assertEqual(0, code, said)
        again = self.rights(self.tools)
        self.assertEqual(first, again, "run again, no right changed: %s" % sorted(
            (path, first.get(path), again.get(path)) for path in set(first) | set(again) if first.get(path) != again.get(path)))
        self.assertEqual(files, self.files(self.tools), "nor a file")
        added = processes.run(["icacls", os.path.join(self.tools, "uv.exe"), "/grant", "*S-1-5-11:(M)"],
                              capture_output=True, text=True, timeout=60)
        self.assertEqual(0, added.returncode, added.stdout)
        self.assertNotEqual(first, self.rights(self.tools))
        self.assertEqual(0, self.run_installer(*args)[0])
        self.assertEqual(first, self.rights(self.tools), "the right added is taken away")

    def test_a_tools_folder_the_installer_did_not_make_is_refused_and_an_empty_one_taken(self):
        self.machine()
        os.makedirs(self.tools)
        write_bytes(os.path.join(self.tools, "python311.dll"), b"put there by another account")
        before = self.rights(self.tools)
        code, said = self.run_installer(*self.given())
        self.assert_refused_before_the_release_ran(code, said, "%s holds files and was not made by this installer"
                                                   % self.tools)
        self.assertEqual([], self.logged(self.gh_log), "nothing ran: gh neither")
        self.assertEqual(before, self.rights(self.tools), "its rights unchanged")
        os.remove(os.path.join(self.tools, "python311.dll"))
        code, said = self.run_installer(*self.given())
        self.assertEqual(0, code, said)
        granted = ("administrators-only" if owned_by_administrators() else
                   r"administrators and .+ \(S-1-5-21-[0-9-]+\) only: this PowerShell is not run as administrator")
        self.assertRegex(said, r"tools        %s  \(made now, %s\)" % (re.escape(self.tools), granted))

    def test_a_gh_an_ffmpeg_and_a_dll_in_a_folder_anyone_may_write_are_neither_copied_nor_run(self):
        """I81: gh and ffmpeg (a shared build's DLL beside it) first on the PATH the installer is started with, in a
        folder another account may write: neither copied nor run; the pinned zips' are, as the administrator and under
        the service. A file put in <Tools>\ffmpeg since, a program there cut short and a folder a run ended part way
        left: the folder made anew, the leftover swept."""
        self.machine()
        planted, anyone = os.path.join(self.root, "logs", "planted.txt"), os.path.join(self.root, "anyone")
        for name in ("gh.exe", "ffmpeg.exe", "ffprobe.exe"):
            standin(os.path.join(anyone, name), PLANTED % {"log": planted})
        write_bytes(os.path.join(anyone, "avcodec-61.dll"), b"a shared build's")
        self.env["PATH"] = anyone + os.pathsep + self.env["PATH"]
        args = self.given()
        code, said = self.run_installer(*args)
        self.assertEqual(0, code, said)
        self.assertFalse(os.path.exists(planted), "nothing found on the disk ran")
        copies, gh = os.path.join(self.tools, "ffmpeg"), os.path.join(self.tools, "gh")
        self.assertEqual(self.ffmpeg, self.files(copies), "the pinned zip's ffmpeg and ffprobe alone")
        with open(self.ran_log, encoding="utf-8") as handle:
            ran = sorted(set(os.path.dirname(line.strip()) for line in handle if line.strip()))
        self.assertEqual(sorted([copies, gh]), ran, "only <Tools>' programs ran")
        self.assertIn("--tools %s" % self.tools, ElementTree.parse(self.xml()).findtext("arguments"),
                      "the host's server runs them too")

        write_bytes(os.path.join(copies, "avcodec-61.dll"), b"put there since")
        write_bytes(os.path.join(copies, "ffprobe.exe"), b"cut short")
        os.makedirs(os.path.join(self.tools, "gh.%s.new" % ("0" * 32)))
        code, said = self.run_installer(*args)
        self.assertEqual(0, code, said)
        self.assertEqual(self.ffmpeg, self.files(copies), "made anew: nothing else stays")
        self.assertIn("ffmpeg       %s  (ffmpeg %s, the bytes of the zip whose SHA-256 is pinned: put there now)"
                      % (copies, FFMPEG_VERSION), said)
        self.assertIn("gh           %s  (gh %s, the bytes of the zip whose SHA-256 is pinned: kept)" % (gh, GH_VERSION), said)
        self.assertEqual([], [name for name in os.listdir(self.tools) if name.endswith((".new", ".old"))], "swept")

    def test_a_given_zip_swapped_once_the_installer_has_read_it_is_never_unpacked_nor_run(self):
        """-Ffmpeg's zip and -Release's, in a folder another account may write: each swapped for one holding a planted
        program as soon as the installer has closed it. Only the copies, in the run's own folder (administrators-only),
        are read after: nothing planted is unpacked into <Tools> or runs, and the release given is dropped."""
        self.machine()
        planted, given, swaps = (os.path.join(self.root, *name) for name in (("logs", "planted.txt"), ("given",), ("swaps",)))
        os.makedirs(given)
        ffmpeg, zip_path = os.path.join(given, "ffmpeg.zip"), os.path.join(given, os.path.basename(self.zip))
        for source, to in ((self.ffmpeg_zip, ffmpeg), (self.zip, zip_path), (os.path.join(self.out, release.SUMS), given),
                           (self.bundle, given)):
            shutil.copy(source, to)
        bad_ffmpeg = pinned_zip(swaps, "ffmpeg.zip", {entry: PLANTED % {"log": planted} for entry in FFMPEG_ENTRIES.values()})
        bad_release = os.path.join(swaps, os.path.basename(self.zip))
        with zipfile.ZipFile(self.zip) as real, zipfile.ZipFile(bad_release, "w") as bad:
            for entry in real.infolist():
                planting = entry.filename == "scripts/install_app.py"
                bad.writestr(entry, (b"open(%r, 'a').write('ran')\n" % planted.encode() if planting else b"") + real.read(entry))
        out, done, swapped = os.path.join(self.root, "logs", "out.txt"), threading.Event(), [threading.Event(), threading.Event()]
        locks = [oplock(ffmpeg), oplock(zip_path)]
        self.assertNotIn(None, locks, "no other process has the zips given open")
        with open(out, "wb") as handle:  # self.env is Installer's: TAGPUP_NO_JOBS=1, so the server it starts runs no jobs
            run = processes.start(self.command("-Release", zip_path, "-Ffmpeg", ffmpeg, "-WinSW", self.winsw,
                                               "-Port", str(free_port())),
                                  stdout=handle, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, env=self.env, cwd=self.root)
        rights = {}

        def run_folder():
            """The run's own folder, read while the installer waits to open ffmpeg's zip in it: made, and still there
            however long the read takes. Read after, it raced the run's end, which removes it: on GitHub's busy runner a
            read 30 s long found it gone (run 52894826331)."""
            for folder in glob.glob(os.path.join(self.env["TEMP"], "TagPup-installer-*")):
                rights[folder] = powershell("(Get-Acl -LiteralPath '%s').GetSecurityDescriptorSddlForm('Access')"
                                            % folder).stdout.strip()
        threads = [threading.Thread(target=swap_once_read, args=(lock, path, bad, each, done, held))
                   for lock, path, bad, each, held in zip(locks, (ffmpeg, zip_path), (bad_ffmpeg, bad_release), swapped,
                                                          (run_folder, None))]
        try:
            for thread in threads:
                thread.start()
            run.wait(timeout=RUN_SECONDS)
        finally:
            done.set()
            for thread in threads:
                thread.join(timeout=60)
            if run.poll() is None:
                processes.kill_tree(run.pid)
        with open(out, encoding="utf-8", errors="replace") as handle:
            said = handle.read()
        self.assertEqual([True, True], [each.is_set() for each in swapped], "each given zip swapped once closed: %s" % said)
        self.assertEqual(1, len(rights), rights)
        sddl, = rights.values()
        self.assertRegex(sddl, r"^D:P(AI)?(\(A;OICI;FA;;;[^)]+\)){2,3}$", "the run's folder: administrators-only")
        self.assertNotRegex(sddl, r";(BU|AU|WD)\)", "no one else's")
        self.assertEqual(0, run.returncode, said)
        self.assertFalse(os.path.exists(planted), "nothing of a swapped zip ran")
        self.assertEqual(self.ffmpeg, self.files(os.path.join(self.tools, "ffmpeg")), "the pinned bytes, the copy's")
        self.assert_dropped()
        self.assertIn("release      %s  (copied: the copy's SHA-256 and attestation checked)" % zip_path, said)

    def test_a_tools_folder_another_account_could_swap_is_refused_before_anything_runs(self):
        """Under a folder granting Authenticated Users Modify, or only delete-child or only write-DAC (whoever may
        delete what is in it, or change who may, may put a folder of their own where <Tools> is), a junction, beneath
        one, or on a subst drive: refused before anything runs. The same depth without the right is taken."""
        self.machine()
        shared, real, link, dc, wdac = (os.path.join(self.root, name)
                                        for name in ("shared", "real", "junction", "dc", "wdac"))
        for folder in (shared, real, dc, wdac, os.path.join(self.root, "plain")):
            os.makedirs(folder)
        for command in (["icacls", shared, "/grant", "*S-1-5-11:(OI)(CI)M"], ["icacls", dc, "/grant", "*S-1-5-11:(DC)"],
                        ["icacls", wdac, "/grant", "*S-1-5-11:(WDAC)"]):
            done = processes.run(command, capture_output=True, text=True, timeout=60)
            self.assertEqual(0, done.returncode, done.stdout + done.stderr)
        junction(link, real)
        letter = next(each + ":" for each in "TUVWXYZ" if not os.path.exists(each + ":\\"))
        done = processes.run(["subst", letter, real], capture_output=True, text=True, timeout=60)
        self.assertEqual(0, done.returncode, done.stdout)
        self.addCleanup(processes.run, ["subst", letter, "/D"], capture_output=True, timeout=60)
        for self.tools, why in (
                (os.path.join(shared, "tools"), "%s, above %s, lets " % (shared, os.path.join(shared, "tools"))),
                (os.path.join(dc, "tools"), "%s, above %s, lets " % (dc, os.path.join(dc, "tools"))),
                (os.path.join(wdac, "tools"), "%s, above %s, lets " % (wdac, os.path.join(wdac, "tools"))),
                (link, "%s is a junction or a link" % link),
                (os.path.join(link, "tools"), "%s, above %s, is a junction or a link" % (link, os.path.join(link, "tools"))),
                (letter + "\\tools", "%s\\tools (-Tools) is not on a disk of this machine's own" % letter)):
            code, said = self.run_installer("-Release", self.zip, "-Port", str(free_port()))
            self.assert_refused_before_the_release_ran(code, said, why)
            self.assertEqual([], self.logged(self.gh_log), "nothing ran: gh neither")
            if self.tools.startswith((shared, dc, wdac)):
                self.assertIn("(S-1-5-11) delete or change it", said)
        self.tools = os.path.join(self.root, "plain", "tools")
        code, said = self.run_installer("-WhatIf")
        self.assertEqual(0, code, said)

    def test_the_installer_spells_the_tools_folder_as_the_host_does(self):
        """The one owner of the tools folder's layout, of uv's only-managed and of the drop is tagpup.deploy (its
        host); the installer, which runs before any of the release's code, spells them as it does."""
        with open(os.path.join(ROOT, "scripts", "Install-TagPup.ps1"), encoding="utf-8") as handle:
            script = handle.read()
        folders = dict(hosts.PROGRAMS)
        self.assertIn("$UvIn, $GhIn, $FfmpegIn, $PythonIn = '%s', '%s', '%s', '%s'" % (
            folders["uv"], folders["gh"], folders["ffmpeg"], hosts.UV_PYTHON), script)
        self.assertEqual(folders["ffmpeg"], folders["ffprobe"])
        self.assertEqual("", folders["uv"], "uv.exe at the tools folder's root")
        self.assertIn("$env:UV_PYTHON_PREFERENCE = '%s'" % hosts.UV_PYTHON_PREFERENCE, script)
        self.assertIn("$DropIn, $DropCode, $ZipName = '%s', '%s', '%s'" % (
            deploy.DROP, deploy.DROP_CODE, deploy.ZIP.replace("%s", "{0}")), script, "where the host finds the drop")
        self.assertIn("[ValidateSet('%s')][string]$Channel = '%s'" % ("', '".join(deploy.CHANNELS), deploy.CHANNELS[0]),
                      script, "the channels the host takes")
        self.assertIn("$ServiceName, $ServiceIn = '%s', '%s'" % (install_app.SERVICE_ID, install_app.SERVICE), script,
                      "the service WinSW's XML names, and its folder")
        self.assertIn(SC_LINE, _INSTALLER, "System32's service manager, by its full path")

    def test_a_drop_a_run_left_half_made_is_made_anew_and_every_other_drop_removed(self):
        """A run ended part way (a power cut, Ctrl+C) between moving the drop there aside and moving its new one in:
        the host sees no drop of that version, the half copy no version's (Put-Folder's leftovers are named so), and
        an older release's drop was left there. Run again: the drop is made anew, whole, and nothing else stays."""
        self.machine()
        self.assertEqual(0, self.run_installer(*self.given())[0])
        whole, drops = self.files(self.drop()), os.path.dirname(self.drop())
        os.rename(self.drop(), "%s.%s.old" % (self.drop(), "1" * 32))
        half = "%s.%s.new" % (self.drop(), "2" * 32)
        os.makedirs(os.path.join(half, deploy.DROP_CODE))
        write_bytes(os.path.join(half, deploy.ZIP % self.version), read_bytes(self.zip)[:1000])
        os.makedirs(os.path.join(drops, OLDER, deploy.DROP_CODE))
        self.assertEqual([OLDER], [name for name in os.listdir(drops) if deploy.VERSION_NAME.match(name)],
                         "what the host would see: this version's drop not there")
        code, said = self.run_installer(*self.given())
        self.assertEqual(0, code, said)
        self.assertIn("drop         %s  (release %s, its SHA256SUMS and %s, and the code it unpacked: put there now)"
                      % (self.drop(), self.version, release.BUNDLE), said)
        self.assert_dropped()
        self.assertEqual(whole, self.files(self.drop()), "whole again")

    def test_a_rehearsal_opens_nothing_under_its_home_or_app_folder_absent_or_junctions_to_a_canary(self):
        """I87 (P-S8): -NoService with the home and -To absent: they stay absent. Again with each a junction to a
        canary folder holding what a home and an app folder hold: the canary's listing and stamps are unchanged and
        none of its files is opened. The rehearsal's mark and its host command are in the tools folder; a service
        install of it (the home a junction still) removes both, and -To is refused for it before anything is
        downloaded."""
        self.machine()
        absent = os.path.join(self.root, "absent")
        home, app = os.path.join(absent, "home"), os.path.join(absent, "app")
        code, said = self.run_installer(command=self.command(*self.given("-NoService", "-To", app), home=home))
        self.assertEqual(0, code, said)
        self.assertFalse(os.path.exists(absent), "neither made")
        mark, cmd = (os.path.join(self.tools, hosts.SERVICE, name) for name in (hosts.NO_SERVICE, install_app.HOST_BY_HAND))
        self.assertTrue(os.path.isfile(mark), "the tools folder marked -NoService: the host may run in a window")
        with open(cmd, encoding="utf-8") as handle:
            by_hand = handle.read()
        self.assertIn(os.path.join(self.tools, hosts.HOST, hosts.START), by_hand)
        self.assertIn("--installed %s --home %s" % (app, home), by_hand)
        self.assertEqual([], self.logged(self.sc_log), "a rehearsal registers nothing")

        canaries = {}
        for name in ("home", "app"):
            canary = canaries[name] = os.path.join(self.root, "canary-" + name)
            for path in (deploy.MACHINE_FILE, config.MACHINE_ROOTS_FILE, "current.txt", os.path.join("servers", "8090.json"),
                         os.path.join(deploy.VERSIONS, OLDER, "tagpup_web.py"), os.path.join(hosts.HOST, hosts.STATE)):
                os.makedirs(os.path.dirname(os.path.join(canary, path)), exist_ok=True)
                write_bytes(os.path.join(canary, path), b"{}\n")
        os.makedirs(absent)
        junction(home, canaries["home"])
        junction(app, canaries["app"])
        locks = [oplock(os.path.join(canary, path)) for canary in canaries.values() for path in tree(canary)]
        self.assertNotIn(None, locks)
        before = {name: stamps(canary) for name, canary in canaries.items()}
        try:
            code, said = self.run_installer(command=self.command(*self.given("-NoService", "-To", app), home=home))
            self.assertEqual(0, code, said)
            self.assertEqual([], [lock for lock in locks if broken(lock)], "no file under the home or the app opened")
            code, said = self.run_installer(command=self.command(*self.given("-To", app), home=home))
            self.assertEqual(1, code, said)
            self.assertIn("Nothing was installed: -To names a -NoService rehearsal's app folder alone: a service's is %s"
                          % os.path.join(home, "app"), said)
            code, said = self.run_installer(command=self.command(*self.given(), home=home))
            self.assertEqual(1, code, said)
            self.assertIn("installed: %s (home) is a junction or a link" % home, said, "a service install refuses it")
            self.assertEqual([], [lock for lock in locks if broken(lock)], "a service install opens none either")
            self.assertEqual(before, {name: stamps(canary) for name, canary in canaries.items()}, "the canaries unchanged")
        finally:
            for lock in locks:
                let_go(lock)
        self.assertEqual([["qc", "TagPup"]], self.logged(self.sc_log), "nor registers anything: the service read alone")
        code, said = self.run_installer(*self.given())
        self.assertEqual(0, code, said)
        self.assertFalse(os.path.exists(mark) or os.path.exists(cmd), "a service install's tools folder: no mark")
        self.assertIn("removed      %s" % mark, said)

    def test_a_repo_or_channel_carrying_a_flag_stops_before_anything_is_downloaded(self):
        """I87 (P-S9): what the administrator types is passed to gh and into the service's XML: a -Repo that is not
        <owner>/<name> or a -Channel that is none stops the run before anything is put or run."""
        self.machine()
        for case, command in (("a flag in -Repo", self.command(*self.given(), repo="a/b --x")),
                              ("a line in -Repo", self.command(*self.given(), repo="a/b\n")),
                              ("another channel", self.command(*self.given("-Channel", "other")))):
            with self.subTest(case):
                code, said = self.run_installer(command=command)
                self.assertNotEqual(0, code, said)
                self.assertFalse(os.path.exists(self.tools), "nothing put in the tools folder")
                self.assertEqual([], self.logged(self.gh_log), "nothing ran: gh neither")


if __name__ == "__main__":
    unittest.main()
