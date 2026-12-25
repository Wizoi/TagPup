"""A person keeps collections (Integration, I32; docs/plans/collections.md, cut 2): photos and folders they mark, by name,
in one library, through the routes at the remote door and at this PC, each in a home of its own through Flask's test
client. Two tabs adding the same photo, and rapid clicks on Add, keep one item; a photo deleted drops out; a folder
renamed outside the app shows missing, with Remove; another library holds its own; another person's id is 404 with the
body of one that is not there; one open is shown newest first when asked, with the cloud of the tags on its photos, and
narrowed to one of them; a viewer makes one; a photo under the hidden tag is withheld from a viewer inside their
collection, held or through a folder; this PC keeps them as the admin's, and refuses with a sentence when there is no
admin. Rows are seeded as the indexer stores them (tests/photo_rows.py); fictional names only.

A person hearts photos into their own Favorites (docs/plans/favorites.md): two people hearting one photo each see their
own; heart, unheart and heart again, rapid hearts one item; Favorites listed first; renamed, the next heart makes a new
one; deleted, nothing is hearted; a hidden-tag photo is not hearted by a viewer.
"""
import json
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
from tagpup.core.library import Library  # noqa: E402
from tagpup.services import accounts, albums, collections  # noqa: E402
from tagpup.services import faces as faces_service  # noqa: E402
from tagpup.services import roots as roots_service  # noqa: E402
from tagpup.services import settings as library_settings  # noqa: E402
from tagpup.store import collections as store_collections  # noqa: E402
from tagpup.store import db  # noqa: E402
from tagpup.store import photos as store_photos  # noqa: E402
from tagpup.store import roots as store_roots  # noqa: E402
from tagpup.store import taxonomy  # noqa: E402

JUNE = {"EXIF:DateTimeOriginal": "2020:06:14 10:00:00"}
#: The collections file's tables as version 2 wrote them (the public links added), written out as they were: an old
#: file is made from these, never from the code's current schema, so an upgrade step it lacks is tested whole.
VERSION_2 = (
    """CREATE TABLE collections (id INTEGER PRIMARY KEY AUTOINCREMENT, owner TEXT NOT NULL, library TEXT NOT NULL,
           name TEXT NOT NULL, created TEXT NOT NULL, changed TEXT NOT NULL)""",
    "CREATE UNIQUE INDEX collections_by_owner ON collections(owner, library, name COLLATE NOCASE)",
    """CREATE TABLE items (collection_id INTEGER NOT NULL, kind TEXT NOT NULL CHECK (kind IN ('photo', 'folder')),
           photo_id INTEGER NOT NULL DEFAULT 0, folder TEXT NOT NULL DEFAULT '' COLLATE %s, added TEXT NOT NULL,
           position INTEGER NOT NULL, PRIMARY KEY (collection_id, kind, photo_id, folder)) WITHOUT ROWID""" % paths.COLLATE,
    """CREATE TABLE shares (id INTEGER PRIMARY KEY AUTOINCREMENT, token_hash TEXT NOT NULL UNIQUE,
           collection_id INTEGER NOT NULL, made_by TEXT NOT NULL, made_at TEXT NOT NULL, expires_at TEXT,
           revoked_at TEXT, passcode_hash TEXT, download INTEGER NOT NULL DEFAULT 0,
           captions INTEGER NOT NULL DEFAULT 0, dates INTEGER NOT NULL DEFAULT 0, show_name INTEGER NOT NULL DEFAULT 1,
           clips INTEGER NOT NULL DEFAULT 0, title TEXT NOT NULL DEFAULT '', updated_at TEXT)""",
    "CREATE INDEX shares_by_collection ON shares(collection_id)",
    """CREATE TABLE share_items (share_id INTEGER NOT NULL, n INTEGER NOT NULL, photo_id INTEGER NOT NULL,
           document_id TEXT NOT NULL, PRIMARY KEY (share_id, n)) WITHOUT ROWID""",
)
#: Version 4's: 3's members and who added each item, 4's albums and shelves (an album's link_share_id, never set then).
VERSION_4 = VERSION_2 + (
    "ALTER TABLE items ADD COLUMN added_by TEXT NOT NULL DEFAULT ''",
    """CREATE TABLE collection_members (collection_id INTEGER NOT NULL, login TEXT NOT NULL,
           role TEXT NOT NULL CHECK (role IN ('view', 'add')), added TEXT NOT NULL,
           PRIMARY KEY (collection_id, login)) WITHOUT ROWID""",
    "CREATE INDEX members_by_login ON collection_members(login, collection_id)",
    """CREATE TABLE albums (collection_id INTEGER PRIMARY KEY, title TEXT NOT NULL, description TEXT NOT NULL DEFAULT '',
           cover_id INTEGER, header_id INTEGER, header_y INTEGER NOT NULL DEFAULT 50,
           header_style TEXT NOT NULL DEFAULT 'full' CHECK (header_style IN ('full', 'fade', 'color')),
           visibility TEXT NOT NULL DEFAULT 'family' CHECK (visibility IN ('family', 'unlisted', 'passcode')),
           slideshow INTEGER NOT NULL DEFAULT 1, people INTEGER NOT NULL DEFAULT 1, download INTEGER NOT NULL DEFAULT 1,
           published_at TEXT, changed TEXT NOT NULL, link_share_id INTEGER)""",
    """CREATE TABLE shelves (id INTEGER PRIMARY KEY AUTOINCREMENT, library TEXT NOT NULL, name TEXT NOT NULL,
           position INTEGER NOT NULL)""",
    "CREATE UNIQUE INDEX shelves_by_name ON shelves(library, name COLLATE NOCASE)",
    """CREATE TABLE album_shelves (collection_id INTEGER NOT NULL, shelf_id INTEGER NOT NULL, position INTEGER NOT NULL,
           PRIMARY KEY (collection_id, shelf_id)) WITHOUT ROWID""",
    "CREATE INDEX album_shelves_by_shelf ON album_shelves(shelf_id, position)",
)


def as_version(path, tables, version):
    """The collections file at `path` made again as one of `version` holds it: `tables` (written out as that version
    wrote them), its rows carried over in the columns both have, a table that version had not dropped."""
    conn = db.connect(path)
    try:
        names = [name for (name,) in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
                 if not name.startswith("sqlite_")]
        for (index,) in conn.execute("SELECT name FROM sqlite_master WHERE type = 'index' AND sql IS NOT NULL").fetchall():
            conn.execute("DROP INDEX %s" % index)
        for name in names:
            conn.execute("ALTER TABLE %s RENAME TO old_%s" % (name, name))
        for statement in tables:
            conn.execute(statement)
        for name in names:
            kept = {row[1] for row in conn.execute("PRAGMA table_info(%s)" % name)}
            columns = ", ".join(row[1] for row in conn.execute("PRAGMA table_info(old_%s)" % name) if row[1] in kept)
            if columns:
                conn.execute("INSERT INTO %s (%s) SELECT %s FROM old_%s" % (name, columns, columns, name))
            conn.execute("DROP TABLE old_%s" % name)
        conn.execute("PRAGMA user_version = %d" % version)
        conn.commit()
    finally:
        conn.close()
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
        self.assertEqual(found["ids"], found["held"],
                         "the photos a collection open lists, in the views' order as its slideshow shows them, not as added")
        listed = self.get(self.wren)[1]["collections"]
        self.assertEqual([("Beach", 2, self.ids["Shore/pier.jpg"])], [(c["name"], c["count"], c["cover"]["id"]) for c in listed])

    def test_one_open_newest_first_its_cloud_and_narrowed_to_a_tag_of_it(self):
        conn = db.connect(self.library.path)
        try:
            taxonomy.add_path(conn, "Trips/Coast")
            conn.commit()
        finally:
            conn.close()
        early, late = (self.add_photo("Coast/%s.jpg" % name, {"EXIF:DateTimeOriginal": taken, "XMP:Subject": ["Trips/Coast"]})
                       for name, taken in (("cove", "2021:03:01 10:00:00"), ("cliff", "2021:08:01 10:00:00")))
        beach = self.made(self.wren, "Beach")
        pier, rose = self.ids["Shore/pier.jpg"], self.ids["Garden/rose.jpg"]
        self.assertEqual(4, self.post(self.wren, "/add", {"id": beach, "photos": [rose, late, pier, early]})[1]["added"])
        self.assertIsNone(self.opened(self.wren, beach)["cloud"], "counted only when asked: the phone draws none")
        status, found = self.get(self.wren, "/photos", id=str(beach), cloud="1")
        self.assertEqual(200, status, found)
        self.assertEqual(([pier, early, late, rose], "taken", None), (found["ids"], found["order"], found["among"]),
                         "oldest first unless asked, the undated after")
        self.assertEqual([("tag", "Trips/Coast", 2)], [(i["kind"], i["tag"], i["count"]) for i in found["cloud"]["items"]],
                         "the tags on its photos, each counted once a photo")
        status, newest = self.get(self.wren, "/photos", id=str(beach), order="taken-desc")
        self.assertEqual(200, status, newest)
        self.assertEqual(([late, early, pier, rose], [late, early, pier, rose], "taken-desc"),
                         (newest["ids"], newest["held"], newest["order"]), "newest first, the undated still after")
        source = found["cloud"]["items"][0]["source"]
        status, narrowed = self.get(self.wren, "/photos", id=str(beach), order="taken-desc", among=json.dumps(source),
                                    cloud="1")
        self.assertEqual(200, status, narrowed)
        self.assertEqual(([late, early], 4, ["Trips/Coast"]),
                         (narrowed["among"], len(narrowed["ids"]), [i["tag"] for i in narrowed["cloud"]["items"]]),
                         "only the photos holding it, in the order asked; the whole and its cloud kept")
        self.assertEqual(400, self.get(self.wren, "/photos", id=str(beach), order="name")[0], "an order it does not offer")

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
        self.assertEqual([(3, 2, 2, self.ids["Shore/pier.jpg"])],
                         [(c["count"], h["holding"], h["in_folders"], c["cover"]["id"]) for c, h in zip(listed, held)],
                         "a photo item under the folder counted once; a selected photo held through the folder, and "
                         "said to be: a photo's Remove would leave it in")
        self.assertEqual([{"id", "name", "holding", "in_folders", "favorites"}], [set(h) for h in held],
                         "the panel's light read: nothing counted, no cover")
        self.assertEqual([(shore, 0)], [(h["id"], h["holding"]) for h in self.get(self.wren, photos="")[1]["collections"]],
                         "the panel with nothing selected: the names alone")
        sent = [self.ids[n] for n in ("Shore/dune.jpg", "Shore/Rocks/gull.jpg", "Garden/rose.jpg")]
        removed = self.post(self.wren, "/remove", {"id": shore, "photos": sent})[1]
        self.assertEqual((1, 2), (removed["removed"], removed["stay"]),
                         "the photo item out; the two under the folder stay, and the server says how many")
        self.assertEqual(1, self.post(self.wren, "/add", {"id": shore, "photos": [self.ids["Shore/dune.jpg"]]})[1]["added"])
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
            return store_collections.add_photos(conn, beach, kept, "2026-12-12T10:00:00+00:00", "wren")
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


class FamilyShareACollection(Collections):
    """Shared collections (docs/plans/shared-collections.md): the owner picks members, Can view or Can add; a member
    finds it under Shared with me, adds if they may and takes out only what they added; the owner alone renames,
    deletes and picks members; each member sees what their own role lets them see."""

    def account(self, login):
        return next((p["id"] for p in accounts.people(self.accounts) if p["login"] == login), 999_999)

    def share(self, client, collection_id, login, role):
        """The owner's Share list sets `login`'s account (by its id, as the page names it) a member, or not."""
        return self.post(client, "/members", {"id": collection_id, "person": self.account(login), "role": role})

    def shared(self, client, **query):
        status, body = self.get(client, **query)
        self.assertEqual(200, status, body)
        return body["shared"]

    def test_a_member_who_can_view_looks_and_one_who_can_add_adds_and_takes_out_only_their_own(self):
        dune, pier, rose = self.ids["Shore/dune.jpg"], self.ids["Shore/pier.jpg"], self.ids["Garden/rose.jpg"]
        trip = self.made(self.tern, "Lake trip")
        self.assertEqual(1, self.post(self.tern, "/add", {"id": trip, "photos": [dune]})[1]["added"])
        family = self.get(self.tern, "/members", id=str(trip))[1]
        self.assertEqual(([], ["Ada Warden", "Wren Holloway"]), (family["members"], [p["name"] for p in family["family"]]),
                         "the accounts holding this library, not the owner")
        self.assertEqual(404, self.get(self.wren, "/photos", id=str(trip))[0], "not shared yet: as none")
        self.assertEqual(1, self.share(self.tern, trip, "wren", "view")[1]["changed"])
        self.assertEqual(0, self.share(self.tern, trip, "wren", "view")[1]["changed"], "two tabs: one member")
        self.assertEqual([("Lake trip", "Tern Holloway", "view", 1)],
                         [(c["name"], c["owner"], c["role"], c["count"]) for c in self.shared(self.wren)])
        self.assertEqual([], self.get(self.wren)[1]["collections"], "not among her own")
        self.assertEqual([], self.shared(self.wren, photos=""), "the Add to list: none she may add to")
        found = self.opened(self.wren, trip)
        self.assertEqual(([dune], "view", "Tern Holloway", [], None), (found["ids"], found["role"], found["owner"],
                                                                          found["removable"], found["link"]))
        status, body = self.post(self.wren, "/add", {"id": trip, "photos": [pier]})
        self.assertEqual((400, collections.ONLY_LOOK), (status, body["error"]))

        self.assertEqual(1, self.share(self.tern, trip, "wren", "add")[1]["changed"])
        self.assertEqual([(trip, 0, "Tern Holloway")],
                         [(c["id"], c["holding"], c["owner"]) for c in self.shared(self.wren, photos=str(pier))])
        self.assertEqual(1, self.post(self.wren, "/add", {"id": trip, "photos": [pier, dune]})[1]["added"])
        self.assertEqual(1, self.post(self.wren, "/add", {"id": trip, "folder": os.path.join(self.home.root, "Garden")})[1]["added"])
        found = self.opened(self.wren, trip)
        self.assertEqual(({str(pier): "Wren Holloway"}, [pier]), (found["added_by"], found["removable"]))
        self.assertEqual([("Garden", "Wren Holloway", True)], [(f["name"], f["added_by"], f["removable"]) for f in found["folders"]])
        self.assertEqual(0, self.post(self.wren, "/remove", {"id": trip, "photos": [dune]})[1]["removed"], "the owner's: left")
        self.assertEqual(1, self.post(self.wren, "/remove", {"id": trip, "photos": [pier]})[1]["removed"])
        owners = self.opened(self.tern, trip)
        self.assertEqual(({}, [dune], 1), (owners["added_by"], owners["removable"], owners["members"]))
        self.assertEqual([("Wren Holloway", True)], [(f["added_by"], f["removable"]) for f in owners["folders"]])
        self.assertIn(rose, owners["ids"], "the folder she added, live")
        self.assertEqual(1, self.post(self.tern, "/remove", {"id": trip, "item": owners["folders"][0]["item"]})[1]["removed"],
                         "the owner takes out anyone's")

    def test_the_owner_alone_renames_deletes_and_picks_members_and_a_member_taken_off_sees_none(self):
        trip = self.made(self.tern, "Lake trip")
        self.share(self.tern, trip, "wren", "add")
        for rule, body in (("/rename", {"id": trip, "name": "Mine now"}), ("/delete", {"id": trip}),
                           ("/members", {"id": trip, "person": self.admin, "role": "view"})):
            status, said = self.post(self.wren, rule, body)
            self.assertEqual((400, collections.OWNERS_ALONE), (status, said["error"]), rule)
        self.assertEqual((400, collections.OWNERS_ALONE), (lambda s, b: (s, b["error"]))(*self.get(self.wren, "/members", id=str(trip))))
        self.assertEqual(404, self.post(self.warden, "/members", {"id": trip, "person": self.admin, "role": "view"})[0],
                         "not a member: as none, even the admin")
        for login, role in (("tern", "view"), ("nobody", "view"), ("wren", "edit")):
            self.assertEqual(400, self.share(self.tern, trip, login, role)[0], (login, role))
        self.assertEqual(400, self.post(self.tern, "/members", {"id": trip, "person": "wren", "role": "view"})[0],
                         "a login is not how a person is named")
        family = self.get(self.tern, "/members", id=str(trip))[1]
        self.assertNotIn("wren", str(family), "no login in the Share list")
        self.assertNotIn("warden", str(family))
        self.assertEqual(1, self.share(self.tern, trip, "wren", "view")[1]["changed"], "demoted to Can view")
        status, said = self.post(self.wren, "/remove", {"id": trip, "photos": [self.ids["Shore/dune.jpg"]]})
        self.assertEqual((400, collections.ONLY_LOOK), (status, said["error"]), "a viewer member takes nothing out")
        robin = self.person("robin", {"library.db": accounts.VIEWER})
        self.assertTrue(accounts.disable(self.accounts, robin).ok)
        self.assertEqual((400, collections.NOT_FAMILY), (lambda s, b: (s, b["error"]))(*self.share(self.tern, trip, "robin", "view")),
                         "a disabled account is not offered")
        self.person("finch", {"meadow.db": accounts.VIEWER})
        self.assertEqual(400, self.share(self.tern, trip, "finch", "view")[0], "an account without this library")
        self.assertEqual(1, self.share(self.tern, trip, "wren", None)[1]["changed"])
        self.assertEqual([], self.shared(self.wren))
        self.post(self.tern, "/favorite", {"ids": [self.ids["Shore/dune.jpg"]], "on": True})
        favorites = self.get(self.tern)[1]["collections"][0]
        self.assertTrue(favorites["favorites"])
        status, said = self.share(self.tern, favorites["id"], "wren", "view")
        self.assertEqual((400, collections.FAVORITES_OWN), (status, said["error"]), "Favorites is each person's own")
        self.share(self.tern, trip, "wren", "view")
        self.assertEqual(1, self.post(self.tern, "/delete", {"id": favorites["id"]})[1]["changed"])
        status, said = self.post(self.tern, "/rename", {"id": trip, "name": "FAVORITES"})
        self.assertEqual((400, collections.FAVORITES_OWN), (status, said["error"]), "a shared one is not renamed Favorites")
        self.share(self.tern, trip, "wren", None)
        self.assertEqual(404, self.get(self.wren, "/photos", id=str(trip))[0], "taken off: as none")
        self.share(self.tern, trip, "wren", "view")
        self.assertEqual(1, self.post(self.tern, "/delete", {"id": trip})[1]["changed"])
        self.assertEqual([], self.shared(self.wren), "deleted: its members went with it")

    def test_a_viewer_member_never_sees_what_the_hidden_tag_holds_that_a_contributor_added(self):
        vault, dune = self.ids["Shore/vault.jpg"], self.ids["Shore/dune.jpg"]
        self.assertIsNone(library_settings.change(self.library, {library_settings.HIDDEN_TAG: "Private"}).refused)
        self.add_photo("Vault/locket.jpg", {"XMP:Subject": ["Private"]})
        trip = self.made(self.tern, "Lake trip")
        self.assertEqual(2, self.post(self.tern, "/add", {"id": trip, "photos": [vault, dune]})[1]["added"])
        self.assertEqual(1, self.post(self.tern, "/add", {"id": trip, "folder": os.path.join(self.home.root, "Vault")})[1]["added"])
        self.share(self.tern, trip, "wren", "add")
        found = self.opened(self.wren, trip)
        self.assertEqual(([dune], [], [dune]), (found["ids"], found["folders"], found["held"]),
                         "neither the photo nor the folder holding only hidden photos, nor its name")
        self.assertNotIn("Vault", str(found))
        self.assertEqual([1], [c["count"] for c in self.shared(self.wren)])
        self.assertEqual(0, self.post(self.wren, "/remove", {"id": trip, "photos": [vault]})[1]["removed"])
        self.assertEqual(3, self.opened(self.tern, trip)["total"], "a contributor, the owner sees all three")

    def test_a_viewer_who_owns_one_is_not_shown_what_a_contributor_member_added_under_the_hidden_tag(self):
        vault = self.ids["Shore/vault.jpg"]
        self.assertIsNone(library_settings.change(self.library, {library_settings.HIDDEN_TAG: "Private"}).refused)
        self.add_photo("Vault/locket.jpg", {"XMP:Subject": ["Private"]})
        mine = self.made(self.wren, "Wren's")
        self.share(self.wren, mine, "tern", "add")
        self.assertEqual(1, self.post(self.tern, "/add", {"id": mine, "photos": [vault]})[1]["added"])
        self.assertEqual(1, self.post(self.tern, "/add", {"id": mine, "folder": os.path.join(self.home.root, "Vault")})[1]["added"])
        found = self.opened(self.wren, mine)
        self.assertEqual(([], [], []), (found["ids"], found["folders"], found["held"]))
        self.assertNotIn("Vault", str(found))
        self.assertEqual(0, self.post(self.wren, "/remove", {"id": mine, "photos": [vault]})[1]["removed"],
                         "the count tells nothing of a hidden photo there")
        self.assertEqual(2, self.opened(self.tern, mine)["total"], "the contributor still sees what they added")
        self.assertEqual([("Vault", True)], [(f["name"], f["removable"]) for f in self.opened(self.tern, mine)["folders"]])
        self.assertEqual(1, self.post(self.tern, "/remove", {"id": mine, "item": os.path.join(self.home.root, "Vault")})[1]["removed"],
                         "a member takes out their own folder")

    def test_a_member_never_makes_or_sees_the_owners_public_link(self):
        from tagpup.services import share_links
        trip = self.made(self.tern, "Lake trip")
        kite = self.add_photo("Shore/kite.jpg", {"XMP-xmpMM:DocumentID": "xmp.did:kite"})   # a link keeps its DocumentID
        self.post(self.tern, "/add", {"id": trip, "photos": [kite]})
        self.share(self.tern, trip, "warden", "add")   # the admin, who may make public links
        with mock.patch.object(collections, "photo_ids", wraps=collections.photo_ids) as resolved:
            reply = self.warden.post("/library/api/shares/make", base_url=REMOTE, headers=SIGNED, json={"collection": trip})
        self.assertEqual(404, reply.status_code, reply.get_data(as_text=True))
        self.assertEqual(0, resolved.call_count, "refused before anything of it was read")
        share_links.make(self.library, "tern", trip)
        self.assertIsNone(self.opened(self.warden, trip)["link"], "the owner's live link is not told to a member")
        self.assertIsNotNone(share_links.of_collection(self.library, "tern", trip, self.opened(self.tern, trip)["ids"]))

    def everyones(self, client=None, base_url=LOCAL):
        """What the admin's Sharing is told: ({collection name: it}, {album title: it}, the reply's text)."""
        reply = (client or self.local).get("/api/collections/shared", base_url=base_url)
        self.assertEqual(200, reply.status_code, reply.get_data(as_text=True))
        said = reply.get_json()
        return ({each["name"]: each for each in said["collections"]}, {each["title"]: each for each in said["albums"]},
                reply.get_data(as_text=True))

    def test_the_admin_is_told_what_everyone_shares_by_name_and_count_and_never_of_a_private_one(self):
        trip, diary = self.made(self.tern, "Lake trip"), self.made(self.tern, "Tern's diary")
        for kept in (trip, diary):
            self.post(self.tern, "/add", {"id": kept, "folder": self.shore})
        self.assertEqual({}, self.everyones()[0], "nothing shared yet, both private")
        self.share(self.tern, trip, "wren", "view")
        self.share(self.tern, trip, "warden", "add")
        walk = self.made(self.warden, "Shore walk")
        self.post(self.warden, "/add", {"id": walk, "photos": [self.ids["Shore/dune.jpg"], self.ids["Shore/pier.jpg"]]})
        albums.publish(self.library, "warden", walk, {"title": "Shore days"}, admin=True)
        draft = self.made(self.warden, "Draft of mine")
        albums.edit(self.library, "warden", draft, {"title": "Not yet"}, admin=True)
        shared, published, text = self.everyones()
        self.assertEqual({"Lake trip"}, set(shared))
        self.assertEqual(("tern", "library.db", 4, [("Ada Warden", "add"), ("Wren Holloway", "view")]),
                         (shared["Lake trip"]["made_by"], shared["Lake trip"]["library"], shared["Lake trip"]["count"],
                          sorted((m["name"], m["role"]) for m in shared["Lake trip"]["members"])),
                         "every photo counted, the hidden ones too: the admin's")
        self.assertEqual({"Shore days": ("warden", 2, "family")},
                         {title: (a["made_by"], a["count"], a["visibility"]) for title, a in published.items()}, "no draft")
        for never in ("diary", "Draft of mine", "Not yet", ".jpg", "cover", "photo", "token", self.home.root):
            self.assertNotIn(never, text)
        self.assertEqual(text, self.everyones(self.warden, REMOTE)[2], "the admin signed in at the private door")
        for client in (self.wren, self.tern, self.capped_admin()):
            self.assertEqual(403, client.get("/api/collections/shared", base_url=REMOTE).status_code)
            self.assertEqual(403, client.get("/library/api/collections/shared", base_url=REMOTE).status_code)

    def test_the_admin_is_not_told_of_one_whose_only_member_was_turned_off_and_a_library_gone_costs_no_other(self):
        trip, orchard = self.made(self.tern, "Lake trip"), Library(os.path.join(self.home.data, "orchard.db"))
        self.post(self.tern, "/add", {"id": trip, "photos": [self.ids["Shore/dune.jpg"]]})
        self.share(self.tern, trip, "wren", "view")
        old = collections.create(orchard, "tern", "Old orchard")["id"]
        collections.set_member(orchard, "tern", old, self.account("warden"), "view")
        store_collections.write(collections.file_of(orchard),
                                lambda conn: store_collections.add_photos(conn, old, [7], collections._now(), "tern"))

        def counts():
            return {name: each["count"] for name, each in self.everyones()[0].items()}
        self.assertEqual({"Lake trip": 1, "Old orchard": None}, counts(), "its library's file is gone: not counted, still said")
        with open(orchard.path, "w", encoding="utf-8") as handle:
            handle.write("not a library any more " * 50)
        with self.assertLogs(collections.logger, "WARNING"):
            self.assertEqual({"Lake trip": 1, "Old orchard": None}, counts(), "nor one that cannot be read")
        accounts.disable(self.accounts, self.account("wren"))
        with self.assertLogs(collections.logger, "WARNING"):
            self.assertEqual({"Old orchard": None}, counts(), "nobody else can open it now")

    def test_a_file_of_version_2_is_upgraded_with_each_item_the_owners(self):
        path = collections.file_of(self.library)
        beach = self.made(self.tern, "Beach")
        self.assertEqual(1, self.post(self.tern, "/add", {"id": beach, "photos": [self.ids["Shore/dune.jpg"]]})[1]["added"])
        as_version(path, VERSION_2, 2)   # as a home made before shared collections holds it
        self.share(self.tern, beach, "wren", "add")
        self.assertEqual([self.ids["Shore/dune.jpg"]], self.opened(self.tern, beach)["removable"])
        self.assertEqual(([], {}), (self.opened(self.wren, beach)["removable"], self.opened(self.wren, beach)["added_by"]),
                         "an item kept before is the owner's")

    def test_a_file_of_version_4_is_upgraded_its_links_kept_frozen_and_its_albums_as_they_were(self):
        from tagpup.services import share_links
        trip = self.made(self.warden, "Lake trip")
        kite = self.add_photo("Shore/kite.jpg", {"XMP-xmpMM:DocumentID": "xmp.did:kite"})
        self.post(self.warden, "/add", {"id": trip, "photos": [kite]})
        made = share_links.make(self.library, "warden", trip)
        shore = self.made(self.warden, "Shore days")
        self.post(self.warden, "/add", {"id": shore, "photos": [kite]})
        published = self.warden.post("/library/api/albums/publish", base_url=REMOTE, headers=SIGNED, json={"id": shore})
        self.assertEqual(200, published.status_code, published.get_data(as_text=True))
        as_version(collections.file_of(self.library), VERSION_4, 4)   # as a home made before album links holds it
        link = share_links.lookup(config.data_dir(), made["token"], "203.0.113.7")
        self.assertEqual((False, 1), (link.live, link.count), "a link kept before is frozen, its items kept")
        self.assertEqual(1, share_links.about(config.data_dir(), link)["count"])
        album = self.warden.get("/library/api/albums/one", base_url=REMOTE, query_string={"id": str(shore)}).get_json()
        self.assertEqual((True, "family", None), (album["published"], album["visibility"], album["link"]))
        conn = db.connect(collections.file_of(self.library))
        try:
            self.assertEqual(store_collections.SCHEMA_VERSION, conn.execute("PRAGMA user_version").fetchone()[0])
        finally:
            conn.close()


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
