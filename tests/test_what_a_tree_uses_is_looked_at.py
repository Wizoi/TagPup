"""What a tree of processes uses of the machine, looked at through the tools Windows has (I53), and the card's use (V76).

The owner (2026-12-20): ports, UDP, TCP and the card are checked in development, testing and production
(docs/plans/resource-health.md, RH1). The looks are netstat, wevtutil and nvidia-smi through tagpup.core.processes,
each with a deadline, and Windows' own counts of a process; no psutil. The parse fixtures were captured on the owner's
PC on 2026-12-20 (tests/fixtures/resources: every address but a wildcard or a loopback, and the machine's name, stood
in for; netstat's 471 lines cut to the installed server's, one other program's and every eighth of the rest). The scenarios: the installed server's tree as netstat saw it; a TIME_WAIT, which no process holds, counted
for the tree whose port it is on; a busy box where a look fails or hangs (ended with its tree, and said -- never a
zero); the Tcpip events since a bookmark; a tree past a ceiling, or half way to one; the card with nvidia-smi there,
missing or saying [N/A].
"""
import os
import shutil
import socket
import sys
import tempfile
import types
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from waiting import wait_until  # noqa: E402

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))
import run_tests  # noqa: E402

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
        self.assertEqual({"BOUND": 27, "ESTABLISHED": 31, "LISTENING": 14, "TIME_WAIT": 7}, found["system"]["tcp"])
        self.assertEqual(13, found["system"]["udp"])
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

    def test_a_program_is_named_without_its_folder_or_the_words_after_it(self):
        self.assertEqual("explorer", processes.program_name('explorer.exe /select,"D:\\Rowan Thackeray\\a.jpg"'))
        self.assertEqual("ffmpeg", processes.program_name([r"C:\Tools\ffmpeg.exe", "-i", "clip.mov"]))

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
        self.assertTrue(all(ceiling.layers and set(ceiling.layers) <= set(resources.LAYERS) and ceiling.value > 0
                            for ceiling in resources.CEILINGS))
        self.assertEqual({"system_tcp_ephemeral", "system_udp_ephemeral"},
                         {ceiling.limit for ceiling in resources.CEILINGS if not ceiling.acts})
        for layer in resources.LAYERS:
            self.assertEqual([], resources.over(self.SERVER, layer), "the server at rest is past nothing")

    def test_a_test_files_wall_time_is_the_runners_until_the_runner_reads_it_from_here(self):
        wall = [ceiling.value for ceiling in resources.CEILINGS
                if ceiling.limit == "seconds" and resources.TEST in ceiling.layers]
        self.assertEqual([run_tests.FILE_TIMEOUT], wall)

    def test_a_tree_past_a_ceiling_is_named_with_its_value_and_half_way_is_near(self):
        rogue = dict(self.SERVER, tcp={"BOUND": 2400}, handles=12000, private_mb=7000)
        self.assertEqual([{"limit": "tcp_held", "value": 2400, "ceiling": 2000, "acts": True},
                          {"limit": "private_mb", "value": 7000, "ceiling": 6144, "acts": True}],
                         resources.over(rogue, resources.TEST))
        self.assertEqual(["tcp_held"], [one["limit"] for one in resources.over(rogue, resources.PROD)],
                         "a server child's tree may hold 16 GB")
        self.assertEqual(["tcp_held", "handles", "private_mb"],
                         [one["limit"] for one in resources.over(rogue, resources.TEST, at=resources.NEAR)])

    def test_the_churn_of_time_waits_is_judged_over_two_samples_running(self):
        churning = dict(self.SERVER, time_wait=3200)
        self.assertNotIn("time_wait_churn", [one["limit"] for one in resources.over(churning, resources.PROD)])
        self.assertIn({"limit": "time_wait_churn", "value": 1600, "ceiling": 1500, "acts": True},
                      resources.over(churning, resources.PROD, earlier=churning))

    def test_the_machines_sockets_are_warned_of_never_stopped(self):
        busy = dict(self.SERVER, system=dict(self.SERVER["system"], tcp_ephemeral=9000))
        self.assertEqual([{"limit": "system_tcp_ephemeral", "value": 9000, "ceiling": 8000, "acts": False}],
                         resources.over(busy, resources.DEV))

    def test_a_look_that_failed_is_past_nothing(self):
        failed = dict(self.SERVER, tcp=None, time_wait=None, udp=None, system=None, handles=None, threads=None,
                      private_mb=None, said="netstat did not answer in 20 s and was ended.")
        self.assertEqual([], resources.over(failed, resources.PROD, earlier=failed, at=resources.NEAR))


class TheCardsUse(unittest.TestCase):
    def test_its_memory_and_the_processes_on_it_from_nvidia_smi(self):
        found = gpu.read_card(fixture("nvidia_smi_gpu.txt"), fixture("nvidia_smi_apps.txt"))
        self.assertEqual((3045, 10240, None), (found["used_mb"], found["total_mb"], found["said"]))
        self.assertEqual(28, len(found["on_card"]))
        self.assertEqual(sorted(found["on_card"]), found["on_card"])

    def test_a_figure_nvidia_smi_does_not_give_is_none_and_said(self):
        found = gpu.read_card("[N/A], 10240\n", "1964, [N/A]\n")
        self.assertEqual((None, None, None), (found["used_mb"], found["total_mb"], found["on_card"]))
        self.assertIn("[N/A]", found["said"])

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

    def test_the_card_of_this_machine_answers_with_figures_or_says_why_not(self):
        found = gpu.card_use()
        if found["said"] is None:
            self.assertGreater(found["total_mb"], 0)
        else:
            self.assertIsNone(found["total_mb"])


if __name__ == "__main__":
    unittest.main()
