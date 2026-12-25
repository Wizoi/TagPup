"""A stranger opens an album's link (Integration, I37; docs/plans/albums.md, cut 4, the threat model of
docs/plans/public-share-links.md): the admin publishes an album unlisted or with a passcode and gives its link; a
stranger at the public door sees the album as it is now, never as it was: a photo hidden after publishing drops at once,
a photo dropped into its folder appears, an item past the end is 404. Its page is told the album's own words and item
numbers, never a person, a name, a path, a file name or an id. Unpublished or back to family it answers 410; a passcode
album asks one (its door's cover a few pixels), a new passcode keeps the address. Download is one ZIP of stripped
pictures named by number, one at a time from one address and a few at once for the home, 404 when the album's Download
is off; each picture asked again before it is put in, what is skipped named in the ZIP's note. A link shows only what
the album's owner added, never a member's addition: the editor says how many of the album's it shows, and the owner
adding a member's item again puts it on the link. Revoked from Admin's Sharing, the album is family's again. A request
in flight when the album goes back to family answers ended; a picture asked with the page's old version answers 409.
Each in a home of its own through Flask's test client; fictional names only.
"""
import io
import os
import sys
import unittest
import zipfile
from unittest import mock

from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import photo_rows  # noqa: E402
from test_a_person_keeps_collections import Collections  # noqa: E402
from test_a_stranger_opens_a_public_link import STRANGER, jpeg_full_of_metadata, markers  # noqa: E402
from test_the_remote_door import REMOTE, SIGNED  # noqa: E402

from tagpup.services import accounts, albums, link_tokens, photos, share_links  # noqa: E402
from tagpup.services import settings as library_settings  # noqa: E402
from tagpup.config import data_dir  # noqa: E402
from tagpup.core.result import NotFound  # noqa: E402

PASSCODE = "harbor-lights"
ADDRESS = "203.0.113.7"


class AStrangerOpensAnAlbumsLink(Collections):
    def add_photo(self, name, metadata):
        """A photo as the indexer records one, its DocumentID in its row (as a public link's tests seed them)."""
        return super().add_photo(name, dict(metadata, **{"XMP-xmpMM:DocumentID": "xmp.did:" + name}))

    def setUp(self):
        super().setUp()
        self.assertIsNone(library_settings.change(self.library, {library_settings.HIDDEN_TAG: "Private"}).refused)
        self.public = self.app(public=True).test_client()
        self.shore_days = self.made(self.warden, "Shore days")
        self.assertEqual(1, self.post(self.warden, "/add", {"id": self.shore_days, "folder": self.shore})[1]["added"])

    def album(self, rule, **body):
        reply = self.warden.post("/library/api/albums/" + rule, base_url=REMOTE, headers=SIGNED,
                                 json=dict(body, id=self.shore_days))
        return reply.status_code, reply.get_json()

    def link(self):
        """The album's link as its owner is shown it, or None."""
        reply = self.warden.get("/library/api/albums/one", base_url=REMOTE, query_string={"id": str(self.shore_days)})
        return reply.get_json()["link"]

    def published(self, **changes):
        status, body = self.album("publish", **changes)
        self.assertEqual((200, True), (status, body.get("published")), body)
        return self.link()["path"]

    def open(self, path):
        return self.public.get(path, base_url=REMOTE, headers=STRANGER)

    def looked_up(self, path):
        return share_links.lookup(data_dir(), path[3:], ADDRESS)

    def hide(self, *names):
        for name in names:
            photo_rows.tag(self.library.path, os.path.join(self.shore, name), ["Private"])

    def zipped(self, data):
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            names = archive.namelist()
            said = archive.read(photos.NOT_INCLUDED).decode("utf-8") if photos.NOT_INCLUDED in names else ""
        return names, said

    def test_an_unlisted_albums_page_is_its_own_words_and_numbers_never_a_person_or_a_name(self):
        self.assertEqual(200, self.album("publish")[0])
        self.assertIsNone(self.link(), "a family album has no link")
        path = self.published(visibility="unlisted", title="Shore days", description="Low tide at the point")
        told = self.open(path + "/data").get_json()
        self.assertEqual({"success", "title", "count", "version", "album"}, set(told))
        self.assertEqual(("Shore days", 3), (told["title"], told["count"]), "the Private photo is not the link's")
        self.assertEqual({"description": "Low tide at the point", "header_style": "full", "header_y": 50, "header": 1,
                          "cover": 1, "slideshow": True, "download": True}, told["album"])
        said = self.open(path + "/data").get_data(as_text=True)
        for kept in ["dune", "pier", "gull", "Shore/", "warden", "Ada", "people", "person", "library"] + [
                '"%d"' % i for i in self.ids.values()]:
            self.assertNotIn(kept, said, "nothing of a person, a path, a file or an id")
        for n in (1, 2, 3):
            self.assertEqual(200, self.open("%s/t/%d" % (path, n)).status_code)
        self.assertEqual(404, self.open(path + "/i/4").status_code, "no item past the end")
        with self.assertRaises(NotFound):
            share_links.update(self.library, self.link()["id"], "warden")
        self.assertIsNone(self.warden.get("/library/api/collections/photos", base_url=REMOTE, query_string={
            "id": str(self.shore_days)}).get_json().get("link"), "the album's link is not the collection's Share sheet's")

    def test_a_photo_hidden_after_publishing_drops_at_once_and_a_folders_new_photo_appears(self):
        path = self.published(visibility="unlisted")
        before = self.open(path + "/data").get_json()
        self.add_photo("Shore/lantern.jpg", {"XMP:Subject": ["Lantern"]})
        grown = self.open(path + "/data").get_json()
        self.assertEqual(4, grown["count"], "live: the folder's new photo is the link's at the next answer")
        self.assertNotEqual(before["version"], grown["version"], "a picture kept from before is not shown renumbered")
        self.assertEqual(200, self.open(path + "/i/4").status_code)
        photo_rows.tag(self.library.path, os.path.join(self.shore, "dune.jpg"), ["Private"])
        self.assertEqual(3, self.open(path + "/data").get_json()["count"], "hidden after publishing: gone at once")
        self.assertEqual(404, self.open(path + "/i/4").status_code)

    def test_unpublished_or_back_to_family_the_link_answers_410(self):
        path = self.published(visibility="unlisted")
        self.assertEqual(200, self.album("unpublish")[0])
        self.assertEqual((410, 410), (self.open(path + "/data").status_code, self.open(path + "/i/1").status_code))
        again = self.published()
        self.assertNotEqual(path, again, "published again, a new address: the old one stays ended")
        self.album("edit", visibility="family")
        self.assertEqual(410, self.open(again + "/t/1").status_code)
        self.assertIsNone(self.link())

    def test_a_passcode_album_asks_one_its_door_a_few_pixels_and_a_new_passcode_keeps_the_address(self):
        status, body = self.album("publish", visibility="passcode")
        self.assertEqual((400, link_tokens.PASSCODE_NEEDED), (status, body["error"]))
        path = self.published(visibility="passcode", passcode=PASSCODE)
        self.assertEqual((401, 401), (self.open(path + "/data").status_code, self.open(path + "/t/1").status_code))
        door = self.open(path + "/door")
        self.assertEqual(200, door.status_code)
        with Image.open(io.BytesIO(door.data)) as cover:
            self.assertLessEqual(max(cover.size), share_links.DOOR_SIDE, "nothing recognisable before the passcode")
        self.assertEqual(200, self.album("edit", passcode="another-tide")[0])
        self.assertEqual(path, self.link()["path"], "a new passcode, the same address")
        self.album("edit", visibility="unlisted")
        self.assertEqual((path, 200), (self.link()["path"], self.open(path + "/data").status_code))

    def test_download_is_one_zip_of_stripped_pictures_named_by_number_one_at_a_time_from_one_address(self):
        with open(os.path.join(self.shore, "dune.jpg"), "wb") as handle:
            handle.write(jpeg_full_of_metadata())
        path = self.published(visibility="unlisted")
        reply = self.public.get(path + "/download", base_url=REMOTE, headers=STRANGER, buffered=True)
        self.assertEqual((200, "application/zip"), (reply.status_code, reply.mimetype))
        with zipfile.ZipFile(io.BytesIO(reply.get_data())) as archive:
            self.assertEqual(["0001.jpg", "0002.jpg", "0003.jpg"], archive.namelist(), "named by number, no file's name")
            pictures = [archive.read(name) for name in archive.namelist()]
            self.assertEqual({(1980, 1, 1, 0, 0, 0)}, {info.date_time for info in archive.infolist()})
        for data in pictures:
            self.assertNotIn(0xE1, markers(data), "no EXIF or XMP")
            for text in (b"Exif", b"8BIM", b"ICC_PROFILE", b"xmpmeta", b"Rowan"):
                self.assertNotIn(text, data)
        first = share_links.download(data_dir(), share_links.lookup(data_dir(), path[3:], "203.0.113.7"), "203.0.113.7")
        next(iter(first))
        self.assertEqual(429, self.open(path + "/download").status_code, "one at a time from one address")
        first.close()
        self.album("edit", download=False)
        self.assertEqual(404, self.open(path + "/download").status_code, "Download off")

    def test_a_link_shows_only_what_the_albums_owner_added_never_a_members_addition(self):
        tern = next(person["id"] for person in accounts.people(self.accounts) if person["login"] == "tern")
        self.assertEqual(200, self.post(self.warden, "/members", {"id": self.shore_days, "person": tern, "role": "add"})[0])
        garden = os.path.join(self.home.root, "Garden")
        self.assertEqual(1, self.post(self.tern, "/add", {"id": self.shore_days, "folder": garden})[1]["added"])
        path = self.published(visibility="unlisted")
        self.assertEqual(3, self.open(path + "/data").get_json()["count"], "the member's folder is not made public")
        self.assertEqual(404, self.open(path + "/i/4").status_code)
        family = self.warden.get("/library/api/albums/one", base_url=REMOTE, query_string={"id": str(self.shore_days)})
        self.assertGreater(family.get_json()["count"], 3, "family see the member's addition")

    def test_the_editor_says_the_link_shows_fewer_and_the_owner_adding_a_members_item_puts_it_on(self):
        tern = next(person["id"] for person in accounts.people(self.accounts) if person["login"] == "tern")
        self.assertEqual(200, self.post(self.warden, "/members", {"id": self.shore_days, "person": tern, "role": "add"})[0])
        garden = os.path.join(self.home.root, "Garden")
        rose = self.ids["Garden/rose.jpg"]

        def added(person, **body):
            reply = self.post(person, "/add", dict(body, id=self.shore_days))[1]
            return reply["added"], reply["taken"]
        self.assertEqual(1, self.post(self.tern, "/add", {"id": self.shore_days, "photos": [rose]})[1]["added"])
        path = self.published(visibility="unlisted")
        self.assertEqual((3, 4), (self.link()["count"], self.link()["of"]), "the editor is told the link shows 3 of 4")
        self.assertEqual((0, 0), added(self.tern, folder=self.shore),
                         "a member adding the owner's folder again takes nothing")
        self.assertEqual((0, 1), added(self.warden, photos=[rose]))
        self.assertEqual((4, 4), (self.link()["count"], self.link()["of"]))
        self.assertEqual(4, self.open(path + "/data").get_json()["count"], "the owner's now: on the link")
        self.assertEqual(1, self.post(self.tern, "/add", {"id": self.shore_days, "folder": garden})[1]["added"])
        self.assertEqual((0, 1), added(self.warden, folder=garden),
                         "a folder a member added is taken over the same way")

    def test_a_request_in_flight_when_the_album_goes_back_to_family_answers_ended(self):
        path = self.published(visibility="unlisted")
        link = self.looked_up(path)
        self.album("edit", visibility="family")
        for asked in (lambda: share_links.about(data_dir(), link), lambda: share_links.picture(data_dir(), link, 1, ADDRESS),
                      lambda: share_links.download(data_dir(), link, ADDRESS)):
            with self.assertRaises(share_links.Ended):
                asked()

    def test_a_download_asks_again_before_each_picture_and_names_what_it_skips(self):
        path = self.published(visibility="unlisted")
        made = share_links.download(data_dir(), self.looked_up(path), ADDRESS)
        try:
            first = next(made)   # the first picture made and begun
            self.hide("dune.jpg", "pier.jpg", os.path.join("Rocks", "gull.jpg"))
            names, said = self.zipped(first + b"".join(made))
        finally:
            made.close()
        self.assertEqual(["0001.jpg", photos.NOT_INCLUDED], names)
        self.assertIn("0002.jpg", said)
        self.assertIn("0003.jpg", said)

    def test_a_download_whose_link_is_revoked_part_way_names_the_rest(self):
        path = self.published(visibility="unlisted")
        made = share_links.download(data_dir(), self.looked_up(path), ADDRESS)
        try:
            first = next(made)
            self.album("edit", visibility="family")
            names, said = self.zipped(first + b"".join(made))
        finally:
            made.close()
        self.assertEqual(["0001.jpg", photos.NOT_INCLUDED], names)
        self.assertIn("0003.jpg", said)

    def test_a_picture_that_fails_unexpectedly_is_named_in_the_note_not_the_stream_cut(self):
        path = self.published(visibility="unlisted")
        real, asked = photos.public_copy, []

        def failing(*args, **kwargs):
            asked.append(args)
            if len(asked) == 2:
                raise ValueError("a decoder's own surprise")
            return real(*args, **kwargs)
        with mock.patch.object(photos, "public_copy", failing):
            reply = self.public.get(path + "/download", base_url=REMOTE, headers=STRANGER, buffered=True)
        names, said = self.zipped(reply.get_data())
        self.assertEqual(["0001.jpg", "0003.jpg", photos.NOT_INCLUDED], names)
        self.assertIn("0002.jpg", said)

    def test_link_downloads_at_once_are_a_few_for_the_home(self):
        path = self.published(visibility="unlisted")
        link, made = self.looked_up(path), []
        try:
            for n in range(share_links.LINK_DOWNLOADS):
                made.append(share_links.download(data_dir(), link, "198.51.100.%d" % n))
            with self.assertRaises(share_links.TooMany):
                share_links.download(data_dir(), link, "198.51.100.99")
            made.pop().close()
            made.append(share_links.download(data_dir(), link, "198.51.100.99"))
        finally:
            for each in made:
                each.close()

    def test_a_picture_asked_with_the_pages_old_version_answers_409_so_the_page_reads_again(self):
        path = self.published(visibility="unlisted")
        old = self.open(path + "/data").get_json()["version"]
        self.add_photo("Shore/lantern.jpg", {})
        new = self.open(path + "/data").get_json()["version"]
        self.assertEqual(409, self.open("%s/t/1?v=%s" % (path, old)).status_code, "item 1 may be another photo now")
        self.assertEqual(409, self.open("%s/i/1?v=%s" % (path, old)).status_code)
        self.assertEqual(200, self.open("%s/t/1?v=%s" % (path, new)).status_code)

    def test_revoking_an_albums_link_from_public_links_sets_the_album_back_to_family(self):
        path = self.published(visibility="unlisted")
        listed = {s["id"]: s for s in self.warden.get("/library/api/shares", base_url=REMOTE).get_json()["shares"]}
        self.assertEqual((True, 3, None), (listed[self.link()["id"]]["album"], listed[self.link()["id"]]["count"],
                                           listed[self.link()["id"]]["expires_at"]),
                         "Admin's Sharing marks it, counts what it shows now, and it never expires")
        self.hide("dune.jpg")
        listed = {s["id"]: s for s in self.warden.get("/library/api/shares", base_url=REMOTE).get_json()["shares"]}
        self.assertEqual(2, listed[self.link()["id"]]["count"], "a photo hidden since: the count is the link's now")
        reply = self.warden.post("/library/api/shares/revoke", base_url=REMOTE, headers=SIGNED, json={"id": self.link()["id"]})
        self.assertEqual((200, 1), (reply.status_code, reply.get_json()["changed"]), reply.get_data(as_text=True))
        album = self.warden.get("/library/api/albums/one", base_url=REMOTE, query_string={"id": str(self.shore_days)}).get_json()
        self.assertEqual((True, "family", None), (album["published"], album["visibility"], album["link"]))
        self.assertEqual(410, self.open(path + "/data").status_code)
        self.assertEqual(200, self.album("edit", title="Shore days again")[0])
        self.assertIsNone(self.link(), "no new link the owner did not ask for")

    def test_a_passcode_typed_where_it_cannot_be_kept_is_refused_never_dropped(self):
        status, body = self.album("edit", visibility="passcode", passcode=PASSCODE)
        self.assertEqual((400, albums.PASSCODE_AT_PUBLISH), (status, body["error"]), "a draft keeps no passcode")
        status, body = self.album("publish", visibility="family", passcode=PASSCODE)
        self.assertEqual((400, albums.PASSCODE_AT_PUBLISH), (status, body["error"]), "family's album has no link")
        self.assertIsNone(self.link())
        path = self.published(visibility="passcode", passcode=PASSCODE)
        self.assertEqual(401, self.open(path + "/data").status_code)

    def test_a_passcode_albums_pictures_and_download_ask_the_pass_and_its_lock_holds(self):
        path = self.published(visibility="passcode", passcode=PASSCODE)
        for rest in ("/data", "/i/1", "/t/1", "/download"):
            self.assertEqual(401, self.open(path + rest).status_code, rest)
        for _ in range(share_links.PASSCODE_LIMIT.failures):
            wrong = self.public.post(path + "/passcode", base_url=REMOTE, headers=dict(STRANGER, **SIGNED),
                                     json={"passcode": "not-the-one"})
            self.assertEqual(401, wrong.status_code)
        right = self.public.post(path + "/passcode", base_url=REMOTE, headers=dict(STRANGER, **SIGNED),
                                 json={"passcode": PASSCODE})
        self.assertEqual(429, right.status_code, "locked: the right passcode too")

    def test_a_frozen_links_door_is_404_and_a_passcode_albums_door_is_kept(self):
        made = share_links.make(self.library, "warden", self.shore_days, passcode=PASSCODE)
        self.assertEqual(404, self.open(made["path"] + "/door").status_code, "a collection's link has no door")
        self.assertIsNone(self.open(made["path"] + "/data").headers.get("X-Share-Door"), "so its page asks none")
        path = self.published(visibility="passcode", passcode=PASSCODE)
        self.assertEqual("1", self.open(path + "/data").headers.get("X-Share-Door"))
        with mock.patch.object(photos, "public_copy", wraps=photos.public_copy) as copied:
            doors = [self.open(path + "/door") for _ in range(2)]
        self.assertEqual([200, 200], [door.status_code for door in doors])
        self.assertEqual(doors[0].data, doors[1].data)
        self.assertEqual(1, copied.call_count, "the door's picture is kept, as the grid's are")


if __name__ == "__main__":
    unittest.main()
