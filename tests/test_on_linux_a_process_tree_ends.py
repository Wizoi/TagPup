"""I94: a Convert is running on a Linux server when the owner updates TagPup. The hand-over ends the old server with its
group -- its indexer and the indexer's ffmpeg, one of them deaf to SIGTERM -- within the deadline; an ffmpeg stopped
(Cancel, a stall) is ended with what it started and never with its group, which is the server's; a server killed
outright takes its conversion's ffmpeg with it; and a process list that cannot be read is never "nothing runs".

Linux only (tagpup.core.processes' POSIX arms): on Windows every test here skips, and GitHub's ubuntu job runs it.
Each "server", "indexer" and "ffmpeg" is a Python that sleeps, started through tagpup.core.processes as the real ones
are; this test process stands for the server where the one under test must survive.
"""
import os
import signal
import subprocess
import sys
import time
import unittest
from unittest import mock

WORKSPACE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, WORKSPACE_DIR)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from tagpup.core import processes  # noqa: E402
from waiting import wait_until  # noqa: E402

ON_LINUX = sys.platform.startswith("linux")

#: A program that starts `children` of its own through tagpup.core.processes (each a sleeper, the first deaf to
#: SIGTERM when asked), prints their ids on one line once the deaf one has said it is deaf (a child's start returns
#: at its exec, before its interpreter has ignored anything), and sleeps. argv: root, how many, deaf, end_with_this.
PARENT = "\n".join([
    "import os, signal, subprocess, sys, time",
    "sys.path.insert(0, sys.argv[1])",
    "from tagpup.core import processes",
    "deaf = 'import signal, time; signal.signal(signal.SIGTERM, signal.SIG_IGN); print(1, flush=True); time.sleep(120)'",
    "plain = 'import time; time.sleep(120)'",
    "deafened = sys.argv[3] == '1'",
    "kids = [processes.start([sys.executable, '-c', deaf if i == 0 and deafened else plain],",
    "                        stdout=subprocess.PIPE if i == 0 and deafened else None,",
    "                        end_with_this=sys.argv[4] == '1') for i in range(int(sys.argv[2]))]",
    "if deafened and not kids[0].stdout.readline():",
    "    sys.exit('the deaf child ended before it said it was deaf')",
    "print(' '.join(str(k.pid) for k in kids), flush=True)",
    "time.sleep(120)",
])


def gone(pid):
    """Has process `pid` ended (no entry in /proc, or a zombie its parent has not yet waited for)?"""
    try:
        with open("/proc/%d/stat" % pid, encoding="ascii", errors="replace") as handle:
            return handle.read().rpartition(")")[2].split()[0] == "Z"
    except FileNotFoundError:
        return True


def killed(pids):
    """Each of `pids` still running sent SIGKILL: what a test left is ended."""
    for pid in pids:
        try:
            if not gone(pid):
                os.kill(pid, signal.SIGKILL)
        except ProcessLookupError:
            pass


@unittest.skipUnless(ON_LINUX, "the process groups, /proc and PR_SET_PDEATHSIG of Linux")
class AConvertWhileTheOwnerUpdates(unittest.TestCase):

    def parent(self, children, deaf=False, end_with_this=False, **kwargs):
        """A parent program started through processes.start with `kwargs`, and the ids of the children it started."""
        parent = processes.start([sys.executable, "-c", PARENT, WORKSPACE_DIR, str(children), "1" if deaf else "0",
                                  "1" if end_with_this else "0"], stdout=subprocess.PIPE, **kwargs)
        self.addCleanup(self.end, parent)
        said = parent.stdout.readline().split()
        kids = [int(one) for one in said]
        self.assertEqual(children, len(kids), "the parent started its children: %r" % said)
        self.addCleanup(killed, kids)
        return parent, kids

    def end(self, child):
        if child.poll() is None:
            child.kill()
        child.wait(timeout=30)
        child.stdout.close()

    def test_the_hand_over_ends_the_old_servers_group_its_indexer_and_ffmpeg_within_the_deadline(self):
        # The host starts the server in a group of its own; the server's indexer and its ffmpeg are in that group, the
        # indexer deaf to SIGTERM (stuck).
        server, (indexer, ffmpeg) = self.parent(2, deaf=True, own_group=True)
        self.assertEqual(server.pid, os.getsid(server.pid), "own_group is a session of its own")
        self.assertEqual({server.pid}, {os.getpgid(indexer), os.getpgid(ffmpeg)})
        self.assertNotEqual(os.getpgrp(), server.pid, "the host is not in the server's group")

        began = time.monotonic()
        processes.kill_tree(server.pid)
        took = time.monotonic() - began
        server.wait(timeout=30)
        wait_until(lambda: gone(indexer) and gone(ffmpeg), 30, 0.05, "the server's indexer and ffmpeg to end")
        self.assertGreaterEqual(took, processes.TERM_WAIT - 1, "the deaf indexer was given its TERM_WAIT")
        self.assertLess(took, processes.TERM_WAIT + 10, "and then SIGKILL, within the deadline")

    def test_an_ffmpeg_stopped_ends_with_its_tree_alone_never_the_servers_group(self):
        # This process is the server: its ffmpeg (with a child of its own) and its indexer are in this process's group.
        ffmpeg, (under,) = self.parent(1)
        indexer, (its_child,) = self.parent(1)
        self.assertEqual(os.getpgrp(), os.getpgid(ffmpeg.pid), "ffmpeg leads no group: its group is the server's")

        processes.kill_tree(ffmpeg.pid)
        ffmpeg.wait(timeout=30)
        wait_until(lambda: gone(under), 30, 0.05, "the process ffmpeg started to end")
        self.assertIsNone(indexer.poll(), "the server's other child runs on")
        self.assertFalse(gone(its_child), "and its child")

    def test_an_ffmpeg_stopped_is_never_let_finish_its_output(self):
        # ffmpeg handles SIGTERM by finishing its output (the trailer, a second pass with +faststart) into a temp that is
        # removed after: a stopped one is ended at once, as taskkill /F ends it on Windows. This one says so if asked.
        finisher = "\n".join([
            "import signal, time",
            "signal.signal(signal.SIGTERM, lambda *_: print('finishing its output', flush=True))",
            "print('converting', flush=True)",
            "time.sleep(120)",
        ])
        ffmpeg = processes.start([sys.executable, "-c", finisher], stdout=subprocess.PIPE)
        self.addCleanup(self.end, ffmpeg)
        self.assertEqual(b"converting", ffmpeg.stdout.readline().strip())
        processes.kill_tree(ffmpeg.pid)
        self.assertEqual(-signal.SIGKILL, ffmpeg.wait(timeout=30))
        self.assertEqual(b"", ffmpeg.stdout.read(), "it was never told to finish")

    def test_a_server_killed_outright_takes_its_conversions_ffmpeg_with_it(self):
        server, (ffmpeg,) = self.parent(1, end_with_this=True)
        os.kill(server.pid, signal.SIGKILL)
        server.wait(timeout=30)
        wait_until(lambda: gone(ffmpeg), 30, 0.05, "the killed server's ffmpeg to end with it")

    def test_a_test_run_and_the_oracles_exiftool_ask_to_end_with_this_process_and_are_never_refused(self):
        # tools/run_tests.py asks it of its own id as its run begins, tests/oracle.py of an ExifTool pyexiftool started
        # (which asked PR_SET_PDEATHSIG itself): off Windows neither has a child a later call could hold.
        processes.end_with_this_process(os.getpid())
        exiftool = processes.start([sys.executable, "-c", "import time; time.sleep(120)"])  # not asked at its start, as pyexiftool starts one
        self.addCleanup(lambda: (exiftool.kill(), exiftool.wait(timeout=30)))
        processes.end_with_this_process(exiftool.pid)

    def test_a_process_list_that_cannot_be_read_is_never_nothing_runs(self):
        ffmpeg, (under,) = self.parent(1)
        real = os.listdir

        def unreadable(path="."):
            if str(path) == "/proc":
                raise PermissionError(13, "Permission denied", path)
            return real(path)
        with mock.patch.object(processes.os, "listdir", side_effect=unreadable):
            with self.assertRaises(OSError) as said:
                processes.kill_tree(ffmpeg.pid)
        self.assertIn("could not be read", str(said.exception))
        ffmpeg.wait(timeout=30)
        self.assertFalse(gone(under), "what it started is unknown, and so left, and said")


if __name__ == "__main__":
    unittest.main()
