"""Scenario I104: a script signed in as a viewer lists the library's ids and fetches every original (every clip asked
from its second byte, as a script that never asks byte 0 would, is counted the same); every answer is
sent (nothing is refused), the owner's phone hears of it once that day, and what was taken adds to the day's total
alone, never to what was looked at, which is the page's (tagpup.services.usage.served, read from
tagpup.web.bytes_served by tagpup.web.app's after_request). The admin and this PC are not counted; a public link is counted by its link. In a home of its own, through Flask's test client at the
remote door; the counter's day and the writer's flush are the test's. What the server sent each day, which recording
off and a library gone still add to, is tests/test_recording_what_family_look_at.py's (DV8).
"""
import datetime
import io
import os
import sys
import unittest
from unittest import mock

from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import photo_rows  # noqa: E402
from test_a_person_keeps_collections import Collections  # noqa: E402
from test_a_stranger_opens_a_public_link import STRANGER  # noqa: E402
from test_the_remote_door import REMOTE, SIGNED, RemoteDoor  # noqa: E402

from tagpup import config  # noqa: E402
from tagpup.core.library import Library  # noqa: E402
from tagpup.services import accounts, alerts, link_tokens, security_settings, share_links, usage  # noqa: E402
from tagpup.services import settings as library_settings  # noqa: E402
from tagpup.store import db  # noqa: E402
from tagpup.store import usage as usage_store  # noqa: E402
from tagpup.web import security  # noqa: E402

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
                        mock.patch.object(security_settings, "MOST_FULL", MOST),
                        mock.patch.object(security_settings, "MOST_VIEWS", 100)):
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

    def events(self):
        """(person id, detail) of each day's mark passed, as the admin reads them on Admin, Sign-in and addresses."""
        desk, _ = self.signed_in("warden")
        said = desk.get("/library/api/accounts/events", base_url=REMOTE, query_string={"kind": accounts.MARK_PASSED})
        self.assertEqual(200, said.status_code, said.get_data(as_text=True))
        return [(event["person_id"], event["detail"]) for event in said.get_json()["events"]]

    def test_the_admin_reads_whose_account_passed_the_mark(self):
        """The phone says "Somebody": the admin asks who, and the events name the viewer's account, once."""
        client, _ = self.signed_in()
        self.take_every_original(client)
        self.take_every_original(client)
        self.assertEqual([(self.viewer, "%s, %d" % (alerts.MANY_DOWNLOADS, MOST + 1))], self.events())

    def test_two_answers_crossing_the_mark_at_once_are_one_alert_and_one_event(self):
        """The script asks two originals at once: the second is answered while the first's alert is being asked, and
        is neither told nor named again."""
        client, _ = self.signed_in()
        listed = client.post("/library/api/library/ids", base_url=REMOTE, headers=SIGNED,
                             json={"kind": "all"}).get_json()["ids"]
        for photo_id in listed[:MOST]:
            self.assertEqual(200, self.get(client, "/library/api/photo-file", query_string={"id": photo_id}).status_code)
        asked = []

        def meanwhile(kind, n=None):
            asked.append((kind, n))
            if len(asked) == 1:
                second = self.get(client, "/library/api/photo-file", query_string={"id": listed[MOST + 1]})
                self.assertEqual(200, second.status_code)
            return True
        with mock.patch.object(alerts, "tell", side_effect=meanwhile):
            self.assertEqual(200, self.get(client, "/library/api/photo-file", query_string={"id": listed[MOST]}).status_code)
        self.assertEqual([(alerts.MANY_DOWNLOADS, MOST + 1)], asked)
        self.assertEqual([(self.viewer, "%s, %d" % (alerts.MANY_DOWNLOADS, MOST + 1))], self.events())

    def test_a_second_louder_mark_is_told_once_and_named(self):
        """The script goes on past the second mark: the phone is told again, louder, once; each alert is an event."""
        client, _ = self.signed_in()
        with mock.patch.object(usage, "MOST_LOUD", MOST + 1):
            self.take_every_original(client)
            self.take_every_original(client)
        self.assertEqual([(alerts.MANY_DOWNLOADS, MOST + 1), (alerts.MANY_DOWNLOADS_AGAIN, MOST + 2)], self.told)
        self.assertEqual([(self.viewer, "%s, %d" % (alerts.MANY_DOWNLOADS_AGAIN, MOST + 2)),
                          (self.viewer, "%s, %d" % (alerts.MANY_DOWNLOADS, MOST + 1))], self.events())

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

    def test_the_admins_session_capped_at_the_public_door_is_counted(self):
        """The admin at the public door is a contributor there and is counted as one (owner, 2026-12-31): a phone signed
        in there and taken is heard of; at the private door the admin is not counted."""
        capped = self.capped_admin()
        self.told.clear()   # the passkey the admin added to sign in there, told as it was added
        self.take_every_original(capped)
        self.assertEqual([(alerts.MANY_DOWNLOADS, MOST + 1)], self.told)

    def test_a_smaller_copy_is_a_view_not_a_download(self):
        client, _ = self.signed_in()
        with mock.patch.object(security_settings, "MOST_VIEWS", MOST):
            self.take_every_original(client, size=240)   # the 600 px shores made smaller; the 60 px lake is every pixel
        self.assertEqual([(alerts.MANY_VIEWS, MOST + 1)], self.told)

    def test_a_thumbnail_is_a_download_only_when_it_is_the_photo_full_size(self):
        """A page's thumbnail is at most 300 px (thumbs.SIZE): of a 600 px shore a view; of the 60 px lake, every pixel
        of it, a download (16 of the seven libraries' photos are 375 px or less, counted 2026-12-31). The rule every
        copy is counted by, photos.full_size."""
        client, _ = self.signed_in()
        listed = client.post("/library/api/library/ids", base_url=REMOTE, headers=SIGNED,
                             json={"kind": "all"}).get_json()["ids"]
        with mock.patch.object(security_settings, "MOST_FULL", 0), mock.patch.object(security_settings, "MOST_VIEWS", PHOTOS):
            for photo_id in listed:
                thumb = self.get(client, "/library/api/photo-thumb", query_string={"id": photo_id})
                self.assertEqual((200, "ok"), (thumb.status_code, thumb.headers.get("X-TagPup-Thumb")), thumb.data[:300])
        self.assertEqual([(alerts.MANY_DOWNLOADS, 1)], self.told, "the lake's alone; six thumbnails, no more views than the mark")

    def test_a_copy_that_keeps_every_pixel_is_a_download(self):
        """A page's size at or past every photo's long side is each photo whole, re-encoded: counted as the file itself,
        so a script cannot take every original as a view by asking the largest size the pages show."""
        client, _ = self.signed_in()
        self.take_every_original(client, size=3840)
        self.assertEqual([(alerts.MANY_DOWNLOADS, MOST + 1)], self.told)

    def test_a_full_size_copy_is_a_download_and_a_screens_slide_a_view(self):
        """A copy of 2,560 px or more on its long side, or of 80% of the photo's, is the photo full-size (owner,
        2026-12-31): a relative's slideshow on a 4K TV (web/common/slideshow.js deviceSize of a 1920 x 1080 window at two
        device pixels a pixel: 3,200) and a script asking size=3840 each take a 4032 px photo; a 1280 screen's slide is
        a view. What each answer was is the day's total, one answer at a time."""
        conn = db.connect(self.library.path)
        try:
            path = os.path.join(self.home.root, "harbour.jpg")
            Image.new("RGB", (4032, 3024)).save(path)
            harbour = photo_rows.add_read(conn, path, {})
            conn.commit()
        finally:
            conn.close()
        client, _ = self.signed_in()

        def totals():
            usage.flush(self.place)
            return usage_store.read(self.place, lambda cursor: cursor.execute(
                "SELECT full, views FROM sent_days").fetchone(), nothing=None) or (0, 0)

        for size, counted in ((1280, (0, 1)), (3200, (1, 0)), (3840, (1, 0))):
            with self.subTest(size=size):
                before = totals()
                photo = self.get(client, "/library/api/photo-file", query_string={"id": harbour, "size": size})
                self.assertEqual(200, photo.status_code)
                with Image.open(io.BytesIO(photo.get_data())) as copy:
                    self.assertEqual(min(size, 4032), max(copy.size), "a copy of the size asked")
                after = totals()
                self.assertEqual(counted, (after[0] - before[0], after[1] - before[1]), "(downloads, views)")


class AnAlbumsZipAndALinkAreCounted(Collections):
    """An album's ZIP is each of its photos taken whole, when the answer begins, a viewer's at the remote door; a public
    link's pictures and its ZIP are its link's, asked through the public door with nobody signed in. Their bytes are the
    day's total alone (a ZIP adds its bytes: tests/test_recording_what_family_look_at.py)."""

    def add_photo(self, name, metadata):
        """A photo as the indexer records one, its DocumentID in its row (as a public link's tests seed them)."""
        return super().add_photo(name, dict(metadata, **{"XMP-xmpMM:DocumentID": "xmp.did:" + name}))

    def setUp(self):
        super().setUp()
        self.assertIsNone(library_settings.change(self.library, {library_settings.HIDDEN_TAG: "Private"}).refused)
        for patched in (mock.patch.object(usage, "_taken", usage._Taken()), mock.patch.object(security_settings, "MOST_FULL", 2),
                        mock.patch.object(usage._Writer, "_start", return_value="not started")):
            patched.start()
            self.addCleanup(patched.stop)
        self.told = []
        telling = mock.patch.object(alerts, "tell", side_effect=lambda kind, n=None: self.told.append((kind, n)) or True)
        telling.start()
        self.addCleanup(telling.stop)
        self.shore_days = self.made(self.warden, "Shore days")
        self.assertEqual(1, self.post(self.warden, "/add", {"id": self.shore_days, "folder": self.shore})[1]["added"])
        reply = self.warden.post("/library/api/albums/publish", base_url=REMOTE, headers=SIGNED,
                                 json={"id": self.shore_days, "visibility": "unlisted"})
        self.assertEqual((200, True), (reply.status_code, reply.get_json().get("published")), reply.get_json())
        self.told.clear()   # the link made public, told as it was published: the takes' are what follows
        self.place = usage.file_of(self.library)

    def link_path(self, album=None):
        reply = self.warden.get("/library/api/albums/one", base_url=REMOTE,
                                query_string={"id": str(album or self.shore_days)})
        return reply.get_json()["link"]["path"]

    def published(self, name, photo_ids):
        """A new album of `photo_ids`, made public as setUp's is: its link's path."""
        album = self.made(self.warden, name)
        self.assertEqual(len(photo_ids), self.post(self.warden, "/add", {"id": album, "photos": photo_ids})[1]["added"])
        reply = self.warden.post("/library/api/albums/publish", base_url=REMOTE, headers=SIGNED,
                                 json={"id": album, "visibility": "unlisted"})
        self.assertEqual((200, True), (reply.status_code, reply.get_json().get("published")), reply.get_json())
        self.told.clear()
        return self.link_path(album)

    def sized_photo(self, name, width, height):
        """A photo `width` x `height` pixels in its own folder, recorded as the indexer records one."""
        path = os.path.join(self.home.root, "Sized", name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        Image.new("RGB", (width, height)).save(path, quality=40)
        conn = db.connect(self.library.path)
        try:
            photo_id = photo_rows.add_read(conn, path, {"XMP-xmpMM:DocumentID": "xmp.did:" + name})
            conn.commit()
        finally:
            conn.close()
        return photo_id

    def zip_of_the_album(self, buffered=True):
        reply = self.wren.get("/library/api/albums/download", base_url=REMOTE, query_string={"id": str(self.shore_days)},
                              buffered=buffered)
        self.assertEqual((200, "application/zip"), (reply.status_code, reply.mimetype))
        return reply

    def test_a_viewer_downloading_an_albums_zip_has_taken_each_photo_whole(self):
        zipped = self.zip_of_the_album()
        self.assertEqual([(alerts.MANY_DOWNLOADS, 3)], self.told, "its three photos the viewer is shown, past two")
        usage.flush(self.place)
        days = usage_store.read(self.place, lambda cursor: cursor.execute(
            "SELECT full, views, bytes FROM sent_days").fetchall())
        self.assertEqual([(0, 0, len(zipped.get_data()))], days, "a ZIP adds its bytes alone to the day's total")

    def test_a_zip_cut_half_way_has_taken_its_photos_and_adds_what_was_sent(self):
        """The visitor closes the tab after the first piece: the photos were counted as the answer began, and the day's
        total holds the bytes handed over, no more."""
        reply = self.zip_of_the_album(buffered=False)
        first = next(iter(reply.response))
        reply.close()
        self.assertEqual([(alerts.MANY_DOWNLOADS, 3)], self.told, "counted as it began, whatever followed")
        usage.flush(self.place)
        days = usage_store.read(self.place, lambda cursor: cursor.execute("SELECT bytes FROM sent_days").fetchall())
        self.assertEqual([(len(first),)], days)

    def test_a_zip_past_the_mark_tells_every_photo_it_held(self):
        """The mark is one photo; the album's ZIP holds three: the phone is told three, once, not the mark plus one."""
        with mock.patch.object(security_settings, "MOST_FULL", 1):
            self.zip_of_the_album()
        self.assertEqual([(alerts.MANY_DOWNLOADS, 3)], self.told)

    def test_a_zip_past_both_marks_is_told_the_louder_alone(self):
        with mock.patch.object(security_settings, "MOST_FULL", 1), mock.patch.object(usage, "MOST_LOUD", 2):
            self.zip_of_the_album()
        self.assertEqual([(alerts.MANY_DOWNLOADS_AGAIN, 3)], self.told, "one alert, the louder, of all it held")

    def test_the_albums_photos_opened_after_its_zip_are_the_same_photos(self):
        with mock.patch.object(security_settings, "MOST_FULL", 3):
            self.zip_of_the_album()
            for name in ("Shore/dune.jpg", "Shore/pier.jpg", "Shore/Rocks/gull.jpg", "Garden/rose.jpg"):
                photo = self.wren.get("/library/api/photo-file", base_url=REMOTE, query_string={"id": self.ids[name]})
                self.assertEqual(200, photo.status_code)
                if name == "Shore/Rocks/gull.jpg":
                    self.assertEqual([], self.told, "three photos, taken twice: still three")
            self.assertEqual([(alerts.MANY_DOWNLOADS, 4)], self.told, "the fourth photo, of no album")

    def test_a_links_pictures_are_counted_by_its_link_through_the_public_door(self):
        public, path = self.app(public=True).test_client(), self.link_path()
        for n in (1, 2, 3, 3):
            self.assertEqual(200, public.get("%s/i/%d" % (path, n), base_url=REMOTE, headers=STRANGER).status_code)
        self.assertEqual([(alerts.MANY_DOWNLOADS, 3)], self.told, "told once, as the link went past")

    def test_two_links_count_apart(self):
        """Each link has its own budget, whoever opens it."""
        public, shore = self.app(public=True).test_client(), self.link_path()
        garden = self.published("Garden days", [self.ids["Garden/rose.jpg"]])
        with mock.patch.object(security_settings, "MOST_FULL", 1), mock.patch.object(security_settings, "MOST_VIEWS", 2):
            for path in (shore, garden):
                self.assertEqual(200, public.get(path + "/i/1", base_url=REMOTE, headers=STRANGER).status_code)
            self.assertEqual([], self.told, "one each: two links count apart")
            self.assertEqual(200, public.get(shore + "/i/2", base_url=REMOTE, headers=STRANGER).status_code)
            self.assertEqual(200, public.get(shore + "/i/3", base_url=REMOTE, headers=STRANGER).status_code)
        self.assertEqual([(alerts.MANY_DOWNLOADS, 2), (alerts.MANY_VIEWS, 3)], self.told)

    def test_a_links_grid_picture_is_a_download_only_when_it_is_the_photo_full_size(self):
        """A stranger scrolls a link's grid, pictures 512 px at most (images.PUBLIC_GRID_SIDE): of a 4,032 px photo each
        is a view; of a 500 px photo, every pixel of it, a download (321 of the seven libraries' photos are 640 px or
        less on their long side, counted 2026-12-31). The rule every copy is counted by, photos.full_size."""
        public = self.app(public=True).test_client()
        wide = self.published("Wide", [self.sized_photo("wide.jpg", 4032, 3024)])
        small = self.published("Small", [self.sized_photo("small.jpg", 500, 375)])
        with mock.patch.object(security_settings, "MOST_FULL", 0), mock.patch.object(security_settings, "MOST_VIEWS", 0):
            self.assertEqual(200, public.get(wide + "/t/1", base_url=REMOTE, headers=STRANGER).status_code)
            self.assertEqual([(alerts.MANY_VIEWS, 1)], self.told, "a 512 px picture of a 4,032 px photo is a view alone")
            self.assertEqual(200, public.get(small + "/t/1", base_url=REMOTE, headers=STRANGER).status_code)
        self.assertEqual([(alerts.MANY_VIEWS, 1), (alerts.MANY_VIEWS, 1), (alerts.MANY_DOWNLOADS, 1)], self.told,
                         "a 500 px picture of a 500 px photo is a download")

    def test_a_links_picture_is_a_download_only_when_it_is_the_photo_full_size(self):
        """A visitor on a 4K screen opens a link's pictures, 2,048 px at most (images.PUBLIC_SIDE): of a 4,032 px photo it
        is a view, the second time too (the picture kept since); of a 2,048 px photo, every pixel of it, a download (and a
        view, as every download is). The rule a page's copy is asked by (photos.full_size: 2,560 px, or 80% of the photo's
        long side). Each link its own budget: the second's view is told too."""
        public = self.app(public=True).test_client()
        wide = self.published("Wide", [self.sized_photo("wide.jpg", 4032, 3024)])
        screen = self.published("Screen", [self.sized_photo("screen.jpg", 2048, 1536)])
        with mock.patch.object(security_settings, "MOST_FULL", 0), mock.patch.object(security_settings, "MOST_VIEWS", 0):
            for _ in range(2):
                self.assertEqual(200, public.get(wide + "/i/1", base_url=REMOTE, headers=STRANGER).status_code)
            self.assertEqual([(alerts.MANY_VIEWS, 1)], self.told, "a 2,048 px picture of a 4,032 px photo is a view alone")
            self.assertEqual(200, public.get(screen + "/i/1", base_url=REMOTE, headers=STRANGER).status_code)
        self.assertEqual([(alerts.MANY_VIEWS, 1), (alerts.MANY_VIEWS, 1), (alerts.MANY_DOWNLOADS, 1)], self.told,
                         "a 2,048 px picture of a 2,048 px photo is a download")

    def test_a_links_zip_is_each_of_its_pictures_and_the_admin_reads_which_link(self):
        """A script pulls the link's ZIP at the public door; the phone says "Somebody"; the admin reads which link it was,
        and who made it."""
        public = self.app(public=True).test_client()
        reply = public.get(self.link_path() + "/download", base_url=REMOTE, headers=STRANGER, buffered=True)
        self.assertEqual((200, "application/zip"), (reply.status_code, reply.mimetype))
        self.assertEqual([(alerts.MANY_DOWNLOADS, 3)], self.told)
        link = self.warden.get("/library/api/albums/one", base_url=REMOTE,
                               query_string={"id": str(self.shore_days)}).get_json()["link"]["id"]
        said = self.warden.get("/library/api/accounts/events", base_url=REMOTE,
                               query_string={"kind": accounts.MARK_PASSED}).get_json()["events"]
        self.assertEqual([(None, "%s, 3, through link %d, made by person %d" % (alerts.MANY_DOWNLOADS, link, self.admin))],
                         [(event["person_id"], event["detail"]) for event in said])

    def test_a_links_zip_then_its_pictures_are_each_photo_once_and_a_photo_put_in_its_place_is_another(self):
        """A stranger downloads a link's ZIP, then opens its pictures: the same three photos. The album's maker puts two
        of them and another in its place between the takes: the link's items are 1 to 3 again, and the new photo is a
        fourth."""
        public, path = self.app(public=True).test_client(), self.link_path()
        with mock.patch.object(security_settings, "MOST_FULL", 3):
            reply = public.get(path + "/download", base_url=REMOTE, headers=STRANGER, buffered=True)
            self.assertEqual(200, reply.status_code)
            for n in (1, 2, 3):
                self.assertEqual(200, public.get("%s/i/%d" % (path, n), base_url=REMOTE, headers=STRANGER).status_code)
            self.assertEqual([], self.told, "three photos, taken twice: still three")
            folder = self.opened(self.warden, self.shore_days)["folders"][0]["item"]
            self.assertEqual(1, self.post(self.warden, "/remove", {"id": self.shore_days, "item": folder})[1]["removed"])
            kept = [self.ids[name] for name in ("Shore/pier.jpg", "Shore/Rocks/gull.jpg", "Garden/rose.jpg")]
            self.assertEqual(3, self.post(self.warden, "/add", {"id": self.shore_days, "photos": kept})[1]["added"])
            for n in (1, 2, 3):
                self.assertEqual(200, public.get("%s/i/%d" % (path, n), base_url=REMOTE, headers=STRANGER).status_code)
        self.assertEqual([(alerts.MANY_DOWNLOADS, 4)], self.told, "the photo put in, a fourth")


class AnAlertNotQueuedIsAskedAgain(Collections):
    """Six links past the mark in one hour spend the kind's budget (security_settings.PER_HOUR): the one not queued is asked again
    at its first picture RETELL_SECONDS later, never lost for the day and never asked at every picture; what it keeps of
    the day stays bounded by its last mark. The link is one the admin made (share_links.make), its answers counted as
    the public door's after_request counts them (usage.served, by its token's hash)."""

    def setUp(self):
        super().setUp()
        self.now = datetime.datetime(2026, 12, 30, 9, 0, tzinfo=datetime.timezone.utc)
        trip = self.made(self.warden, "Lake trip")
        kite = self.add_photo("Lake/kite.jpg", {"XMP-xmpMM:DocumentID": "xmp.did:kite"})   # as the indexer records one
        self.assertEqual(1, self.post(self.warden, "/add", {"id": trip, "photos": [kite]})[1]["added"])
        with mock.patch.object(alerts, "tell", return_value=True):
            made = share_links.make(self.library, "warden", trip)
        self.link_id, self.link = made["id"], (usage.LINK, link_tokens.hash_of(made["token"]))
        for patched in (mock.patch.object(usage, "_taken", usage._Taken()), mock.patch.object(security_settings, "MOST_FULL", 1),
                        mock.patch.object(usage, "_now", side_effect=lambda: self.now),
                        mock.patch.object(usage._Writer, "_start", return_value="not started")):
            patched.start()
            self.addCleanup(patched.stop)

    def take(self, n, kind=usage.FULL):
        return usage.served(self.link, kind, ("photo", n), home=config.data_dir())

    def events(self):
        said = self.warden.get("/library/api/accounts/events", base_url=REMOTE,
                               query_string={"kind": accounts.MARK_PASSED}).get_json()["events"]
        return [event["detail"] for event in said]

    def test_a_mark_passed_while_the_budget_is_spent_is_recorded_all_the_same(self):
        """Other links spent the kind's budget this hour: the link passes the mark and takes nothing more. The phone is
        never told; the admin still reads which link it was, once."""
        with mock.patch.object(alerts, "tell", return_value=False):
            self.take(1)
            self.assertEqual([], self.take(2), "not queued: not told")
            self.assertEqual([], self.take(2), "the same photo again")
        self.assertEqual(["%s, 2, through link %d, made by person %d" % (alerts.MANY_DOWNLOADS, self.link_id, self.admin)],
                         self.events(), "the owner's record, though the phone was not told")

    def test_the_first_picture_a_while_later_asks_again_until_it_is_queued(self):
        with mock.patch.object(alerts, "tell", side_effect=[False, True]) as tell:
            self.take(1)
            self.assertEqual([], self.take(2), "not queued: not told")
            self.assertEqual([], self.take(3), "asked a moment ago: not asked again")
            self.assertEqual(1, tell.call_count)
            self.now += datetime.timedelta(seconds=usage.RETELL_SECONDS)
            self.assertEqual([alerts.MANY_DOWNLOADS], [kind for kind, _ in self.take(4)])
            self.take(5)
        self.assertEqual(2, tell.call_count, "asked again once, then told: nothing more that day")
        self.assertEqual(["%s, 2, through link %d, made by person %d" % (alerts.MANY_DOWNLOADS, self.link_id, self.admin)],
                         self.events(), "one event naming the link, as the mark was first reached")

    def test_a_budget_spent_all_day_keeps_the_day_bounded(self):
        """alerts.tell answers False all day: each minute's first thumbnail asks once (the first mark, then the louder),
        and the link's set stops at its last mark plus one however many thumbnails follow."""
        with mock.patch.object(security_settings, "MOST_VIEWS", 1), mock.patch.object(usage, "MOST_LOUD", 3), \
                mock.patch.object(alerts, "tell", return_value=False) as tell:
            for n in range(40):
                self.take(n, usage.VIEW)
                if n % 10 == 9:
                    self.now += datetime.timedelta(seconds=usage.RETELL_SECONDS)
            self.assertEqual([alerts.MANY_VIEWS] + [alerts.MANY_VIEWS_AGAIN] * 3,
                             [kind for (kind, _n), _ in tell.call_args_list], "once past a mark, then once a wait")
            self.assertEqual(3 + 1, len(usage._taken._things[(self.link, usage.VIEW)]))


if __name__ == "__main__":
    unittest.main()
