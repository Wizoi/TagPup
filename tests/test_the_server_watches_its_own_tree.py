"""The server watches its own tree and writes down what it used (I56; docs/plans/resource-health.md, RH4).

The phone over Tailscale said "no longer connected" after a Tcpip port event, and nothing said whose sockets they were.
A server now records its start, each child it starts and sees end, a port its tree listens on that it did not bind,
the card's turns, a Tcpip event with TagPup's share of the system's sockets that minute, and stops within an update's
drain after one `end`. Recording only: nothing is stopped.

This test process is the server: its runtime, its background tasks and its lifecycle, as tagpup_web.main makes them,
and a port of its own bound the way the server binds. Its children are real; the card and the System log are stood in
for where the case cannot be made on this PC (a pid on the card with no work under way, a port-exhaustion event).

The card is judged by the work under way, not by the turn (the owner's rule, 2026-12-20), and a state is written at
every look that shows it: what the owner is told is read by the one reader, tagpup.services.resource_health, from the
records the watch wrote.
"""
import collections
import datetime
import os
import subprocess
import sys
import threading
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import own_home  # noqa: E402
import tagpup_web  # noqa: E402
from waiting import wait_until  # noqa: E402

from tagpup import resource_records  # noqa: E402
from tagpup import runtime as runtimes  # noqa: E402
from tagpup.core import processes, resources  # noqa: E402
from tagpup.core.library import Library  # noqa: E402
from tagpup.jobs import resource_watch  # noqa: E402
from tagpup.ml import gpu  # noqa: E402
from tagpup.runtime import Background, Runtime  # noqa: E402
from tagpup.services import job_runs as recorded_runs  # noqa: E402
from tagpup.store import schema  # noqa: E402
from tagpup.web import app as web  # noqa: E402
from tagpup.web.lifecycle import Lifecycle  # noqa: E402

#: A child that listens on a port of its own until its stdin closes: what no server binds.
LISTENER = """
import socket, sys
listening = socket.socket()
listening.bind(("127.0.0.1", 0))
listening.listen(1)
print(listening.getsockname()[1], flush=True)
sys.stdin.read()
"""


def records(kind=None):
    """The records of this test's home, oldest first; of `kind` only when given."""
    found = list(reversed(resource_records.read()["records"]))
    return [record for record in found if kind is None or record["kind"] == kind]


def card_warned(why=None):
    """The card's unexpected states written, oldest first: those the reader warns (`unexpected` true); `why` only."""
    return [record for record in records(resource_records.GPU)
            if record.get("unexpected") is True and why in (None, record.get("why"))]


def told():
    """What the owner is told now, from the records the watch wrote: {(kind, subject): warning}. The reader is RH7's
    (merged before this unit), imported here so the rest of the file runs where it is not."""
    from tagpup.services import resource_health
    answer = resource_health.warnings(resource_records.folder())
    assert answer["failed"] is None, answer["failed"]
    return {(warning["kind"], warning["subject"]): warning for warning in answer["warnings"]}


class TheServerWatchesItsOwnTree(unittest.TestCase):
    def setUp(self):
        self.home = own_home.for_test(self, prefix="resource_watch_")
        self.addCleanup(own_home.end_processes, self.home.root)
        with mock.patch.dict(os.environ, {runtimes.WATCH_RESOURCES: "1"}):
            self.assertTrue(runtimes.watches_resources(), "a test asks for the watch")
        self.sockets = web.bind(0)
        self.addCleanup(lambda: [sock.close() for sock in self.sockets])
        self.port = self.sockets[0].getsockname()[1]
        runtime = Runtime()
        self.background = Background([])
        self.lifecycle = Lifecycle(version="20261220-090000-abc1234", background=self.background, runtime=runtime)
        watch = runtimes.resource_watch(
            runtime, resource_records.Writer(resources.PROD, self.port), ports=[self.port],
            work=lambda: [(work.kind, work.library) for work in self.lifecycle.under_way()],
            related=[(self.home.root, "home")], tick_seconds=0.05, sample_seconds=0.5)
        self.background.add(runtimes.RESOURCE_WATCH, watch)
        self.addCleanup(self.background.stop, 5)

    def test_a_child_its_listener_and_the_drain_are_written_down(self):
        self.background.start()
        start = wait_until(lambda: records(resource_records.START), what="the start record")[0]
        self.assertEqual((os.getpid(), "server"), (start["tree"]["pid"], start["tree"]["what"]))
        self.assertIn(self.port, start["listening"], start["said"])
        self.assertEqual([self.port], start["ports"])
        self.assertIsNotNone(start["system"], "the machine's totals beside the tree's: " + str(start["said"]))
        self.assertIn("watcher", start, "the watcher's own counts in each record")

        child = processes.start([sys.executable, "-c", LISTENER], what="listener", stdin=subprocess.PIPE,
                                stdout=subprocess.PIPE)
        self.addCleanup(lambda: child.poll() is None and processes.kill_tree(child.pid))
        theirs = int(child.stdout.readline())
        started = wait_until(lambda: [record for record in records(resource_records.CHILD)
                                      if record["tree"]["pid"] == child.pid and not record.get("ended")],
                             what="the child's start")[0]
        self.assertEqual("listener", started["tree"]["what"])
        port = wait_until(lambda: [record for record in records(resource_records.PORT) if record["port"] == theirs],
                          what="the child's port, which the server did not bind")[0]
        self.assertIn("a port the server did not bind", port["said"])
        self.assertFalse([record for record in records(resource_records.PORT) if record["port"] == self.port],
                         "the server's own port is no surprise")

        child.stdin.close()
        child.wait(timeout=30)
        child.stdout.close()
        wait_until(lambda: [record for record in records(resource_records.CHILD)
                            if record["tree"]["pid"] == child.pid and record.get("ended")], what="the child's end")

        began = time.monotonic()
        self.assertEqual({"drained": True}, self.lifecycle.drain(seconds=10, lease=60))
        self.assertLess(time.monotonic() - began, 5, "a sampler does not hold a drain")
        written = records()
        self.assertEqual([resource_records.END], [record["kind"] for record in written
                                                  if record["kind"] == resource_records.END])
        self.assertEqual(resource_records.END, written[-1]["kind"], "nothing after the end")
        self.assertNotIn(self.home.root.lower().replace("\\", "/"),
                         str(written).lower().replace("\\\\", "/"), "no folder in a record")

        self.lifecycle.resume()   # a drain that gave the server back: the watch starts again, a start of its own
        wait_until(lambda: len(records(resource_records.START)) == 2, what="the start after the resume")


class ThePageItOpens(unittest.TestCase):
    """The TagPup app's launcher starts the server with `--open tagpup`; at a fresh login no browser runs yet, and the one opened
    from the server (ShellExecute) would be its child: of its tree, an unexpected child, its figures the server's."""

    def test_the_browser_is_handed_to_the_shell_and_is_no_child_of_the_server(self):
        with mock.patch.dict(os.environ, {"TAGPUP_WEB_RELOADED_CHILD": "1"}), \
                mock.patch("webbrowser.open") as from_the_server, mock.patch.object(processes, "start") as started:
            os.environ.pop("TAGPUP_WEB_RELOADED", None)
            tagpup_web.open_page("http://127.0.0.1:8090/")
        self.assertFalse(from_the_server.called, "opened by the server, the browser is a process of its tree")
        started.assert_called_once_with(["explorer.exe", "http://127.0.0.1:8090/"], what="browser")


def stand_in_card(on_card=(), used=3000, reserved=None, said=None):
    def card_use():
        return {"used_mb": None if said else used, "total_mb": None if said else 10240,
                "on_card": None if said else list(on_card), "reserved_mb": reserved,
                "holds_turn": gpu.card().holds(), "holder": None, "said": said}
    return card_use


class WhatItJudges(unittest.TestCase):
    """The card, the System log and a slow look, stood in for: what this PC cannot be made to do in a test."""

    def setUp(self):
        self.home = own_home.for_test(self, prefix="resource_judged_")

    def watch(self, card_use, work=list, **timings):
        watch = resource_watch.Watch(resource_records.Writer(resources.DEV, "8090"), ports=[], work=work,
                                     card_use=card_use, card_holder=lambda: None, card_turns=gpu.listen,
                                     tick_seconds=0.05, **timings)
        self.addCleanup(watch.stop, 5)
        return watch

    def test_the_server_on_the_card_with_no_work_under_way_is_written_at_each_look(self):
        watch = self.watch(stand_in_card(on_card=[os.getpid()]), sample_seconds=0.1)
        watch.start()
        wait_until(lambda: len(card_warned("no work")) >= 2, what="the card with no work, at two looks")
        warned = card_warned("no work")[0]
        self.assertEqual((os.getpid(), "server"), (warned["tree"]["pid"], warned["tree"]["what"]))
        self.assertIn("with no TagPup work under way", warned["said"])

    def test_a_turn_taken_and_given_is_written_and_a_pid_whose_work_is_under_way_is_expected_on_the_card(self):
        card = gpu.Card(where=os.path.join(self.home.root, "card"))
        watch = self.watch(stand_in_card(on_card=[os.getpid()]), sample_seconds=0.1,
                           work=lambda: [(resource_watch.MODELS_KEPT, None)])   # its models kept: its idle release
        watch.start()
        wait_until(lambda: records(resource_records.START), what="the start")
        card.hold("a test's turn").release()
        turns = wait_until(lambda: [record["turn"] for record in records(resource_records.GPU) if "turn" in record]
                           == ["taken", "given"] and records(resource_records.GPU), what="the turn taken and given")
        self.assertTrue(all(record["ours"] for record in turns))
        wait_until(lambda: len(records(resource_records.SAMPLE)) >= 3, what="looks after the turn")
        self.assertEqual([], card_warned(), "a process whose work is under way keeps its context on the card: expected")

    def test_the_cheap_looks_run_no_tool_while_a_process_holds_the_card(self):
        tools, asked = [], []
        real_run = processes.run

        def run(args, **kwargs):
            tools.append(os.path.basename(str(args[0])).lower())
            return real_run(args, **kwargs)

        def card_holder():
            asked.append(1)
            return {"pid": os.getpid(), "since": time.time()}   # this server, its models kept: it holds the turn
        with mock.patch.object(processes, "run", side_effect=run):
            watch = resource_watch.Watch(resource_records.Writer(resources.DEV, "8090"), ports=[], work=list,
                                         card_use=stand_in_card(), card_holder=card_holder, card_turns=gpu.listen,
                                         tick_seconds=0.02, sample_seconds=60)
            self.addCleanup(watch.stop, 5)
            watch.start()
            wait_until(lambda: records(resource_records.START), what="the start")
            before, ticks = list(tools), len(asked)
            wait_until(lambda: len(asked) >= ticks + 10, what="ten ticks, no look between them")
        self.assertEqual(before, tools, "a tick every 5 s asks the process itself whether the holder lives")

    def test_a_resume_while_a_stopped_look_still_runs_keeps_that_look_out_of_the_new_run(self):
        held, calls = threading.Event(), []

        def card_use():
            calls.append(1)
            if len(calls) == 1:   # the first run's start look: a tool past its deadline
                held.wait(10)
            return stand_in_card()()
        watch = self.watch(card_use, sample_seconds=60)
        watch.start()
        wait_until(lambda: calls, what="the first look under way")
        old = watch._thread
        self.assertFalse(watch.stop(timeout=0.2), "the look still runs")
        watch.start()   # the drain gave the server back
        wait_until(lambda: records(resource_records.START), what="the new run's start")
        held.set()
        old.join(10)
        self.assertEqual([resource_records.END, resource_records.START], [record["kind"] for record in records()],
                         "the stopped run's look wrote nothing after its end, nor into the new run")

    def test_a_port_exhaustion_event_says_tagpups_share_of_the_systems_sockets(self):
        now = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
        answers = iter([{"events": [], "bookmark": 7},
                        {"events": [{"id": 4266, "at": now, "record": 8, "said": resources.TCPIP_EVENTS[4266]}],
                         "bookmark": 8}])
        with mock.patch.object(resources, "tcpip_events",
                               side_effect=lambda after=None: next(answers, {"events": [], "bookmark": after})):
            watch = self.watch(stand_in_card(), sample_seconds=0.1)
            watch.start()
            event = wait_until(lambda: records(resource_records.EXHAUSTION), what="the exhaustion record")[0]
        self.assertEqual((4266, 8), (event["event"], event["record"]))
        self.assertIn("UDP ran out of ephemeral ports. At that minute TagPup's tree held", event["said"])
        self.assertIn("of the system's", event["said"])
        self.assertEqual(1, len(records(resource_records.EXHAUSTION)), "the bookmark moved: told once")

    def test_a_look_past_its_interval_skips_the_next_and_a_card_without_nvidia_smi_is_said(self):
        slow = threading.Event()
        missing = stand_in_card(said="nvidia-smi could not be started (The system cannot find the file specified).")

        def card_use():
            slow.wait(0.3)   # each look takes longer than its 0.1 s
            return missing()
        watch = self.watch(card_use, sample_seconds=0.1)
        watch.start()
        late = wait_until(lambda: [record for record in records(resource_records.SAMPLE) if record.get("late")],
                          what="a late look")[0]
        self.assertIn("look(s) skipped", late["said"])
        self.assertIn("nvidia-smi could not be started", late["said"])
        self.assertIsNone(late["gpu"]["used_mb"], "a card not looked at is not a card with nothing on it")
        self.assertGreater(late["watcher"]["late"], 0)

    def test_a_tagpup_process_it_did_not_start_is_recorded_related(self):
        folder = os.path.join(self.home.root, "checkout")
        lines = {4321: "python %s\\tagpup_cli.py index" % folder}
        with mock.patch.object(processes, "command_lines", return_value=lines), \
                mock.patch.object(processes, "started", side_effect=lambda pid: None if pid == 4321 else 1):
            watch = resource_watch.Watch(resource_records.Writer(resources.DEV, "8090"), ports=[], work=list,
                                         card_use=stand_in_card(), card_holder=lambda: None, card_turns=gpu.listen,
                                         related=[(folder, "home")], tick_seconds=0.05, sample_seconds=0.1)
            self.addCleanup(watch.stop, 5)
            watch.start()
            related = wait_until(lambda: [record for record in records(resource_records.CHILD)
                                          if record.get("related")], what="the related process")[0]
        self.assertEqual((4321, "home"), (related["tree"]["pid"], related["under"]))
        self.assertNotIn(folder.lower(), str(records()).lower(), "the word, never the folder")


class TheRunsItAsks(unittest.TestCase):
    """What the watch asks of a TagPup process on the card that the server did not start: a CLI's index claims its run's
    row in the library and holds it through its bake (tagpup_cli), so the row names it."""

    def test_a_run_under_way_names_its_process_and_a_library_not_read_is_no_answer(self):
        home = own_home.for_test(self, prefix="resource_runs_")
        library = Library(home.library("harbour.db"))
        schema.ensure(library.path)
        self.assertEqual({}, recorded_runs.owners_running([library]))
        with recorded_runs.run(library, recorded_runs.INDEX, library.name):
            self.assertEqual({os.getpid(): processes.started(os.getpid())}, recorded_runs.owners_running([library]))
        self.assertEqual({}, recorded_runs.owners_running([library]), "its end: no run under way")
        gone = Library(home.library("removed meanwhile.db"))
        self.assertIsNone(recorded_runs.owners_running([library, gone]), "not 'no run' from what was not read")


class WhatHoursOfLooksShow(unittest.TestCase):
    """Six idle hours and ten minutes of a card held by another program, as the looks a watch takes in them: each look
    its `sample` and then the judgments at its moment, as _sample writes them, since no test waits hours."""

    def setUp(self):
        self.home = own_home.for_test(self, prefix="resource_hours_")
        self.watch = resource_watch.Watch(resource_records.Writer(resources.PROD, "8090"), ports=[], work=list,
                                          card_use=stand_in_card(), card_holder=lambda: None, card_turns=gpu.listen)
        self.watch._state = resource_watch._State(0)

    def look(self, minute, handles, card=None, work=(), on_card=(), tree=(), related=()):
        self.watch._state.work_before = collections.Counter(work)
        if work:   # as the tick keeps it
            self.watch._state.last_work = sorted({kind for kind, _subject in work})
        self.watch._write(resource_records.SAMPLE, handles=handles)
        snapshot = {"handles": handles, "threads": 100, "private_mb": 500, "tcp": {"LISTENING": 6}}
        card = card or {"used_mb": 3000, "holds_turn": False, "on_card": list(on_card), "reserved_mb": None}
        self.watch._growth_judged(snapshot, card, minute * 60)
        self.watch._card_judged(card, {os.getpid(), *tree}, set(related), None, minute * 60)

    def test_handles_rising_over_six_idle_hours_are_written_at_each_look_and_work_begins_the_window_again(self):
        for minute in range(0, 300, 10):
            self.look(minute, 800 + minute)
        self.look(300, 2000, work=[("index", "a library")])   # an index ran: the hours before are no baseline
        for minute in range(310, 310 + 6 * 60, 10):
            self.look(minute, 900)
        self.assertEqual([], records(resource_records.GROWTH), "work began the window again; flat since")
        for minute in range(670, 1100, 10):
            self.look(minute, 900 + (minute - 670) * 2)
        grown = records(resource_records.GROWTH)
        self.assertEqual({"handles"}, {record["limit"] for record in grown}, "the other figures flat")
        self.assertGreater(len(grown), 1, "a state is written at every look that shows it")
        self.assertEqual([resource_records.SAMPLE, resource_records.GROWTH],
                         [record["kind"] for record in records()[-2:]], "after the look that shows it")
        self.assertGreater(grown[-1]["value"], grown[-1]["baseline"] * 1.5)

    def test_the_owners_own_gpu_work_with_nothing_of_tagpups_on_the_card_is_no_warning(self):
        """A game or a render for twenty minutes, the card's total from 576 to 9,994 MiB: not TagPup's to judge."""
        for minute in range(0, 21):
            used = 576 + (9994 - 576) * minute // 20
            self.look(minute, 800, card={"used_mb": used, "holds_turn": False, "on_card": [], "reserved_mb": None})
        self.assertEqual([], card_warned(), "no `gpu` record")
        self.assertEqual({}, told(), "no warning")

    def test_a_card_state_an_older_server_wrote_is_a_warning_with_a_general_step_not_a_failed_page(self):
        """The installed server of an earlier version left a `gpu` spell open (ended without its stop); this version
        does not name its `why`. The one reader still answers, so the Activity page's other sections stay."""
        self.look(0, 800)
        self.watch._write(resource_records.GPU, unexpected=True, why="over baseline",
                          said="The card is over its baseline.")
        shown = told()
        self.assertEqual(1, len(shown), "one warning, not a KeyError")
        self.assertIn("does not name", next(iter(shown.values()))["next_step"])

    def test_memory_the_server_keeps_on_the_card_with_no_work_is_written_at_each_look(self):
        self.look(0, 800)
        for minute in range(1, 15):
            self.look(minute, 800, card={"used_mb": 3000 + 600, "holds_turn": False, "on_card": [],
                                         "reserved_mb": 200})
        said = collections.Counter(record["why"] for record in card_warned())
        self.assertEqual({"reserved": 12}, dict(said), "from 120 s, each look")
        self.look(15, 800, work=[("index", "a library")], card={"used_mb": 3600, "holds_turn": False, "on_card": [],
                                                                "reserved_mb": 200})
        self.assertEqual(resource_records.SAMPLE, records()[-1]["kind"], "work under way: neither is a state now")

    def test_a_child_left_on_the_card_after_its_run_is_written_and_a_cli_index_baking_is_not(self):
        child, cli, stray = 7001, 7002, 7003
        self.watch._state.children = {child: {"pid": child, "what": "indexer", "started": 11}}
        self.watch._runners = lambda: {cli: 22}   # the CLI's index owns its run's row through its bake
        starts = {child: 11, cli: 22, stray: 33}
        with mock.patch.object(processes, "started", side_effect=lambda pid: starts.get(pid, 1)):
            for minute in (0, 1):   # the server's index runs: its child on the card is its run's
                self.look(minute, 800, work=[("index", "a library")], on_card=[child, cli, stray], tree=[child],
                          related=[cli, stray])
            self.assertEqual([stray], [record["tree"]["pid"] for record in card_warned()],
                             "one this server did not start, owning no run")
            for minute in (2, 3):   # the run ended; its child stays on the card
                self.look(minute, 800, on_card=[child, cli], tree=[child], related=[cli])
        warned = [record for record in card_warned("no work") if record["tree"]["pid"] == child]
        self.assertEqual(1, len(warned), "two looks running")
        self.assertIn("indexer", warned[0]["said"])
        self.assertEqual(["index"], warned[0]["last"], "what it last did")
        self.assertFalse([record for record in card_warned() if record["tree"]["pid"] == cli])

    def test_each_of_the_cards_states_tells_the_owner_its_own_next_step(self):
        """Memory this server keeps is the server's; a child left on the card is that process: two warnings, two next
        steps, through the one reader."""
        child = 7001
        self.watch._state.children = {child: {"pid": child, "what": "indexer", "started": 11}}
        self.look(0, 800)
        with mock.patch.object(processes, "started", return_value=11):
            for minute in range(1, 12):
                self.look(minute, 800, card={"used_mb": 3600, "holds_turn": False, "on_card": [child],
                                             "reserved_mb": 200}, tree=[child])
        shown = told()
        self.assertEqual({("gpu", "indexer: no work"), ("gpu", "server: reserved")},
                         set(shown), "two states of the card, one warning each")
        steps = {key[1]: warning["next_step"] for key, warning in shown.items()}
        self.assertIn("end that process", steps["indexer: no work"])
        self.assertIn("Restart TagPup when nothing runs", steps["server: reserved"])
        self.assertEqual(2, len(set(steps.values())), "a next step for each why")

    def test_what_the_owner_is_told_lasts_while_the_looks_show_it_and_goes_when_they_stop(self):
        for minute in range(0, 6 * 60 + 40, 10):   # handles rising with nothing under way
            self.look(minute, 800 + minute * 2, on_card=[os.getpid()] if minute >= 6 * 60 else ())
        shown = told()
        self.assertEqual({("growth", "handles"), ("gpu", "server: no work")}, set(shown))
        self.assertGreater(shown[("growth", "handles")]["count"], 1, "one spell, a record a look")
        self.assertEqual("state", shown[("gpu", "server: no work")]["stays"])
        self.look(6 * 60 + 40, 1600, work=[("index", "a library")], on_card=[os.getpid()])
        self.assertEqual({}, told(), "the look with work under way showed neither: resolved")

    def test_a_dismissed_state_stays_dismissed_through_looks_that_could_not_judge_it(self):
        """Handles rising over the idle hours and the server on the card with no work: the owner dismisses both; then
        three looks with nvidia-smi gone and the process table unread. A look that saw nothing is not a look that saw
        the state gone: the spell goes on, and so does the dismissal, until the state is gone from a look that could
        tell."""
        from tagpup.services import resource_health
        for minute in range(0, 6 * 60 + 40, 10):
            self.look(minute, 800 + minute * 2, on_card=[os.getpid()])
        shown = told()
        self.assertEqual({("growth", "handles"), ("gpu", "server: no work")}, set(shown))
        for warning in shown.values():
            resource_health.dismiss(warning["key"], resource_records.folder())
        self.assertEqual({}, told(), "dismissed")
        blind = {"used_mb": None, "total_mb": None, "on_card": None, "reserved_mb": None, "holds_turn": False,
                 "said": "nvidia-smi could not be started (The system cannot find the file specified)."}
        for minute in (410, 420, 430):
            self.look(minute, None, card=blind)
        kept = [record for record in records() if record.get("kept")]
        self.assertEqual({"gpu", "growth"}, {record["kind"] for record in kept}, "both written again, kept")
        self.assertTrue(all("the state before it is kept" in record["said"] for record in kept))
        self.assertEqual(3, len([record for record in kept if record["kind"] == "gpu"]), "one a blind look")
        self.look(440, 800 + 440 * 2, on_card=[os.getpid()])
        self.assertEqual({}, told(), "one spell through the blind looks: the dismissal covers it")
        self.look(450, 800 + 450 * 2, work=[("index", "a library")], on_card=[os.getpid()])
        self.assertEqual({}, told(), "work under way: the states resolved")

    BLIND = {"used_mb": None, "total_mb": None, "on_card": None, "reserved_mb": None, "holds_turn": False,
             "said": "nvidia-smi could not be started (The system cannot find the file specified)."}

    def shown_no_work(self, child, starts):
        """An index child left on the card after its run, shown for two looks."""
        self.watch._state.children = {child: {"pid": child, "what": "indexer", "started": 11}}
        self.watch._runners = lambda: {}
        with mock.patch.object(processes, "started", side_effect=lambda pid: starts.get(pid, 1)):
            for minute in (0, 1, 2, 3):
                self.look(minute, 800, on_card=[child], tree=[child])
        self.assertEqual({("gpu", "indexer: no work")}, set(told()))

    def test_a_state_is_not_kept_through_blind_looks_once_what_they_did_read_contradicts_it(self):
        """The child shown with no work exits; nvidia-smi fails; an index then runs holding the turn: resolved."""
        child, starts = 7001, {7001: 11}
        self.shown_no_work(child, starts)
        starts.pop(child)   # it exited
        with mock.patch.object(processes, "started", side_effect=lambda pid: starts.get(pid)):
            self.look(4, 800, card=self.BLIND)
            self.assertEqual({}, told(), "the pid is gone: not on the card")

    def test_a_kept_state_resolves_at_a_blind_look_where_an_index_holds_the_turn(self):
        child, starts = 7001, {7001: 11}
        self.shown_no_work(child, starts)
        with mock.patch.object(processes, "started", side_effect=lambda pid: starts.get(pid)):
            self.look(4, 800, card=self.BLIND)
            self.assertEqual({("gpu", "indexer: no work")}, set(told()), "the same process, nothing contradicts")
            self.look(5, 800, card=dict(self.BLIND, holds_turn=True), work=[("index", "a library")])
            self.assertEqual({}, told(), "an index holds the turn: it is not idle")

    def test_a_kept_state_whose_pid_is_another_process_now_or_whose_blind_looks_ran_out_resolves(self):
        child, starts = 7001, {7001: 11}
        self.shown_no_work(child, starts)
        starts[child] = 99   # the pid was reused
        with mock.patch.object(processes, "started", side_effect=lambda pid: starts.get(pid)):
            self.look(4, 800, card=self.BLIND)
            self.assertEqual({}, told(), "a start that is not the one shown")
        starts[child] = 11
        with mock.patch.object(processes, "started", side_effect=lambda pid: starts.get(pid)):
            self.look(5, 800, on_card=[child], tree=[child])
            self.look(6, 800, on_card=[child], tree=[child])
            self.assertEqual({("gpu", "indexer: no work")}, set(told()), "shown again by a look that could read")
            for minute in range(7, 7 + resource_watch.BLIND_LOOKS):
                self.look(minute, 800, card=self.BLIND)
            self.assertEqual({("gpu", "indexer: no work")}, set(told()), "kept through the bounded blind looks")
            self.look(30, 800, card=self.BLIND)
            self.assertEqual({}, told(), "after them it resolves")

    def test_the_server_on_the_card_with_no_work_is_not_told_to_end_itself(self):
        for minute in range(0, 4):
            self.look(minute, 800, on_card=[os.getpid()])
        step = told()[("gpu", "server: no work")]["next_step"]
        self.assertIn("Restart TagPup when nothing runs", step)
        self.assertNotIn("end that process", step)


if __name__ == "__main__":
    unittest.main()
