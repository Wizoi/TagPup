"""Each of TagPup's programs commits only the math threads it uses (scenario I56; tagpup.core.math_threads).

2026-12-20: the owner saw in Task Manager each running MCP server (`python -m tagpup.mcp`, Claude Code's) commit 2,489 MB
private, 102 MB of it resident, and the server 3,294 MB: numpy's and faiss's OpenBLAS each reserving a buffer for every
one of the machine's 16 threads as they load, used or not. The scenarios: Claude Code starts the MCP as it does and asks
it a question; the server, the CLI and the MCP are started as the owner's installed copy starts them, by a process given
no thread settings; the owner set a number of their own; the server starts the index's CLI. The order is asked of each
program's OpenBLAS pools as they are loaded (threadpoolctl), never read from its source: a numpy import moved above the
setter fails here.

Broken in a scratch copy (`git archive` of the trunk before tagpup.core.math_threads) and this file fails: the MCP
committed 2,489 MB against the bound of 200, and every pool of each program ran on 16 threads.
"""
import json
import os
import queue
import subprocess
import sys
import threading
import unittest
import uuid

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import own_home  # noqa: E402
from shipped_sources import ROOT  # noqa: E402

from mcp import types  # noqa: E402

from tagpup.core import math_threads, processes  # noqa: E402

#: The most a running MCP server may commit, in MiB: about 100 on one thread (2026-12-20), 2,489 on sixteen.
MCP_BOUND_MB = 200

#: The variables a test run sets for itself (tests/__init__.py): a program the owner starts has neither.
THREAD_VARIABLES = ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS")

#: A fresh interpreter imports the entry point named as starting it does, then numpy and faiss (the server and the MCP
#: load them in their imports, the CLI at its first index), and prints the thread count of each OpenBLAS loaded.
POOLS = """
import importlib, json, sys
importlib.import_module(sys.argv[1])
import numpy, faiss, threadpoolctl
print(json.dumps([pool["num_threads"] for pool in threadpoolctl.threadpool_info() if pool["internal_api"] == "openblas"]))
"""

#: As POOLS, in a process the server's imports started: what a child of the server (the index's CLI) is given.
CHILD_POOLS = """
import json, subprocess, sys
import tagpup_web
from tagpup.core import processes
done = processes.run([sys.executable, "-c", "import numpy, faiss, threadpoolctl, json; print(json.dumps([p['num_threads'] "
                      "for p in threadpoolctl.threadpool_info() if p['internal_api'] == 'openblas']))"],
                     capture_output=True, text=True, timeout=120)
print(done.stdout.strip() or done.stderr)
"""


def given_nothing(**extra):
    """The environment of a program the owner starts: this test's home, and no thread setting."""
    env = {k: v for k, v in os.environ.items() if k not in THREAD_VARIABLES}
    env.update(extra)
    return env


def expected(threads):
    """What OpenBLAS runs on when told `threads`: never more than the machine has."""
    return min(threads, os.cpu_count() or threads)


class EachProgramAsTheOwnersInstalledCopyStartsIt(unittest.TestCase):
    def setUp(self):
        own_home.for_test(self)

    def pools(self, module, **extra):
        done = processes.run([sys.executable, "-c", POOLS, module], cwd=ROOT, env=given_nothing(**extra),
                             stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=180)
        self.assertEqual(0, done.returncode, done.stderr[-2000:])
        found = json.loads(done.stdout.strip().splitlines()[-1])
        self.assertEqual(2, len(found), "numpy's OpenBLAS and faiss's: %s" % found)
        return found

    def test_the_server_and_the_cli_work_on_a_few_threads(self):
        """TagPup.cmd and TagPup CLI.cmd run tagpup_web.py and tagpup_cli.py (scripts/install_app.py)."""
        for module in ("tagpup_web", "tagpup_cli"):
            with self.subTest(module):
                self.assertEqual([expected(math_threads.WORKING)] * 2, self.pools(module))

    def test_the_mcp_looks_on_one_thread(self):
        """`python -m tagpup.mcp` runs tagpup/mcp/__main__.py."""
        self.assertEqual([1, 1], self.pools("tagpup.mcp.__main__"))

    def test_a_number_the_owner_set_is_kept(self):
        self.assertEqual([expected(2)] * 2, self.pools("tagpup.mcp.__main__", OPENBLAS_NUM_THREADS="2"))

    def test_the_index_the_server_starts_is_given_the_servers_number(self):
        """The index queue starts tagpup_cli.py through tagpup.core.processes with the server's environment
        (tagpup.services.indexing): a child given nothing else of its own runs on the server's number."""
        done = processes.run([sys.executable, "-c", CHILD_POOLS], cwd=ROOT, env=given_nothing(),
                             stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=240)
        self.assertEqual(0, done.returncode, done.stderr[-2000:])
        self.assertEqual([expected(math_threads.WORKING)] * 2, json.loads(done.stdout.strip().splitlines()[-1]))


@unittest.skipUnless(os.name == "nt", "a process's commit is asked of Windows (tagpup.core.processes.counts)")
class ClaudeCodeStartsTheMcpAndAsksIt(unittest.TestCase):
    def test_it_commits_under_200_mb_while_it_answers(self):
        """As .mcp.json starts it (tools/mcp_launcher.cjs): `python -m tagpup.mcp`, given no thread settings, asked over
        stdio. The venv's python.exe starts the real interpreter as its child with the same command line, so each
        process carrying this test's mark is measured: every one under the bound."""
        home = own_home.for_test(self)
        mark = "tagpup_test=%s" % uuid.uuid4().hex
        child = processes.start([sys.executable, "-X", mark, "-m", "tagpup.mcp"], cwd=ROOT,
                                env=given_nothing(TAGPUP_HOME=home.root, TAGPUP_NO_JOBS="1"),
                                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        self.addCleanup(lambda: child.poll() is None and processes.kill_tree(child.pid))
        lines = queue.Queue()
        threading.Thread(target=lambda: [lines.put(line) for line in child.stdout], daemon=True).start()

        def ask(message):
            child.stdin.write((json.dumps(message) + "\n").encode("utf-8"))
            child.stdin.flush()
            return json.loads(lines.get(timeout=120)) if "id" in message else None

        ask({"jsonrpc": "2.0", "id": 1, "method": "initialize",
             "params": {"protocolVersion": types.LATEST_PROTOCOL_VERSION, "capabilities": {},
                        "clientInfo": {"name": "test", "version": "0"}}})
        ask({"jsonrpc": "2.0", "method": "notifications/initialized"})
        answer = ask({"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "libraries", "arguments": {}}})
        self.assertEqual({"libraries": []}, answer["result"]["structuredContent"])

        marked = [pid for pid, line in (processes.command_lines(python_only=True) or {}).items() if mark in line]
        self.assertTrue(marked, "the MCP's processes are listed by their command line")
        held = {pid: (processes.counts(pid) or {}).get("private_mb") for pid in marked}
        self.assertNotIn(None, held.values(), "each process's commit is read: %s" % held)
        self.assertLess(max(held.values()), MCP_BOUND_MB, "MiB committed by each MCP process: %s" % held)
        child.stdin.close()
        self.assertEqual(0, child.wait(timeout=60))
        child.stdout.close()


if __name__ == "__main__":
    unittest.main()
