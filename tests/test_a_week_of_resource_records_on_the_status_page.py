"""The Status page's Resources section reads a week of this PC's resource records (I55; docs/plans/resource-health.md,
RH8, "The route"): after the phone says "no longer connected", the owner opens Status and sees the Tcpip mark beside
TagPup's flat socket line.

GET /api/activity/resources, over records written as every layer's writer writes them (tagpup.resource_records.Writer),
in a home of its own: a week of the server's 60 s samples (about 10,000) comes down to at most 2,000 points on the
server, a peak kept; a look that failed is a gap, never a zero; a hand-over's two servers on one port are two series;
the dev and test layers' records come with production's; the events come whole with their dismissed state; the limits
in force say which come from this PC's ceilings.json, and the file's path, and reading them writes nothing; each says
what the server's newest look found of it, one not read never 0, and who has the graphics card now is said; each figure
says the most of the week beside its ceiling and how that stands, for each layer and for all (#5848); records
older than the days asked are left out; a read stopped at its bound says it was cut; no records is no series, a folder
that cannot be read is said; another address is refused. The replies the page reads are written to
tests/frontend/fixtures/resources.json (tests/frontend/resources-tab.test.mjs answers from them). Fictional names only.
"""
import datetime
import json
import os
import sys
import types
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import page_fixtures  # noqa: E402
import web_client  # noqa: E402

from tagpup import resource_records  # noqa: E402
from tagpup.core import processes, resources  # noqa: E402
from tagpup.ml import gpu  # noqa: E402
from tagpup.resource_records import EXHAUSTION, GPU, KILL, NEAR, PORT, SAMPLE, Writer  # noqa: E402
from tagpup.services import resource_health  # noqa: E402

FIXTURE = page_fixtures.path_of("resources.json")
LOCAL = "http://localhost:8090"
SERVER = {"pid": 4100, "what": "server", "started": 900.0}
NEW_SERVER = {"pid": 4600, "what": "server", "started": 5000.0}
INDEX = {"pid": 4242, "what": "python", "started": 1000.0}
RUN = {"pid": 5000, "what": "run", "started": 1100.0}
#: The fixture's moment, the same on every machine: 2026-12-20 09:00 on the US west coast.
WEST = datetime.timezone(datetime.timedelta(hours=-8))
NOON = datetime.datetime(2026, 12, 20, 9, 0, tzinfo=WEST)
#: The fixture's folder, as a PC of the owner's shape spells it (the real one is the test's home).
FOLDER = "C:\\Users\\Wren\\AppData\\Local\\TagPup\\resources"


class Clock:
    """The writers' clock: each record `step` seconds after the one before, from `at`."""

    def __init__(self, at, step=60):
        self.at, self.step = at, datetime.timedelta(seconds=step)
        clock = self

        class Moment:
            @staticmethod
            def now(tz=None):
                clock.at += clock.step
                return clock.at
        self.module = types.SimpleNamespace(datetime=Moment, date=datetime.date)


def sample(writer, tree=SERVER, tcp=None, **fields):
    """A sample as the server's watch writes one (tagpup.jobs.resource_watch.Watch._sample), its figures by default
    the installed server's busiest look (RH5): 6 listening, 2 established."""
    figures = {"tcp": {"LISTENING": 6, "ESTABLISHED": 2} if tcp is None else tcp, "time_wait": 1, "udp": 0,
               "listening": [8090, 8091, 8092], "children": 1, "handles": 814, "threads": 102, "private_mb": 58,
               "seconds": 60, "system": {"tcp": {"ESTABLISHED": 150, "BOUND": 160}, "udp": 64},
               "gpu": {"used_mb": 2917, "total_mb": 10240, "ours_on_card": [], "turn": None, "reserved_mb": None}}
    figures.update(fields)
    writer.write(SAMPLE, tree=tree, said=None, **figures)


def exhaustion(writer, event=4231):
    writer.write(EXHAUSTION, tree=SERVER, event=event, at="2026-12-20 01:45:34", record=900 + event,
                 tcp={"LISTENING": 6, "ESTABLISHED": 2}, time_wait=1, udp=0,
                 system={"tcp": {"ESTABLISHED": 4000, "BOUND": 12000, "TIME_WAIT": 384}, "udp": 64},
                 said="Windows ran out of TCP ports for new connections (event %d)." % event)


class AWeekOfResourceRecordsOnTheStatusPage(unittest.TestCase):
    def setUp(self):
        self.app, self.home = web_client.app_for(self)
        self.client = self.app.test_client()
        self.clock = Clock(datetime.datetime.now().astimezone().replace(microsecond=0) - datetime.timedelta(hours=3))
        self.enterContext(mock.patch.object(resource_records, "datetime", self.clock.module))
        self.server = Writer(resources.PROD, "8090")

    def graphs(self, query=""):
        reply = self.client.get("/api/activity/resources" + query, base_url=LOCAL)
        self.assertEqual(200, reply.status_code, reply.get_data(as_text=True))
        return reply.get_json()

    def test_the_phone_lost_its_connection_and_status_shows_the_tcpip_mark_beside_a_flat_socket_line(self):
        for _ in range(30):
            sample(self.server)
        exhaustion(self.server)
        for _ in range(30):
            sample(self.server)
        found = self.graphs()
        self.assertIsNone(found["failed"])
        self.assertEqual(["tcp", "time_wait", "udp", "listening", "children", "handles", "card_mb"],
                         [each["figure"] for each in found["figures"]])
        (server,) = found["series"]
        self.assertEqual(("prod", "8090", 4100, "server", 60, 1), tuple(server[name] for name in (
            "layer", "source", "pid", "what", "samples", "every")))
        self.assertEqual({(8, 1, 0, 3, 1, 814, 2917)}, {tuple(point[1:]) for point in server["points"]}, "flat")
        (mark,) = found["marks"]
        self.assertEqual(("exhaustion", "prod", "server: event 4231", False), (mark["kind"], mark["layer"],
                                                                               mark["subject"], mark["dismissed"]))
        self.assertTrue(server["first"] < mark["t"] < server["last"], "the mark sits among the samples")
        self.assertIn("ran out of TCP ports", mark["said"])
        dismissed = self.client.post("/api/activity/resources/dismiss", json={"key": mark["key"]}, base_url=LOCAL)
        self.assertEqual(1, dismissed.get_json()["dismissed"])
        self.assertTrue(self.graphs()["marks"][0]["dismissed"], "the mark stays, said dismissed")

    def test_a_week_of_the_servers_60_s_samples_comes_down_on_the_server_its_peak_kept(self):
        self.clock.at = datetime.datetime.now().astimezone().replace(microsecond=0) - datetime.timedelta(days=7)
        self.clock.at += datetime.timedelta(minutes=5)
        for minute in range(10080):
            sample(self.server, handles=9000 if minute == 5003 else 814)
        found = self.graphs()
        (server,) = found["series"]
        self.assertEqual((10080, 6), (server["samples"], server["every"]))
        self.assertLessEqual(len(server["points"]), 2000)
        self.assertEqual(1680, len(server["points"]))
        handles = [point[6] for point in server["points"]]
        self.assertEqual((9000, 1), (max(handles), handles.count(9000)), "the one high look is a point's, not smoothed")
        times = [point[0] for point in server["points"]]
        self.assertEqual(times, sorted(times))
        self.assertEqual(server["first"], times[0])

    def test_a_look_that_failed_is_a_gap_never_a_zero(self):
        sample(self.server)
        self.server.write(SAMPLE, tree=SERVER, said="netstat did not answer in 20 s: ended.", tcp=None, time_wait=None,
                          udp=None, listening=None, handles=None, gpu={"used_mb": None, "total_mb": None})
        sample(self.server, tcp={})
        points = self.graphs()["series"][0]["points"]
        self.assertEqual([8, None, 0], [point[1] for point in points], "TCP: held, not looked at, none held")
        self.assertEqual([2917, None, 2917], [point[7] for point in points])

    def test_a_hand_overs_two_servers_on_one_port_are_two_series_and_every_layer_comes(self):
        for _ in range(3):
            sample(self.server)
        newer = Writer(resources.PROD, "8090")   # the new version's server: another process, its own file
        for _ in range(3):
            sample(newer, tree=NEW_SERVER)
            sample(self.server)
        run = Writer(resources.TEST, "run")
        sample(run, tree=RUN, tcp={}, listening=[], children=11)
        Writer(resources.DEV, "sweep").write(SAMPLE, children=2, kept=1, said=None)
        found = self.graphs()
        self.assertEqual([("dev", "sweep", None, None, 1), ("prod", "8090", 4100, "server", 6),
                          ("prod", "8090", 4600, "server", 3), ("test", "run", 5000, "run", 1)],
                         [(each["layer"], each["source"], each["pid"], each["what"], each["samples"])
                          for each in found["series"]])
        self.assertEqual([[None, None, None, None, 2, None, None]], [p[1:] for p in found["series"][0]["points"]],
                         "the sweep counts what it found, and looks at no socket")

    def test_the_limits_in_force_say_which_come_from_this_pcs_file_and_reading_them_writes_nothing(self):
        sample(self.server)
        where = resource_records.folder()
        with open(os.path.join(where, resources.CEILINGS_FILE), "w", encoding="utf-8") as handle:
            json.dump({"tcp_held": 3000, "seconds": {"test": 900}, "handels": 30000}, handle)
        ceilings = self.graphs()["ceilings"]
        self.assertEqual(os.path.join(where, "ceilings.json"), ceilings["file"])
        self.assertEqual(["No limit 'handels': ignored."], ceilings["ignored"])
        limits = {each["limit"]: each for each in ceilings["limits"]}
        self.assertEqual({name for name, *_rest in resources.CEILINGS}, set(limits))
        self.assertEqual({layer: {"ceiling": 3000, "from": "file", "warns_at": 1500 if layer == "prod" else None}
                          for layer in resources.LAYERS}, limits["tcp_held"]["layers"], "half way warns the server's alone")
        self.assertEqual({"test": {"ceiling": 900, "from": "file", "warns_at": None},
                          "dev": {"ceiling": 3600, "from": "default", "warns_at": None}}, limits["seconds"]["layers"])
        self.assertEqual({"test": {"ceiling": 8192, "from": "default", "warns_at": None},
                          "prod": {"ceiling": 24576, "from": "default", "warns_at": 12288}}, limits["private_mb"]["layers"])
        self.assertIsNone(limits["system_udp_ephemeral"]["layers"]["prod"]["warns_at"], "it never warns by itself")
        self.assertEqual((False, True), (limits["system_udp_ephemeral"]["acts"], limits["udp"]["acts"]))
        kinds = [record["kind"] for record in resource_records.read(where)["records"]]
        self.assertEqual([SAMPLE], kinds, "a look at the page writes no `ceilings` record")
        with open(os.path.join(where, resources.CEILINGS_FILE), "w", encoding="utf-8") as handle:
            handle.write("{tcp_held: 3000")   # a half-typed edit
        ceilings = self.graphs()["ceilings"]
        self.assertEqual(1, len(ceilings["ignored"]))
        self.assertIn("could not be read", ceilings["ignored"][0])
        self.assertEqual({"default"}, {one["from"] for each in ceilings["limits"] for one in each["layers"].values()})

    def test_each_limit_says_what_the_server_uses_of_it_now_and_when_it_warns_and_one_not_read_is_never_0(self):
        found = self.graphs()
        self.assertEqual((None, {"used_mb": None, "total_mb": None}), (found["looked"], found["card"]), "no look yet")
        self.assertEqual(resource_health.LOOKED_NEVER, found["looked_said"])
        self.assertEqual({None}, {each["now"] for each in found["ceilings"]["limits"]})
        sample(self.server)
        sample(self.server, tcp={"ESTABLISHED": 1240}, udp=None, children=0, private_mb=30000,
               system={"tcp": {"ESTABLISHED": 150}, "udp": 64, "tcp_ephemeral": 2600}, gpu={"used_mb": 7373, "total_mb": 10240})
        sample(Writer(resources.TEST, "run"), tree=RUN, tcp={}, children=11)   # newer, and not the server's
        found = self.graphs()
        limits = {each["limit"]: each for each in found["ceilings"]["limits"]}
        self.assertEqual({"used_mb": 7373, "total_mb": 10240}, found["card"])
        self.assertEqual(round(self.clock.at.timestamp()) - 60, found["looked"], "when the server looked, not the run")
        self.assertEqual((1240, "Near its ceiling"), (limits["tcp_held"]["now"], limits["tcp_held"]["stands"]))
        self.assertEqual((30000, "Past its ceiling", "MB"), tuple(limits["private_mb"][name]
                                                                  for name in ("now", "stands", "unit")))
        self.assertEqual((None, ""), (limits["udp"]["now"], limits["udp"]["stands"]), "not looked at: not read")
        self.assertRegex(found["looked_said"], r"^As this PC's server found them at .*; it looks once a minute\.$")
        with mock.patch.object(resources, "LOOK_SECONDS", 90):
            resource_health._graphed.clear()
            self.assertTrue(self.graphs()["looked_said"].endswith("it looks every 90 seconds."), "the interval is the watch's")
        ephemeral = limits["system_tcp_ephemeral"]
        self.assertEqual((2600, False, ""), (ephemeral["now"], ephemeral["acts"], ephemeral["stands"]),
                         "half way to a limit that never acts is shown as a figure, not as a warning")
        self.assertEqual(0, limits["children"]["now"], "none found is 0")
        self.assertIsNone(limits["seconds"]["now"], "no limit of the server's")
        self.assertEqual(list(resource_health.TILES), [name for name, each in limits.items() if each["tile"]])
        for each in limits.values():
            self.assertTrue(each["words"] and each["warns"], each)
        self.assertIn("Never by itself", limits["system_tcp_ephemeral"]["warns"])

    def test_each_figure_says_the_weeks_most_beside_its_ceiling_and_how_it_stands_as_the_file_has_it_now(self):
        def peaks(figure):
            (found,) = [each for each in self.graphs()["figures"] if each["figure"] == figure]
            return {layer: (peak["layer"], peak["most"], peak["ceiling"], peak["said"])
                    for layer, peak in found["peaks"].items()}

        def ceilings(changed):
            with open(os.path.join(resource_records.folder(), resources.CEILINGS_FILE), "w", encoding="utf-8") as handle:
                json.dump(changed, handle)

        sample(self.server, tcp={"ESTABLISHED": 35}, udp=None)
        sample(self.server, udp=None)   # quieter now: the week's most is still the 35
        sample(Writer(resources.TEST, "run"), tree=RUN, tcp={"ESTABLISHED": 20}, udp=None)
        found = {each["figure"]: each for each in self.graphs()["figures"]}
        limits = {each["limit"]: each for each in self.graphs()["ceilings"]["limits"]}
        self.assertEqual((limits["tcp_held"]["words"], "tcp_held"), (found["tcp"]["words"], found["tcp"]["limit"]),
                         "a graph, a tile and a row of the limits call one thing one name")
        self.assertEqual([("card_mb", 10240)], [(name, each["size"]) for name, each in found.items() if each["size"]])
        self.assertEqual({"prod": ("prod", 35, 2000, "normal"), "test": ("test", 20, 2000, "normal"),
                          "all": ("prod", 35, 2000, "normal")}, peaks("tcp"))
        self.assertEqual({(None, 200, "")}, {peak[1:] for peak in peaks("udp").values()}, "not read, never 0")
        self.assertEqual(("prod", 3, None, ""), peaks("listening")["all"], "no ceiling")
        ceilings({"tcp_held": 30})
        self.assertEqual({"prod": ("prod", 35, 30, "past its ceiling"), "test": ("test", 20, 30, "normal"),
                          "all": ("prod", 35, 30, "past its ceiling")}, peaks("tcp"),
                         "the next read; a test run is warned of nothing before its ceiling")
        ceilings({"tcp_held": 70})
        self.assertEqual(("prod", 35, 70, "near its ceiling"), peaks("tcp")["all"], "half way is near, as the watch has it")
        ceilings({"tcp_held": {"prod": 70, "test": 25}})
        self.assertEqual(("prod", 35, 70, "near its ceiling"), peaks("tcp")["all"],
                         "a test run nearer its own, and normal, hides no warning")
        ceilings({"tcp_held": {"test": 20}})
        self.assertEqual(("test", 20, 20, "past its ceiling"), peaks("tcp")["all"], "nearest its own, not the highest")

    def test_who_has_the_card_is_asked_each_time_and_one_whose_process_ended_is_not_shown(self):
        sample(self.server)
        folder = os.path.join(self.home.root, "a card")
        os.makedirs(folder)
        self.enterContext(mock.patch.dict(os.environ, {gpu.ENV: folder}))
        self.assertEqual("Its turn: no one.", self.graphs()["turn"])
        card = gpu.Card(folder)
        self.addCleanup(card.close)
        with mock.patch.object(resource_records, "read", wraps=resource_records.read) as read:
            hold = card.hold("indexing Regatta (harbour)")
            self.assertRegex(self.graphs()["turn"],
                             r"^Its turn: indexing Regatta \(harbour\), since \d{4}-\d\d-\d\d \d\d:\d\d\.$")
            self.assertEqual(["card.json", "card.lock"], sorted(name for name in os.listdir(folder) if name != "queue"))
            with open(os.path.join(folder, gpu.HOLDER), encoding="utf-8") as handle:
                held = json.load(handle)
            hold.release()
            card.close()
            self.assertEqual("Its turn: no one.", self.graphs()["turn"], "let go")
            # A holder ended in Task Manager leaves its record, and Windows gives its id to a process begun later.
            with open(os.path.join(folder, gpu.HOLDER), "w", encoding="utf-8") as handle:
                json.dump(dict(held, since=processes.began(processes.started(os.getpid())) - 60), handle)
            self.assertEqual("Its turn: no one.", self.graphs()["turn"], "another process with its id")
            self.assertEqual(0, read.call_count, "the records are not read again for it")

    def test_records_older_than_the_days_asked_are_left_out_and_days_is_bounded(self):
        self.clock.at = datetime.datetime.now().astimezone().replace(microsecond=0) - datetime.timedelta(days=8)
        sample(self.server)   # eight days ago, in a file written today: read, and left out by its own time
        self.clock.at = datetime.datetime.now().astimezone().replace(microsecond=0) - datetime.timedelta(days=2)
        sample(self.server)
        self.clock.at = datetime.datetime.now().astimezone().replace(microsecond=0) - datetime.timedelta(hours=1)
        sample(self.server)
        self.assertEqual(2, self.graphs()["series"][0]["samples"])
        self.assertEqual((1, 1), (self.graphs("?days=1")["series"][0]["samples"], self.graphs("?days=1")["days"]))
        self.assertEqual(7, self.graphs("?days=30")["days"])
        self.assertEqual(400, self.client.get("/api/activity/resources?days=a", base_url=LOCAL).status_code)

    def test_a_read_stopped_at_its_bound_says_it_was_cut(self):
        for _ in range(20):
            sample(self.server)
        with mock.patch.object(resource_records, "READ_AT_MOST", 4000):
            found = self.graphs()
        self.assertTrue(found["cut"])
        self.assertLess(found["series"][0]["samples"], 20, "the newest kept, the oldest left out")
        self.assertFalse(self.graphs()["cut"])

    def test_no_records_is_no_series_and_a_folder_that_cannot_be_read_is_said(self):
        found = self.graphs()
        self.assertEqual(([], [], None, False), (found["series"], found["marks"], found["failed"], found["cut"]))
        self.assertEqual(resource_records.folder(), found["folder"])
        path = os.path.join(self.home.root, "not a folder")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("a file")
        with mock.patch.dict(os.environ, {resource_records.ENV: path}):
            found = self.graphs()
        self.assertTrue(found["failed"].startswith("TagPup could not read its resource records"), found["failed"])
        self.assertEqual([], found["series"])
        self.assertEqual("", found["looked_said"], "the looks may be there, unread: nothing said of them")
        self.assertTrue(found["ceilings"]["limits"], "the limits in force are said all the same")

    def test_another_address_is_refused(self):
        reply = self.client.get("/api/activity/resources", base_url=LOCAL, environ_base={"REMOTE_ADDR": "192.168.1.20"})
        self.assertEqual(403, reply.status_code)

    def test_a_poll_with_nothing_new_is_answered_from_memory_and_a_new_record_is_read(self):
        for _ in range(5):
            sample(self.server)
        with mock.patch.object(resource_records, "read", wraps=resource_records.read) as read:
            first = self.graphs()
            with mock.patch.object(resource_health, "time", types.SimpleNamespace(
                    time=lambda: first["now"] + 30)):
                again = self.graphs()
            self.assertEqual(1, read.call_count, "the folder held what it held: not read again")
            self.assertEqual((first["now"] + 30, first["series"]), (again["now"], again["series"]))
            self.graphs("?days=1")
            self.assertEqual(2, read.call_count, "another number of days is its own answer")
            sample(self.server)
            self.assertEqual(6, self.graphs()["series"][0]["samples"])
            self.assertEqual(3, read.call_count, "a record written: read again")

    def test_tcp_held_is_one_sum_the_ceiling_the_graph_and_the_exhaustion_sentence_read(self):
        snapshot = {"tcp": {"LISTENING": 6, "ESTABLISHED": 2, "CLOSE_WAIT": 3}, "time_wait": 4}
        self.assertEqual(11, resources.tcp_held(snapshot))
        self.assertIsNone(resources.tcp_held({"tcp": None}))
        self.assertEqual(11, resource_health._figures(dict(snapshot, kind=SAMPLE))[0])
        self.assertIn("TagPup held 15 of the 100 TCP sockets", resource_health._share(
            dict(snapshot, system={"tcp": {"ESTABLISHED": 100}})))
        self.assertEqual(11, resources.value_of("tcp_held", snapshot, None))

    def test_every_figure_names_a_limit_the_ceilings_hold(self):
        held = {each.limit for each in resources.CEILINGS}
        self.assertEqual(set(), {limit for _, limit, _, _ in resource_health.FIGURES if limit} - held)

    def test_the_replies_the_page_reads_are_the_page_tests_fixture(self):
        self.enterContext(mock.patch.object(resource_health, "time", types.SimpleNamespace(
            time=lambda: (NOON + datetime.timedelta(minutes=1)).timestamp())))
        where = resource_records.folder()
        os.makedirs(where, exist_ok=True)
        with open(os.path.join(where, resources.CEILINGS_FILE), "w", encoding="utf-8") as handle:
            json.dump({"tcp_held": 3000, "handels": 30000}, handle)
        self.clock.at, self.clock.step = NOON - datetime.timedelta(days=6, hours=23), datetime.timedelta(minutes=30)
        run = Writer(resources.TEST, "run")
        for hour in range(6 * 48):   # six days and more of the server, the test runs and the sweep beside it
            sample(self.server, handles=814 + (hour % 7), children=1 + (hour % 48 == 30))
            if hour % 48 == 20:
                sample(run, tree=dict(RUN, pid=5000 + hour), tcp={}, listening=[], time_wait=0, children=11, handles=2985,
                       gpu={"used_mb": 4827, "total_mb": 10240, "ours_on_card": [], "said": None})
            if hour % 48 == 40:
                Writer(resources.DEV, "sweep").write(SAMPLE, children=hour % 3, kept=1, said=None)
            if hour == 200:
                self.server.write(PORT, tree=SERVER, port=51515, pids=[4100],
                                  said="Port 51515 is listened on by python (process 4100), a port the server did "
                                       "not bind.")
            if hour == 230:
                self.server.write(KILL, tree=INDEX, limit="handles", value=41000, ceiling=40000, ended=[4242],
                                  asked_to_stop_first=True, said="The index child held 41000 handles, past 40000: "
                                                                 "stopped.")
                self.server.write(NEAR, tree=INDEX, limit="tcp_held", value=1200, ceiling=2000, said="Near.")
                self.server.write(GPU, tree=SERVER, turn={"pid": 4100}, said="The server took the card's turn.")
        newer = Writer(resources.PROD, "8090")
        for _ in range(4):   # an install: the new version's server beside the old one's last looks
            sample(newer, tree=NEW_SERVER)
            sample(self.server)
        exhaustion(self.server)
        sample(newer, tree=NEW_SERVER)
        found = {"week": self.steady(self.graphs())}
        port = [each["key"] for each in found["week"]["marks"] if each["kind"] == PORT][0]
        self.client.post("/api/activity/resources/dismiss", json={"key": port}, base_url=LOCAL)
        found["dismissed"] = self.steady(self.graphs())
        with mock.patch.dict(os.environ, {resource_records.ENV: os.path.join(self.home.root, "none yet")}):
            found["empty"] = self.steady(self.graphs())
        with mock.patch.object(resource_records, "READ_AT_MOST", 6000):
            found["cut"] = self.steady(self.graphs())
        with open(os.path.join(where, resources.CEILINGS_FILE), "w", encoding="utf-8") as handle:
            json.dump({"tcp_held": {"prod": 5}}, handle)
        found["past"] = self.steady(self.graphs("?days=1"))
        resource_health._graphed.clear()   # the folder is unchanged: the reply held would hide the patched failure
        with mock.patch.object(resource_health, "_dismissed", side_effect=ValueError("Expecting value: line 1")):
            found["unread"] = self.steady(self.graphs())
        self.assertEqual((9, 0, 3), (len(found["week"]["series"]), len(found["empty"]["series"]),
                                     len(found["week"]["marks"])), "two servers, six test runs, the sweep")
        self.assertEqual(["exhaustion", "kill", "port"], sorted(each["kind"] for each in found["week"]["marks"]))
        self.assertTrue(found["cut"]["cut"])
        text = "{\n" + ",\n".join("%s: %s" % (json.dumps(name), json.dumps(found[name], sort_keys=True))
                                  for name in sorted(found)) + "\n}\n"
        page_fixtures.hold_to(self, FIXTURE, text, "tests.test_a_week_of_resource_records_on_the_status_page",
                              "the Resources section")

    @staticmethod
    def steady(found):
        """The reply as the page reads it, the same on every machine: the folder a fictional PC's, a mark's time as
        the west coast spells it."""
        found = dict(found, folder=FOLDER, ceilings=dict(found["ceilings"], file=FOLDER + "\\ceilings.json"))
        found["marks"] = [dict(mark, at=datetime.datetime.fromtimestamp(mark["t"], WEST).strftime("%Y-%m-%d %H:%M:%S"))
                          for mark in found["marks"]]
        return found


if __name__ == "__main__":
    unittest.main()
