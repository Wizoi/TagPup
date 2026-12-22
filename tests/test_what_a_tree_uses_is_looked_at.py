"""What a tree of processes uses of the machine, looked at through the tools Windows has (I53), and the card's use (V76).

docs/plans/resource-health.md, RH1. Fixtures captured on the owner's PC, 2026-12-20 (tests/fixtures/resources: every
address but a wildcard or a loopback, and the machine's name, stood in for; netstat cut to the installed server's rows,
one other program's and every sixteenth of the rest; nvidia-smi's 28 processes to ten). A look that fails or hangs is
ended with its tree and said, never a zero.
"""
import glob
import json
import os
import shutil
import socket
import sys
import tempfile
import types
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import own_home  # noqa: E402
from waiting import wait_until  # noqa: E402

from tagpup import resource_records  # noqa: E402
from tagpup.core import processes, resources  # noqa: E402
from tagpup.ml import gpu  # noqa: E402

FIXTURES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "resources")

#: The installed server in the netstat fixture, and a program listening on 54836 that two TIME_WAITs are on.
SERVER, LISTENER = 225748, 61596

ON_WINDOWS = os.name == "nt"


def fixture(name):
    with open(os.path.join(FIXTURES, name), encoding="utf-8") as handle:
        return handle.read()


def counted(pid):
    """processes.counts as a server of 814 handles and 102 threads answers it."""
    return {"handles": 814, "threads": 102, "private_mb": 58}


class TheInstalledServersTreeFromNetstat(unittest.TestCase):
    def setUp(self):
        self.looked = resources.read_netstat(fixture("netstat_anoq.txt"))

    def test_its_sockets_in_every_state_its_ports_and_the_machines_totals(self):
        with mock.patch.object(processes, "counts", counted):
            found = resources.snapshot([SERVER], looked=self.looked)
        self.assertIsNone(found["said"])
        self.assertEqual({"LISTENING": 6, "ESTABLISHED": 12, "BOUND": 6}, found["tcp"])
        self.assertEqual((0, 0, [8090, 8091, 8092]), (found["udp"], found["time_wait"], found["listening"]))
        self.assertEqual((814, 102, 58, 0), (found["handles"], found["threads"], found["private_mb"], found["children"]))
        self.assertEqual({'BOUND': 9, 'ESTABLISHED': 13, 'LISTENING': 11, 'TIME_WAIT': 4}, found["system"]["tcp"])
        self.assertEqual(6, found["system"]["udp"])
        self.assertLess(found["system"]["tcp_ephemeral"], sum(found["system"]["tcp"].values()))

    def test_a_time_wait_no_process_holds_is_the_trees_whose_port_it_is_on(self):
        with mock.patch.object(processes, "counts", counted):
            listener = resources.snapshot([LISTENER], looked=self.looked)
            server = resources.snapshot([SERVER], looked=self.looked)
        self.assertEqual((2, [54836]), (listener["time_wait"], listener["listening"]))
        self.assertEqual(0, server["time_wait"])

    def test_a_netstat_line_that_cannot_be_read_fails_the_look_rather_than_counting_short(self):
        cut = fixture("netstat_anoq.txt") + "  TCP    127.0.0.1:8090         0.0.0.0:0              LISTENING\n"
        self.assertIn("could not be read", resources.read_netstat(cut)["failed"])

    def test_a_netstat_that_fails_or_hangs_on_a_busy_box_is_said_and_never_a_zero(self):
        hung = processes.NoAnswer("netstat did not answer in 20 s and was ended.")
        with mock.patch.object(processes, "output", side_effect=hung), mock.patch.object(processes, "counts", counted):
            found = resources.snapshot([SERVER])
        self.assertEqual("netstat did not answer in 20 s and was ended.", found["said"])
        for name in ("tcp", "time_wait", "udp", "listening", "system"):
            self.assertIsNone(found[name], name)
        self.assertEqual(814, found["handles"], "what could be looked at is still recorded")

    def test_a_tree_none_of_whose_processes_answers_says_so(self):
        with mock.patch.object(processes, "counts", return_value=None):
            found = resources.snapshot([SERVER, 4242], looked=self.looked)
        self.assertEqual((None, None, None, 1), (found["handles"], found["threads"], found["private_mb"],
                                                 found["children"]))
        self.assertIn("could be asked", found["said"])


@unittest.skipUnless(ON_WINDOWS, "the counts are Windows'")
class ThisProcessLookedAtAsItRuns(unittest.TestCase):
    def test_a_port_it_listens_on_and_a_udp_socket_it_holds_are_its_own(self):
        tcp = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.addCleanup(tcp.close)
        self.addCleanup(udp.close)
        tcp.bind(("127.0.0.1", 0))
        tcp.listen()
        udp.bind(("127.0.0.1", 0))
        found = resources.snapshot([os.getpid()])
        self.assertIsNone(found["said"])
        self.assertIn(tcp.getsockname()[1], found["listening"])
        self.assertGreaterEqual(found["udp"], 1)
        self.assertGreater(found["handles"], 10)
        self.assertGreaterEqual(found["threads"], 1)
        self.assertGreater(found["private_mb"], 0)
        self.assertGreater(found["system"]["tcp"]["LISTENING"], 0)

    def test_a_child_started_here_is_listed_by_its_programs_name_and_gone_once_it_ends(self):
        told = []
        self.addCleanup(processes.listen(told.append))
        child = processes.start([sys.executable, "-c", "import sys; sys.stdin.read()"], stdin=processes.subprocess.PIPE)
        entry = {"pid": child.pid, "what": "python", "started": processes.started(child.pid), "outlives": False}
        self.assertIn(entry, processes.started_here())
        self.assertEqual([entry], told)
        self.assertTrue(processes.recorded_alive(entry))
        self.assertGreater(processes.counts(child.pid)["handles"], 0)
        child.communicate(b"")
        self.assertNotIn(child.pid, [one["pid"] for one in processes.started_here()])
        self.assertIsNone(processes.counts(child.pid))

    def test_a_tool_that_hangs_is_ended_with_its_tree_at_its_deadline(self):
        folder = tempfile.mkdtemp(prefix="tagpup_hung_tool_")
        self.addCleanup(shutil.rmtree, folder, True)
        said = os.path.join(folder, "pid")
        # The venv's python.exe is a launcher: the interpreter that hangs is its child, which kill_tree reaches.
        hangs = "import os, time\nopen(%r, 'w').write(str(os.getpid()))\ntime.sleep(120)\n" % said
        with self.assertRaises(processes.NoAnswer) as caught:
            processes.output([sys.executable, "-c", hangs], deadline=3)
        self.assertEqual("python did not answer in 3 s and was ended.", str(caught.exception))
        with open(said, encoding="ascii") as handle:
            interpreter = int(handle.read())
        wait_until(lambda: processes.started(interpreter) is None, what="the hung interpreter ended")
        self.assertEqual([], [one for one in processes.started_here() if one["pid"] == interpreter])

    def test_a_tool_not_there_or_failing_says_so(self):
        with self.assertRaises(processes.NoAnswer) as caught:
            processes.output(["tagpup-no-such-tool"])
        self.assertIn("could not be started", str(caught.exception))
        with self.assertRaises(processes.NoAnswer) as caught:
            processes.output([sys.executable, "-c", "import sys; sys.exit('no card here')"])
        self.assertEqual("python failed (exit 1): no card here", str(caught.exception))


class TheTcpipEventsSinceABookmark(unittest.TestCase):
    def test_the_events_newest_first_in_local_time_and_the_bookmark(self):
        found = resources.read_events(fixture("wevtutil_tcpip.xml"))
        self.assertEqual([4266, 4231, 4231, 4231, 4231], [event["id"] for event in found["events"]])
        self.assertEqual(120932, found["bookmark"])
        newest = found["events"][0]
        self.assertEqual("UDP ran out of ephemeral ports.", newest["said"])
        self.assertRegex(newest["at"], r"^2026-12-20T\d\d:45:34[+-]\d\d:\d\d$")

    def test_a_look_after_the_bookmark_asks_only_for_newer_records_and_keeps_the_bookmark_when_none_came(self):
        with mock.patch.object(processes, "output", return_value="") as output:
            found = resources.tcpip_events(after=120932)
        self.assertEqual({"events": [], "bookmark": 120932}, found)
        query = output.call_args.args[0][3]
        self.assertIn("EventRecordID>120932", query)
        self.assertIn("EventID=4227 or EventID=4231 or EventID=4266", query)

    def test_a_log_that_cannot_be_read_says_so(self):
        failed = processes.NoAnswer("wevtutil failed (exit 5): Access is denied.")
        with mock.patch.object(processes, "output", side_effect=failed):
            self.assertEqual({"failed": "wevtutil failed (exit 5): Access is denied."}, resources.tcpip_events())
        self.assertIn("could not be read", resources.read_events("<Event><System>")["failed"])

    @unittest.skipUnless(ON_WINDOWS, "the System log is Windows'")
    def test_the_system_log_answers(self):
        self.assertEqual({"events": [], "bookmark": 2 ** 62}, resources.tcpip_events(after=2 ** 62))


class TheCeilings(unittest.TestCase):
    SERVER = {"tcp": {"LISTENING": 6, "ESTABLISHED": 12, "BOUND": 6}, "time_wait": 0, "udp": 0, "children": 1,
              "handles": 814, "threads": 102, "private_mb": 58, "seconds": None,
              "system": {"tcp": {"BOUND": 159}, "udp": 64, "tcp_ephemeral": 300, "udp_ephemeral": 40}}

    def test_every_limit_holds_in_a_layer_and_the_systems_are_never_acted_on(self):
        self.assertEqual({"system_tcp_ephemeral", "system_udp_ephemeral"},
                         {ceiling.limit for ceiling in resources.CEILINGS if not ceiling.acts})
        for layer in resources.LAYERS:
            self.assertEqual([], resources.over(self.SERVER, layer), "the server at rest is past nothing")

    def test_a_tree_past_a_ceiling_is_named_with_its_value_and_half_way_is_near(self):
        rogue = dict(self.SERVER, tcp={"BOUND": 2400}, handles=24000, private_mb=9000)
        self.assertEqual([{"limit": "tcp_held", "value": 2400, "ceiling": 2000, "acts": True, "from": "default"},
                          {"limit": "private_mb", "value": 9000, "ceiling": 8192, "acts": True, "from": "default"}],
                         resources.over(rogue, resources.TEST))
        self.assertEqual(["tcp_held"], [one["limit"] for one in resources.over(rogue, resources.PROD)],
                         "a server child's tree may hold 24 GB")
        self.assertEqual(["tcp_held", "handles", "private_mb"],
                         [one["limit"] for one in resources.over(rogue, resources.TEST, at=resources.NEAR)])

    def test_the_churn_of_time_waits_is_judged_over_two_samples_running(self):
        churning = dict(self.SERVER, time_wait=3200)
        self.assertNotIn("time_wait_churn", [one["limit"] for one in resources.over(churning, resources.PROD)])
        self.assertIn({"limit": "time_wait_churn", "value": 1600, "ceiling": 1500, "acts": True, "from": "default"},
                      resources.over(churning, resources.PROD, earlier=churning))

    def test_the_machines_sockets_are_warned_of_never_stopped(self):
        busy = dict(self.SERVER, system=dict(self.SERVER["system"], tcp_ephemeral=5000))
        self.assertEqual([{"limit": "system_tcp_ephemeral", "value": 5000, "ceiling": 4000, "acts": False,
                           "from": "default"}],
                         resources.over(busy, resources.DEV))

    def test_a_look_that_failed_is_past_nothing(self):
        failed = dict(self.SERVER, tcp=None, time_wait=None, udp=None, system=None, handles=None, threads=None,
                      private_mb=None, said="netstat did not answer in 20 s and was ended.")
        self.assertEqual([], resources.over(failed, resources.PROD, earlier=failed, at=resources.NEAR))

    def test_the_owner_changes_a_ceiling_in_this_pcs_file_and_the_next_check_uses_it_what_it_cannot_take_said_once(self):
        own_home.for_test(self, prefix="ceilings_")
        writer = resource_records.Writer(resources.PROD, "8090")
        path = os.path.join(writer.where, resources.CEILINGS_FILE)
        rogue = dict(self.SERVER, tcp={"BOUND": 3200})

        def check(layer=resources.PROD):
            return resources.over(rogue, layer, changed=writer.ceilings())

        def said():
            found = []
            for name in os.listdir(writer.where) if os.path.isdir(writer.where) else []:
                if name.endswith(".jsonl"):
                    with open(os.path.join(writer.where, name), encoding="utf-8") as handle:
                        found += [record["said"] for record in map(json.loads, handle)
                                  if record["kind"] == resource_records.CEILINGS]
            return found

        def owner_writes(text):
            os.makedirs(writer.where, exist_ok=True)
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(text)

        self.assertEqual([{"limit": "tcp_held", "value": 3200, "ceiling": 2000, "acts": True, "from": "default"}],
                         check(), "no file: the defaults")
        self.assertEqual([], said())
        owner_writes(json.dumps({"tcp_held": 4000, "seconds": {"test": 900}, "sockets": 5, "udp": -1,
                                 "handles": "lots", "private_mb": {"phone": 1}, "threads": True}))
        self.assertEqual([], check(), "the file's 4,000 holds from the next check, no restart")
        forced = {one["limit"]: (one["ceiling"], one["from"]) for one in resources.in_force(resources.TEST,
                                                                                           writer.ceilings())}
        self.assertEqual(((4000, "file"), (900, "file"), (200, "default"), (40000, "default"), (2000, "default")),
                         (forced["tcp_held"], forced["seconds"], forced["udp"], forced["handles"], forced["threads"]))
        self.assertEqual(3600, [one["ceiling"] for one in resources.in_force(resources.DEV, writer.ceilings())
                                if one["limit"] == "seconds"][0], "an orphan's hour is another layer's")
        self.assertEqual(1, len(said()), "what it cannot take is said once, however often it is checked")
        for word in ("'sockets'", "-1", "'lots'", "'phone'", "True"):
            self.assertIn(word, said()[0])
        owner_writes('{"tcp_held": 3000,')
        self.assertEqual(["tcp_held"], [one["limit"] for one in check()], "a file half saved: the defaults")
        self.assertIn("could not be read", said()[1])
        owner_writes('{"tcp_held": 3000}')
        self.assertEqual([{"limit": "tcp_held", "value": 3200, "ceiling": 3000, "acts": True, "from": "file"}],
                         check(), "the record of a kill or a near names the value used and where it came from")
        os.remove(path)
        self.assertEqual("default", check()[0]["from"])
        self.assertEqual(2, len(said()), "a file taken whole or gone says nothing")


class TheCardsUse(unittest.TestCase):
    def test_its_memory_and_the_processes_on_it_from_nvidia_smi(self):
        found = gpu.read_card(fixture("nvidia_smi_gpu.txt"), fixture("nvidia_smi_apps.txt"))
        self.assertEqual((3045, 10240, None), (found["used_mb"], found["total_mb"], found["said"]))
        self.assertEqual(10, len(found["on_card"]))
        self.assertEqual(sorted(found["on_card"]), found["on_card"])

    def test_a_figure_nvidia_smi_does_not_give_is_none_and_said(self):
        found = gpu.read_card("[N/A], 10240\n", "1964, [N/A]\n")
        self.assertEqual((None, None, None), (found["used_mb"], found["total_mb"], found["on_card"]))
        self.assertIn("[N/A]", found["said"])

    def test_an_empty_memory_answer_is_no_figure_never_a_zero(self):
        found = gpu.read_card("", "")
        self.assertEqual((None, None), (found["used_mb"], found["total_mb"]))
        self.assertIn("no memory", found["said"])

    def test_who_holds_the_turn_comes_with_the_card_so_a_cli_run_is_not_a_leak(self):
        holder = {"what": "an index", "since": 1.0, "pid": 4242}
        with mock.patch.object(processes, "output", return_value=""), \
                mock.patch.object(gpu, "read_holder", return_value=holder):
            found = gpu.card_use()
        self.assertEqual((holder, False), (found["holder"], found["holds_turn"]))

    def test_a_look_at_the_card_makes_no_folder_and_still_reads_a_holder_where_one_is(self):
        before = set(glob.glob(os.path.join(tempfile.gettempdir(), "tagpup_gpu_test_*")))
        with mock.patch.dict(os.environ), mock.patch.object(gpu, "_test_folder", None), \
                mock.patch.object(processes, "output", return_value=""):
            os.environ.pop(gpu.ENV, None)
            found = gpu.card_use()
            self.assertIsNone(found["holder"])
            self.assertIsNone(gpu._test_folder)
            there = tempfile.mkdtemp(prefix="tagpup_a_holder_")
            self.addCleanup(shutil.rmtree, there, True)
            with open(os.path.join(there, gpu.HOLDER), "w", encoding="utf-8") as f:
                json.dump({"what": "an index", "since": 1.0, "pid": 4242}, f)
            os.environ[gpu.ENV] = there
            self.assertEqual(4242, gpu.card_use()["holder"]["pid"])
        self.assertEqual(before, set(glob.glob(os.path.join(tempfile.gettempdir(), "tagpup_gpu_test_*"))))

    def test_nvidia_smi_missing_or_hung_gives_no_figures_never_zeros(self):
        missing = processes.NoAnswer("nvidia-smi could not be started (The system cannot find the file specified).")
        with mock.patch.object(processes, "output", side_effect=missing):
            found = gpu.card_use()
        self.assertEqual((None, None, None), (found["used_mb"], found["total_mb"], found["on_card"]))
        self.assertEqual(str(missing), found["said"])
        self.assertFalse(found["holds_turn"])

    def test_this_processes_reserved_memory_only_when_torch_is_already_loaded(self):
        with mock.patch.dict(sys.modules), mock.patch.object(processes, "output", return_value=""):
            sys.modules.pop("torch", None)
            self.assertIsNone(gpu.card_use()["reserved_mb"])
            cuda = types.SimpleNamespace(is_initialized=lambda: True, memory_reserved=lambda: 512 * 2 ** 20)
            sys.modules["torch"] = types.SimpleNamespace(cuda=cuda)
            self.assertEqual(512, gpu.card_use()["reserved_mb"])
            sys.modules["torch"] = types.SimpleNamespace(cuda=types.SimpleNamespace(is_initialized=lambda: False))
            self.assertEqual(0, gpu.card_use()["reserved_mb"], "no context made: nothing reserved")


if __name__ == "__main__":
    unittest.main()
