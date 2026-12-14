"""A stranger opens an album's link (Integration, I37; docs/plans/albums.md, cut 4, the threat model of
docs/plans/public-share-links.md): the admin publishes an album unlisted or with a passcode and gives its link; a
stranger at the public door sees the album as it is now, never as it was: a photo hidden after publishing drops at once,
a photo dropped into its folder appears, an item past the end is 404. Its page is told the album's own words and item
numbers, never a person, a name, a path, a file name or an id. Unpublished or back to family it answers 410; a passcode
album asks one (its door's cover a few pixels), a new passcode keeps the address. Download is one ZIP of stripped
pictures named by number, one at a time from one address, 404 when the album's Download is off. Each in a home of its
own through Flask's test client; fictional names only.
"""
import io
import os
import sys
import unittest
import zipfile

from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import photo_rows  # noqa: E402
from test_a_person_keeps_collections import Collections  # noqa: E402
from test_a_stranger_opens_a_public_link import STRANGER, jpeg_full_of_metadata, markers  # noqa: E402
from test_the_remote_door import REMOTE, SIGNED  # noqa: E402

from tagpup.services import settings as library_settings  # noqa: E402
from tagpup.services import share_links  # noqa: E402
from tagpup.config import data_dir  # noqa: E402
from tagpup.core.result import NotFound  # noqa: E402

PASSCODE = "harbor-lights"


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
        self.assertEqual((400, share_links.PASSCODE_NEEDED), (status, body["error"]))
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


if __name__ == "__main__":
    unittest.main()
