"""Scenario I104: a script signed in as a viewer lists the library's ids and fetches every original (every clip asked
from its second byte, as a script that never asks byte 0 would, is counted the same); every answer is
sent (nothing is refused), the owner's phone hears of it once that day, and what was taken adds to the day's total
alone, never to what was looked at, which is the page's (tagpup.services.usage.served, read from
tagpup.web.bytes_served by tagpup.web.app's after_request). The admin and this PC are not counted; a public link is counted by its link. In a home of its own, through Flask's test client at the
remote door; the counter's day and the writer's flush are the test's. What the server sent each day, which recording
off and a library gone still add to, is tests/test_recording_what_family_look_at.py's (DV8).
"""
import datetime
import os
import sys
import unittest
from unittest import mock

from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import own_home  # noqa: E402
import photo_rows  # noqa: E402
from test_the_remote_door import REMOTE, SIGNED, RemoteDoor  # noqa: E402

from tagpup.core.library import Library  # noqa: E402
from tagpup.services import accounts, alerts, usage  # noqa: E402
from tagpup.store import db  # noqa: E402
from tagpup.store import usage as usage_store  # noqa: E402
from tagpup.web import bytes_served, security  # noqa: E402

#: How many originals the script takes: past the patched MOST_FULL by a few, so the crossing and what follows it run.
PHOTOS = 6
MOST = 3


class AScriptTakesEveryOriginal(RemoteDoor):
    def setUp(self):
        super().setUp()
        conn = db.connect(self.library.path)
        try:
            for n in range(PHOTOS - 1):
                path = os.path.join(self.home.root, "shore_%d.jpg" % n)
                Image.new("RGB", (600, 300)).save(path)
                photo_rows.add_read(conn, path, {})
            conn.commit()
        finally:
            conn.close()
        self.now = datetime.datetime(2026, 12, 30, 9, 0, tzinfo=datetime.timezone.utc)
        for patched in (mock.patch.object(usage, "_now", side_effect=lambda: self.now),
                        # The writer thread is not started: the test flushes on its own thread, with nothing racing it.
                        mock.patch.object(usage._Writer, "_start", return_value="not started"),
                        mock.patch.object(usage, "_taken", usage._Taken()),
                        mock.patch.object(usage, "MOST_FULL", MOST),
                        mock.patch.object(usage, "MOST_VIEWS", 100)):
            patched.start()
            self.addCleanup(patched.stop)
        self.told = []
        telling = mock.patch.object(alerts, "tell", side_effect=lambda kind, n=None: self.told.append((kind, n)) or True)
        telling.start()
        self.addCleanup(telling.stop)
        self.place = usage.file_of(self.library)

    def take_every_original(self, client, size=None):
        ids = client.post("/library/api/library/ids", base_url=REMOTE, headers=SIGNED, json={"kind": "all"})
        self.assertEqual(200, ids.status_code, ids.get_data(as_text=True))
        listed = ids.get_json()["ids"]
        self.assertEqual(PHOTOS, len(listed))
        for photo_id in listed:
            asked = {"id": photo_id} if size is None else {"id": photo_id, "size": size}
            photo = self.get(client, "/library/api/photo-file", query_string=asked)
            self.assertEqual(200, photo.status_code, "nothing is refused")
        return listed

    def test_the_owners_phone_hears_of_it_once_and_nothing_is_refused(self):
        client, _ = self.signed_in()
        self.take_every_original(client)
        self.take_every_original(client)
        self.assertEqual([(alerts.MANY_DOWNLOADS, MOST + 1)], self.told, "told once, as the count went past")
        said = usage.flush(self.place)
        self.assertEqual(0, said["seen"], "a script's takes are no look: seen and opened are the page's")
        rows = usage_store.read(self.place, lambda cursor: cursor.execute("SELECT * FROM seen_days").fetchall())
        self.assertEqual([], rows)
        days = usage_store.read(self.place, lambda cursor: cursor.execute(
            "SELECT day, full, views FROM sent_days").fetchall())
        self.assertEqual([("2026-12-30", 2 * PHOTOS, 0)], days, "every answer the script took, in the day's total")

    def test_a_new_day_tells_again(self):
        client, _ = self.signed_in()
        self.take_every_original(client)
        self.now += datetime.timedelta(days=1)
        self.take_every_original(client)
        self.assertEqual([(alerts.MANY_DOWNLOADS, MOST + 1)] * 2, self.told)

    def test_one_look_is_counted_once_whichever_comes_first(self):
        """The page's photo is fetched (its copy, then the zoom's file), a flush falls, and only then does the
        page's report of that one look land; and the other way round: one look either way."""
        client, _ = self.signed_in()
        shore = self.photo_id

        def fetched():
            self.get(client, "/library/api/photo-file", query_string={"id": shore, "size": 240})
            self.get(client, "/library/api/photo-file", query_string={"id": shore})
            usage.flush(self.place)

        def reported():
            report = client.post("/library/api/usage", base_url=REMOTE, headers=SIGNED,
                                 json={"seen": [shore], "opened": [[shore, 1000]]})
            self.assertEqual(204, report.status_code, report.get_data(as_text=True))
            usage.flush(self.place)

        for order in ((fetched, reported), (reported, fetched)):
            with self.subTest(first=order[0].__name__):
                usage.clear(self.place, None, self.accounts)
                for step in order:
                    step()
                rows = usage_store.read(self.place, lambda cursor: cursor.execute(
                    "SELECT seen, opened, ms FROM seen_days WHERE photo_id = ?", (shore,)).fetchall(), nothing=[])
                self.assertEqual([(1, 1, 1000)], rows)

    def test_recording_off_records_no_photo_and_still_tells(self):
        usage.set_recording(self.place, False, self.accounts)
        client, _ = self.signed_in()
        self.take_every_original(client)
        self.assertEqual([(alerts.MANY_DOWNLOADS, MOST + 1)], self.told)
        self.assertEqual(0, usage.flush(self.place)["seen"], "the day's total alone")

    def test_a_script_that_asks_every_clip_from_its_second_byte_is_told_and_its_bytes_added(self):
        conn = db.connect(self.library.path)
        try:
            clips = []
            for n in range(PHOTOS):
                path = os.path.join(self.home.root, "tide_%d.mp4" % n)
                with open(path, "wb") as handle:
                    handle.write(bytes(range(256)) * 40)
                clips.append(photo_rows.add_read(conn, path, {}))
            conn.commit()
        finally:
            conn.close()
        client, _ = self.signed_in()
        sent = 0
        for clip_id in clips:
            for asked in ("bytes=1-", "bytes=1-"):   # asked twice: still one clip
                part = self.get(client, "/library/api/video-file", query_string={"id": clip_id}, headers={"Range": asked})
                self.assertEqual(206, part.status_code, part.get_data()[:300])
                self.assertEqual("bytes 1-10239/10240", part.headers["Content-Range"])
                sent += len(part.get_data())
        self.assertEqual([(alerts.MANY_DOWNLOADS, MOST + 1)], self.told, "a part from byte 1 is the clip taken")
        usage.flush(self.place)
        days = usage_store.read(self.place, lambda cursor: cursor.execute("SELECT * FROM sent_days").fetchall())
        self.assertEqual([("2026-12-30", 0, 0, sent)], days, "the day's photos count a part from byte 0 alone")

    def test_the_same_id_in_two_libraries_is_two_photos(self):
        """Ids start again in each library file: a person granted two takes photo 1 and 2 of each, four photos."""
        meadow = Library(self.home.library("meadow.db"))
        conn = db.connect(meadow.path)
        try:
            ids = []
            for n in range(2):
                path = os.path.join(self.home.root, "meadow_%d.jpg" % n)
                Image.new("RGB", (40, 20)).save(path)
                ids.append(photo_rows.add_read(conn, path, {}))
            conn.commit()
        finally:
            conn.close()
        self.person("tern", {"library.db": accounts.VIEWER, "meadow.db": accounts.VIEWER})
        client, _ = self.signed_in("tern")
        for name in ("library", "meadow"):
            for photo_id in ids:
                photo = self.get(client, "/%s/api/photo-file" % name, query_string={"id": photo_id})
                self.assertEqual(200, photo.status_code, photo.get_data()[:300])
        self.assertEqual([(alerts.MANY_DOWNLOADS, MOST + 1)], self.told, "two photos of each library: four")

    def test_the_admin_and_this_pc_are_not_counted(self):
        admin, _ = self.signed_in("warden")
        self.take_every_original(admin)
        here = self.app(security.LOCAL_DOOR).test_client()
        for photo_id in here.get("/library/api/library/ids", query_string={"kind": "all"}).get_json()["ids"]:
            self.assertEqual(200, here.get("/library/api/photo-file", query_string={"id": photo_id}).status_code)
        self.assertEqual([], self.told)
        self.assertIsNone(usage.flush(self.place))

    def test_a_smaller_copy_is_a_view_not_a_download(self):
        client, _ = self.signed_in()
        with mock.patch.object(usage, "MOST_VIEWS", MOST):
            self.take_every_original(client, size=240)   # the 600 px shores made smaller; the 60 px lake is every pixel
        self.assertEqual([(alerts.MANY_VIEWS, MOST + 1)], self.told)

    def test_a_copy_that_keeps_every_pixel_is_a_download(self):
        """A page's size at or past every photo's long side is each photo whole, re-encoded: counted as the file itself,
        so a script cannot take every original as a view by asking the largest size the pages show."""
        client, _ = self.signed_in()
        self.take_every_original(client, size=3840)
        self.assertEqual([(alerts.MANY_DOWNLOADS, MOST + 1)], self.told)


class ALinkIsCountedByItsLink(unittest.TestCase):
    """A public link's pictures are counted by the link: its token's hash, nothing of the link looked up."""

    def setUp(self):
        self.home = own_home.for_test(self).data   # where the day's total goes: a link names no library
        for patched in (mock.patch.object(usage, "_taken", usage._Taken()), mock.patch.object(usage, "MOST_FULL", 1)):
            patched.start()
            self.addCleanup(patched.stop)

    def test_two_links_count_apart_and_the_grid_is_a_view(self):
        first = bytes_served.taken("/s/<token>/i/<int:n>", {}, {"token": "aaaa", "n": 1}, None, None)
        self.assertEqual(((usage.LINK, bytes_served.link_tokens.hash_of("aaaa")), usage.FULL, ("item", 1)), first)
        self.assertEqual(usage.VIEW, bytes_served.taken("/s/<token>/t/<int:n>", {}, {"token": "aaaa", "n": 1}, None, None)[1])
        with mock.patch.object(alerts, "tell", return_value=True) as tell:
            usage.served(*first, home=self.home)
            usage.served(*bytes_served.taken("/s/<token>/i/<int:n>", {}, {"token": "bbbb", "n": 2}, None, None), home=self.home)
            self.assertEqual(0, tell.call_count, "one each: two links count apart")
            usage.served(*bytes_served.taken("/s/<token>/i/<int:n>", {}, {"token": "aaaa", "n": 2}, None, None), home=self.home)
            tell.assert_called_once_with(alerts.MANY_DOWNLOADS, 2)


class AnAlertNotQueuedIsAskedAgain(unittest.TestCase):
    """Six links past the mark in one hour spend the kind's budget (alerts.PER_HOUR): the one not queued is asked again
    at its next picture, never lost for the day."""

    def setUp(self):
        self.home = own_home.for_test(self).data   # where the day's total goes: a link names no library
        for patched in (mock.patch.object(usage, "_taken", usage._Taken()), mock.patch.object(usage, "MOST_FULL", 1),
                        mock.patch.object(usage._Writer, "_start", return_value="not started")):
            patched.start()
            self.addCleanup(patched.stop)

    def test_the_next_thing_taken_asks_again_until_it_is_queued(self):
        link = (usage.LINK, "a link's hash")
        with mock.patch.object(alerts, "tell", side_effect=[False, True]) as tell:
            usage.served(link, usage.FULL, ("item", 1), home=self.home)
            self.assertEqual([], usage.served(link, usage.FULL, ("item", 2), home=self.home), "not queued: not told")
            self.assertEqual([(alerts.MANY_DOWNLOADS, 3)], usage.served(link, usage.FULL, ("item", 3), home=self.home))
            usage.served(link, usage.FULL, ("item", 4), home=self.home)
        self.assertEqual(2, tell.call_count, "asked again once, then told: nothing more that day")


if __name__ == "__main__":
    unittest.main()
