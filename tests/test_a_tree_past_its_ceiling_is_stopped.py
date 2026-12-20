"""A tree of TagPup's own past a ceiling is stopped, and says what tripped and why (I59; docs/plans/resource-health.md,
RH6, "What a ceiling stops, and only that" and "A write in flight").

The owner's scenario: a rogue test or job eats the machine's ports overnight while the phone loses its connection
over Tailscale. The owner, 2026-12-20: "When one of TagPup's own processes ... goes past an absolute limit, it is
stopped through tagpup.core.processes.kill_tree, with a record naming what tripped and why ... In production, it stops
the offending job or child, never the server itself or the owner's data mid-write ... only TagPup's own process trees
can be killed, never another program's. It still reports those."

Each layer calls resources.over() alone, with this PC's ceilings.json read at that check, and acts only on its own
trees. The ceilings here are lowered in that file, as the owner would tweak one, and the processes are real.
"""
import os
import re
import subprocess
import sys
import time
import unittest

WORKSPACE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(WORKSPACE_DIR, "tools"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from tagpup.core import processes  # noqa: E402
from tests.test_a_test_run_takes_its_turn_and_leaves_nothing import TOOLS, AFictionalCheckout  # noqa: E402
from tests.test_a_test_run_writes_down_what_it_used import RUN_QUICKLY, records_in  # noqa: E402

#: A test file that opens twenty listening sockets and holds them: a rogue eating the machine's ports.
EATS_PORTS = """
import socket
import time
import unittest


class EatsPorts(unittest.TestCase):
    def test_it(self):
        held = []
        for _ in range(20):
            one = socket.socket()
            one.bind(("127.0.0.1", 0))
            one.listen()
            held.append(one)
        time.sleep(60)
"""

#: A test file of a second's work: its lane goes on beside the rogue's.
QUIET = """
import time
import unittest


class Quiet(unittest.TestCase):
    def test_it(self):
        time.sleep(1)
"""


class ATestFileEatsTheMachinesPorts(unittest.TestCase):
    def test_it_is_ended_past_the_lowered_ceiling_and_fails_naming_the_limit_its_value_and_its_ceiling(self):
        """The owner lowered tcp_held to 5 for the test layer in this PC's ceilings.json. A file opening twenty sockets
        is ended at the next look with everything it started, long before its 60 s; it fails naming tcp_held, the
        value and the ceiling from the file; a `kill` record says the same; the quiet file in the other lane passes."""
        checkout = AFictionalCheckout(self, {"test_fictional_eats_ports.py": EATS_PORTS,
                                             "test_fictional_quiet.py": QUIET})
        checkout.ceilings({"tcp_held": {"test": 5}})
        began = time.monotonic()
        run = processes.start([sys.executable, "-c", RUN_QUICKLY, TOOLS, checkout.root, "--no-retry", "--jobs", "2",
                               "test_fictional_eats_ports", "test_fictional_quiet"], env=checkout.env,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                              errors="replace")
        self.addCleanup(processes.kill_tree, run.pid)
        output = run.communicate(timeout=180)[0]
        self.assertEqual(1, run.returncode, output)
        self.assertLess(time.monotonic() - began, 50, "ended at a look, not at its own end: " + output)
        self.assertIn("FAILED  test_fictional_eats_ports", output)
        self.assertNotIn("FAILED  test_fictional_quiet", output)
        said = re.search(r"\[run_tests\] past a ceiling of the test layer: tcp_held (\d+), past its ceiling of 5 "
                         r"\(this PC's ceilings.json\): ended it and every process it started", output)
        self.assertIsNotNone(said, output)
        self.assertGreaterEqual(int(said.group(1)), 5)

        kills = [r for r in records_in(checkout.resources) if r["kind"] == "kill"]
        self.assertEqual(1, len(kills), kills)
        kill = kills[0]
        self.assertEqual(("tests.test_fictional_eats_ports", "tcp_held", 5, "file", False),
                         (kill["tree"]["what"], kill["limit"], kill["ceiling"], kill["from"],
                          kill["asked_to_stop_first"]))
        self.assertGreaterEqual(kill["value"], 5)
        self.assertIn(kill["tree"]["pid"], kill["ended"])
        self.assertTrue(any(line.startswith("  stopped: tests.test_fictional_eats_ports: past a ceiling")
                            for line in output.splitlines()), output)


if __name__ == "__main__":
    unittest.main()
