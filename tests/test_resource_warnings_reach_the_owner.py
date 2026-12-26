"""A resource warning reaches the owner without reading a graph (I55; docs/plans/resource-health.md, RH7, "Warnings"
and "Where it shows"): Needs attention on Admin's overview, the one place it shows (docs/plans/admin-redesign.md).

Records written as every layer's writer writes them (tagpup.resource_records.Writer), in a home of its own: a test run's
leak is not told (owner, 2026-12-25) while the Resources tab still marks it; a Tcpip port event is told only when the
PC's ports of its protocol were at half their ceiling (#5880), else marked alone; each kind gives one warning, a flood of one kill is one warning with its count rising; a dismissed one stays gone across a reload,
two tabs' Dismiss is one dismissal, and the same thing happening again shows it again; a state warning resolves when its
writer's newest look comes without it, and an `end` resolves it too; a record cut short is passed over; a folder that
cannot be read is said, never "no warnings". The replies the pages read are written to
tests/frontend/fixtures/resource_warnings.json (tests/frontend/resource-warnings.test.mjs answers from them).
Fictional names only.
"""
import datetime
import json
import os
import re
import sys
import types
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import page_fixtures  # noqa: E402
import web_client  # noqa: E402

from tagpup import launcher, resource_records  # noqa: E402
from tagpup.core import resources  # noqa: E402
from tagpup.resource_records import (CHILD, END, EXHAUSTION, GPU, GROWTH, KILL, LEAK, NEAR, PORT,  # noqa: E402
                                     SAMPLE, START, Writer)
from tagpup.services import resource_health  # noqa: E402

FIXTURE = page_fixtures.path_of("resource_warnings.json")
INDEX = {"pid": 4242, "what": "python", "started": 1000.0}
SERVER = {"pid": 4100, "what": "server", "started": 900.0}
ORPHAN = {"pid": 6100, "what": "sleep"}


class Clock:
    """The writers' clock, a second a record: two records never share a second unless a test says so."""

    def __init__(self):
        self.at = datetime.datetime.now().astimezone().replace(microsecond=0) - datetime.timedelta(hours=2)
        clock = self

        class Moment:
            @staticmethod
            def now(tz=None):
                clock.at += datetime.timedelta(seconds=1)
                return clock.at
        self.module = types.SimpleNamespace(datetime=Moment, date=datetime.date)


class ResourceWarningsReachTheOwner(unittest.TestCase):
    def setUp(self):
        self.app, self.home = web_client.app_for(self)
        self.client = self.app.test_client()
        self.enterContext(mock.patch.object(launcher, "default_installed",
                                            lambda: os.path.join(self.home.root, "none installed")))
        self.clock = Clock()
        self.enterContext(mock.patch.object(resource_records, "datetime", self.clock.module))
        self.server = Writer(resources.PROD, "8090")
        self.run = Writer(resources.TEST, "run")
        self.sweep = Writer(resources.DEV, "sweep")

    def shown(self):
        told = resource_health.warnings()
        self.assertIsNone(told["failed"])
        return told["warnings"]

    def by_kind(self):
        return {each["kind"]: each for each in self.shown() if each["layer"] == resources.PROD}

    def every_kind(self):
        """One server and one test run, each kind of warning among their records, a kill repeated three times."""
        self.server.write(START, tree=SERVER, said="The server began.")
        for _ in range(3):
            self.server.write(SAMPLE, tree=SERVER, tcp={"LISTENING": 6}, said=None)
            self.server.write(KILL, tree=INDEX, limit="handles", value=24000, ceiling=20000, ended=[4242],
                              asked_to_stop_first=True, said="The index child held 24000 handles, past 20000: stopped.")
        self.server.write(PORT, tree=SERVER, port=51515, said="The server listened on 51515, which it did not bind.")
        self.server.write(CHILD, tree=SERVER, child={"pid": 4300, "what": "powershell"}, unexpected=True,
                          said="powershell ran in the server's tree, not started through its processes.")
        self.server.write(CHILD, tree=SERVER, child={"pid": 4301, "what": "ffmpeg"}, said="ffmpeg started.")
        self.server.write(EXHAUSTION, tree=SERVER, event=4231, tcp={"ESTABLISHED": 12, "LISTENING": 6}, time_wait=6,
                          system={"tcp": {"ESTABLISHED": 150, "BOUND": 200, "TIME_WAIT": 50}, "udp": 64,
                                  "tcp_ephemeral": 2400, "udp_ephemeral": 33},
                          said="TCP ran out of ephemeral ports.")
        self.server.write(GPU, tree=SERVER, turn={"pid": 4100}, said="The server took the card's turn.")
        self.server.write(SAMPLE, tree=SERVER, tcp={"LISTENING": 6}, said=None)
        self.server.write(NEAR, tree=INDEX, limit="tcp_held", value=1200, ceiling=2000, past=False, stops=True,
                          said="The index child holds 1200 TCP sockets, past half of 2000.")
        self.server.write(GROWTH, tree=SERVER, limit="handles", value=1400, said="The server's handles grew from 814 to "
                                                                                 "1400 in six hours with no work.")
        self.server.write(GPU, tree={"pid": 4500, "what": "python"}, unexpected=True, why="no work",
                          said="Process 4500 of TagPup (python) is on the graphics card with no TagPup work under way.")
        self.sweep.write(KILL, tree=ORPHAN, limit="seconds", value=4000, ceiling=3600, ended=[6100],
                         asked_to_stop_first=False, said="An orphan shell (sleep) under the checkout: ended with its tree.")

    def leak(self, test_file):
        """A test file's leak as the tier runner writes it (tools/run_tests.py, FileUse.tree): the file is the tree."""
        self.run.write(LEAK, tree={"pid": 5100, "what": test_file, "started": 1200.0}, left=[5101], listening=[8123],
                       said="%s ended (code 1) leaving 1 process(es) of its own running: 5101, listening on 8123"
                       % test_file)

    def test_records_of_each_kind_give_one_warning_each_a_repeating_kill_one_with_its_count(self):
        self.every_kind()
        found = self.by_kind()
        self.assertEqual({KILL, PORT, CHILD, EXHAUSTION, NEAR, GROWTH, GPU}, set(found))
        self.assertEqual(8, len(self.shown()), "the sweep's kill too; the ffmpeg child and the turn taken are the tree's own")
        kill = found[KILL]
        self.assertEqual((3, "python: handles", "prod", "This PC's server", "event"),
                         (kill["count"], kill["subject"], kill["layer"], kill["layer_said"], kill["stays"]))
        self.assertLess(kill["since"], kill["last"])
        self.assertEqual("The index child held 24000 handles, past 20000: stopped.", kill["sentence"])
        self.assertEqual(("server: port 51515", "server: powershell", "python: tcp_held"),
                         (found[PORT]["subject"], found[CHILD]["subject"], found[NEAR]["subject"]))
        self.assertIn(("dev", "sleep: seconds"), [(each["layer"], each["subject"]) for each in self.shown()])
        self.assertEqual("TCP ran out of ephemeral ports. TagPup held 24 of the 400 TCP sockets at that minute (6%).",
                         found[EXHAUSTION]["sentence"])
        self.assertEqual({"state"}, {found[kind]["stays"] for kind in (NEAR, GROWTH, GPU)})
        self.assertTrue(all(each["next_step"] for each in found.values()))
        for _ in range(200):   # a flood: one warning, its count rising
            self.server.write(KILL, tree=INDEX, limit="handles", value=24000, ceiling=20000, said="Stopped again.")
        self.assertEqual((203, "Stopped again."), (self.by_kind()[KILL]["count"], self.by_kind()[KILL]["sentence"]))

    def test_a_near_promises_a_stop_only_for_a_tree_that_is_stopped(self):
        said = {}
        for name, tree, stops, past in (("child", INDEX, True, False), ("server", SERVER, False, False),
                                        ("related", {"pid": 7000, "what": "python"}, False, False),
                                        ("past", SERVER, False, True)):
            self.server.write(START, tree=SERVER, said="The server began.")
            self.server.write(NEAR, tree=tree, limit="tcp_held", value=1200, ceiling=2000, past=past, stops=stops,
                              said="Near.")
            said[name] = self.by_kind()[NEAR]["next_step"]
            self.server.write(END, tree=SERVER, said="The server stopped.")
        self.assertIn("TagPup stops it", said["child"])
        for name in ("server", "related", "past"):
            self.assertIn("TagPup does not stop this one", said[name])
            self.assertNotIn("TagPup stops it", said[name])
        self.assertNotEqual(said["server"], said["past"])

    def test_a_mistyped_entry_in_ceilings_json_is_told_not_believed_raised(self):
        os.makedirs(self.server.where, exist_ok=True)
        with open(os.path.join(self.server.where, resources.CEILINGS_FILE), "w", encoding="utf-8") as handle:
            json.dump({"handels": 30000}, handle)
        self.assertEqual({}, self.server.ceilings())
        found = self.by_kind()
        self.assertEqual({resource_records.CEILINGS}, set(found))
        self.assertIn("handels", found[resource_records.CEILINGS]["sentence"])
        self.assertEqual("event", found[resource_records.CEILINGS]["stays"])
        self.assertTrue(found[resource_records.CEILINGS]["next_step"])

    def test_a_dismissed_warning_stays_gone_across_a_reload_and_two_tabs_are_one_dismissal(self):
        self.every_kind()
        items = self.warning_items()
        self.assertEqual(8, len(items))
        key = [each["key"] for each in items if each["key"].startswith("resource:kill|prod|")][0][len("resource:"):]
        first = self.client.post("/api/activity/resources/dismiss", json={"key": key})
        again = self.client.post("/api/activity/resources/dismiss", json={"key": key})   # the second tab, or a double click
        self.assertEqual([(200, 1), (200, 0)], [(each.status_code, each.get_json()["dismissed"]) for each in (first, again)])
        self.assertNotIn("resource:" + key, {each["key"] for each in self.warning_items()}, "gone on the next read")
        with open(os.path.join(resource_records.folder(), resource_health.DISMISSED), encoding="utf-8") as handle:
            self.assertEqual([key], list(json.load(handle)["dismissed"]))
        self.server.write(KILL, tree=INDEX, limit="handles", value=25000, ceiling=20000, said="Stopped once more.")
        back = self.by_kind()[KILL]
        self.assertEqual((1, "Stopped once more."), (back["count"], back["sentence"]), "counted from the dismissal")
        refused = self.client.post("/api/activity/resources/dismiss", json={"key": 7})
        self.assertEqual(400, refused.status_code)

    def test_a_state_warning_resolves_when_its_writers_newest_look_no_longer_shows_it(self):
        near = dict(tree=INDEX, limit="tcp_held", value=1200, ceiling=2000, said="Near.")
        for _ in range(2):
            self.server.write(SAMPLE, tree=SERVER, said=None)
            self.server.write(NEAR, **near)
        self.assertEqual(2, self.by_kind()[NEAR]["count"], "a spell of two looks")
        self.server.write(SAMPLE, tree=SERVER, said=None)
        self.assertEqual([], self.shown(), "the newest look came without it: resolved")
        self.server.write(SAMPLE, tree=SERVER, said=None)
        self.server.write(NEAR, **near)
        self.assertEqual(1, self.by_kind()[NEAR]["count"], "a new spell")
        self.assertEqual(1, resource_health.dismiss(self.shown()[0]["key"]))
        self.server.write(SAMPLE, tree=SERVER, said=None)
        self.server.write(NEAR, **near)
        self.assertEqual([], self.shown(), "the dismissed spell goes on: still dismissed")
        self.server.write(SAMPLE, tree=SERVER, said=None)
        self.server.write(SAMPLE, tree=SERVER, said=None)
        self.server.write(NEAR, **near)
        self.assertEqual(1, self.by_kind()[NEAR]["count"], "it resolved, then came back: shown again")
        self.server.write(END, tree=SERVER, said="The server stopped.")
        self.assertEqual([], self.shown(), "its tree ended: resolved")
        other = Writer(resources.PROD, "8091")   # a hand-over's other server
        other.write(GROWTH, tree={"pid": 5100, "what": "server"}, limit="threads", value=900, said="Grew.")
        self.assertEqual([GROWTH], [each["kind"] for each in self.shown()], "another writer's looks resolve none of it")
        other.write(SAMPLE, said=None)
        self.assertEqual([], self.shown(), "a server killed with no `end` of its own: its next look resolves it")

    def test_a_dismissal_lasts_while_its_records_are_read_and_goes_with_them(self):
        now = self.clock.at
        self.clock.at = now - datetime.timedelta(days=resource_records.KEEP_DAYS, hours=1)
        self.server.write(KILL, tree=INDEX, limit="handles", value=24000, ceiling=20000, said="Stopped.")
        other = Writer(resources.PROD, "8091")
        other.write(KILL, tree=SERVER, limit="threads", value=900, ceiling=800, said="The other server stopped.")
        self.clock.at = now
        self.server.write(PORT, tree=SERVER, port=51515, said="The server listened on 51515.")
        self.assertEqual(3, len(self.shown()), "a record past KEEP_DAYS by its own time, in a file written since: read")
        dismissed = [resource_health.dismiss(each["key"]) for each in self.shown() if each["kind"] == KILL]
        self.assertEqual([1, 1], dismissed)
        self.assertEqual([PORT], [each["kind"] for each in self.shown()])
        os.remove(other.path())   # its file pruned: its records are no longer read
        self.assertEqual(1, resource_health.dismiss(self.shown()[0]["key"]), "another warning dismissed a day later")
        self.assertEqual([], self.shown(), "the kill still read stays dismissed, though its own time is past KEEP_DAYS")
        with open(os.path.join(resource_records.folder(), resource_health.DISMISSED), encoding="utf-8") as handle:
            self.assertEqual(["kill|prod|python: handles", "port|prod|server: port 51515"],
                             sorted(json.load(handle)["dismissed"]), "the pruned file's kill went with its records")

    def test_a_test_run_that_leaves_a_process_and_a_server_near_a_ceiling_the_same_morning_tell_the_servers_alone(self):
        """Needs attention and the count hold the server's near; the Resources tab still marks both leaks, one a
        dismissal made before covers, and a dismiss of a test's key is 0."""
        self.run.write(START, said="A test run began.")
        self.leak("tests.test_ferry_pier")
        self.leak("tests.test_harbour_lights")
        self.server.write(NEAR, tree=INDEX, limit="tcp_held", value=1200, ceiling=2000, past=False, stops=True,
                          said="The index child holds 1200 TCP sockets, past half of 2000.")
        self.assertEqual([(NEAR, "prod")], [(each["kind"], each["layer"]) for each in self.shown()])
        self.assertEqual(1, len(self.warning_items()))
        self.assertEqual(1, self.client.get("/api/activity/attention").get_json()["count"])
        leaked = "leak|test|tests.test_ferry_pier"
        self.assertEqual(0, resource_health.dismiss(leaked), "a test's warning is not shown: nothing to dismiss")
        self.assertEqual(0, self.client.post("/api/activity/resources/dismiss", json={"key": leaked}).get_json()["dismissed"])
        launcher.write_json(os.path.join(resource_records.folder(), resource_health.DISMISSED),
                            {"dismissed": {leaked: self.clock.at.isoformat()}})   # made before the rule
        marks = {each["subject"]: each for each in resource_health.graphs()["marks"] if each["kind"] == LEAK}
        self.assertEqual({"tests.test_ferry_pier", "tests.test_harbour_lights"}, set(marks))
        self.assertEqual({"test"}, {each["layer"] for each in marks.values()})
        self.assertEqual((True, False), (marks["tests.test_ferry_pier"]["dismissed"], marks["tests.test_harbour_lights"]["dismissed"]))
        self.assertEqual(1, resource_health.dismiss(self.shown()[0]["key"]))
        with open(os.path.join(resource_records.folder(), resource_health.DISMISSED), encoding="utf-8") as handle:
            self.assertIn(leaked, json.load(handle)["dismissed"], "its records are still read: its dismissal is kept")

    def test_windows_logging_a_port_shortage_with_few_ports_in_use_is_marked_not_told(self):
        """#5880: Windows logged UDP out of ports with 35 of 16,384 in use on the PC; told only once the PC's UDP were
        at half their ceiling, and a ceilings.json raising it is believed. Every event stays a mark on the graphs."""
        def logged(event, tcp, udp):
            self.server.write(EXHAUSTION, tree=SERVER, event=event, tcp={"ESTABLISHED": 12, "LISTENING": 6}, time_wait=0,
                              udp=0, system={"tcp": {"ESTABLISHED": 170, "BOUND": 171}, "udp": 94, "tcp_ephemeral": tcp,
                                             "udp_ephemeral": udp},
                              said="Logged.")
        logged(4266, 419, 35)
        logged(4231, 424, 2100)   # the PC's UDP were high, but this event is TCP's
        self.assertEqual([], self.shown())
        self.assertEqual(0, self.client.get("/api/activity/attention").get_json()["count"])
        logged(4266, 419, 2100)
        self.assertEqual([("exhaustion", "server: event 4266", 1)],
                         [(each["kind"], each["subject"], each["count"]) for each in self.shown()])
        marks = [each for each in resource_health.graphs()["marks"] if each["kind"] == EXHAUSTION]
        self.assertEqual([4266, 4231, 4266], [int(each["subject"].rsplit(" ", 1)[1]) for each in marks])
        self.assertEqual({"Windows logged a port shortage"}, {each["words"] for each in marks})
        with open(os.path.join(resource_records.folder(), resources.CEILINGS_FILE), "w", encoding="utf-8") as handle:
            json.dump({"system_udp_ephemeral": 10000}, handle)
        self.assertEqual([], self.shown(), "this PC's ceiling raised: 2,100 is not half of it")
        self.assertNotIn("Port Watch", json.dumps(resource_health.WARNED[EXHAUSTION]))

    def test_a_record_cut_short_is_passed_over_and_a_folder_that_cannot_be_read_is_said(self):
        self.every_kind()
        with open(self.server.path(), "ab") as handle:
            handle.write(b'{"t":"2026-12-20T10:00:00-05:00","layer":"prod","source":"8090","kind":"kill","tr')
        self.assertEqual(8, len(self.shown()))
        with mock.patch.dict(os.environ, {resource_records.ENV: self.not_a_folder()}):
            told = resource_health.warnings()
            self.assertEqual([], told["warnings"])
            self.assertTrue(told["failed"].startswith("TagPup could not read its resource records"), told["failed"])
            said = self.client.get("/api/activity/attention").get_json()
            self.assertEqual([], [each for each in said["items"] if each["key"].startswith("resource:")])
            self.assertEqual([told["failed"]], [each["error"] for each in said["stale"] if each["source"] == "resource warnings"])
            self.assertEqual(503, self.client.post("/api/activity/resources/dismiss", json={"key": "kill|prod|x"}).status_code)

    def test_no_warning_is_no_item_and_a_warning_that_stands_is_not_in_the_jobs_needs_you(self):
        self.server.write(SAMPLE, tree=SERVER, said=None)
        self.assertEqual([], self.warning_items())
        self.every_kind()
        self.assertEqual(8, len(self.warning_items()), "told in Needs attention")
        self.assertEqual([], self.client.get("/api/activity/jobs").get_json()["needs_you"], "Status's jobs poll holds only the jobs'")

    def not_a_folder(self):
        """A file where the records' folder should be: a folder that cannot be read (one not made yet is no records)."""
        path = os.path.join(self.home.root, "not a folder")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("a file")
        return path

    def warning_items(self):
        """The resource warnings among /api/activity/attention's items, as the rail's count and Admin's overview tell them."""
        said = self.client.get("/api/activity/attention").get_json()
        return [each for each in said["items"] if each["key"].startswith("resource:")]

    def test_the_replies_the_pages_read_are_the_page_tests_fixture(self):
        self.every_kind()
        found = {"overview": self.overview()}
        key = [item["key"] for item in found["overview"]["attention"]["items"] if item["key"].startswith("resource:kill|prod|")][0]
        key = key[len("resource:"):]
        found["dismissed"] = self.client.post("/api/activity/resources/dismiss", json={"key": key}).get_json()
        found["dismissed_again"] = self.client.post("/api/activity/resources/dismiss", json={"key": key}).get_json()
        found["attention_after"] = self.overview()["attention"]
        with mock.patch.dict(os.environ, {resource_records.ENV: self.not_a_folder()}):
            found["attention_unread"] = self.overview()["attention"]
        self.assertEqual((8, 7), tuple(len(each["items"]) for each in (found["overview"]["attention"], found["attention_after"])))
        text = "{\n" + ",\n".join("%s: %s" % (json.dumps(name), json.dumps(found[name], sort_keys=True))
                                  for name in sorted(found)) + "\n}\n"
        page_fixtures.hold_to(self, FIXTURE, text, "tests.test_resource_warnings_reach_the_owner", "the resource warnings")

    def overview(self):
        """/api/activity/overview as Admin draws it, its times and the folder made fixed, and what is this PC's."""
        said = json.dumps(self.client.get("/api/activity/overview").get_json())
        said = json.loads(re.sub(r"\d{4}-\d\d-\d\d \d\d:\d\d(:\d\d)?", "2026-12-20 01:47:34", said))
        for each in said["attention"]["stale"]:
            if each["source"] == "resource warnings":
                each["error"] = "TagPup could not read its resource records: [WinError 267] The directory name is invalid"
        return said


if __name__ == "__main__":
    unittest.main()
