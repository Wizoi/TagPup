"""A disk running low warns the admin (I109; docs/plans/storage-view.md, SV3).

A nightly snapshot of a 4 GB library fills the disk while nobody looks; the next morning the admin sees it in Needs
attention and on the rail's count, frees space, and it resolves by itself. The server's watch looks at the disks it is
handed (tagpup.runtime.watched_disks: the home's and, where it is another disk, Downloads') at each whole look, after
its `sample`, and writes a `disk` state for each below the floor (tagpup.core.resources.DISK_FLOOR); the one reader,
tagpup.services.resource_health, makes it a warning: one however many looks, resolved at the first look without it,
a dismissal holding until a new spell. A disk that could not be read is said in the look's sample and is neither low
nor fine. A test run's watcher is not told.

The disks are stood in for (shutil.disk_usage, as the watch asks it): no test fills a disk. The records are written by
the watch itself, in a home of its own, read through the routes the rail and Admin's overview ask.
"""
import collections
import datetime
import os
import sys
import types
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import web_client  # noqa: E402

from tagpup import config as tagpup_config  # noqa: E402
from tagpup import resource_records  # noqa: E402
from tagpup import runtime as runtimes  # noqa: E402
from tagpup.core import resources  # noqa: E402
from tagpup.files import recycle_bin  # noqa: E402
from tagpup.jobs import resource_watch  # noqa: E402
from tagpup.ml import gpu  # noqa: E402
from tagpup.runtime import Runtime  # noqa: E402
from tagpup.services import resource_health, storage  # noqa: E402

#: A GB as Status says every size (web/activity/format.js `bytes`), the warning and the Storage rows alike.
GB = 10 ** 9
Usage = collections.namedtuple("Usage", "total used free")
#: The owner's disk as it was measured (2026-12-30): 999 GB (Explorer's 930.5 GB of 2**30), its floor a tenth of it.
TOTAL = 999 * GB
FINE, LOW = 164 * GB, 15 * GB


class Clock:
    """The records' clock, a second a record: a dismissal covers only the records before it."""

    def __init__(self):
        self.at = datetime.datetime.now().astimezone().replace(microsecond=0) - datetime.timedelta(hours=3)
        clock = self

        class Moment:
            @staticmethod
            def now(tz=None):
                clock.at += datetime.timedelta(seconds=1)
                return clock.at
        self.module = types.SimpleNamespace(datetime=Moment, date=datetime.date)


class ADiskRunningLowWarnsTheAdmin(unittest.TestCase):
    def setUp(self):
        self.app, self.home = web_client.app_for(self)
        self.client = self.app.test_client()
        self.enterContext(mock.patch.object(resource_records, "datetime", Clock().module))
        self.free = {"home": FINE, "downloads": FINE}   # each disk's free bytes now; an exception: it cannot be read
        self.folders = {"home": os.path.join(self.home.root, "data"), "downloads": os.path.join(self.home.root, "D")}
        self.enterContext(mock.patch.object(resource_watch, "shutil", types.SimpleNamespace(disk_usage=self.usage)))
        self.enterContext(mock.patch.object(storage, "shutil", types.SimpleNamespace(disk_usage=self.usage)))
        storage.forget()
        self.addCleanup(storage.forget)
        self.watch = self.watch_of(resources.PROD, ["home"])

    def usage(self, folder):
        word = next((word for word, there in self.folders.items() if there == folder), "home")   # Storage's: the home's
        free = self.free[word]
        if isinstance(free, Exception):
            raise free
        return Usage(TOTAL, TOTAL - free, free)

    def watch_of(self, layer, words):
        watch = resource_watch.Watch(resource_records.Writer(layer, "8090"), ports=[], work=list,
                                     card_use=dict, card_holder=lambda: None, card_turns=gpu.listen,
                                     disks=lambda: [(word, self.folders[word]) for word in words])
        watch._state = resource_watch._State(0)
        return watch

    def look(self, watch=None):
        """One whole look's disks, as _sample takes them: looked at before its `sample`, which says what failed, and
        judged after it."""
        watch = watch or self.watch
        looked, said = watch._disks_looked()
        watch._write(resource_records.SAMPLE, said=said)
        watch._disks_judged(looked)

    def attention(self):
        """(the disk warnings among Needs attention's items, the rail's count), as the rail and Admin's overview ask."""
        said = self.client.get("/api/activity/attention").get_json()
        return [each for each in said["items"] if each["key"].startswith("resource:disk|")], said["count"]

    def told(self):
        answer = resource_health.warnings()
        self.assertIsNone(answer["failed"])
        return {each["subject"]: each for each in answer["warnings"] if each["kind"] == resource_records.DISK}

    def test_a_disk_filled_overnight_is_one_warning_through_sixty_looks_and_resolves_when_space_is_freed(self):
        for _ in range(3):
            self.look()
        self.assertEqual(([], 0), self.attention(), "164 GB free of 999 GB is above the floor")
        self.free["home"] = LOW   # the snapshot filled it
        for _ in range(60):   # an hour of the watch's looks, nobody looking
            self.look()
        items, count = self.attention()
        self.assertEqual((1, 1), (len(items), count), "one warning, never one a minute")
        warning = self.told()["home"]
        self.assertEqual((60, "state"), (warning["count"], warning["stays"]))
        self.assertIn("15.0 GB free of 999.0 GB", warning["sentence"])
        self.assertIn("99.9 GB", warning["sentence"], "its floor: a tenth of the disk")
        self.assertIn("Storage", warning["next_step"], "where to see what TagPup keeps on it")
        row = self.client.get("/api/activity/storage").get_json()["folders"][0]   # the row the step sends the owner to
        self.assertIn("%.1f GB free of %.1f GB" % (row["free"] / GB, row["total"] / GB), warning["sentence"],
                      "the warning says the disk in the unit its Storage row does (format.js: '15 GB free of 999 GB')")
        written = [record for record in resource_records.read()["records"] if record["kind"] == resource_records.DISK]
        self.assertEqual({("home", 15.0, 999.0)}, {(each["disk"], each["free_gb"], each["total_gb"]) for each in written})
        self.assertNotIn(self.home.root.lower(), str(written).lower().replace("\\\\", "\\"), "no path in a record")
        self.free["home"] = FINE   # the admin freed space
        self.look()
        self.assertEqual(([], 0), self.attention(), "resolved by itself at the first look above the floor")

    def test_a_dismissal_holds_through_the_spell_and_the_next_spell_shows_again(self):
        self.free["home"] = LOW
        self.look()
        key = self.attention()[0][0]["key"][len("resource:"):]
        self.assertEqual(1, self.client.post("/api/activity/resources/dismiss", json={"key": key}).get_json()["dismissed"])
        for _ in range(5):
            self.look()
        self.assertEqual(([], 0), self.attention(), "the dismissed spell goes on: still dismissed")
        self.free["home"] = FINE
        self.look()
        self.free["home"] = LOW   # filled again the next night
        self.look()
        items, count = self.attention()
        self.assertEqual((1, 1), (len(items), count), "a new spell")
        self.assertEqual(1, self.told()["home"]["count"])

    def test_two_disks_low_are_two_warnings_each_resolved_by_its_own_look(self):
        watch = self.watch_of(resources.PROD, ["home", "downloads"])
        self.free.update(home=LOW, downloads=LOW)
        self.look(watch)
        self.assertEqual({"home", "downloads"}, set(self.told()))
        self.assertIn("Downloads", self.told()["downloads"]["sentence"])
        self.assertEqual(2, self.attention()[1])
        self.free["downloads"] = FINE
        self.look(watch)
        self.assertEqual({"home"}, set(self.told()), "Downloads freed: its warning alone resolved")

    def test_a_disk_that_cannot_be_read_is_said_and_neither_warns_nor_resolves(self):
        self.free["home"] = PermissionError(5, "Access is denied")
        self.look()
        sample = resource_records.read()["records"][0]
        self.assertEqual(resource_records.SAMPLE, sample["kind"])
        self.assertIn("could not be read", sample["said"], "said in the look's sample")
        self.assertEqual(([], 0), self.attention(), "a disk not read is not low")
        self.free["home"] = LOW
        self.look()
        self.free["home"] = OSError(21, "The device is not ready")
        self.look()
        self.assertEqual(2, self.told()["home"]["count"], "a disk not read is not fine either: the state is kept")
        self.assertIn("could not read the disk", self.told()["home"]["sentence"])
        for _ in range(resource_watch.BLIND_LOOKS + 2):   # the card's bound is not a disk's: it is as full while unread
            self.look()
        self.assertEqual(1, self.attention()[1], "still not read, still told")
        self.watch._end("Stopped: the server's end.", self.watch._stop)
        self.assertEqual({}, self.told(), "the server stopped: its `end` resolves it, as every state")

    def test_a_test_runs_watcher_is_not_told(self):
        self.free["home"] = LOW
        self.look(self.watch_of(resources.TEST, ["home"]))
        self.assertEqual(([], 0), self.attention())


class OneLookADisk(unittest.TestCase):
    """The disks the server's start hands in (tagpup.runtime.watched_disks), through a whole look of the watch."""

    def setUp(self):
        self.app, self.home = web_client.app_for(self)
        self.client = self.app.test_client()
        self.enterContext(mock.patch.object(resource_records, "datetime", Clock().module))
        self.asked = []
        self.away = []   # folders whose disk cannot be read

        def usage(folder):
            self.asked.append(folder)
            if folder in self.away:
                raise OSError(21, "The device is not ready")
            return Usage(TOTAL, TOTAL - LOW, LOW)
        self.enterContext(mock.patch.object(resource_watch, "shutil", types.SimpleNamespace(disk_usage=usage)))
        self.data = tagpup_config.data_dir()

    def server_watch(self):
        watch = runtimes.resource_watch(Runtime(), resource_records.Writer(resources.PROD, "8090"), ports=[],
                                        work=list, disks=runtimes.watched_disks(self.data))
        watch._state = resource_watch._State(0)
        watch._local.watching = True
        return watch

    def warned(self):
        said = self.client.get("/api/activity/attention").get_json()
        return [each["key"][len("resource:"):] for each in said["items"] if each["key"].startswith("resource:disk|")]

    def test_the_home_and_downloads_on_one_disk_are_one_look_written_after_the_sample(self):
        watch = self.server_watch()
        watch._sample(resource_records.SAMPLE)
        self.assertEqual([self.data], self.asked, "the home's Downloads is on its disk: one look")
        kinds = [record["kind"] for record in reversed(resource_records.read()["records"])]
        self.assertEqual([resource_records.SAMPLE, resource_records.DISK],
                         [kind for kind in kinds if kind in (resource_records.SAMPLE, resource_records.DISK)])

    def test_downloads_on_another_disk_is_looked_at_too(self):
        os.makedirs(recycle_bin.downloads_folder(), exist_ok=True)
        volumes = {self.data: "c:\\", recycle_bin.mirror_root(): "d:\\"}
        with mock.patch.object(recycle_bin, "bin_volume", lambda folder: volumes[folder]):
            disks = runtimes.watched_disks(self.data)()
        self.assertEqual([("home", self.data), ("downloads", recycle_bin.downloads_folder())], disks)

    def test_a_downloads_folder_not_there_yet_is_looked_at_by_the_folder_above_it(self):
        above = os.path.join(self.home.root, "service")
        os.makedirs(above)
        missing = os.path.join(above, "Downloads")   # a service account's profile has none
        with mock.patch.dict(os.environ, {"TAGPUP_DOWNLOADS": missing}), \
                mock.patch.object(recycle_bin, "bin_volume", lambda folder: folder):
            disks = dict(runtimes.watched_disks(self.data)())
        self.assertEqual(above, disks["downloads"])

    def test_downloads_moved_to_a_drive_that_is_away_leaves_the_homes_disk_judged(self):
        away = os.path.join(self.home.root, "away")
        os.makedirs(away)
        self.away.append(away)

        def volume(folder):
            if folder != self.data:
                raise OSError("no volume for %s" % folder)
            return "c:\\"
        with mock.patch.dict(os.environ, {"TAGPUP_DOWNLOADS": away}), mock.patch.object(recycle_bin, "bin_volume", volume):
            watch = self.server_watch()
            watch._sample(resource_records.SAMPLE)
        self.assertEqual(["disk|prod|home"], self.warned())
        sample = [each for each in resource_records.read()["records"] if each["kind"] == resource_records.SAMPLE]
        self.assertIn("Downloads", sample[0]["said"])
        self.assertIn("could not be read", sample[0]["said"])

    def test_a_look_whose_later_judgment_fails_does_not_bring_a_dismissed_warning_back(self):
        watch = self.server_watch()
        watch._guarded(watch._sample, resource_records.SAMPLE)
        watch._guarded(watch._sample, resource_records.SAMPLE)
        key = self.warned()[0]
        self.client.post("/api/activity/resources/dismiss", json={"key": key})
        with mock.patch.object(watch, "_ports_judged", side_effect=OSError("the table could not be read")), \
                self.assertLogs(resource_watch.logger, "ERROR"):
            watch._guarded(watch._sample, resource_records.SAMPLE)
        watch._guarded(watch._sample, resource_records.SAMPLE)
        self.assertEqual([], self.warned(), "the same spell: still dismissed")


if __name__ == "__main__":
    unittest.main()
