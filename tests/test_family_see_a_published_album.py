"""The owner publishes a collection as an album and family see it (Data, D15; docs/plans/albums.md, cut 1), through the
routes at the remote door and at this PC, each in a home of its own through Flask's test client. The admin publishes;
family holding a role in the library see it, a viewer without what the hidden tag holds; a draft is the owner's alone
and 404 to family; another library's or another person's album id is 404 as none; two publishes of one collection make
one album; deleting the collection takes the album and its shelf rows, also while its page is open; a folder item stays
live; a cover photo deleted falls back to the first; a role taken away refuses at the next request; shelves keep their
order and an album on none is under More albums; an album of hidden photos alone and its shelf are nothing to a viewer;
another library's shelf is nothing through this library's URL; a capped admin and a contributor change no album, and any
admin takes an album back to a draft; Favorites is never an album. Download sends a ZIP of the originals the asker may
see, whole and named apart, a clip larger than one answer of /api/video-file in one piece, one at a time a person, a
file gone named in the ZIP's note. Rows are seeded as the indexer stores them; fictional
names only.
"""
import io
import os
import sys
import zipfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_a_person_keeps_collections import Collections  # noqa: E402
from test_the_remote_door import PASSWORD, REMOTE, SIGNED  # noqa: E402
from test_this_pc_acts_as_its_owner import LOCAL  # noqa: E402

import photo_rows  # noqa: E402

from tagpup.core import validation  # noqa: E402
from tagpup.files import shares  # noqa: E402
from tagpup.services import accounts, albums, collections  # noqa: E402
from tagpup.services import photos as photos_service  # noqa: E402
from tagpup.store import db  # noqa: E402
from tagpup.services import settings as library_settings  # noqa: E402
from tagpup.store import collections as store_collections  # noqa: E402
from tagpup.store import library_view as view_store  # noqa: E402
from tagpup.store import photos as store_photos  # noqa: E402


class FamilySeeAPublishedAlbum(Collections):
    def setUp(self):
        super().setUp()
        self.assertIsNone(library_settings.change(self.library, {library_settings.HIDDEN_TAG: "Private"}).refused)
        self.shore_photos = {self.ids[n] for n in ("Shore/dune.jpg", "Shore/pier.jpg", "Shore/Rocks/gull.jpg")}

    def album_post(self, client, rule, body, base_url=REMOTE):
        reply = client.post("/library/api/albums%s" % rule, base_url=base_url, headers=SIGNED, json=body)
        return reply.status_code, reply.get_json()

    def album_get(self, client, rule="", library="library", base_url=REMOTE, **query):
        reply = client.get("/%s/api/albums%s" % (library, rule), base_url=base_url, query_string=query)
        return reply.status_code, reply.get_json()

    def published_shore(self, **changes):
        """The admin's collection of the Shore folder, published: its id."""
        shore = self.made(self.warden, "Shore days")
        self.assertEqual(1, self.post(self.warden, "/add", {"id": shore, "folder": self.shore})[1]["added"])
        status, body = self.album_post(self.warden, "/publish", dict(changes, id=shore))
        self.assertEqual((200, True), (status, body.get("published")), body)
        return shore

    def test_the_owner_publishes_and_family_see_it_by_day_a_viewer_without_the_hidden_tag(self):
        shore = self.published_shore()
        listed = self.album_get(self.wren)[1]
        self.assertEqual([("Shore days", 3, True, False)],
                         [(a["title"], a["count"], a["live"], a["mine"]) for a in listed["more"]],
                         "titled as the collection, on no shelf; the Private photo not counted for a viewer")
        self.assertNotIn("visibility", listed["more"][0], "the owner's alone")
        self.assertEqual(("2020-05-01", "2020-06-14", self.ids["Shore/pier.jpg"]),
                         (listed["more"][0]["first"], listed["more"][0]["last"], listed["more"][0]["cover"]["id"]),
                         "its days and its first photo the cover, from the summary")
        self.assertEqual([], listed["drafts"])
        self.assertNotIn("may_publish", listed, "who may publish is /api/me's can, the session's: one source")
        opened = self.album_get(self.wren, "/one", id=str(shore))[1]
        self.assertEqual([("2020-05-01", [self.ids["Shore/pier.jpg"]]), ("2020-06-14", [self.ids["Shore/dune.jpg"]]),
                          (None, [self.ids["Shore/Rocks/gull.jpg"]])], [(d["day"], d["ids"]) for d in opened["days"]],
                         "by Date Taken, oldest first, the undated last")
        self.assertEqual(("full", True, True, True, self.ids["Shore/pier.jpg"]),
                         (opened["header_style"], opened["slideshow"], opened["people_shown"], opened["download"],
                          opened["cover"]), "the defaults; the cover its first photo")
        self.assertNotIn(self.ids["Shore/vault.jpg"], [i for d in opened["days"] for i in d["ids"]] + [opened["cover"]])
        theirs = self.album_get(self.tern, "/one", id=str(shore))[1]
        self.assertIn(self.ids["Shore/vault.jpg"], [i for d in theirs["days"] for i in d["ids"]], "a contributor sees it")
        self.assertNotIn("visibility", theirs, "family are told nothing of how it is shared")

    def test_a_draft_is_the_owners_alone_and_404_to_family_and_unpublished_it_is_one_again(self):
        shore = self.made(self.warden, "Shore days")
        self.post(self.warden, "/add", {"id": shore, "folder": self.shore})
        self.assertEqual((200, False), (lambda s, b: (s, b["published"]))(*self.album_post(self.warden, "/edit", {"id": shore})))
        self.assertEqual([shore], [a["id"] for a in self.album_get(self.warden)[1]["drafts"]])
        for client in (self.wren, self.tern):
            self.assertEqual(([], []), (lambda b: (b["more"], b["drafts"]))(self.album_get(client)[1]))
            status, body = self.album_get(client, "/one", id=str(shore))
            self.assertEqual((404, albums.NO_SUCH), (status, body["error"]))
        self.album_post(self.warden, "/publish", {"id": shore})
        self.assertEqual(200, self.album_get(self.wren, "/one", id=str(shore))[0])
        self.assertEqual(1, self.album_post(self.warden, "/unpublish", {"id": shore})[1]["changed"])
        self.assertEqual(404, self.album_get(self.wren, "/one", id=str(shore))[0], "back to a draft")

    def test_another_librarys_or_another_persons_album_is_404_as_none(self):
        shore = self.published_shore()
        self.assertEqual((404, albums.NO_SUCH), (lambda s, b: (s, b["error"]))(
            *self.album_get(self.warden, "/one", library="meadow", id=str(shore))))
        self.assertEqual([], self.album_get(self.warden, library="meadow")[1]["more"], "switching library: its own")
        theirs = self.made(self.tern, "Tern's own")
        self.assertEqual((404, collections.NO_SUCH),
                         (lambda s, b: (s, b["error"]))(*self.album_post(self.warden, "/publish", {"id": theirs})),
                         "the admin publishes only a collection of their own")
        for asked in ("999999", "0", "-1", "x"):
            self.assertEqual(404, self.album_get(self.wren, "/one", id=asked)[0], asked)
        self.assertEqual(403, self.album_post(self.tern, "/publish", {"id": theirs})[0], "a contributor publishes nothing")
        self.assertEqual(404, self.album_post(self.warden, "/edit", {"id": shore + 1000, "title": "Mine"})[0])

    def test_favorites_is_never_an_album_published_or_renamed_into_one(self):
        hearts = self.made(self.warden, collections.FAVORITES)
        self.post(self.warden, "/add", {"id": hearts, "photos": [self.ids["Garden/rose.jpg"]]})
        for rule in ("/publish", "/edit"):
            status, body = self.album_post(self.warden, rule, {"id": hearts})
            self.assertEqual((400, collections.FAVORITES_OWN), (status, body["error"]), rule)
        self.assertEqual(([], []), (lambda b: (b["more"], b["drafts"]))(self.album_get(self.warden)[1]))
        shore = self.published_shore()
        self.assertEqual(1, self.post(self.warden, "/rename", {"id": hearts, "name": "Hearts"})[1]["changed"])
        status, body = self.post(self.warden, "/rename", {"id": shore, "name": "favorites"})
        self.assertEqual((400, collections.FAVORITES_OWN), (status, body["error"]), "an album's collection stays shown")
        self.assertEqual(["Shore days"], [a["title"] for a in self.album_get(self.wren)[1]["more"]])

    def test_two_publishes_of_one_collection_make_one_album_the_second_an_edit(self):
        shore = self.published_shore()
        second = self.album_post(self.warden, "/publish", {"id": shore, "title": "Dunes and piers"})[1]
        self.assertEqual((1, True), (second["changed"], second["published"]))
        self.assertEqual(0, self.album_post(self.warden, "/publish", {"id": shore, "title": "Dunes and piers"})[1]["changed"],
                         "a tab sending what it holds already changes nothing")
        local = self.local.post("/library/api/albums/publish", base_url=LOCAL, headers=SIGNED, json={"id": shore})
        self.assertEqual((200, 0), (local.status_code, local.get_json()["changed"]), "this PC is the admin")
        self.assertEqual(["Dunes and piers"], [a["title"] for a in self.album_get(self.wren)[1]["more"]])
        status, body = self.album_post(self.warden, "/edit", {"id": shore, "title": "x" * 121})
        self.assertEqual((400, validation.problem("album title", "x" * 121)), (status, body["error"]),
                         "the editor's rule as typed, the server's as saved: one rule")
        status, body = self.album_post(self.warden, "/shelves", {"op": "create", "name": "Trips" + chr(0x200b)})
        self.assertEqual((400, validation.problem("shelf name", "Trips" + chr(0x200b))), (status, body["error"]))
        for bad in ({"header_style": "neon"}, {"header_y": 101}, {"title": " "}, {"slideshow": "yes"},
                    {"visibility": "public"}, {"cover": self.ids["Garden/rose.jpg"]}, {"shelves": [7]}):
            self.assertEqual(400, self.album_post(self.warden, "/edit", dict(bad, id=shore))[0], bad)

    def test_deleting_the_collection_takes_the_album_and_its_shelf_rows_while_its_page_is_open(self):
        shore = self.published_shore()
        shelf = self.album_post(self.warden, "/shelves", {"op": "create", "name": "Trips"})[1]["id"]
        self.album_post(self.warden, "/edit", {"id": shore, "shelves": [shelf]})
        self.assertEqual(200, self.album_get(self.wren, "/one", id=str(shore))[0], "family has it open")
        self.assertEqual(1, self.post(self.warden, "/delete", {"id": shore})[1]["changed"])
        self.assertEqual(404, self.album_get(self.wren, "/one", id=str(shore))[0], "its next request")
        counted = store_collections.read(collections.file_of(self.library), lambda c: [c.execute(
            "SELECT COUNT(*) FROM %s" % table).fetchone()[0] for table in ("albums", "album_shelves", "shelves")])
        self.assertEqual([0, 0, 1], counted, "the shelf stays, empty")
        self.assertEqual([], self.album_get(self.wren)[1]["shelves"], "an empty shelf is the admin's to see")
        self.assertEqual([("Trips", [])], [(s["name"], s["albums"]) for s in self.album_get(self.warden)[1]["shelves"]])

    def test_a_folder_item_stays_live_and_a_cover_deleted_falls_back_to_the_first(self):
        shore = self.published_shore(cover=self.ids["Shore/dune.jpg"])
        self.assertEqual(self.ids["Shore/dune.jpg"], self.album_get(self.wren, "/one", id=str(shore))[1]["cover"])
        self.assertEqual(self.ids["Shore/dune.jpg"], self.album_get(self.wren)[1]["more"][0]["cover"]["id"])
        later = self.add_photo("Shore/kite.jpg", {"EXIF:DateTimeOriginal": "2020:04:02 08:00:00"})
        store_photos.forget_photo(self.library.path, os.path.join(self.home.root, "Shore", "dune.jpg"))
        opened = self.album_get(self.wren, "/one", id=str(shore))[1]
        self.assertEqual((3, later, "2020-04-02"), (opened["count"], opened["cover"], opened["days"][0]["day"]),
                         "the new photo in at once; the deleted cover replaced by the first")
        owners = self.album_get(self.warden, "/one", id=str(shore))[1]
        self.assertEqual((True, False), (owners["cover_moved"], owners["header_moved"]), "the editor's Picked again")
        self.assertEqual(later, self.album_get(self.wren)[1]["more"][0]["cover"]["id"])

    def test_a_role_taken_away_refuses_at_the_next_request_and_tells_nothing(self):
        shore = self.published_shore()
        self.assertEqual(200, self.album_get(self.wren, "/one", id=str(shore))[0])
        self.assertTrue(accounts.set_grant(self.accounts, self.viewer, "library.db", None).ok)
        status, body = self.album_get(self.wren, "/one", id=str(shore))
        self.assertIn(status, (403, 404))
        self.assertNotIn("Shore days", str(body))
        self.assertEqual(albums.NO_SUCH, self._service_says_none(shore), "the service refuses on its own too")

    def test_any_admin_takes_an_album_back_to_a_draft_whoever_published_it(self):
        """The admin who published stops being one (or is away): another admin of the home unpublishes it, and only
        that; a contributor's own id of it is still nothing they may change."""
        shore = self.published_shore()
        made = accounts.add_person(self.accounts, "heron", "Heron Ashby", is_admin=True)
        token = accounts.invite(self.accounts, made.details["person_id"]).details["token"]
        accounts.accept_invite(self.accounts, token, PASSWORD, "test")
        heron, _ = self.signed_in("heron")
        self.assertEqual(404, self.album_post(heron, "/edit", {"id": shore, "title": "Theirs"})[0], "an edit stays the owner's")
        self.assertEqual((200, 1), (lambda s, b: (s, b["changed"]))(*self.album_post(heron, "/unpublish", {"id": shore})))
        self.assertEqual(404, self.album_get(self.wren, "/one", id=str(shore))[0], "a draft again, the owner's")
        self.assertEqual([shore], [a["id"] for a in self.album_get(self.warden)[1]["drafts"]])

    def test_family_see_a_published_album_whatever_its_visibility(self):
        """An unlisted or passcode album only adds a link (cut 4): family still find it on the Albums page."""
        shore = self.published_shore()
        for visibility in ("unlisted", "passcode"):
            store_collections.write(collections.file_of(self.library), lambda conn: store_collections.save_album(
                conn, shore, {"visibility": visibility}, "2026-12-13T10:00:00+00:00"))
            self.assertEqual([shore], [a["id"] for a in self.album_get(self.wren)[1]["more"]], visibility)
            self.assertEqual(200, self.album_get(self.wren, "/one", id=str(shore))[0], visibility)

    def test_the_albums_page_reads_no_folders_every_photo_and_an_album_asks_only_its_people(self):
        """An album of a folder of thousands is listed from its collection's summary (a count and its two ends), never
        each photo read, and its page asks who is in it, not the dates, cameras and folders a selection's panel shows."""
        shore = self.published_shore()
        refused = AssertionError("read photo by photo")
        with mock.patch.object(view_store, "source_taken", side_effect=refused):
            self.assertEqual([3], [a["count"] for a in self.album_get(self.wren)[1]["more"]])
        with mock.patch.object(view_store, "dates_and_cameras", side_effect=refused):
            self.assertEqual(200, self.album_get(self.wren, "/one", id=str(shore))[0])

    def test_an_album_of_hidden_photos_alone_and_its_shelf_are_nothing_to_a_viewer(self):
        """A published album holding only Private photos, alone on its shelf: a viewer's list holds neither its title nor
        its shelf's name and its id is 404; a contributor sees both."""
        vault = self.made(self.warden, "Vault days")
        self.post(self.warden, "/add", {"id": vault, "photos": [self.ids["Shore/vault.jpg"]]})
        shelf = self.album_post(self.warden, "/shelves", {"op": "create", "name": "Locked shelf"})[1]["id"]
        self.assertEqual(200, self.album_post(self.warden, "/publish", {"id": vault, "shelves": [shelf]})[0])
        status, listed = self.album_get(self.wren)
        self.assertEqual(200, status)
        self.assertNotIn("Vault days", str(listed))
        self.assertNotIn("Locked shelf", str(listed))
        self.assertEqual((404, albums.NO_SUCH), (lambda s, b: (s, b["error"]))(*self.album_get(self.wren, "/one", id=str(vault))))
        theirs = self.album_get(self.tern)[1]
        self.assertEqual([("Locked shelf", ["Vault days"])],
                         [(s["name"], [a["title"] for a in s["albums"]]) for s in theirs["shelves"]])

    def test_another_librarys_shelf_is_nothing_through_this_librarys_url(self):
        shore = self.published_shore()
        reply = self.warden.post("/meadow/api/albums/shelves", base_url=REMOTE, headers=SIGNED,
                                 json={"op": "create", "name": "Meadow walks"})
        self.assertEqual(200, reply.status_code, reply.get_data(as_text=True))
        theirs = reply.get_json()["id"]
        status, body = self.album_post(self.warden, "/edit", {"id": shore, "shelves": [theirs]})
        self.assertEqual((400, albums.NO_SHELF), (status, body["error"]), "an album sits on its own library's shelves")
        for op in ({"op": "rename", "shelf": theirs, "name": "Mine"}, {"op": "delete", "shelf": theirs}):
            self.assertEqual((404, albums.NO_SHELF), (lambda s, b: (s, b["error"]))(
                *self.album_post(self.warden, "/shelves", op)), op["op"])
        self.assertEqual([], self.album_get(self.warden)[1]["shelves"])
        self.assertEqual(["Meadow walks"], [s["name"] for s in self.album_get(self.warden, library="meadow")[1]["shelves"]])

    def test_a_capped_admin_and_a_contributor_change_no_album(self):
        """The admin signed in at the public door is a contributor there: they, and a contributor, are refused every
        album write at the door, and nothing changes."""
        shore = self.published_shore()
        shelf = self.album_post(self.warden, "/shelves", {"op": "create", "name": "Trips"})[1]["id"]
        capped, _ = self.signed_in("warden", app=self.app(public=True))
        writes = (("/publish", {"id": shore, "title": "Theirs"}), ("/edit", {"id": shore, "title": "Theirs"}),
                  ("/unpublish", {"id": shore}), ("/shelves", {"op": "rename", "shelf": shelf, "name": "Theirs"}))
        for who, client in (("capped admin", capped), ("contributor", self.tern)):
            for rule, body in writes:
                self.assertEqual(403, self.album_post(client, rule, body)[0], (who, rule))
        listed = self.album_get(self.wren)[1]
        self.assertEqual((["Shore days"], ["Trips"]),
                         ([a["title"] for s in listed["shelves"] for a in s["albums"]] + [a["title"] for a in listed["more"]],
                          [s["name"] for s in self.album_get(self.warden)[1]["shelves"]]))

    def _service_says_none(self, shore):
        try:
            albums.opened(self.library, "wren", shore)
        except albums.NotFound as why:
            return str(why)
        return None

    def zipped(self, client, album, base_url=REMOTE):
        # Buffered: the answer is closed, as the server closes it, which ends the asker's turn.
        reply = client.get("/library/api/albums/download", base_url=base_url, query_string={"id": str(album)}, buffered=True)
        if reply.mimetype != "application/zip":
            return reply.status_code, reply.get_json()
        with zipfile.ZipFile(io.BytesIO(reply.get_data())) as archive:
            return reply.status_code, {name: archive.read(name) for name in archive.namelist()}

    def test_download_sends_the_originals_the_asker_may_see_whole_and_named_apart(self):
        """A viewer's ZIP holds the album's files byte for byte, the Private one left out; two files of one name are named
        apart; a clip larger than one answer of /api/video-file (photos.VIDEO_SPAN) comes whole; a file gone is named in
        the ZIP's note, never a file cut short."""
        twin = os.path.join(self.home.root, "Garden", "dune.jpg")
        with open(twin, "wb") as made:
            made.write(b"\xff\xd8 another dune")
        self.ids["Garden/dune.jpg"] = self.add_photo_row(twin)
        clip = os.path.join(self.shore, "waves.mp4")
        with open(clip, "wb") as made:
            made.write(os.urandom(photos_service.VIDEO_SPAN + 12345))
        self.ids["Shore/waves.mp4"] = self.add_photo_row(clip)
        shore = self.published_shore()
        self.assertEqual(1, self.post(self.warden, "/add", {"id": shore, "photos": [self.ids["Garden/dune.jpg"]]})[1]["added"])
        status, files = self.zipped(self.wren, shore)
        self.assertEqual(200, status, files)
        self.assertEqual({"dune.jpg", "dune (2).jpg", "pier.jpg", "gull.jpg", "waves.mp4"}, set(files),
                         "the Private photo is the viewer's to miss; two of one name named apart")
        with open(clip, "rb") as held:
            self.assertEqual(held.read(), files["waves.mp4"], "a clip over one answer's span comes whole")
        with open(os.path.join(self.shore, "dune.jpg"), "rb") as held:
            self.assertEqual(held.read(), files["dune.jpg"])
        self.assertIn("vault.jpg", self.zipped(self.tern, shore)[1], "a contributor's ZIP holds it")
        os.remove(os.path.join(self.shore, "Rocks", "gull.jpg"))
        files = self.zipped(self.wren, shore)[1]
        self.assertNotIn("gull.jpg", files)
        self.assertIn(b"gull.jpg: gone", files[photos_service.NOT_INCLUDED], "what was not sent is said")

    def test_a_file_another_program_holds_is_named_unreadable_in_the_zip_note_and_read_whole_says_the_same(self):
        """A file that is there but cannot be read (locked, no permission) is listed in the ZIP's note as unreadable, not
        as unanswered; a file that ends before its stamped size is `changed while read` to read_whole and cut short in the
        ZIP: one loop of the pieces (shares.file_pieces), one triage."""
        path = os.path.join(self.home.root, "Garden", "locked.jpg")
        with open(path, "wb") as made:
            made.write(b"\xff\xd8 held")
        with mock.patch.object(shares, "stamp_of", return_value=shares.CANNOT_READ):
            sent = b"".join(photos_service.originals_zip([path]))
            self.assertEqual((shares.UNREADABLE, None), shares.read_whole(path))
        with zipfile.ZipFile(io.BytesIO(sent)) as archive:
            self.assertEqual(["locked.jpg: unreadable"], [
                line for line in archive.read(photos_service.NOT_INCLUDED).decode().splitlines() if "locked" in line])
        found = os.stat(path)
        longer = (found.st_mtime, found.st_size + 10)
        with mock.patch.object(shares, "stamp_of", return_value=longer), \
                mock.patch.object(shares, "read_span", side_effect=[b"", b""]):
            self.assertEqual((shares.CHANGED, None), shares.read_whole(path))
            sent = b"".join(photos_service.originals_zip([path]))
        with zipfile.ZipFile(io.BytesIO(sent)) as archive:
            self.assertIn(shares.CHANGED, archive.read(photos_service.NOT_INCLUDED).decode())

    def test_download_is_one_at_a_time_a_person_and_ends_its_turn_when_cut(self):
        """A second Download of one person's while the first is being sent is refused with a sentence; another person's
        goes; the first cut short (the tab closed) ends the turn, and the next goes."""
        shore = self.published_shore()
        first = albums.download(self.library, "wren", shore)
        next(iter(first))
        status, body = self.zipped(self.wren, shore)
        self.assertEqual((400, photos_service.ONE_DOWNLOAD), (status, body["error"]))
        self.assertEqual(200, self.zipped(self.tern, shore)[0], "another person's goes")
        first.close()
        self.assertEqual(200, self.zipped(self.wren, shore)[0], "the turn ended with the answer cut")

    def test_download_off_is_refused_to_family_and_a_draft_is_404(self):
        shore = self.published_shore(download=False)
        self.assertEqual((400, albums.NO_DOWNLOAD), (lambda s, b: (s, b["error"]))(*self.zipped(self.wren, shore)))
        self.assertEqual(200, self.zipped(self.warden, shore)[0], "its owner still may")
        self.album_post(self.warden, "/unpublish", {"id": shore})
        self.assertEqual(404, self.zipped(self.wren, shore)[0])

    def add_photo_row(self, path):
        conn = db.connect(self.library.path)
        try:
            photo_id = photo_rows.add_read(conn, path, {})
            conn.commit()
        finally:
            conn.close()
        return photo_id

    def test_publish_as_album_left_without_saving_leaves_no_album(self):
        """The editor opens on a collection not yet an album: its owner, the admin, reads its defaults and photos, saved
        false; nothing is written, so leaving leaves no draft; family and a contributor are told none; Save draft makes it."""
        shore = self.made(self.warden, "Shore days")
        self.post(self.warden, "/add", {"id": shore, "folder": self.shore})
        status, opened = self.album_get(self.warden, "/one", id=str(shore))
        self.assertEqual((200, False, "Shore days", "Shore days", "full", 50, True), (status, opened["saved"], opened["title"],
                         opened["collection"], opened["header_style"], opened["header_y"], opened["download"]), opened)
        self.assertEqual(4, opened["count"], "the collection's photos, to pick a cover from")
        self.assertEqual({"shelves": [], "more": [], "drafts": []}, {k: v for k, v in self.album_get(self.warden)[1].items()
                                                                     if k in ("shelves", "more", "drafts")}, "nothing written")
        self.assertEqual(404, self.album_get(self.wren, "/one", id=str(shore))[0])
        self.assertEqual(404, self.album_get(self.tern, "/one", id=str(shore))[0], "a contributor is not the admin")
        self.album_post(self.warden, "/edit", {"id": shore})
        self.assertTrue(self.album_get(self.warden, "/one", id=str(shore))[1]["saved"])

    def test_the_list_gives_each_published_albums_date(self):
        shore = self.published_shore()
        listed = self.album_get(self.wren)[1]["more"][0]
        self.assertEqual(shore, listed["id"])
        self.assertRegex(listed["published_at"], r"^\d{4}-\d{2}-\d{2}T")

    def test_shelves_keep_their_order_and_an_album_sits_on_several_or_under_more_albums(self):
        shore, garden = self.published_shore(), self.made(self.warden, "Garden")
        self.post(self.warden, "/add", {"id": garden, "photos": [self.ids["Garden/rose.jpg"]]})
        self.album_post(self.warden, "/publish", {"id": garden})
        made = [self.album_post(self.warden, "/shelves", {"op": "create", "name": name})[1]["id"]
                for name in ("Trips", "Holidays")]
        self.assertEqual(400, self.album_post(self.warden, "/shelves", {"op": "create", "name": "trips"})[0], "named once")
        self.assertEqual(400, self.album_post(self.warden, "/shelves", {"op": "create", "name": "Trips", "shelf": made[0]})[0],
                         "a create naming a shelf id is no rename: told the name is taken, not 503")
        self.assertEqual(1, self.album_post(self.warden, "/shelves", {"op": "rename", "name": "trips", "shelf": made[0]})[1]
                         ["changed"], "a rename keeps its own name in another case")
        self.album_post(self.warden, "/shelves", {"op": "rename", "name": "Trips", "shelf": made[0]})
        self.assertEqual(400, self.album_post(self.warden, "/shelves", {"op": "order", "order": made[:1]})[0],
                         "another window's shelf is not dropped from the order")
        self.assertEqual(2, self.album_post(self.warden, "/shelves", {"op": "order", "order": made[::-1]})[1]["changed"])
        self.album_post(self.warden, "/edit", {"id": shore, "shelves": made})
        listed = self.album_get(self.wren)[1]
        self.assertEqual([("Holidays", [shore]), ("Trips", [shore])],
                         [(s["name"], [a["id"] for a in s["albums"]]) for s in listed["shelves"]])
        self.assertEqual([garden], [a["id"] for a in listed["more"]])
        self.assertEqual(1, self.album_post(self.warden, "/shelves", {"op": "delete", "shelf": made[1]})[1]["changed"])
        self.assertEqual(["Trips"], [s["name"] for s in self.album_get(self.wren)[1]["shelves"]])
        self.assertEqual(403, self.album_post(self.wren, "/shelves", {"op": "create", "name": "Mine"})[0])


if __name__ == "__main__":
    unittest.main()
