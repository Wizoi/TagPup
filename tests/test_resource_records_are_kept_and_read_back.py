"""The machine's resource records, kept and read back (I54; docs/plans/resource-health.md, RH1).

Each writer has a file of its own, so the server, a test run and the sweep never wait on one another and a hand-over's
two servers (one port, two processes) write two files; a record is one whole line, and a line cut short by a kill is
passed over; a file that reaches its cap takes one `capped` record and then events only; a week is kept by the file's
date and nothing else in the folder is touched; the read is newest first and bounded. A test's home writes its own
folder, never the owner's (tagpup.config.own_home_environment).
"""
import json
import os
import sys
import threading
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import own_home  # noqa: E402

from tagpup import launcher, resource_records  # noqa: E402
from tagpup.core import processes, resources  # noqa: E402
from tagpup.resource_records import CAPPED, KILL, SAMPLE, START, Writer  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

#: A second server on the same port, as a hand-over runs it: another process writing its records while this one does.
OTHER_SERVER = """
import sys
sys.path.insert(0, %r)
from tagpup import resource_records
records = resource_records.Writer("prod", "8090")
for n in range(int(sys.argv[1])):
    records.write("sample", n=n, tcp={"LISTENING": 6}, said=None)
"""


def lines_of(path):
    with open(path, "rb") as handle:
        return handle.read().split(b"\n")


class TheRecordsOfOneMachine(unittest.TestCase):
    def setUp(self):
        self.home = own_home.for_test(self, prefix="resource_records_")
        self.folder = resource_records.folder()

    def test_a_tests_home_writes_its_own_folder_never_the_owners(self):
        self.assertEqual(os.path.join(self.home.root, "resources"), self.folder)
        self.assertNotEqual(os.path.normcase(os.path.join(launcher.default_installed(), "resources")),
                            os.path.normcase(self.folder))
        Writer(resources.TEST, "run").write(START, said="a test run began")
        self.assertEqual(["test-run-%d-%s.jsonl" % (os.getpid(), time.strftime("%Y%m%d"))], os.listdir(self.folder))

    def test_two_servers_of_one_port_at_a_hand_over_write_two_files_every_line_whole(self):
        child = processes.start([sys.executable, "-c", OTHER_SERVER % ROOT, "400"])
        mine = Writer(resources.PROD, "8090")
        for n in range(400):
            mine.write(SAMPLE, n=n, tcp={"LISTENING": 6}, said=None)
        self.assertEqual(0, child.wait(timeout=60))
        names = sorted(os.listdir(self.folder))
        self.assertEqual(2, len(names), names)
        # the other server's pid is its interpreter's: the venv's python.exe started it
        writers = {int(resource_records.NAME.match(name).group(3)) for name in names}
        self.assertIn(os.getpid(), writers)
        self.assertEqual({"prod-8090"}, {name.rsplit("-", 2)[0] for name in names})
        for name in names:
            records = [json.loads(line) for line in lines_of(os.path.join(self.folder, name)) if line]
            self.assertEqual(list(range(400)), [record["n"] for record in records], name)
        self.assertEqual(800, len(resource_records.read()["records"]))

    def test_two_writers_of_one_name_in_one_process_take_turns(self):
        writers = [Writer(resources.PROD, "8090") for _ in range(2)]
        threads = [threading.Thread(target=lambda w=w, k=k: [w.write(SAMPLE, writer=k, n=n) for n in range(300)])
                   for k, w in enumerate(writers)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        records = resource_records.read()["records"]
        self.assertEqual(600, len(records))
        for k in range(2):
            self.assertEqual(list(range(299, -1, -1)), [r["n"] for r in records if r["writer"] == k], "newest first")

    def test_a_line_cut_short_by_a_kill_is_passed_over(self):
        records = Writer(resources.PROD, "8090")
        records.write(START, said="the server began")
        records.write(SAMPLE, handles=814)
        with open(records.path(), "ab") as handle:
            handle.write(b'{"t":"2026-12-20T08:40:00-08:00","layer":"prod","kind":"sam')
        found = resource_records.read()
        self.assertEqual([SAMPLE, START], [record["kind"] for record in found["records"]])
        self.assertEqual({"t", "layer", "source", "kind", "handles"}, set(found["records"][0]))
        self.assertFalse(found["cut"])

    def test_a_full_file_takes_one_capped_record_then_events_and_kills_only(self):
        records = Writer(resources.TEST, "run")
        with mock.patch.object(resource_records, "FILE_CAP", 1000):
            written = [records.write(SAMPLE, n=n, tcp={"BOUND": 2400}) for n in range(30)]
            self.assertTrue(records.write(KILL, limit="tcp_held", value=2400, ceiling=2000, ended=[4242],
                                          asked_to_stop_first=False))
            self.assertFalse(records.write(SAMPLE, n=99))
        kinds = [record["kind"] for record in reversed(resource_records.read()["records"])]
        self.assertEqual(1, kinds.count(CAPPED))
        self.assertEqual([CAPPED, KILL], kinds[-2:])
        self.assertEqual(written.count(True), kinds.count(SAMPLE))
        self.assertLess(os.path.getsize(records.path()), 1500)

    def test_a_week_is_kept_by_the_files_date_and_nothing_else_is_touched(self):
        os.makedirs(self.folder)
        week_old = time.time() - 8 * 86400
        names = {"old": "prod-8090-4242-20261211.jsonl", "recent": "test-run-4243-20261215.jsonl",
                 "dismissed": "dismissed.json", "other": "notes.txt"}
        for key, name in names.items():
            path = os.path.join(self.folder, name)
            with open(path, "w", encoding="ascii") as handle:
                handle.write('{"t":"2026-12-11T08:00:00-08:00","layer":"prod","source":"8090","kind":"end"}\n')
            when = week_old if key != "recent" else time.time() - 5 * 86400
            os.utime(path, (when, when))
        Writer(resources.DEV, "sweep").write(START, said="the sweep began")
        left = set(os.listdir(self.folder))
        self.assertNotIn(names["old"], left)
        self.assertTrue({names["recent"], names["dismissed"], names["other"]} <= left)
        self.assertEqual(["sweep", "8090"], [record["source"] for record in resource_records.read()["records"]])
        self.assertEqual(["sweep"], [record["source"] for record in resource_records.read(days=1)["records"]])

    def test_the_read_is_newest_first_and_stops_at_its_bound(self):
        old, new = Writer(resources.TEST, "run"), Writer(resources.PROD, "8090")
        for n in range(50):
            old.write(SAMPLE, n=n)
        os.utime(old.path(), (time.time() - 60, time.time() - 60))
        for n in range(50):
            new.write(SAMPLE, n=n)
        found = resource_records.read(at_most=os.path.getsize(new.path()) + 300)
        self.assertTrue(found["cut"])
        self.assertEqual(["8090"] * 50, [record["source"] for record in found["records"][:50]])
        self.assertEqual(49, found["records"][0]["n"])
        older = found["records"][50:]
        self.assertTrue(0 < len(older) < 50)
        self.assertEqual(49, older[0]["n"], "the older file's newest records, from a whole line")

    def test_a_record_names_a_kind_of_the_list_and_keeps_its_own_fields(self):
        records = Writer(resources.PROD, "8090")
        with self.assertRaises(ValueError):
            records.write("leaky", said="no such kind")
        with self.assertRaises(ValueError):
            records.write(SAMPLE, layer="test")
        with self.assertRaises(ValueError):
            Writer("staging", "8090")
        with self.assertRaises(ValueError):
            Writer(resources.PROD, "port-8090")


if __name__ == "__main__":
    unittest.main()
