"""I80: the server's one-time installer and its repair mode (scripts/Install-TagPup.ps1;
docs/plans/server-install-and-updates.md, U6 and "The service installs itself"), run by PowerShell in a home of its own.

A release of a small repository holding TagPup's own package and installer scripts is built by scripts/build_release.py,
and the installer it attached runs against a scratch home: with -WhatIf it prints each step and runs nothing, a
relative path read from where PowerShell stands; given the zip (-Release), it downloads uv and checks its zip, verifies
the release and drops it in the tools folder (the zip, its SHA256SUMS and bundle, the code it unpacked), then hands over
to the dropped release's own install_app.py --service, which writes the host and WinSW's XML there; it installs no
version; run again it repairs from the newest release, the same drop kept; a uv.exe planted in the tools folder is replaced, never run; a changed release, a refused attestation or
a changed uv zip stops it before any of the release runs; an older attested build served under the newest release's
name is refused; two runs at once drop one release, whole; on the prerelease channel it takes the greatest version's
tag. The drop is unpacked by .NET's zip reader: a verified release whose zip holds an entry outside the folder it is
unpacked into (`..\\x`) or naming a stream (`a:b`) is refused whole, nothing of it unpacked. Windows Server 2016's
PowerShell offers SSL 3 and TLS 1.0 unless told: every download offers TLS 1.2 alone (set once, assigned, at the
script's top, no certificate callback), and a server refusing it is a sentence naming TLS 1.2, never a stack.

I83: the release is verified against the attestation's bundle published beside it, the installer's gh and
release.attestation_command asked alike; a -Release zip without its bundle stops before anything is put in the tools
folder, and a release downloaded without one is refused before any of it runs. On GitHub's runs alone, the real gh,
with no token and no sign-in, proves this repository's newest release with its bundle, and refuses that valid bundle
asked for another repository's.

I87 (P-S10): what answers on -Port (a redirect, a page, 10 MB, terminal escapes, silence) is asked over loopback
and decides nothing, the same exit and none of its bytes printed; a server naming its version is said, that
version alone.

The installer, its release and its stand-ins are server_installer's (`Installer`).
"""
import os
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
import unittest
import unittest.mock
import zipfile
from xml.etree import ElementTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from server_installer import (  # noqa: E402
    ANSWERS,
    FFMPEG_VERSION,
    GH_VERSION,
    Installer,
    Listener,
    OLDER,
    PLANTED,
    POWERSHELL,
    REPO,
    ROOT,
    RUN_SECONDS,
    UNPRINTED,
    http,
    read_bytes,
    standin,
    tree,
    write_bytes,
)
import own_home  # noqa: E402
from free_port import free_port  # noqa: E402
from tagpup import deploy  # noqa: E402
from tagpup.core import processes  # noqa: E402
from tagpup.core.result import Unavailable  # noqa: E402
from tagpup.deploy import environments, release  # noqa: E402
from tagpup.deploy import host as hosts  # noqa: E402


def refusing_tls(test):
    """A server on a port of its own that reads each ClientHello and answers TLS's fatal protocol_version alert, as one
    taking none of the versions offered does: (its port, the hellos it read)."""
    server = socket.create_server(("127.0.0.1", 0))
    server.settimeout(0.5)
    hellos, done = [], threading.Event()

    def serve():
        deadline = time.monotonic() + RUN_SECONDS
        while not done.is_set() and time.monotonic() < deadline:
            try:
                connection, _ = server.accept()
            except OSError:   # no one asked in half a second, or the socket closed
                continue
            with connection:
                try:
                    connection.settimeout(5)
                    hello = b""
                    while len(hello) < 5 or len(hello) < 5 + int.from_bytes(hello[3:5], "big"):
                        more = connection.recv(65536)
                        if not more:
                            break
                        hello += more
                    hellos.append(hello)
                    connection.sendall(b"\x15\x03\x03\x00\x02\x02\x46")
                except OSError:
                    pass
    thread = threading.Thread(target=serve, daemon=True)
    thread.start()

    def close():
        done.set()
        server.close()
        thread.join(timeout=30)
    test.addCleanup(close)
    return server.getsockname()[1], hellos


def offered(hello):
    """A ClientHello record's (client_version, its supported_versions extension or None): a client of TLS 1.2 alone
    says 0x0303 and offers no supported_versions, the list by which a client offers 1.3 beside older ones (RFC 8446,
    4.2.1)."""
    body = hello[9:]   # the record's header (5) and the handshake's (4)
    at = 2 + 32   # client_version, random
    at += 1 + body[at]   # session id
    at += 2 + int.from_bytes(body[at:at + 2], "big")   # cipher suites
    at += 1 + body[at]   # compression methods
    end, at = at + 2 + int.from_bytes(body[at:at + 2], "big"), at + 2
    versions = None
    while at < end:
        kind, size = int.from_bytes(body[at:at + 2], "big"), int.from_bytes(body[at + 2:at + 4], "big")
        if kind == 43:
            versions = body[at + 4:at + 4 + size]
        at += 4 + size
    return body[:2], versions


class TheInstallRunsOnce(Installer):
    def test_a_dry_run_prints_each_step_and_runs_and_writes_nothing(self):
        before = tree(self.root, leave=("local", "roaming", "temp", "user"))
        code, said = self.run_installer("-WhatIf")
        self.assertEqual(0, code, said)
        with open(os.path.join(ROOT, "tagpup_web.py"), encoding="utf-8") as handle:
            port = re.search(r"^PORT = (\d+)$", handle.read(), re.M).group(1)
        for step in ("What if: download gh %s" % GH_VERSION, "What if: download ffmpeg %s" % FFMPEG_VERSION,
                     "What if: download uv 0.11.24", "What if: uv python install %s --no-bin" % environments.PYTHON,
                     "What if: download the newest release of %s's latest channel with gh" % REPO,
                     "What if: check its SHA-256 against SHA256SUMS and its attestation",
                     "What if: put the release, its SHA256SUMS", "install_app.py --service", "--port %s " % port,
                     "--repo %s --channel latest" % REPO, "What if: make it and %s, each once, empty" % self.app,
                     "What if: register it as NT SERVICE\\TagPup, its program \"%s\", on demand" % self.exe(),
                     "What if: ask over loopback",
                     "Dry run (-WhatIf). Nothing was changed."):
            self.assertIn(step, said, "each step printed; the port tagpup_web.PORT")
        self.assertEqual([], self.logged(self.gh_log) + self.logged(self.sc_log), "a dry run runs no program")
        self.assertEqual(before, tree(self.root, leave=("local", "roaming", "temp", "user")), "nothing written")

        # Dot-run where PowerShell stands (`cd`), its process started elsewhere: a relative path is PowerShell's.
        run = "Set-Location -LiteralPath '%s'; & '%s' -TagPupHome .\\home -Repo %s -Tools .\\tools -WhatIf" % (
            self.root, self.installer, REPO)
        code, said = self.run_installer(command=[POWERSHELL, "-NoProfile", "-NonInteractive", "-ExecutionPolicy",
                                                 "Bypass", "-Command", run])
        self.assertEqual(0, code, said)
        # PowerShell's location spells an 8.3 name (a CI runner's TEMP) out; a path given whole is printed as given.
        home, tools = (os.path.realpath(path) for path in (self.tagpup_home, self.tools))
        self.assertIn("home         %s  " % home, said)
        self.assertIn("tools        %s  " % tools, said)

    def test_dropped_from_a_release_then_repaired_from_the_newest_the_drop_kept(self):
        self.machine()
        port = free_port()
        code, said = self.run_installer("-Release", self.zip, "-WinSW", self.winsw, "-Port", str(port))
        self.assertEqual(0, code, said)
        self.assert_dropped()
        self.assertIn("port         %d  (nothing answers: the host takes %s from the drop at its next start only when "
                      "it is newer than the version current.txt names, or mends it when it is that version and its "
                      "folder or environment is missing, and says in WinSW's log when it leaves it)"
                      % (port, self.version), said)
        self.assertIn('service      TagPup  (NT SERVICE\\TagPup, its program "%s", SeChangeNotifyPrivilege alone, '
                      'automatic: registered now)' % self.exe(), said)
        xml = ElementTree.parse(self.xml())
        self.assertEqual(self.python, xml.findtext("executable"), "the host runs on the Python in the tools folder")
        self.assertIn('--home %s --port %d --tools %s' % (self.tagpup_home, port, self.tools), xml.findtext("arguments"))
        self.assertIn('--repo %s --channel latest' % REPO, xml.findtext("arguments"), "-Repo's and -Channel's")
        self.assertEqual(os.path.join(self.tools, hosts.HOST), xml.findtext("workingdirectory"))
        self.assertTrue(os.path.isfile(os.path.join(self.tools, hosts.HOST, hosts.START)))
        self.assertFalse(os.path.exists(os.path.join(self.tools, hosts.SERVICE, hosts.NO_SERVICE)), "a service's")
        self.assertEqual(read_bytes(self.uv), read_bytes(os.path.join(self.tools, "uv.exe")),
                         "the uv of the zip whose SHA-256 is pinned, kept for the service")
        self.assertEqual([["--version"], ["python", "install", environments.PYTHON, "--no-bin"],
                          ["python", "find", environments.PYTHON]], self.logged(self.uv_log),
                         "uv's pinned version, then its Python: no environment built, the service's account builds it")
        attested = [args for args in self.logged(self.gh_log) if args[:2] == ["attestation", "verify"]]
        copy = attested[0][2]
        self.assertEqual((self.env["TEMP"], os.path.basename(self.zip)),
                         (os.path.dirname(os.path.dirname(os.path.dirname(copy))), os.path.basename(copy)),
                         "the copy in the run's own folder is what is checked, never the zip given")
        self.assertEqual([release.attestation_command(copy, REPO)[1:]], attested,
                         "the installer checks the attestation as the host's install does, before running its code")
        for args in self.logged(self.uv_log) + self.logged(self.gh_log):
            for arg in args:
                if os.path.isabs(arg):   # the test's, or the release given
                    self.assertTrue(arg.startswith((self.root, self.out)), "nothing outside the home: %s" % arg)

        # Run again: the newest release of the channel, the same, its drop kept; the service's files again.
        dropped = self.files(self.drop())
        os.remove(self.xml())
        code, said = self.run_installer("-Port", str(port), "-WinSW", self.winsw)
        self.assertEqual(0, code, said)
        self.assertTrue(os.path.isfile(self.xml()))
        self.assertNotIn("put there now", said, "uv downloaded again and checked; gh's, ffmpeg's and the drop kept")
        self.assertIn("drop         %s  (release %s, its SHA256SUMS and %s, and the code it unpacked: kept)"
                      % (self.drop(), self.version, release.BUNDLE), said)
        self.assertEqual(dropped, self.files(self.drop()))
        self.assertIn("service      TagPup  (NT SERVICE\\TagPup, its program \"%s\", SeChangeNotifyPrivilege alone, "
                      "automatic: read back, left as it is)" % self.exe(), said)
        self.assertIn(["release", "view", "--repo", REPO, "--json", "tagName", "--jq", ".tagName"],
                      self.logged(self.gh_log), "the latest channel's newest release, asked of gh")
        self.assert_dropped()
        self.assertEqual([], os.listdir(self.env["TEMP"]), "the download is removed")

    def test_a_uv_planted_in_the_tools_folder_is_replaced_and_never_run(self):
        self.machine()
        self.assertEqual(0, self.run_installer(*self.given())[0])
        planted_log = os.path.join(self.root, "logs", "planted.txt")
        standin(os.path.join(self.tools, "uv.exe"), PLANTED % {"log": planted_log})
        code, said = self.run_installer(*self.given())
        self.assertEqual(0, code, said)
        self.assertFalse(os.path.exists(planted_log), "a uv.exe on the disk saying the pinned version never runs")
        self.assertEqual(read_bytes(self.uv), read_bytes(os.path.join(self.tools, "uv.exe")),
                         "replaced by the pinned zip's")
        self.assertIn("uv           %s  (uv 0.11.24, the bytes of the zip whose SHA-256 is pinned: put there now)"
                      % os.path.join(self.tools, "uv.exe"), said)

    def test_a_changed_release_a_refused_attestation_or_a_changed_uv_runs_none_of_it(self):
        self.machine()
        changed = os.path.join(self.root, "changed")
        os.makedirs(changed)
        shutil.copyfile(self.zip, os.path.join(changed, os.path.basename(self.zip)))
        with open(os.path.join(changed, os.path.basename(self.zip)), "ab") as handle:
            handle.write(b"cut or changed")
        shutil.copyfile(os.path.join(self.out, release.SUMS), os.path.join(changed, release.SUMS))
        shutil.copy(self.bundle, changed)
        code, said = self.run_installer("-Release", os.path.join(changed, os.path.basename(self.zip)),
                                        "-Port", str(free_port()))
        self.assert_refused_before_the_release_ran(
            code, said, "%s is not the file its SHA256SUMS names" % os.path.basename(self.zip))

        self.gh(attest=1)
        code, said = self.run_installer("-Release", self.zip, "-Port", str(free_port()))
        self.assert_refused_before_the_release_ran(code, said, "gh refused the release's attestation")

        self.gh()
        self.addCleanup(write_bytes, self.uv_zip, read_bytes(self.uv_zip))   # the class's zip, for the next test
        with open(self.uv_zip, "ab") as handle:
            handle.write(b"not uv's")
        code, said = self.run_installer("-Release", self.zip, "-Port", str(free_port()))
        self.assert_refused_before_the_release_ran(
            code, said, "the uv zip downloaded is not uv 0.11.24's: its SHA-256 is not the one pinned")

    def test_an_older_build_served_under_the_newest_releases_name_is_refused(self):
        self.machine()
        newer, served = "20271231-235959-0123456789ab", os.path.join(self.root, "served")
        os.makedirs(served)
        name = release.ZIP % newer
        shutil.copyfile(self.zip, os.path.join(served, name))   # attested, its SHA256SUMS written to match
        with open(os.path.join(served, release.SUMS), "w", encoding="utf-8") as handle:
            handle.write("%s  %s\n" % (release.sha256(self.zip), name))
        shutil.copy(self.bundle, served)
        self.gh(tag=newer, assets=served)
        code, said = self.run_installer("-WinSW", self.winsw, "-Port", str(free_port()))
        self.assert_refused_before_the_release_ran(
            code, said, "the zip GitHub served as release %s is version %s" % (newer, self.version))

    def test_a_release_without_its_bundle_runs_none_of_it_and_a_given_one_touches_no_tools(self):
        """I83 (P-S19): the administrator gives a zip downloaded by hand with its SHA256SUMS alone, or beside a file
        named as the bundle larger than any (P-S18): stopped before the tools folder is made, nothing run, nothing
        copied. The newest release published before release.yml attached the bundle, or with its bundle replaced by a
        larger file: downloaded, refused before any of it runs, gh never given it."""
        self.machine()
        alone = os.path.join(self.root, "alone")
        os.makedirs(alone)
        for source in (self.zip, os.path.join(self.out, release.SUMS)):
            shutil.copy(source, alone)
        given = os.path.join(alone, os.path.basename(self.zip))
        code, said = self.run_installer("-Release", given, "-Port", str(free_port()))
        self.assert_refused_before_the_release_ran(code, said, "%s has no %s beside it" % (given, release.BUNDLE))
        self.assertFalse(os.path.exists(self.tools), "nothing put in the tools folder")
        self.assertEqual([], self.logged(self.gh_log), "nothing ran: gh neither")
        large = os.path.join(alone, release.BUNDLE)
        with open(large, "wb") as handle:
            handle.truncate(release.MOST_ANSWER + 1)
        code, said = self.run_installer("-Release", given, "-Port", str(free_port()))
        self.assert_refused_before_the_release_ran(code, said, "%s is larger than any attestation's bundle" % large)
        self.assertFalse(os.path.exists(self.tools), "nothing put in the tools folder")
        self.assertEqual([], self.logged(self.gh_log), "nothing ran: gh neither")
        os.remove(large)

        self.gh(assets=alone)
        code, said = self.run_installer("-WinSW", self.winsw, "-Port", str(free_port()))
        self.assert_refused_before_the_release_ran(code, said, "release %s has no %s" % (os.path.basename(self.zip),
                                                                                         release.BUNDLE))
        downloads = [args for args in self.logged(self.gh_log) if args[:2] == ["release", "download"]]
        self.assertIn(release.BUNDLE, downloads[0], "the bundle asked of gh with the zip")
        self.assertEqual([], [args for args in self.logged(self.gh_log) if args[:1] == ["attestation"]])
        with open(large, "wb") as handle:
            handle.truncate(release.MOST_ANSWER + 1)
        code, said = self.run_installer("-WinSW", self.winsw, "-Port", str(free_port()))
        self.assertEqual(1, code, said)
        self.assertRegex(said, "Nothing was installed: .*%s is larger than any attestation's bundle"
                         % re.escape(release.BUNDLE))
        self.assertFalse(self.ran_python(), "none of the release's code ran")
        self.assertEqual([], [args for args in self.logged(self.gh_log) if args[:1] == ["attestation"]],
                         "gh is never given a bundle larger than any")
        with open(self.installer, encoding="utf-8") as handle:
            self.assertIn("$MostBundle = %d" % release.MOST_ANSWER, handle.read(), "release.MOST_ANSWER, spelled once "
                          "more where nothing of a release runs yet")

    def test_two_runs_at_once_drop_one_release_whole(self):
        """The second waits for the first's lock on the tools folder, from setting it to the service's files: the two
        together take as long as two runs. Each writes to a file of its own: a pipe read only after the other run
        ended would hold the one with the lock at its next line."""
        self.machine()
        port, runs = str(free_port()), []
        for each in range(2):
            out = os.path.join(self.root, "logs", "run-%d.txt" % each)
            # self.env is Installer's: TAGPUP_NO_JOBS=1, so the server it starts runs no jobs
            with open(out, "wb") as handle:
                runs.append((processes.start(self.command("-Release", self.zip, "-WinSW", self.winsw, "-Port", port),
                                             stdout=handle, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                             env=self.env, cwd=self.root), out))
            self.addCleanup(lambda run=runs[-1][0]: run.poll() is None and processes.kill_tree(run.pid))
        for run, out in runs:
            run.wait(timeout=2 * RUN_SECONDS)
            with open(out, encoding="utf-8", errors="replace") as handle:
                self.assertEqual(0, run.returncode, handle.read())
        self.assert_dropped()
        self.assertEqual(read_bytes(self.uv), read_bytes(os.path.join(self.tools, "uv.exe")))
        self.assertEqual([], [name for name in os.listdir(self.tools) if name.endswith((".new", ".old"))],
                         "each run's own copy of uv moved into place, none left")

    def test_whatever_answers_on_the_port_decides_nothing_and_none_of_its_bytes_is_printed(self):
        """I87 (P-S10): the server's port held by anyone's program: a redirect to one naming a version, a page, 10 MB,
        terminal escapes, a connection held open saying nothing. The same exit each time, the drop made, and nothing
        of what it sent printed; a server naming its version as one is said, and only that version."""
        self.machine()
        target = Listener(self, http(b"200 OK", b'{"version": "%s"}' % UNPRINTED.encode()))
        for case, (answer, unprinted) in ANSWERS.items():
            with self.subTest(case):
                held = Listener(self, answer(target.port))
                began = time.monotonic()
                code, said = self.run_installer(*self.given()[:-2], "-Port", str(held.port))
                self.assertEqual(0, code, said)
                self.assert_dropped()
                self.assertNotIn("\x1b", said)
                if unprinted:
                    self.assertNotIn(unprinted, said)
                self.assertIn("port         %d  (held by what names no TagPup version" % held.port, said)
                self.assertLess(time.monotonic() - began, RUN_SECONDS / 2)
        server = Listener(self, http(b"200 OK", b'{"version": "%s", "busy": []}' % OLDER.encode()))
        code, said = self.run_installer(*self.given()[:-2], "-Port", str(server.port))
        self.assertEqual(0, code, said)
        self.assertIn("port         %d  (TagPup %s answers: the host takes %s from the drop at its next start only when "
                      "it is newer" % (server.port, OLDER, self.version), said)

    def test_a_release_holding_an_entry_outside_its_folder_is_refused_whole_nothing_unpacked(self):
        """A verified release (its SHA-256 and attestation pass) whose zip holds `..\\x`, a path out of the folder it
        is unpacked into, and `a:b`, NTFS's alternate data stream of a file `a`: refused whole in a sentence naming
        both, every name judged before anything is written; nothing dropped and none of it run."""
        self.machine()
        evil = os.path.join(self.root, "evil")
        os.makedirs(evil)
        given = os.path.join(evil, os.path.basename(self.zip))
        with zipfile.ZipFile(self.zip) as source, zipfile.ZipFile(given, "w") as archive:
            for info in source.infolist():
                archive.writestr(info, source.read(info))
            for name in ("..\\x", "a:b"):
                planted = zipfile.ZipInfo("planted")
                planted.filename = name   # as stored: ZipInfo("..\\x") would read its backslash as "/"
                archive.writestr(planted, b"planted")
        with open(os.path.join(evil, release.SUMS), "w", encoding="utf-8") as handle:
            handle.write("%s  %s\n" % (release.sha256(given), os.path.basename(given)))
        shutil.copy(self.bundle, evil)
        code, said = self.run_installer("-Release", given, "-WinSW", self.winsw, "-Port", str(free_port()))
        self.assertEqual(1, code, said)
        self.assertRegex(said, r"(Nothing|No version) was installed: %s could not be put \(release %s\): its zip holds "
                         r"entries outside the folder it is unpacked into, so none of it is: \.\.[\\/]x, a:b"
                         % (re.escape(self.drop()), re.escape(self.version)))
        self.assertEqual({}, tree(os.path.join(self.tools, deploy.DROP)), "nothing of it dropped")
        self.assertEqual([], [path for path in tree(self.tools) if os.path.basename(path) in ("x", "a")])
        self.assertFalse(self.ran_python(), "none of the release's code ran")

    def test_every_download_offers_tls_1_2_alone_and_a_server_refusing_it_is_a_sentence(self):
        """The line that sets TLS 1.2 alone, assigned, is the first statement after the parameters, before anything is
        asked of the network, and no certificate callback is anywhere. A server refusing the TLS offered (the fatal
        protocol_version alert) stops the run before anything is downloaded, in a sentence naming TLS 1.2, no stack;
        the ClientHello it read offered TLS 1.2 alone."""
        with open(self.attached, encoding="utf-8") as handle:
            script = handle.read()
        self.assertEqual(1, script.count("SecurityProtocol ="), "assigned once, never OR-ed after")
        self.assertNotIn("CertificateValidationCallback", script)
        after = script[re.search(r"^param\(\r?$.*?^\)\r?$", script, re.M | re.S).end():]
        self.assertEqual("[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12",
                         [line for line in after.splitlines() if line.strip() and not line.startswith("#")][0],
                         "the first statement after the parameters")

        port, hellos = refusing_tls(self)
        url = "https://127.0.0.1:%d/gh.zip" % port
        with open(self.installer, encoding="utf-8") as handle:
            script = handle.read()
        pinned = re.compile(r'^\$GhZip = "file:///[^"]+"$', re.M)
        self.assertEqual(1, len(pinned.findall(script)), "the tests' installer names gh's zip once")
        refused = os.path.join(self.root, "refused", "Install-TagPup.ps1")
        os.makedirs(os.path.dirname(refused))
        with open(refused, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(pinned.sub(lambda _: '$GhZip = "%s"' % url, script))
        code, said = self.run_installer(command=self.command(*self.given(), installer=refused))
        self.assertEqual(1, code, said)
        self.assertRegex(said, r"(Nothing|No version) was installed: gh %s could not be downloaded \(%s\): no TLS 1\.2 "
                         r"connection could be made, and TLS 1\.2 is the one protocol this installer speaks"
                         % (re.escape(GH_VERSION), re.escape(url)))
        self.assertNotIn("CategoryInfo", said, "a sentence, not PowerShell's error record")
        self.assertTrue(hellos, "the download reached the server")
        for hello in hellos:
            self.assertEqual((b"\x03\x03", None), offered(hello), "TLS 1.2 alone: no 1.3, 1.1 or 1.0 offered")
        self.assertFalse(os.path.exists(os.path.join(self.tools, "gh")), "nothing of gh put")


@unittest.skipUnless(os.environ.get("GITHUB_ACTIONS") == "true", "the real gh and GitHub's network: GitHub's runs alone")
class TheRealGh(unittest.TestCase):
    """I83 (P-S17): gh as the service's account runs it, with no token and a config of its own, never signed in."""

    def test_the_published_bundle_proves_this_repositorys_workflow_and_no_other(self):
        """The newest release of the repository this run is of, fetched as the updater fetches it (release.fetch: the
        bundle is the asset release.yml published, never the attestations API's). release.attested_by proves this
        repository's release workflow built its zip; the same valid bundle asked with another repository, or with
        another repository's signer workflow, each alone, is refused. Skipped, saying why, when GitHub does not answer
        (a runner's shared address past its limit without a token), when the repository has published no release (a
        fork) or when its newest was published before release.yml attached the bundle."""
        home = own_home.for_test(self, prefix="real_gh_")
        repo = os.environ["GITHUB_REPOSITORY"]
        machine = deploy.Machine(repo, "prerelease", "cpu", deploy.GITHUB_API, {})
        try:
            newest = release.find(machine)
        except Unavailable as e:
            self.skipTest("GitHub did not answer about %s's releases: %s" % (repo, e))
        if newest is None:
            self.skipTest("%s has published no release named as a version (a fork): nothing to verify" % repo)
        if release.BUNDLE not in newest.assets:
            self.skipTest("release %s was published before release.yml attached its %s" % (newest.tag, release.BUNDLE))
        try:
            zip_path = release.fetch(newest, os.path.join(home.root, "release"), machine)[release.ZIP % newest.tag]
        except Unavailable as e:
            self.skipTest("GitHub did not serve release %s: %s" % (newest.tag, e))
        other = "example-owner/" + repo.split("/")[1]
        workflow = "%s/%s" % (repo, release.SIGNER_WORKFLOW)

        def changed(swap):
            """processes.run of attestation_command with one argument changed."""
            return lambda argv, **kwargs: processes.run([swap.get(each, each) for each in argv], **kwargs)
        config_dir = os.path.join(home.root, "gh")
        os.makedirs(config_dir)
        environ = {name: value for name, value in os.environ.items()
                   if name not in ("GH_TOKEN", "GITHUB_TOKEN", "GH_ENTERPRISE_TOKEN", "GITHUB_ENTERPRISE_TOKEN")}
        with unittest.mock.patch.dict(os.environ, dict(environ, GH_CONFIG_DIR=config_dir), clear=True):
            release.attested_by(repo)(zip_path)
            for swap in ({repo: other}, {workflow: "%s/%s" % (other, release.SIGNER_WORKFLOW)}):
                with self.subTest(swap=swap), self.assertRaisesRegex(release.ReleaseRefused,
                                                                      "gh refused the release's attestation"):
                    release.attested_by(repo, run=changed(swap))(zip_path)


if __name__ == "__main__":
    unittest.main()
