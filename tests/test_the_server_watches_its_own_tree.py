"""The server watches its own tree and writes down what it used (I55; docs/plans/resource-health.md, RH4).

The phone over Tailscale said "no longer connected" after a Tcpip port event, and nothing said whose sockets they were.
A server now records its start, each child it starts and sees end, a port its tree listens on that it did not bind,
the card's turns, a Tcpip event with TagPup's share of the system's sockets that minute, and stops within an update's
drain after one `end`. Recording only: nothing is stopped.

This test process is the server: its runtime, its background tasks and its lifecycle, as tagpup_web.main makes them,
and a port of its own bound the way the server binds. Its children are real; the card and the System log are stood in
for where the case cannot be made on this PC (a pid on the card with no turn, a port-exhaustion event).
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
from waiting import wait_until  # noqa: E402

from tagpup import resource_records  # noqa: E402
from tagpup import runtime as runtimes  # noqa: E402
from tagpup.core import processes, resources  # noqa: E402
from tagpup.jobs import resource_watch  # noqa: E402
from tagpup.ml import gpu  # noqa: E402
from tagpup.runtime import Background, Runtime  # noqa: E402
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


class TheServerWatchesItsOwnTree(unittest.TestCase):
    def setUp(self):
        self.home = own_home.for_test(self, prefix="resource_watch_")
        self.addCleanup(own_home.end_processes, self.home.root)
        watching = mock.patch.dict(os.environ, {runtimes.WATCH_RESOURCES: "1"})
        watching.start()
        self.addCleanup(watching.stop)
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
        self.assertIsNotNone(watch, "a test asked for the watch")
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

    def watch(self, card_use, **timings):
        watch = resource_watch.Watch(resource_records.Writer(resources.DEV, "8090"), ports=[], work=list,
                                     card_use=card_use, card_holder=lambda: None, card_turns=gpu.listen,
                                     tick_seconds=0.05, **timings)
        self.addCleanup(watch.stop, 5)
        return watch

    def test_a_pid_of_its_tree_on_the_card_that_never_took_a_turn_is_said_once(self):
        watch = self.watch(stand_in_card(on_card=[os.getpid()]), sample_seconds=0.1)
        watch.start()
        warned = wait_until(lambda: [record for record in records(resource_records.GPU)
                                     if record.get("unexpected") == "no turn"], what="the card without a turn")
        self.assertEqual(os.getpid(), warned[0]["pid"])
        wait_until(lambda: len(records(resource_records.SAMPLE)) >= 3, what="more looks")
        self.assertEqual(1, len([record for record in records(resource_records.GPU)
                                 if record.get("unexpected") == "no turn"]), "said once, not each look")

    def test_a_turn_taken_and_given_is_written_and_its_pid_is_expected_on_the_card(self):
        card = gpu.Card(where=os.path.join(self.home.root, "card"))
        watch = self.watch(stand_in_card(on_card=[os.getpid()]), sample_seconds=0.1)
        watch.start()
        wait_until(lambda: records(resource_records.START), what="the start")
        card.hold("a test's turn").release()
        turns = wait_until(lambda: [record["turn"] for record in records(resource_records.GPU) if "turn" in record]
                           == ["taken", "given"] and records(resource_records.GPU), what="the turn taken and given")
        self.assertTrue(all(record["ours"] for record in turns))
        wait_until(lambda: len(records(resource_records.SAMPLE)) >= 3, what="looks after the turn")
        self.assertFalse([record for record in records(resource_records.GPU) if record.get("unexpected")],
                         "a pid that took a turn keeps its context on the card: expected")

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


class WhatHoursOfLooksShow(unittest.TestCase):
    """Six idle hours and ten minutes of a card held by another program, as the looks a watch takes in them: the
    judgments handed each look at its moment, since no test waits hours."""

    def setUp(self):
        self.home = own_home.for_test(self, prefix="resource_hours_")
        self.watch = resource_watch.Watch(resource_records.Writer(resources.PROD, "8090"), ports=[], work=list,
                                          card_use=stand_in_card(), card_holder=lambda: None, card_turns=gpu.listen)
        self.watch._state = resource_watch._State(0)
        self.watch._work_before = collections.Counter()

    def look(self, minute, handles, card=None, work=()):
        self.watch._work_before = collections.Counter(work)
        snapshot = {"handles": handles, "threads": 100, "private_mb": 500, "tcp": {"LISTENING": 6}}
        card = card or {"used_mb": 3000, "holds_turn": False, "on_card": [], "reserved_mb": None}
        self.watch._growth_judged(snapshot, card, minute * 60)
        self.watch._card_judged(card, {os.getpid()}, None, minute * 60)

    def test_handles_rising_over_six_idle_hours_are_said_once_and_work_begins_the_window_again(self):
        for minute in range(0, 300, 10):
            self.look(minute, 800 + minute)
        self.look(300, 2000, work=[("index", "a library")])   # an index ran: the hours before are no baseline
        for minute in range(310, 310 + 6 * 60, 10):
            self.look(minute, 900)
        self.assertEqual([], records(resource_records.GROWTH), "work began the window again; flat since")
        for minute in range(670, 1100, 10):
            self.look(minute, 900 + (minute - 670) * 2)
        grown = records(resource_records.GROWTH)
        self.assertEqual(["handles"], [record["limit"] for record in grown], "said once, the other figures flat")
        self.assertGreater(grown[0]["value"], grown[0]["baseline"] * 1.5)

    def test_the_card_over_its_baseline_ten_minutes_and_memory_kept_without_a_turn_are_said_once(self):
        self.look(0, 800)
        for minute in range(1, 15):
            self.look(minute, 800, card={"used_mb": 3000 + 600, "holds_turn": False, "on_card": [],
                                         "reserved_mb": 200})
        said = {record["unexpected"]: record for record in records(resource_records.GPU)}
        self.assertEqual({"over baseline", "reserved"}, set(said))
        self.assertEqual((3600, 3000), (said["over baseline"]["used_mb"], said["over baseline"]["baseline_mb"]))
        self.assertEqual(2, len(records(resource_records.GPU)), "each said once")


if __name__ == "__main__":
    unittest.main()
