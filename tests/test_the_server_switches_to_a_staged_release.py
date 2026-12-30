"""I78: the server switches to the release its update check staged once it is idle, and the host starts it
(tagpup.deploy.updater.Switch, tagpup_web.main; docs/plans/server-install-and-updates.md, U5b).

A release is published to the update check's own GitHub (the stand-ins of
tests/test_the_server_stages_a_newer_release.py, in a home of their own) and staged by the real check; the server is a
real Lifecycle whose work under way the test says. An update arriving while a bulk edit runs waits for it, saying so in
the state, and switches when it ends; one arriving while a person's long download streams is refused at once, the server
never closed, and switches once it has ended, while one no person made (a link's visitor) holds nothing back; the machine restarting after any step of an update leaves the old version or the
new one, never half of one, and the staged one is not lost; a release that migrates is taken when idle like any other;
two switches at once are one; a hold pressed while it drains, an install by hand since the server started and a
library the release cannot open switch nothing and the server takes work again; a release it cannot take costs no
drain, a failure waits for the next check rather than draining once a minute, and is said after three in a row
across the checks between; drained longer than its lease, it switches nothing. A release the host rolled back from
is not staged again, nor switched to, until a newer one is published. The job's own run never holds off its switch;
tagpup_web.main returns serving.START_NEW once it has switched, the server still starting or not, a server that
switched ends whatever its way out waits for, and the host (U4's stand-in servers) starts the new version at once, the
one before kept to roll back to, even after a power cut before it saw the old one end.
"""
import os
import socket
import sys
import threading
import time
import types
import unittest
from unittest import mock

TESTS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TESTS)
sys.path.insert(0, TESTS)
sys.path.insert(0, ROOT)
import test_the_host_keeps_the_server_running as hosting  # noqa: E402
import test_the_server_stages_a_newer_release as staging  # noqa: E402
from free_port import free_port  # noqa: E402
from waiting import wait_until  # noqa: E402

from tagpup import deploy, launcher, runtime as runtimes  # noqa: E402
from tagpup.core import processes, serving  # noqa: E402
from tagpup.core.result import Unavailable  # noqa: E402
from tagpup.deploy import environments, host as hosts, release, updater  # noqa: E402
from tagpup.jobs import recurring  # noqa: E402
from tagpup.services import batches  # noqa: E402
from tagpup.services import libraries as library_actions  # noqa: E402
from tagpup.store import db, schema  # noqa: E402
from tagpup.web import app as web_app  # noqa: E402
from tagpup.web import lifecycle as lifecycles  # noqa: E402
import tagpup_web  # noqa: E402

RUNNING, V2, V3 = staging.RUNNING, staging.V2, staging.V3
BULK_EDIT = lifecycles.Work(lifecycles.BATCH, None, "1 photo batch (300 photos in all, 0 waiting)")


class PowerCut(BaseException):
    """The machine stops here: nothing after it runs, as after a kill."""


def then_cut(real):
    def cut(*args, **kwargs):
        real(*args, **kwargs)
        raise PowerCut
    return cut


class Updating(unittest.TestCase):
    def setUp(self):
        self.github = staging.TheServerStagesANewerRelease()   # its GitHub, gh, uv and --check, in a home of its own
        self.github.setUp()
        self.addCleanup(self.github.doCleanups)
        self.home, self.installed = self.github.home, self.github.installed
        os.makedirs(self.installed)
        serving.write_current(self.installed, RUNNING)   # as the host started it
        updater.STAGED.clear()
        self.addCleanup(updater.STAGED.clear)
        self.work, self.ended = [], []
        self.server = self.restarted()

    def restarted(self, background=None, clock=time.monotonic):
        """The server, as it starts: taking work, nothing under way."""
        self.server = lifecycles.Lifecycle(version=RUNNING, background=background, work=lambda: list(self.work),
                                           clock=clock, runtime=types.SimpleNamespace(index_queues={}))
        return self.server

    def switch(self, running=RUNNING, drain=None, asked=None):
        return updater.Switch(self.installed, self.home.root, running, drain or self.server.drain_unattended,
                              self.server.resume, self.server.end_drained, lambda: self.ended.append(running),
                              asked or threading.Event())

    def current(self):
        return serving.read_current(self.installed)

    def state(self, *keys):
        found = updater.state(self.installed)
        return tuple(found.get(key) for key in keys)

    def whole(self, version):
        """Is `version` there as release.take leaves one: its release.json and the zip's hash beside it?"""
        folder = os.path.join(self.installed, updater.VERSIONS, version)
        return all(os.path.isfile(os.path.join(folder, name)) for name in (release.MANIFEST, release.MARK))

    def test_an_update_arriving_while_a_bulk_edit_runs_waits_for_it_then_switches(self):
        self.github.publish(V2)
        self.assertEqual(1, self.github.check().changed)
        self.assertTrue(updater.STAGED.is_set(), "the check wakes the switch")
        self.work = [BULK_EDIT]
        switch = self.switch()
        self.assertTrue(switch.once(), "asked again while the bulk edit runs")
        self.assertEqual((RUNNING, [], True), (self.current(), self.ended, self.server.status()["taking_work"]),
                         "nothing switched, nothing turned away, the bulk edit never cut")
        self.assertEqual((V2, BULK_EDIT.sentence), self.state("staged", "waits_for"))
        self.github.check()
        self.assertEqual((V2, BULK_EDIT.sentence), self.state("staged", "waits_for"),
                         "a check between keeps what the switch waits for")
        self.work = []
        self.assertFalse(switch.once())
        self.assertEqual((V2, [RUNNING], V2, False), (self.current(), self.ended, switch.switched,
                                                      self.server.status()["taking_work"]))
        self.assertEqual((None, None, None), self.state("staged", "waits_for", "failure"))

    def test_an_update_arriving_while_a_person_s_long_download_streams_closes_nothing_until_it_ends(self):
        later, stops = [0.0], []
        background = types.SimpleNamespace(stop=lambda timeout=None: stops.append(timeout) or [], start=lambda: None,
                                           busy=lambda: [], task=lambda name: None)
        self.restarted(background=background, clock=lambda: time.monotonic() + later[0])
        self.github.publish(V2)
        self.github.check()

        def album_zip(environ, start_response):
            start_response("200 OK", [("Content-Type", "application/zip")])
            return iter([b"PK"])
        # At this PC's door (no `seen`): every request is the owner's.
        download = self.server.wrap(album_zip)({"PATH_INFO": "/api/albums/7/originals", "REQUEST_METHOD": "GET"},
                                               lambda status, headers, exc_info=None: None)
        later[0] = launcher.QUIET + 1   # the download has streamed past the quiet moment
        with mock.patch.object(lifecycles, "DRAIN_SECONDS", 1):   # the old drain's wait, kept short
            self.assertTrue(self.switch().once(), "asked again once the download has ended")
        self.assertEqual(([], RUNNING, True), (stops, self.current(), self.server.status()["taking_work"]),
                         "the server never closed: nothing stopped, nobody turned away")
        self.assertEqual("1 request(s) in flight", self.state("waits_for")[0])
        download.close()
        self.assertTrue(self.switch().once(), "its end is the person's last request: a quiet moment after it")
        later[0] += launcher.QUIET + 1
        self.assertFalse(self.switch().once())
        self.assertEqual(V2, self.current())

    def test_a_long_download_no_person_made_holds_back_no_update_and_is_cut_by_its_end(self):
        self.github.publish(V2)
        self.github.check()

        def pictures_zip(environ, start_response):
            start_response("200 OK", [("Content-Type", "application/zip")])
            return iter([b"PK"])
        # At a remote door, a link's visitor: the Door named no person.
        download = self.server.wrap(pictures_zip, seen=lambda environ: False)(
            {"PATH_INFO": "/s/token/pictures.zip", "REQUEST_METHOD": "GET"}, lambda status, headers, exc_info=None: None)
        self.addCleanup(download.close)
        self.assertFalse(self.switch().once())
        self.assertEqual((V2, [RUNNING], 1), (self.current(), self.ended, self.server.status()["requests"]),
                         "switched with the download in flight: the end cuts it")

    def test_the_machine_restarting_after_any_step_leaves_one_whole_version_and_loses_no_staged_one(self):
        steps = (("the download", release, "fetch"), ("the unpack", release, "take"),
                 ("the environment", environments, "environment"), ("the check that it starts", None, "starts"),
                 ("the staging", None, None), ("the drain", None, "drain"),
                 ("current.txt", serving, "write_current"))
        for step, owner, name in steps:
            with self.subTest(step):
                if step != steps[0][0]:
                    self.setUp()   # a home of its own for each
                self.github.publish(V2)
                drain = None
                if owner is not None:
                    with mock.patch.object(owner, name, then_cut(getattr(owner, name))), \
                            self.assertRaises(PowerCut):
                        self.github.check()
                        self.switch().once()
                elif name == "starts":
                    with mock.patch.object(self.github.stand_ins, "starts",
                                           then_cut(self.github.stand_ins.starts)), self.assertRaises(PowerCut):
                        self.github.check()
                elif name == "drain":
                    self.github.check()
                    drain = then_cut(self.server.drain_unattended)
                    with self.assertRaises(PowerCut):
                        self.switch(drain=drain).once()
                else:
                    self.github.check()
                self.assertIn(self.current(), (RUNNING, V2))
                self.assertTrue(self.current() == RUNNING or self.whole(V2), "current.txt never names half a version")
                running = self.current()   # what the host starts again
                self.restarted()
                self.github.check(running=running)
                self.switch(running).once()
                self.assertEqual(V2, self.current(), "the staged version was lost")
                self.assertTrue(self.whole(V2))
                self.assertEqual((None, None), self.state("staged", "failure"))

    def test_a_release_that_migrates_is_switched_to_when_idle_and_the_switch_copies_nothing(self):
        harbour = self.home.library("harbour.db")
        library_actions.create(harbour)
        self.github.publish(V2, latest=schema.LATEST + 1)
        self.github.check()
        self.assertEqual({"harbour.db": schema.MIGRATES}, release.libraries_judged(
            {"schema": {"latest": schema.LATEST + 1, "baseline": schema.BASELINE}}, self.home.root))
        before = sorted(os.listdir(os.path.dirname(harbour)))
        self.assertFalse(self.switch().once())
        self.assertEqual(V2, self.current(), "taken like any other: its migration runs as V2 opens each library")
        self.assertEqual(before, sorted(os.listdir(os.path.dirname(harbour))), "the switch itself copies nothing")
        self.assertEqual(schema.LATEST, schema.judged(harbour)[1], "nothing migrated by the switch")

    def test_a_switch_that_fails_costs_no_drain_it_need_not_and_waits_for_the_next_check(self):
        self.github.publish(V2)
        self.github.check()
        drains = []

        def counted(quiet, cut=False):
            drains.append(quiet)
            return self.server.drain_unattended(quiet, cut)
        with mock.patch.object(release, "libraries_judged",
                               side_effect=Unavailable("harbour.db is held by another program")):
            self.assertFalse(self.switch(drain=counted).once(), "asked again by the next check, not in a minute")
        self.assertEqual(([], RUNNING, True), (drains, self.current(), self.server.status()["taking_work"]),
                         "a release it cannot take costs no drain")
        held = mock.patch.object(serving, "write_current", side_effect=PermissionError("current.txt is held"))
        with held:
            self.assertFalse(self.switch(drain=counted).once())
        self.assertEqual((1, RUNNING, True), (len(drains), self.current(), self.server.status()["taking_work"]))
        self.github.check()   # a check between, ending well, keeps the switch's failures in a row
        with held:
            self.switch(drain=counted).once()
        self.assertEqual((3, True), self.state("failures", "said"), "said after three in a row")
        self.github.check()
        self.assertEqual((3, True, V2), self.state("failures", "said", "staged"))
        self.assertIn("current.txt is held", self.state("failure")[0])
        self.assertFalse(self.switch().once())
        self.assertEqual((V2, None, False), (self.current(),) + self.state("failure", "said"))

    def test_a_batch_claimed_once_the_unattended_drain_closed_the_server_never_begins(self):
        """The settle thread reads the journal before it claims: its batch may arrive after the server closed."""
        library = types.SimpleNamespace(key="harbour")
        self.addCleanup(self.server.resume)
        self.assertTrue(self.server.drain_unattended(0)["drained"])
        with self.assertRaises(batches.Refused):
            with batches.claim(library, "settle", 3, wait=False):
                self.fail("begun beside the switch, to be cut by its end")
        self.server.resume()
        with batches.claim(library, "settle", 3, wait=False) as batch:
            self.assertFalse(batch.stop.is_set(), "work taken again: batches begin as usual")

    def test_github_unreachable_after_a_switch_failed_once_is_still_said(self):
        self.github.publish(V2)
        self.github.check()
        with mock.patch.object(serving, "write_current", side_effect=PermissionError("current.txt is held")):
            self.assertFalse(self.switch().once())
        with mock.patch.object(release, "find", side_effect=Unavailable("GitHub did not answer")):
            for _ in range(updater.SAY_AFTER):
                self.github.check()
        self.assertEqual(("GitHub did not answer", updater.SAY_AFTER, True, V2),
                         self.state("failure", "failures", "said", "staged"))

    def test_a_switch_drained_longer_than_its_lease_switches_nothing_and_work_goes_on(self):
        later = [0.0]
        self.restarted(clock=lambda: time.monotonic() + later[0])
        self.github.publish(V2)
        self.github.check()
        judged = release.libraries_judged

        def slow_to_open(manifest, home):   # a library slow to open once the server is closed: an antivirus scan
            if not self.server.status()["taking_work"]:
                later[0] += launcher.LEASE + 1
            return judged(manifest, home)
        with mock.patch.object(release, "libraries_judged", slow_to_open):
            self.assertTrue(self.switch().once(), "asked again")
        self.assertEqual((RUNNING, [], True), (self.current(), self.ended, self.server.status()["taking_work"]),
                         "a request since the lease passed is never cut by the end")

    def test_two_switches_at_once_are_one(self):
        self.github.publish(V2)
        self.github.check()
        draining, go, drains = threading.Event(), threading.Event(), []

        def slow_drain(quiet, cut=False):
            drains.append(quiet)
            draining.set()
            go.wait(20)
            return self.server.drain_unattended(quiet, cut)
        first = threading.Thread(target=self.switch(drain=slow_drain).once)
        first.start()
        self.addCleanup(first.join, 20)
        draining.wait(20)
        self.assertTrue(self.switch(drain=slow_drain).once(), "the second finds the first under way and asks later")
        go.set()
        first.join(20)
        self.assertEqual((1, [RUNNING], V2), (len(drains), self.ended, self.current()))

    def test_a_hold_an_install_by_hand_or_a_library_it_cannot_open_switches_nothing_and_work_goes_on(self):
        self.github.publish(V2, baseline=schema.LATEST)
        self.github.check()
        on_hold = self.server.drain_unattended

        def held_as_it_drains(quiet, cut=False):
            updater.hold(self.installed, True)
            return on_hold(quiet, cut)
        self.assertFalse(self.switch(drain=held_as_it_drains).once())
        self.assertEqual((RUNNING, True, True), (self.current(), self.server.status()["taking_work"],
                                                 self.state("held")[0]))
        updater.hold(self.installed, False)

        serving.write_current(self.installed, "20261205-090000-eeeeeeeeeeee")   # installed by hand since it started
        self.assertFalse(self.switch().once())
        self.assertEqual("20261205-090000-eeeeeeeeeeee", self.current())
        serving.write_current(self.installed, RUNNING)

        harbour = self.home.library("harbour.db")   # restored from before the release's baseline
        library_actions.create(harbour)
        conn = db.connect(harbour)
        try:
            conn.execute("DELETE FROM schema_version WHERE version = (SELECT MAX(version) FROM schema_version)")
            conn.commit()
        finally:
            conn.close()
        self.assertFalse(self.switch().once())
        self.assertEqual((RUNNING, [], True), (self.current(), self.ended, self.server.status()["taking_work"]))
        staged, failure = self.state("staged", "failure")
        self.assertIsNone(staged, "a release no library opens never waits for the switch")
        self.assertIn("cannot open harbour.db (%s)" % schema.TOO_OLD, failure)
        self.assertNotIn(self.home.root, failure)

    def test_a_release_the_host_rolled_back_from_is_not_switched_to_again_until_a_newer_one(self):
        self.github.publish(V2)
        self.github.check()
        self.assertFalse(self.switch().once())
        self.assertEqual(V2, self.current())
        # V2 passed its --check but does not come up: the host rolls back to the version before, as it does.
        host = hosts.Host(self.installed, self.home.root, 0, say=lambda line: None)
        with mock.patch.object(host, "_program", return_value=(None, deploy.LIBRARIES_OPEN + "\n")):
            self.assertIsNone(host._roll_back(V2, RUNNING, "no answer"))
        self.assertEqual(RUNNING, self.current())
        self.restarted()
        updater.STAGED.clear()
        result = self.github.check()
        self.assertEqual((0, None, False), (result.changed, self.state("staged")[0], updater.STAGED.is_set()),
                         "not staged again: it would roll back again, each round an outage")
        self.assertEqual(updater.WAITS_FOR_NEWER % V2, self.state("waits_for")[0])
        self.assertFalse(self.switch().once())
        self.assertEqual((RUNNING, [RUNNING]), (self.current(), self.ended), "switched once, not again")

        self.github.publish(V3)   # a newer release: taken as any other
        self.assertEqual(1, self.github.check().changed)
        self.assertEqual(V3, self.state("staged")[0])
        self.assertFalse(self.switch().once())
        self.assertEqual(V3, self.current())

    def test_the_job_s_own_run_never_holds_off_its_switch(self):
        registry = recurring.Registry()
        recurring.register_updates(registry)
        runner = recurring.Runner(lambda: [], registry,
                                  given={recurring.UPDATES: lambda stopping: self.github.check(stopping=stopping)})
        self.restarted(background=runtimes.Background([(runtimes.RECURRING_JOBS, runner)]))
        self.github.publish(V2)
        switch = self.switch(asked=updater.STAGED)
        switch.start()   # its first look is FIRST_SWITCH_AFTER away: the check wakes it
        self.addCleanup(switch.stop)
        self.assertTrue(runner.start_job(recurring.UPDATES).ran)
        wait_until(lambda: self.ended, 30, what="the switch after the check staged")
        self.assertEqual(V2, self.current())


class TheServerEnds(unittest.TestCase):
    """tagpup_web.main, under the host, returns START_NEW once its switch has switched."""

    def setUp(self):
        self.github = staging.TheServerStagesANewerRelease()
        self.github.setUp()
        self.addCleanup(self.github.doCleanups)
        self.installed = self.github.installed
        os.makedirs(self.installed)
        serving.write_current(self.installed, RUNNING)
        for patch in (mock.patch.dict(os.environ, {"TAGPUP_WEB_NO_WARMUP": "1", "TAGPUP_WEB_RELOADED": "1"}),
                      mock.patch.object(tagpup_web.logs, "to_file", return_value="(no log file)")):
            patch.start()
            self.addCleanup(patch.stop)

    def serve_until_switched(self):
        """tagpup_web.main under the host, with V2 staged before it starts: (what it returned, its port)."""
        self.github.publish(V2)
        self.github.check()
        registry = recurring.Registry()
        recurring.register_updates(registry)   # as under the host (tagpup.runtime.host_jobs)
        runner = recurring.Runner(lambda: [], registry)
        port = free_port()
        with mock.patch.object(tagpup_web.runtimes, "background",
                               lambda runtime: runtimes.Background([(runtimes.RECURRING_JOBS, runner)])), \
                mock.patch.object(tagpup_web.updater, "installed_of", lambda: self.installed), \
                mock.patch.object(tagpup_web.tagpup_config, "code_version", lambda: RUNNING), \
                mock.patch.object(updater, "FIRST_SWITCH_AFTER", 0.5):
            return tagpup_web.main(["--tagpup-port", str(port)]), port

    def test_main_returns_start_new_once_it_has_switched(self):
        code, port = self.serve_until_switched()
        self.assertEqual((serving.START_NEW, V2), (code, serving.read_current(self.installed)))
        with socket.socket() as again:
            again.bind(("127.0.0.1", port))   # its ports let go, for the version the host starts

    def test_a_switch_while_the_server_is_still_starting_ends_it_the_same_way(self):
        def slow_to_start(*args):
            """A loaded machine: the switch ends the serve before Waitress's loop is reached."""
            wait_until(lambda: serving.read_current(self.installed) == V2, 30, what="the switch")
            for _ in range(200):   # its end() is the next thing the switch does: it arrives here
                time.sleep(0.05)
            raise AssertionError("the switch never ended the serve")

        with mock.patch.object(web_app, "server", slow_to_start):
            code, port = self.serve_until_switched()
        self.assertEqual((serving.START_NEW, V2), (code, serving.read_current(self.installed)))
        with socket.socket() as again:
            again.bind(("127.0.0.1", port))

    def test_a_server_that_switched_ends_whatever_its_way_out_waits_for(self):
        started = time.monotonic()
        ended = processes.run([sys.executable, "-c", HUNG_ON_ITS_WAY_OUT, ROOT], capture_output=True, text=True,
                              timeout=60)
        self.assertEqual(serving.START_NEW, ended.returncode, ended.stderr)
        self.assertLess(time.monotonic() - started, 30, "the host would wait for it, no version serving")


HUNG_ON_ITS_WAY_OUT = '''import sys, threading, time
sys.path.insert(0, sys.argv[1])
import tagpup_web
from tagpup.core import serving
# A run's end still being written to a library that does not answer: a thread that is not a daemon (job_runs.RunEnd).
threading.Thread(target=time.sleep, args=(50,), daemon=False).start()
tagpup_web.ended(serving.START_NEW, wait=1)
'''


SWITCHES = '''import os, sys, threading, time
def switch():
    while not os.path.exists({go!r}):
        time.sleep(0.05)
    with open({current!r} + ".writing", "w", encoding="utf-8") as handle:
        handle.write({new!r})
    os.replace({current!r} + ".writing", {current!r})
    os._exit({code!r})
if "--check" not in sys.argv and "--stop" not in sys.argv:
    threading.Thread(target=switch, daemon=True).start()
'''


class TheHostStartsTheNewVersion(unittest.TestCase):
    """U4's host and stand-in servers: the old one switches current.txt and exits START_NEW, as tagpup_web.main does."""

    def setUp(self):
        self.host = hosting.TheHost()
        self.host.setUp()
        self.addCleanup(self.host.doCleanups)

    def test_the_host_starts_the_version_switched_to_at_once_keeping_the_one_before(self):
        host, old, new = self.host, hosting.V1, hosting.V2
        host.version(old)
        host.version(new)
        go = os.path.join(host.home.root, "switch-now")
        script = os.path.join(host.installed, updater.VERSIONS, old, "tagpup_web.py")
        with open(script, encoding="utf-8") as handle:
            stand_in = handle.read()
        with open(script, "w", encoding="utf-8") as handle:
            handle.write(SWITCHES.format(go=go, current=os.path.join(host.installed, "current.txt"), new=new,
                                         code=serving.START_NEW) + stand_in)
        serving.write_current(host.installed, old)

        def until():
            if host.answers(old) and not os.path.exists(go):
                open(go, "w").close()   # the switch: idle
            return host.answers(new)
        with self.assertRaises(hosting.Enough):
            host.host(until=until).run()
        state = hosting.hosts.Host(host.installed, host.home.root, host.port).state()
        self.assertEqual((new, old), (state["running"], state["previous"]), "the one before kept to roll back to")
        self.assertIn("TagPup %s ended; current.txt names %s: starting it." % (old, new), host.said)
        self.assertEqual([], [line for line in host.said if "did not start" in line or "starting it again" in line])
        self.assertEqual(new, serving.read_current(host.installed))

    def test_a_power_cut_after_the_switch_before_the_host_saw_it_keeps_the_rollback_ready(self):
        host, old, new = self.host, hosting.V1, hosting.V2
        host.version(old)
        host.version(new, ends=True)   # passes its --check, never comes up
        hosting.hosts.Host(host.installed, host.home.root, host.port)._keep(running=old)   # serving when the power went
        serving.write_current(host.installed, new)   # the switch's write; the host never saw its server end
        with self.assertRaises(hosting.Enough):
            host.host(until=lambda: host.answers(old)).run()
        state = hosting.hosts.Host(host.installed, host.home.root, host.port).state()
        self.assertEqual((old, new, old), (serving.read_current(host.installed), state["rolled_back"]["from"],
                                           state["running"]))


if __name__ == "__main__":
    unittest.main()
