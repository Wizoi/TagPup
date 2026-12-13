"""A person keeps collections (Integration, I32; docs/plans/collections.md, cut 2): photos and folders they mark, by name,
in one library, through the routes at the remote door and at this PC, each in a home of its own through Flask's test
client. Two tabs adding the same photo, and rapid clicks on Add, keep one item; a photo deleted drops out; a folder
renamed outside the app shows missing, with Remove; another library holds its own; another person's id is 404 with the
body of one that is not there; a viewer makes one; a photo under the hidden tag is withheld from a viewer inside their
collection, held or through a folder; this PC keeps them as the admin's, and refuses with a sentence when there is no
admin. Rows are seeded as the indexer stores them (tests/photo_rows.py); fictional names only.

A person hearts photos into their own Favorites (docs/plans/favorites.md): two people hearting one photo each see their
own; heart, unheart and heart again, rapid hearts one item; Favorites listed first; renamed, the next heart makes a new
one; deleted, nothing is hearted; a hidden-tag photo is not hearted by a viewer.
"""
import os
import shutil
import sys
import unittest
from unittest import mock

from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import photo_rows  # noqa: E402
from test_the_remote_door import REMOTE, SIGNED  # noqa: E402
from test_this_pc_acts_as_its_owner import LOCAL, ThisPCActsAsItsOwner  # noqa: E402

from tagpup import config  # noqa: E402
from tagpup.core import paths, validation  # noqa: E402
from tagpup.services import accounts, collections  # noqa: E402
from tagpup.services import faces as faces_service  # noqa: E402
from tagpup.services import roots as roots_service  # noqa: E402
from tagpup.services import settings as library_settings  # noqa: E402
from tagpup.store import collections as store_collections  # noqa: E402
from tagpup.store import db  # noqa: E402
from tagpup.store import photos as store_photos  # noqa: E402
from tagpup.store import roots as store_roots  # noqa: E402

JUNE = {"EXIF:DateTimeOriginal": "2020:06:14 10:00:00"}
MAY = {"EXIF:DateTimeOriginal": "2020:05:01 10:00:00"}


class Collections(ThisPCActsAsItsOwner):
    def setUp(self):
        super().setUp()
        self.wren, _ = self.signed_in("wren")
        self.ids = {name: self.add_photo(name, tags) for name, tags in (
            ("Shore/dune.jpg", JUNE), ("Shore/pier.jpg", MAY), ("Shore/Rocks/gull.jpg", {}),
            ("Shore/vault.jpg", dict(JUNE, **{"XMP:Subject": ["Private"]})), ("Garden/rose.jpg", {}))}
        self.shore = os.path.join(self.home.root, "Shore")

    def add_photo(self, name, metadata):
        path = os.path.join(self.home.root, *name.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        Image.new("RGB", (40, 20)).save(path)
        conn = db.connect(self.library.path)
        try:
            photo_id = photo_rows.add_read(conn, path, metadata)
            conn.commit()
        finally:
            conn.close()
        return photo_id

    def post(self, client, rule, body, base_url=REMOTE, library="library"):
        reply = client.post("/%s/api/collections%s" % (library, rule), base_url=base_url, headers=SIGNED, json=body)
        return reply.status_code, reply.get_json()

    def get(self, client, rule="", base_url=REMOTE, library="library", **query):
        reply = client.get("/%s/api/collections%s" % (library, rule), base_url=base_url, query_string=query)
        return reply.status_code, reply.get_json()

    def made(self, client, name, base_url=REMOTE, library="library"):
        status, body = self.post(client, "/create", {"name": name}, base_url, library)
        self.assertEqual(200, status, body)
        return body["id"]

    def rooted(self):
        """The library's root `shore`, at Shore: its rows become `@shore/...`."""
        machine = roots_service.Machine(config.machine_roots, config.add_machine_root, config.machine_roots_path)
        made = roots_service.set_root(self.library, "shore", self.shore, machine, apply=True)
        self.assertIsNone(made.refused, made.refused)

    def moved(self, folder, to):
        """The rows of the photos under `folder` moved under `to`, as a move outside the app is synced."""
        conn = db.connect(self.library.path)
        try:
            rows = [path for (path,) in conn.execute("SELECT path FROM photos")]
            moved = {store_roots.from_row(conn, row): None for row in rows}
            moved = {path: to + path[len(folder):] for path in moved if path.lower().startswith(folder.lower() + os.sep)}
            self.assertEqual(len(moved), store_photos.move_rows_in(conn, moved)[0])
            conn.commit()
        finally:
            conn.close()

    def opened(self, client, collection_id, base_url=REMOTE):
        status, body = self.get(client, "/photos", base_url, id=str(collection_id))
        self.assertEqual(200, status, body)
        return body


class APersonKeepsCollections(Collections):
    def test_two_tabs_and_rapid_clicks_adding_the_same_photo_keep_one_item(self):
        beach = self.made(self.wren, "Beach")
        replies = [self.post(self.wren, "/add", {"id": beach, "photos": [self.ids["Shore/dune.jpg"]]}) for _ in range(5)]
        self.assertEqual([1, 0, 0, 0, 0], [body["added"] for _status, body in replies], "one item, the rest already kept")
        self.assertEqual([self.ids["Shore/dune.jpg"]], self.opened(self.wren, beach)["ids"])

    def test_photos_are_in_the_views_order_and_a_deleted_photo_drops_out(self):
        beach = self.made(self.wren, "Beach")
        ids = [self.ids[name] for name in ("Garden/rose.jpg", "Shore/dune.jpg", "Shore/pier.jpg")]
        self.assertEqual(3, self.post(self.wren, "/add", {"id": beach, "photos": ids})[1]["added"])
        self.assertEqual([self.ids["Shore/pier.jpg"], self.ids["Shore/dune.jpg"], self.ids["Garden/rose.jpg"]],
                         self.opened(self.wren, beach)["ids"], "by Date Taken, the undated after")
        store_photos.forget_photo(self.library.path, os.path.join(self.home.root, "Shore", "dune.jpg"))
        found = self.opened(self.wren, beach)
        self.assertEqual([self.ids["Shore/pier.jpg"], self.ids["Garden/rose.jpg"]], found["ids"])
        self.assertEqual(set(found["ids"]), set(found["held"]))
        listed = self.get(self.wren)[1]["collections"]
        self.assertEqual([("Beach", 2, self.ids["Shore/pier.jpg"])], [(c["name"], c["count"], c["cover"]["id"]) for c in listed])

    def test_a_folder_is_live_and_once_renamed_shows_missing_with_remove(self):
        shore = self.made(self.wren, "Shore")
        self.assertEqual(1, self.post(self.wren, "/add", {"id": shore, "folder": self.shore})[1]["added"])
        self.assertEqual(0, self.post(self.wren, "/add", {"id": shore, "folder": self.shore.upper()})[1]["added"],
                         "the same folder in another spelling")
        found = self.opened(self.wren, shore)
        self.assertEqual({self.ids[n] for n in ("Shore/dune.jpg", "Shore/pier.jpg", "Shore/Rocks/gull.jpg")}, set(found["ids"]),
                         "its subfolders too; the Private photo withheld from a viewer")
        self.assertEqual([("Shore", 3, False)], [(f["name"], f["count"], f["missing"]) for f in found["folders"]])
        self.assertEqual(1, self.post(self.wren, "/add", {"id": shore, "photos": [self.ids["Shore/dune.jpg"]]})[1]["added"])
        self.assertEqual([], self.opened(self.wren, shore)["held"],
                         "a photo item the folder holds too is there through the folder: Remove is the folder's")
        asked = ",".join(str(self.ids[n]) for n in ("Shore/Rocks/gull.jpg", "Shore/dune.jpg", "Garden/rose.jpg"))
        listed, held = self.get(self.wren)[1]["collections"], self.get(self.wren, photos=asked)[1]["collections"]
        self.assertEqual([(3, 2, self.ids["Shore/pier.jpg"])],
                         [(c["count"], h["holding"], c["cover"]["id"]) for c, h in zip(listed, held)],
                         "a photo item under the folder counted once; a selected photo held through the folder")
        self.assertEqual([{"id", "name", "holding", "favorites"}], [set(h) for h in held],
                         "the panel's light read: nothing counted, no cover")
        self.assertEqual([(shore, 0)], [(h["id"], h["holding"]) for h in self.get(self.wren, photos="")[1]["collections"]],
                         "the panel with nothing selected: the names alone")
        later = self.add_photo("Shore/kite.jpg", {})
        self.assertIn(later, self.opened(self.wren, shore)["ids"], "what the folder holds now")
        self.moved(self.shore, os.path.join(self.home.root, "Coast"))
        found = self.opened(self.wren, shore)
        self.assertEqual(([self.ids["Shore/dune.jpg"]], [True]), (found["ids"], [f["missing"] for f in found["folders"]]),
                         "a photo item follows its id; the folder does not follow")
        self.assertEqual([self.ids["Shore/dune.jpg"]], found["held"], "out of the folder now: its own Remove")
        self.assertEqual(1, self.post(self.wren, "/remove", {"id": shore, "item": found["folders"][0]["item"]})[1]["removed"])
        self.assertEqual([], self.opened(self.wren, shore)["folders"])
        status, body = self.post(self.wren, "/add", {"id": shore, "folder": self.shore})
        self.assertEqual((400, collections.NOTHING_THERE), (status, body["error"]))

    def test_a_folder_under_a_root_that_moves_to_a_new_first_place_is_still_one_item(self):
        self.rooted()
        shore = self.made(self.wren, "Shore")
        self.assertEqual(1, self.post(self.wren, "/add", {"id": shore, "folder": self.shore})[1]["added"])
        copy = os.path.join(self.home.root, "Copy", "Shore")
        shutil.copytree(self.shore, copy)
        config.set_location("shore", copy)   # the root's new first place; the old one kept after it
        self.assertEqual(0, self.post(self.wren, "/add", {"id": shore, "folder": copy})[1]["added"], "the same folder")
        found = self.opened(self.wren, shore)
        self.assertEqual([("@shore", copy, 3, False)], [(f["item"], f["folder"], f["count"], f["missing"]) for f in found["folders"]])
        self.assertEqual(1, self.post(self.wren, "/remove", {"id": shore, "item": "@shore"})[1]["removed"])
        self.assertEqual([], self.opened(self.wren, shore)["folders"])

    def test_a_viewer_removes_a_folder_outside_the_roots_that_the_library_no_longer_offers(self):
        self.rooted()
        garden = self.made(self.wren, "Garden")
        folder = os.path.join(self.home.root, "Garden")
        self.assertEqual(1, self.post(self.wren, "/add", {"id": garden, "folder": folder})[1]["added"])
        removed = faces_service.remove_folder(self.library, folder)   # the admin's Remove from library
        self.assertEqual(1, removed.details["photos_removed"], removed.details)
        status, body = self.post(self.wren, "/add", {"id": garden, "folder": folder})
        self.assertEqual(403, status, "the door no longer offers the folder: %s" % body)
        found = self.opened(self.wren, garden)
        self.assertEqual([True], [f["missing"] for f in found["folders"]])
        status, body = self.post(self.wren, "/remove", {"id": garden, "item": found["folders"][0]["item"]})
        self.assertEqual((200, 1), (status, body.get("removed")), body)

    def test_another_library_holds_its_own_and_another_persons_id_is_404_as_none(self):
        theirs = self.made(self.warden, "Heron's")
        mine = self.made(self.wren, "Beach")
        meadow = self.made(self.warden, "Meadow walk", library="meadow")
        nobody = self.get(self.wren, "/photos", id=str(meadow + 1000))
        for asked in (theirs, meadow):
            self.assertEqual(nobody, self.get(self.wren, "/photos", id=str(asked)), "the same 404 as one not there")
            self.assertEqual(404, self.post(self.wren, "/add", {"id": asked, "photos": [self.photo_id]})[0])
            self.assertEqual(404, self.post(self.wren, "/rename", {"id": asked, "name": "Mine now"})[0])
            self.assertEqual(404, self.post(self.wren, "/delete", {"id": asked})[0])
        self.assertEqual(404, nobody[0])
        self.assertEqual(["Heron's"], [c["name"] for c in self.get(self.warden)[1]["collections"]], "this library's alone")
        self.assertEqual(["Meadow walk"], [c["name"] for c in self.get(self.warden, library="meadow")[1]["collections"]])
        self.assertEqual(["Beach"], [c["name"] for c in self.get(self.wren)[1]["collections"]], "the admin's are not hers")
        self.assertEqual(404, self.get(self.warden, "/photos", id=str(mine))[0], "private even from the admin")

    def test_a_viewer_names_renames_and_deletes_their_own(self):
        beach = self.made(self.wren, "Beach")
        status, body = self.post(self.wren, "/create", {"name": " beach "})
        self.assertEqual((400, collections.TAKEN % "beach"), (status, body["error"]))
        self.assertEqual(400, self.post(self.wren, "/create", {"name": "   "})[0])
        self.assertEqual(1, self.post(self.wren, "/rename", {"id": beach, "name": "Dunes"})[1]["changed"])
        self.assertEqual(beach, self.get(self.wren)[1]["collections"][0]["id"], "a rename keeps its id")
        self.assertEqual(1, self.post(self.wren, "/delete", {"id": str(beach)})[1]["changed"])
        self.assertEqual([], self.get(self.wren)[1]["collections"])

    def test_a_private_photo_is_withheld_from_a_viewer_inside_their_collection(self):
        vault = self.ids["Shore/vault.jpg"]
        self.assertIsNone(library_settings.change(self.library, {library_settings.HIDDEN_TAG: "Private"}).refused)
        beach = self.made(self.wren, "Beach")
        self.assertEqual(0, self.post(self.wren, "/add", {"id": beach, "photos": [vault]})[1]["added"],
                         "as a photo the library lacks")
        self.assertEqual(1, self.post(self.wren, "/add", {"id": beach, "folder": self.shore})[1]["added"])
        # Kept before the tag hid it: seeded as the service writes it.
        self.assertEqual(1, collections.add(self.library, "wren", beach, [vault])["added"])
        found = self.opened(self.wren, beach)
        self.assertNotIn(vault, found["ids"] + found["held"])
        self.assertEqual(3, found["folders"][0]["count"])
        listed = self.get(self.wren)[1]["collections"][0]
        self.assertEqual((3, 0), (listed["count"], self.get(self.wren, photos=str(vault))[1]["collections"][0]["holding"]))
        self.assertNotEqual(vault, listed["cover"]["id"])
        mine = self.made(self.tern, "Tern's")
        self.assertEqual(1, self.post(self.tern, "/add", {"id": mine, "photos": [vault]})[1]["added"], "a contributor sees it")

    def test_a_viewers_collection_of_twelve_thousand_photos_opens(self):
        """More ids than one statement may bind (about 11,000 with the hidden tag's arms): each read in batches."""
        self.assertIsNone(library_settings.change(self.library, {library_settings.HIDDEN_TAG: "Private"}).refused)
        beach = self.made(self.wren, "Beach")
        kept = [self.ids["Shore/dune.jpg"]] + list(range(10_000_000, 10_012_000))   # the rest deleted since

        def seeded(conn):   # as the service writes the items of a photo it saw then
            return store_collections.add_photos(conn, beach, kept, "2026-12-12T10:00:00+00:00")
        self.assertEqual(len(kept), store_collections.write(collections.file_of(self.library), seeded))
        self.assertEqual([self.ids["Shore/dune.jpg"]], self.opened(self.wren, beach)["ids"])

    def test_a_name_or_an_id_out_of_bounds_is_refused_with_a_sentence(self):
        beach = self.made(self.wren, "Beach")
        for name in ("Dune" + chr(0x200b), "Dune" + chr(0x7f), chr(0x202e) + "enuD", "x" * 81):
            status, body = self.post(self.wren, "/create", {"name": name})
            self.assertEqual((400, validation.problem("collection name", name)), (status, body["error"]), repr(name))
        self.assertEqual(404, self.post(self.wren, "/add", {"id": 2 ** 63, "photos": [self.photo_id]})[0])
        self.assertEqual(404, self.get(self.wren, "/photos", id=str(2 ** 64))[0])
        self.assertEqual(400, self.post(self.wren, "/add", {"id": beach, "photos": [2 ** 63]})[0])
        self.assertEqual(400, self.post(self.wren, "/remove", {"id": beach, "photos": [-1]})[0])

    def test_a_viewer_adding_a_folder_of_hidden_photos_alone_is_told_what_an_empty_folder_is(self):
        self.assertIsNone(library_settings.change(self.library, {library_settings.HIDDEN_TAG: "Private"}).refused)
        self.add_photo("Vault/locket.jpg", {"XMP:Subject": ["Private"]})
        beach = self.made(self.wren, "Beach")
        empty = {"success": False, "error": collections.NOTHING_THERE}
        self.assertEqual((400, empty), self.post(self.wren, "/add", {"id": beach, "folder": os.path.join(self.home.root, "Vault")}))
        mine = self.made(self.tern, "Tern's")
        self.assertEqual(1, self.post(self.tern, "/add", {"id": mine, "folder": os.path.join(self.home.root, "Vault")})[1]["added"],
                         "a contributor sees it")

    def test_the_caps_refuse_with_a_sentence_and_write_nothing(self):
        with mock.patch.object(collections, "MOST_COLLECTIONS", 1), mock.patch.object(collections, "MOST_ITEMS", 2):
            beach = self.made(self.wren, "Beach")
            status, body = self.post(self.wren, "/create", {"name": "Dunes"})
            self.assertEqual((400, collections.TOO_MANY % 1), (status, body["error"]))
            self.assertEqual(1, self.post(self.wren, "/add", {"id": beach, "photos": [self.ids["Shore/dune.jpg"]]})[1]["added"])
            three = [self.ids[name] for name in ("Shore/dune.jpg", "Shore/pier.jpg", "Garden/rose.jpg")]
            status, body = self.post(self.wren, "/add", {"id": beach, "photos": three})
            self.assertEqual((400, collections.FULL % 2), (status, body["error"]))
            self.assertEqual([self.ids["Shore/dune.jpg"]], self.opened(self.wren, beach)["held"], "nothing of the refused add")
            self.made(self.tern, "Tern's")   # another person's count is their own


class APersonHeartsFavorites(Collections):
    def heart(self, client, ids, on=True):
        status, body = self.post(client, "/favorite", {"ids": ids, "on": on})
        self.assertEqual(200, status, body)
        return body["changed"], body["hearted"]

    def hearted(self, client, ids):
        status, body = self.get(client, "/favorites", ids=",".join(map(str, ids)))
        self.assertEqual(200, status, body)
        return body["hearted"]

    def test_two_people_heart_the_same_photo_and_each_sees_only_their_own(self):
        dune, pier = self.ids["Shore/dune.jpg"], self.ids["Shore/pier.jpg"]
        self.assertEqual([], self.hearted(self.wren, [dune, pier]), "no Favorites yet: none hearted, nothing made")
        self.assertEqual([], self.get(self.wren)[1]["collections"])
        self.assertEqual((1, [dune]), self.heart(self.wren, [dune]))
        self.assertEqual((2, [dune, pier]), self.heart(self.warden, [dune, pier]))
        self.assertEqual([dune], self.hearted(self.wren, [pier, dune]))
        self.assertEqual([pier, dune], self.hearted(self.warden, [pier, dune]), "in the order asked")
        mine, theirs = self.get(self.wren)[1]["collections"], self.get(self.warden)[1]["collections"]
        self.assertEqual([(collections.FAVORITES, 1, True)], [(c["name"], c["count"], c["favorites"]) for c in mine])
        self.assertEqual([2], [c["count"] for c in theirs])
        self.assertNotEqual(mine[0]["id"], theirs[0]["id"], "a Favorites each")
        self.assertEqual((1, []), self.heart(self.wren, [dune], on=False))
        self.assertEqual([pier, dune], self.hearted(self.warden, [pier, dune]), "theirs untouched")

    def test_heart_unheart_and_heart_again_and_rapid_hearts_keep_one_item(self):
        dune = self.ids["Shore/dune.jpg"]
        self.made(self.wren, "Apples")
        replies = [self.heart(self.wren, [dune]) for _ in range(4)]
        self.assertEqual([(1, [dune])] + [(0, [dune])] * 3, replies, "one item, the rest already hearted")
        self.assertEqual((1, []), self.heart(self.wren, [dune], on=False))
        self.assertEqual((0, []), self.heart(self.wren, [dune], on=False), "unhearted already")
        self.assertEqual((1, [dune]), self.heart(self.wren, [dune]))
        listed = self.get(self.wren)[1]["collections"]
        self.assertEqual([collections.FAVORITES, "Apples"], [c["name"] for c in listed], "Favorites first")
        self.assertEqual([(collections.FAVORITES, True), ("Apples", False)],
                         [(c["name"], c["favorites"]) for c in self.get(self.wren, photos="")[1]["collections"]],
                         "the light read's too, as the phone's Favorites tile finds it")
        self.assertEqual([dune], self.opened(self.wren, listed[0]["id"])["ids"], "a collection like any other")

    def test_renamed_the_next_heart_makes_a_new_favorites_and_deleted_nothing_is_hearted(self):
        dune, pier = self.ids["Shore/dune.jpg"], self.ids["Shore/pier.jpg"]
        self.heart(self.wren, [dune])
        first = self.get(self.wren)[1]["collections"][0]["id"]
        self.assertEqual(1, self.post(self.wren, "/rename", {"id": first, "name": "Best of June"})[1]["changed"])
        self.assertEqual([], self.hearted(self.wren, [dune]), "a plain collection now")
        self.assertEqual((1, [pier]), self.heart(self.wren, [pier]))
        listed = {c["name"]: c for c in self.get(self.wren)[1]["collections"]}
        self.assertEqual({"Best of June": (1, False), collections.FAVORITES: (1, True)},
                         {name: (c["count"], c["favorites"]) for name, c in listed.items()})
        self.assertEqual(1, self.post(self.wren, "/delete", {"id": listed[collections.FAVORITES]["id"]})[1]["changed"])
        self.assertEqual([], self.hearted(self.wren, [dune, pier]))
        self.assertEqual((0, []), self.heart(self.wren, [pier], on=False), "no Favorites: nothing made to take from")
        self.assertEqual(["Best of June"], [c["name"] for c in self.get(self.wren)[1]["collections"]])

    def test_a_photo_there_through_a_folder_stays_hearted_and_a_heart_adding_nothing_makes_nothing(self):
        dune, gull = self.ids["Shore/dune.jpg"], self.ids["Shore/Rocks/gull.jpg"]
        self.assertEqual((0, []), self.heart(self.wren, [10_000_000]), "a photo the library lacks")
        self.assertEqual([], self.get(self.wren)[1]["collections"], "no empty Favorites left behind")
        self.heart(self.wren, [dune])
        favorites = self.get(self.wren)[1]["collections"][0]["id"]
        self.assertEqual(1, self.post(self.wren, "/add", {"id": favorites, "folder": self.shore})[1]["added"])
        self.assertEqual([dune, gull], self.hearted(self.wren, [dune, gull]), "Add this folder to Favorites hearts its photos")
        self.assertEqual((1, [dune]), self.heart(self.wren, [dune], on=False),
                         "taken out as a photo, still there through the folder: the reply says so")
        self.assertEqual((0, [gull]), self.heart(self.wren, [gull], on=False))

    def test_a_name_that_folds_to_favorites_only_outside_ascii_is_not_favorites(self):
        lookalike = "Favorite" + chr(0x17f)   # a long s: Python's casefold makes it "favorites", SQLite's NOCASE does not
        self.made(self.wren, lookalike)
        self.heart(self.wren, [self.ids["Shore/dune.jpg"]])
        listed = self.get(self.wren)[1]["collections"]
        self.assertEqual([(collections.FAVORITES, True), (lookalike, False)], [(c["name"], c["favorites"]) for c in listed])

    def test_a_viewer_does_not_heart_a_hidden_photo_and_a_bad_ask_is_refused(self):
        vault, dune = self.ids["Shore/vault.jpg"], self.ids["Shore/dune.jpg"]
        self.assertIsNone(library_settings.change(self.library, {library_settings.HIDDEN_TAG: "Private"}).refused)
        self.assertEqual((1, [dune]), self.heart(self.wren, [vault, dune]), "as a photo the library lacks")
        self.assertEqual((1, [vault]), self.heart(self.tern, [vault]), "a contributor sees it")
        for body in ({"ids": [dune], "on": "yes"}, {"ids": [-1], "on": True}, {"ids": dune, "on": True}, {"on": True}):
            self.assertEqual(400, self.post(self.wren, "/favorite", body)[0], body)
        self.assertEqual(400, self.get(self.wren, "/favorites", ids="dune")[0])

    def test_a_collection_of_many_photos_and_folders_is_listed_making_each_paths_key_once(self):
        """Listing asks of each photo item whether a folder item holds it: each folder's key made once, each photo's
        once, never one for each pair (50 folders and 20,000 photo items took 3.2 s so)."""
        beach = self.made(self.wren, "Beach")
        self.assertEqual(4, self.post(self.wren, "/add", {"id": beach, "photos": sorted(self.ids.values())})[1]["added"], "the Private one withheld")
        for folder in ("Shore", os.path.join("Shore", "Rocks"), "Garden"):
            self.assertEqual(1, self.post(self.wren, "/add", {"id": beach, "folder": os.path.join(self.home.root, folder)})[1]["added"])
        with mock.patch.object(paths, "key", wraps=paths.key) as made:
            listed = collections.listed(self.library, "wren")["collections"]
        self.assertEqual([5], [kept["count"] for kept in listed], "the Private one too: nothing withheld here")
        self.assertLessEqual(made.call_count, 2 * (3 + 4), "keys made in step with the 3 folders and 4 photos, not their pairs")

    def test_a_first_write_refused_leaves_the_home_readable(self):
        """The home's first collections write, refused inside its transaction, leaves a file of no schema behind: read
        as nothing kept yet, never as a file of another version (503 for every read of the home)."""
        self.assertEqual(404, self.post(self.wren, "/rename", {"id": 7, "name": "Dunes"})[0], "a stale id")
        self.assertTrue(os.path.isfile(collections.file_of(self.library)), "the refused write made the file")
        self.assertEqual((200, []), (lambda status, body: (status, body.get("collections")))(*self.get(self.wren)))
        self.assertEqual(200, self.get(self.wren, photos=str(self.ids["Shore/dune.jpg"]))[0])
        beach = self.made(self.wren, "Beach")
        self.assertEqual([beach], [c["id"] for c in self.get(self.wren)[1]["collections"]], "the next write makes it whole")

    def test_this_pc_keeps_them_as_the_admins_and_refuses_with_no_admin(self):
        made = self.made(self.local, "Kept here", base_url=LOCAL)
        self.assertEqual([made], [c["id"] for c in self.get(self.warden)[1]["collections"]], "the admin's, signed in away")
        self.gone()
        accounts._owner_kept.clear()   # the lookup kept OWNER_KEPT seconds: a new process, as a restart
        status, body = self.get(self.local, base_url=LOCAL)
        self.assertEqual((400, collections.NO_ONE), (status, body["error"]))


if __name__ == "__main__":
    unittest.main()
