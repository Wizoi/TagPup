"""The hidden tag (Views, V43; docs/plans/logins-roles-and-public-access.md, cut 5): a photo carrying the library's hidden
tag (the setting access.hidden_tag, default Private) or a tag under it is left out of everything a viewer at the remote
door is shown -- the grid, its counts, the navigator, a selection's tally, On This Day -- and its file, thumbnail and face
crop answer them 404 as an unknown id; a contributor, the admin and this PC see every photo. Each test in a home of its
own, through Flask's test client at the remote door's name and this PC's.
"""
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import corpus  # noqa: E402
import face_rows  # noqa: E402
import photo_rows  # noqa: E402
from test_file_journal import EXIFTOOL  # noqa: E402
from test_the_remote_door import REMOTE, RemoteDoor  # noqa: E402

from tagpup.files import field_values  # noqa: E402
from tagpup.services import accounts  # noqa: E402
from tagpup.services import journal as journal_service  # noqa: E402
from tagpup.services import settings as library_settings  # noqa: E402
from tagpup.services import sync as sync_service  # noqa: E402
from tagpup.services import tags as tag_actions  # noqa: E402
from tagpup.store import db  # noqa: E402
from tagpup.store import library_view as store  # noqa: E402
from tagpup.store import people as people_store  # noqa: E402
from tagpup.store import photos as photos_store  # noqa: E402
from tagpup.store import today as today_store  # noqa: E402
from tagpup.web import security  # noqa: E402

LOCAL = "http://localhost"
JUNE = {"EXIF:DateTimeOriginal": "2020:06:14 10:00:00"}


class AViewerAndTheHiddenTag(RemoteDoor):
    def setUp(self):
        super().setUp()
        self.made = {}
        conn = db.connect(self.library.path)
        try:
            for name, tags in (("garden", ["Private/Garden"]), ("diary", ["Private"]), ("coast", ["Places/Coast"]),
                               ("harbour", ["Places/Coast", "Private"])):
                path = os.path.join(self.home.root, name + ".jpg")
                # The file holds the keywords its row says it does, as the indexer read them: a rename of the tag starts from
                # the file (tagging.replace_tag), and a file holding none is skipped, its row made to say so.
                read = dict(JUNE, **{"XMP:Subject": tags})
                corpus.jpeg(path, read, EXIFTOOL, size=(60, 30))
                self.made[name] = photo_rows.add_read(conn, path, read)
            self.face = face_rows.add_face(conn, os.path.join(self.home.root, "garden.jpg"))
            self.open_face = face_rows.add_face(conn, os.path.join(self.home.root, "coast.jpg"))
            conn.commit()
            tagged = conn.execute("SELECT COUNT(DISTINCT photo_id) FROM photo_tags").fetchone()[0]
        finally:
            conn.close()
        self.assertEqual(4, tagged, "the rows carry their tags as the indexer files them")
        self.hidden = {self.made["garden"], self.made["diary"], self.made["harbour"]}
        self.everyone = self.hidden | {self.made["coast"], self.photo_id}
        self.contributor = self.person("tern", {"library.db": accounts.CONTRIBUTOR})

    def clients(self):
        """{who: (client, base url)}: a viewer and a contributor at the remote door, and this PC at its own."""
        viewer, _ = self.signed_in("wren")
        contributor, _ = self.signed_in("tern")
        return {"viewer": (viewer, REMOTE), "contributor": (contributor, REMOTE),
                "this PC": (self.app(security.LOCAL_DOOR).test_client(), LOCAL)}

    def ids(self, client, base, **query):
        reply = client.get("/library/api/library/ids", base_url=base, query_string=query)
        self.assertEqual(200, reply.status_code, reply.get_data(as_text=True))
        return reply.get_json()

    def test_the_grid_and_its_counts_leave_the_hidden_photos_out_for_a_viewer_alone(self):
        for who, (client, base) in self.clients().items():
            shown = set() if who == "viewer" else self.hidden
            with self.subTest(who=who):
                everything = self.ids(client, base, kind="all")
                self.assertEqual(self.everyone - (self.hidden - shown), set(everything["ids"]))
                self.assertEqual(len(everything["ids"]), everything["total"])
                self.assertEqual(len(shown),
                                 self.ids(client, base, kind="keyword", value="Private")["total"])
                coast = self.ids(client, base, kind="search", value=json.dumps({"words": "", "any_of": [
                    {"kind": "keyword", "value": "Places"}]}))
                self.assertEqual({self.made["coast"]} | (shown & {self.made["harbour"]}), set(coast["ids"]))
                cards = client.get("/library/api/library/cards", base_url=base,
                                   query_string={"ids": ",".join(map(str, sorted(self.everyone)))}).get_json()["cards"]
                self.assertEqual(self.everyone - (self.hidden - shown), {card["id"] for card in cards})
                keywords = client.get("/library/api/library/navigator?section=keywords", base_url=base).get_json()["keywords"]
                self.assertEqual(who != "viewer", any(node["tag"].startswith("Private") for node in keywords))
                self.assertEqual(2 if who != "viewer" else 1,
                                 next(node["count"] for node in keywords if node["tag"] == "Places/Coast"))
                dates = client.get("/library/api/library/navigator?section=dates", base_url=base).get_json()
                self.assertEqual(4 - len(self.hidden - shown), sum(year["count"] for year in dates["years"]))
                folders = client.get("/library/api/library/navigator?section=folders", base_url=base).get_json()["folders"]
                self.assertEqual(len(self.everyone - (self.hidden - shown)), max(f["recursive"] for f in folders))
                tally = client.post("/library/api/library/selection/tally", base_url=base, headers={"X-TagPup": "1"},
                                    json={"selection": {"ids": sorted(self.everyone)}}).get_json()
                self.assertEqual(len(self.everyone - (self.hidden - shown)), tally["total"])
                panel = client.get("/library/api/library/photo?id=%d" % self.made["diary"], base_url=base)
                self.assertEqual(404 if who == "viewer" else 200, panel.status_code)
                found = client.get("/library/api/library/find", base_url=base, query_string={
                    "path": os.path.join(self.home.root, "diary.jpg")}).get_json()["id"]
                self.assertEqual(None if who == "viewer" else self.made["diary"], found)

    def test_on_this_day_shows_a_viewer_none_of_the_hidden_photos(self):
        for who, (client, base) in self.clients().items():
            with self.subTest(who=who):
                story = client.get("/library/api/today?md=06-14&year=2026", base_url=base).get_json()
                picks = {pick["id"] for year in story["years"] for pick in year["picks"]}
                if who == "viewer":
                    self.assertEqual({self.made["coast"]}, picks)
                else:
                    self.assertTrue(picks & self.hidden, "a card's picks are a few of its photos, the hidden among them")
                cloud = client.get("/library/api/today/cloud", base_url=base, query_string={"window": story["window"]["value"],
                                                                                    "raw": "1"}).get_json()
                self.assertEqual(1 if who == "viewer" else 4, cloud["total"])

    def test_a_hidden_photos_file_thumbnail_and_face_answer_a_viewer_as_an_unknown_id(self):
        unknown = max(self.everyone) + 100
        for who, (client, base) in self.clients().items():
            with self.subTest(who=who):
                for route, hidden, known in (("/library/api/photo-file?id=%d", self.made["garden"], unknown),
                                             ("/library/api/photo-thumb?id=%d", self.made["garden"], unknown),
                                             ("/library/api/video-file?id=%d", self.made["garden"], unknown),
                                             ("/library/api/face-crop?id=%d", self.face, self.face + 100)):
                    asked, nothing = client.get(route % hidden, base_url=base), client.get(route % known, base_url=base)
                    self.assertEqual(404, nothing.status_code, route)
                    if who == "viewer" or "video-file" in route:   # a photo is no video to anyone
                        self.assertEqual(404, asked.status_code, route)
                        self.assertEqual(nothing.get_data(as_text=True).replace(str(known), str(hidden)),
                                         asked.get_data(as_text=True), route)
                    else:
                        self.assertEqual(200, asked.status_code, route)
                self.assertEqual(200, client.get("/library/api/photo-thumb?id=%d" % self.made["coast"], base_url=base).status_code)
                self.assertEqual(200, client.get("/library/api/face-crop?id=%d" % self.open_face, base_url=base).status_code)

    def test_the_owner_changes_the_hidden_tag_while_a_viewers_page_is_open(self):
        viewer, _ = self.signed_in("wren")
        before = self.ids(viewer, REMOTE, kind="all")["ids"]
        changed = library_settings.change(self.library, {library_settings.HIDDEN_TAG: "Places"})
        self.assertIsNone(changed.refused, changed.refused)
        cards = viewer.get("/library/api/library/cards", base_url=REMOTE,
                           query_string={"ids": ",".join(map(str, before))}).get_json()["cards"]
        self.assertEqual({self.photo_id}, {card["id"] for card in cards}, "the page's ids, read before: the coast is gone")
        self.assertEqual(self.everyone - {self.made["coast"], self.made["harbour"]},
                         set(self.ids(viewer, REMOTE, kind="all")["ids"]))

    def test_a_file_tagged_elsewhere_is_shown_to_a_viewer_as_its_row_says_until_the_sync(self):
        path = os.path.join(self.home.root, "coast.jpg")
        corpus.jpeg(path, dict(JUNE, **{"XMP:Subject": ["Places/Coast", "Private"]}), EXIFTOOL, size=(64, 32))
        viewer, _ = self.signed_in("wren")
        contributor, _ = self.signed_in("tern")
        coast = self.made["coast"]

        def panel(client):
            return client.get("/library/api/library/photo?id=%d" % coast, base_url=REMOTE)

        self.assertIn(coast, self.ids(viewer, REMOTE, kind="all")["ids"])
        self.assertEqual(["Places/Coast"], panel(viewer).get_json()["photo"]["tags"])
        self.assertEqual(200, viewer.get("/library/api/photo-file?id=%d" % coast, base_url=REMOTE).status_code)
        self.assertIn("Private", panel(contributor).get_json()["photo"]["tags"], "who sees every photo reads the file")

        synced = sync_service.sync(self.library, apply=True)
        self.assertIsNone(synced.refused, synced.refused)
        self.assertNotIn(coast, self.ids(viewer, REMOTE, kind="all")["ids"])
        self.assertEqual(404, panel(viewer).status_code)
        self.assertEqual(404, viewer.get("/library/api/photo-file?id=%d" % coast, base_url=REMOTE).status_code)

    def test_a_tag_taken_off_a_file_elsewhere_reaches_a_viewer_at_the_sync(self):
        corpus.jpeg(os.path.join(self.home.root, "coast.jpg"), JUNE, EXIFTOOL, size=(64, 32))
        viewer, _ = self.signed_in("wren")
        contributor, _ = self.signed_in("tern")

        def tags(client):
            url = "/library/api/library/photo?id=%d" % self.made["coast"]
            return client.get(url, base_url=REMOTE).get_json()["photo"]["tags"]

        self.assertEqual(["Places/Coast"], tags(viewer))
        self.assertEqual([], tags(contributor), "who sees every photo reads the file")
        synced = sync_service.sync(self.library, apply=True)
        self.assertIsNone(synced.refused, synced.refused)
        self.assertEqual([], tags(viewer))

    def test_a_photo_tagged_private_while_a_viewers_grid_is_half_read(self):
        viewer, _ = self.signed_in("wren")
        listed = self.ids(viewer, REMOTE, kind="all")["ids"]
        self.assertIn(self.made["coast"], listed)
        conn = db.connect(self.library.path)
        try:
            photo_rows.add_read(conn, os.path.join(self.home.root, "coast.jpg"),
                                dict(JUNE, **{"XMP:Subject": ["Places/Coast", "Private/Garden"]}))
            conn.commit()
        finally:
            conn.close()
        cards = viewer.get("/library/api/library/cards", base_url=REMOTE,
                           query_string={"ids": ",".join(map(str, listed))}).get_json()["cards"]
        self.assertEqual({self.photo_id}, {card["id"] for card in cards})
        self.assertEqual(404, viewer.get("/library/api/photo-thumb?id=%d" % self.made["coast"], base_url=REMOTE).status_code)

    def test_the_faces_names_and_days_a_viewer_is_told_leave_the_hidden_photos_out(self):
        """The lists beside the grid: one photo's faces, a face's matches, the people lists' faces, the tag tree, the tags
        offered while typing, the people, and Today's fallback days. A person filed under the hidden tag is no one to a
        viewer; a person with a face on a hidden photo and one on a shown photo keeps the shown one."""
        garden, coast = (os.path.join(self.home.root, name + ".jpg") for name in ("garden", "coast"))
        conn = db.connect(self.library.path)
        try:
            hidden_face = face_rows.add_face(conn, garden, box=(5, 5, 25, 25), name="Ottilie Varga", name_source="manual")
            shown_face = face_rows.add_face(conn, coast, box=(5, 5, 25, 25), name="Ottilie Varga", name_source="manual")
            # A day whose one photo is hidden: Today's fallback (the nearest day, the busiest) is no day to a viewer. The
            # library's oldest year holds only a hidden photo: its first year to a viewer is the one after.
            photo_rows.add_read(conn, os.path.join(self.home.root, "hearth.jpg"),
                                {"EXIF:DateTimeOriginal": "2020:01:03 09:00:00", "XMP:Subject": ["Private"]})
            photo_rows.add_read(conn, os.path.join(self.home.root, "cellar.jpg"),
                                {"EXIF:DateTimeOriginal": "2011:03:09 09:00:00", "XMP:Subject": ["Private/Garden"]})
            conn.commit()
        finally:
            conn.close()
        # A person filed under the hidden tag: the owner marks it as holding faces (the tree's flags) and files one there.
        conn = db.connect(self.library.path)
        try:
            private = conn.execute("SELECT id FROM tag_taxonomy WHERE tag = 'Private'").fetchone()[0]
        finally:
            conn.close()
        for made in (tag_actions.set_flags(self.library, private, has_face=1, hidden=None),
                     tag_actions.create(self.library, "Private/Kin/Tamsin Orrell")):
            self.assertTrue(made.ok, made)
        for who, (client, base) in self.clients().items():
            viewer = who == "viewer"
            with self.subTest(who=who):
                strip = client.get("/library/api/photo-faces", base_url=base, query_string={"path": garden}).get_json()
                self.assertEqual(0 if viewer else 2, strip["total"])
                matches = client.get("/library/api/face-matches?id=%d" % hidden_face, base_url=base)
                self.assertEqual(404 if viewer else 200, matches.status_code)
                self.assertEqual(200, client.get("/library/api/face-matches?id=%d" % shown_face, base_url=base).status_code)
                samples = client.get("/library/api/people-face-samples", base_url=base).get_json()
                sampled = {face for faces in samples.values() for face in faces}
                self.assertEqual({shown_face} if viewer else {hidden_face, shown_face}, sampled)
                shown = set(client.get("/library/api/people-faces", base_url=base).get_json().values())
                self.assertTrue(shown <= ({shown_face} if viewer else {hidden_face, shown_face}), shown)
                tree = client.get("/library/api/taxonomy/tree", base_url=base).get_json()
                self.assertEqual(not viewer, any(node["tag"].lower().startswith("private") for node in tree))
                self.assertEqual(1 if viewer else 2, next(node["usage_count"] for node in tree if node["tag"] == "Places/Coast"))
                offered = client.get("/library/api/tags", base_url=base).get_json()
                self.assertEqual(not viewer, "Private/Garden" in offered)
                self.assertIn("Places/Coast", offered)
                # The Faces page's /api/people answers from the same people_service.records.
                for route in ("/library/api/people",):
                    asked = client.get(route, base_url=base, query_string={"include_hidden": "1"})
                    self.assertEqual(200, asked.status_code, asked.get_data(as_text=True)[:300])
                    people = asked.get_json()
                    self.assertEqual(not viewer, "Tamsin Orrell" in {each["name"] for each in people}, route)
                    self.assertIn("Ottilie Varga", {each["name"] for each in people}, route)
        for viewer in (True, False):
            conn = db.connect(db.readonly_uri(self.library.path), uri=True)
            try:
                if viewer:
                    store.withhold(conn, "Private")
                self.assertEqual(not viewer, "01-03" in today_store.month_days(conn, 2000, 2030))
                self.assertEqual(not viewer, "2020-01-03" in today_store.busiest(conn, 2000, 2030, 10))
                self.assertIn("2020-06-14", today_store.busiest(conn, 2000, 2030, 10))
                self.assertEqual(2020 if viewer else 2011, today_store.first_year(conn))
            finally:
                conn.close()

    def person_filed_under_the_hidden_tag(self, keyword):
        """The admin files a person under the hidden tag (Private/Kin/...) and names their face on the coast photo, the
        file keyworded with the person (`keyword`) or the face named only; an unnamed face like theirs is on another
        photo. A viewer is told neither the person's name nor the hidden tag's, by any list; a contributor is."""
        coast = os.path.join(self.home.root, "coast.jpg")
        conn = db.connect(self.library.path)
        try:
            private = conn.execute("SELECT id FROM tag_taxonomy WHERE tag = 'Private'").fetchone()[0]
        finally:
            conn.close()
        for made in (tag_actions.set_flags(self.library, private, has_face=1, hidden=None),
                     tag_actions.create(self.library, "Private/Kin/Tamsin Orrell")):
            self.assertTrue(made.ok, made)
        likeness = face_rows.vector_of(4242)
        conn = db.connect(self.library.path)
        try:
            if keyword:
                photo_rows.add_read(conn, coast, dict(JUNE, **{"XMP:Subject": ["Places/Coast", "Private/Kin/Tamsin Orrell"]}))
            face_rows.add_face(conn, coast, box=(5, 5, 25, 25), name="Tamsin Orrell", name_source="manual",
                               embedding=likeness)
            unnamed = face_rows.add_face(conn, self.photo, box=(5, 5, 25, 25), embedding=likeness)
            people_store.rebuild(conn)
            conn.commit()
        finally:
            conn.close()
        for who, (client, base) in self.clients().items():
            viewer = who == "viewer"
            with self.subTest(who=who, keyword=keyword):
                replies = {
                    "photo-faces": client.get("/library/api/photo-faces", base_url=base, query_string={"path": self.photo}),
                    "face-matches": client.get("/library/api/face-matches", base_url=base, query_string={"id": unnamed}),
                    "navigator people": client.get("/library/api/library/navigator", base_url=base,
                                                   query_string={"section": "people"}),
                    "tally": client.post("/library/api/library/selection/tally", base_url=base, headers={"X-TagPup": "1"},
                                         json={"selection": {"ids": sorted(self.everyone)}})}
                for route, reply in replies.items():
                    self.assertEqual(200, reply.status_code, route)
                    body = reply.get_data(as_text=True)
                    self.assertEqual(not viewer, "Tamsin" in body, (route, body[:400]))
                    if viewer:
                        self.assertNotIn("Private", body, route)
                person = self.ids(client, base, kind="person", value="Private/Kin/Tamsin Orrell")
                self.assertEqual(0 if viewer else 1, person["total"])
                self.assertEqual(not viewer, self.made["coast"] in self.ids(client, base, kind="all")["ids"])

    def test_a_person_filed_under_the_hidden_tag_and_keyworded_is_no_one_to_a_viewer(self):
        self.person_filed_under_the_hidden_tag(keyword=True)

    def test_a_person_filed_under_the_hidden_tag_and_named_on_a_face_only_is_no_one_to_a_viewer(self):
        self.person_filed_under_the_hidden_tag(keyword=False)

    def test_a_folder_opened_from_the_disk_is_a_contributors(self):
        """A disk folder's listing, what the library holds of it and the folders under it name every file and folder, a
        folder holding only the hidden tag's photos among them: a viewer is refused all three, as its role does not allow
        (auth.NEEDS); a contributor is answered."""
        os.makedirs(os.path.join(self.home.root, "clinic-visit"))
        for who, (client, base) in self.clients().items():
            with self.subTest(who=who):
                for route, query in (("/library/api/folder/scan", {"path": self.home.root}),
                                     ("/library/api/folder/membership", {"path": self.home.root}),
                                     ("/library/api/library/folder-children", {}),
                                     ("/library/api/library/folder-children", {"path": self.home.root})):
                    asked = client.get(route, base_url=base, query_string=query)
                    self.assertEqual(who == "viewer", asked.status_code == 403, (route, query, asked.status_code))
                    if who != "viewer":
                        self.assertEqual(200, asked.status_code, (route, query))

    def test_a_row_never_read_is_no_viewers_until_its_file_is_read(self):
        """The admin adds a folder of Private-tagged photos (and a clip) and a viewer looks before the index reads them: the
        rows Suggest makes hold the path alone (photos.ensure_row), no tag, so whatever the files carry is not known yet. A
        viewer is shown none of them, by any list, thumbnail or file; a contributor and this PC see them."""
        # Both named with a date: store.library_view.UNREAD finds an unread photo by its missing Date Taken, which a
        # photo's name never gives (dates.date_taken), and a clip's by its kind.
        ward = os.path.join(self.home.root, "ward", "IMG_20200614_101500.jpg")
        clip = os.path.join(self.home.root, "ward", "VID_20200614_101500.mp4")
        os.makedirs(os.path.dirname(ward))
        corpus.jpeg(ward, dict(JUNE, **{"XMP:Subject": ["Private"]}), EXIFTOOL, size=(60, 30))
        conn = db.connect(self.library.path)
        try:
            ward_id = photo_rows.add_unread(conn, ward)
            unread = {ward_id, photos_store.ensure_row(conn, clip, kind="video")}
            conn.commit()
            dated = conn.execute("SELECT COUNT(*) FROM photos WHERE id IN (%s) AND taken IS NOT NULL"
                                 % ",".join("?" * len(unread)), sorted(unread)).fetchone()[0]
        finally:
            conn.close()
        self.assertEqual(1, dated, "the clip is dated by its name, never read; the photo is not (else UNREAD misses it)")
        for who, (client, base) in self.clients().items():
            viewer = who == "viewer"
            with self.subTest(who=who):
                listed = set(self.ids(client, base, kind="all")["ids"])
                self.assertEqual(set() if viewer else unread, listed & unread)
                self.assertIn(self.made["coast"], listed, "the rows read are as they were")
                for photo_id in unread:
                    for route in ("/library/api/photo-thumb?id=%d", "/library/api/photo-file?id=%d"):
                        reply = client.get(route % photo_id, base_url=base)
                        if viewer:
                            self.assertEqual(404, reply.status_code, route)
                        elif "thumb" in route and photo_id == ward_id:   # its row holds no size: photos.full_size
                            self.assertEqual(200, reply.status_code, reply.data[:300])
                folders = client.get("/library/api/library/navigator?section=folders", base_url=base).get_json()["folders"]
                self.assertEqual(not viewer, any(folder["name"] == "ward" for folder in folders))
        conn = db.connect(db.readonly_uri(self.library.path), uri=True)
        try:
            store.withhold(conn, "Nowhere/Kept")
            self.assertEqual(unread, store.withheld_among(conn, self.everyone | unread),
                             "a library whose tree holds no such tag yet: the file may carry it all the same")
        finally:
            conn.close()

    def viewer_sees(self):
        viewer, _ = self.signed_in("wren")
        return set(self.ids(viewer, REMOTE, kind="all")["ids"])

    def held(self):
        return library_settings.of(self.library)[library_settings.HIDDEN_TAG]

    def node(self, tag):
        conn = db.connect(db.readonly_uri(self.library.path), uri=True)
        try:
            return conn.execute("SELECT id FROM tag_taxonomy WHERE tag = ?", (tag,)).fetchone()[0]
        finally:
            conn.close()

    def files_and_tree(self):
        """What each made photo's row says its file holds, and the tree's tags: what a refused edit leaves as it was."""
        conn = db.connect(db.readonly_uri(self.library.path), uri=True)
        try:
            return (sorted(conn.execute("SELECT id, tags FROM photos")),
                    sorted(tag for (tag,) in conn.execute("SELECT tag FROM tag_taxonomy")))
        finally:
            conn.close()

    def test_a_branch_holding_hidden_photos_is_not_renamed_moved_or_merged(self):
        """The admin renames the Private tag (or a tag under it, or above it), moves it on delete, or merges it in the Faces page,
        while photos carry it: refused before any file is written, the sentence saying to change the hidden tag first. Made,
        each photo already rewritten spelled a tag with no node yet, under no node of the hidden tag, and a viewer was shown
        it -- for good after a stopped rename. A branch holding none of them is renamed as any other."""
        shown = self.everyone - self.hidden
        before = self.files_and_tree()
        opened = field_values.opened()
        edits = {
            "rename the hidden tag": lambda: tag_actions.rename(self.library, self.node("Private"), "Secret", opened),
            "rename a tag under it": lambda: tag_actions.rename(self.library, self.node("Private/Garden"), "Yard", opened),
            "move it on delete": lambda: tag_actions.delete(self.library, self.node("Private"), "move", "Places/Secret",
                                                            opened),
            "merge it": lambda: tag_actions.merge(self.library, "Private", "Places", opened, apply=True),
        }
        for edit, made in edits.items():
            with self.subTest(edit=edit):
                result = made()
                self.assertTrue(result.refused, result)
                self.assertIn("change the hidden tag in Settings first", result.refused)
                self.assertEqual(before, self.files_and_tree(), "no file rewritten, no node moved")
                self.assertEqual(shown, self.viewer_sees())
        changed = library_settings.change(self.library, {library_settings.HIDDEN_TAG: "Private/Garden"})
        self.assertIsNone(changed.refused, changed.refused)
        above = tag_actions.rename(self.library, self.node("Private"), "Secret", opened)
        self.assertTrue(above.refused, "a tag above the hidden one moves its photos too")
        self.assertEqual(before, self.files_and_tree())
        coast = tag_actions.rename(self.library, self.node("Places/Coast"), "Shore", opened)
        self.assertTrue(coast.ok, coast)
        self.assertEqual(2, coast.details["photos_rewritten"], "a branch holding no hidden photo is renamed")

    def test_a_tag_in_the_hidden_branch_deleted_or_retired_is_refused(self):
        """The admin deletes Private/Garden in the tree, or retires Private in the Faces page, while photos carry it: refused, nothing
        written. Made, the tag was taken off the files and out of the tree, and the photos it held were shown to viewers."""
        shown = self.everyone - self.hidden
        before = self.files_and_tree()
        opened = field_values.opened()
        edits = {
            "delete a tag under it": lambda: tag_actions.delete(self.library, self.node("Private/Garden"), "delete", None,
                                                                opened),
            "delete the hidden tag": lambda: tag_actions.delete(self.library, self.node("Private"), "delete", None, opened),
            "retire it": lambda: tag_actions.merge(self.library, "Private", None, opened, retire=True, apply=True),
        }
        for edit, made in edits.items():
            with self.subTest(edit=edit):
                result = made()
                self.assertTrue(result.refused, result)
                self.assertIn("change the hidden tag in Settings first", result.refused)
                self.assertEqual(before, self.files_and_tree(), "no file rewritten, no node taken out")
                self.assertEqual(shown, self.viewer_sees())

    def test_a_branch_holding_a_person_named_on_a_face_only_is_not_moved(self):
        """The admin files a person under Private/Kin and names their face on the coast photo, the file not keyworded, then
        moves Kin out from under Private: refused, as for a photo keyworded. Made, the person was no longer under the hidden
        tag and the coast photo was shown to viewers, their name with it (the Faces page's merge into Family/Kin)."""
        coast = os.path.join(self.home.root, "coast.jpg")
        for made in (tag_actions.set_flags(self.library, self.node("Private"), has_face=1, hidden=None),
                     tag_actions.create(self.library, "Private/Kin/Tamsin Orrell")):
            self.assertTrue(made.ok, made)
        conn = db.connect(self.library.path)
        try:
            face_rows.add_face(conn, coast, box=(5, 5, 25, 25), name="Tamsin Orrell", name_source="manual")
            people_store.rebuild(conn)
            conn.commit()
        finally:
            conn.close()
        shown = self.everyone - self.hidden - {self.made["coast"]}
        self.assertEqual(shown, self.viewer_sees())
        before = self.files_and_tree()
        moved = tag_actions.merge(self.library, "Private/Kin", "Family/Kin", field_values.opened(), apply=True)
        self.assertTrue(moved.refused, moved)
        self.assertIn("change the hidden tag in Settings first", moved.refused)
        self.assertEqual(before, self.files_and_tree())
        self.assertEqual(shown, self.viewer_sees())

    def test_a_hidden_tag_naming_no_tag_is_refused_while_the_old_one_hides_photos(self):
        """The admin types Privat in Settings: refused, nothing written, the sentence naming how many photos would be shown.
        Made, it hid nothing and every photo was shown to viewers, with nothing said. A tag the tree holds is taken, and the
        reply says how many photos it hides; a dry run says the same."""
        shown = self.everyone - self.hidden
        local = self.app(security.LOCAL_DOOR).test_client()
        typo = local.post("/library/api/settings", base_url=LOCAL, headers={"X-TagPup": "1"},
                          json={"values": {library_settings.HIDDEN_TAG: "Privat"}})
        self.assertEqual(400, typo.status_code, typo.get_data(as_text=True))
        self.assertIn("would be shown to viewers", typo.get_json()["error"])
        self.assertIn("3 photo(s)", typo.get_json()["error"])
        self.assertEqual("Private", self.held())
        self.assertEqual(shown, self.viewer_sees())
        dry = library_settings.change(self.library, {library_settings.HIDDEN_TAG: "Privat"}, apply=False)
        self.assertTrue(dry.refused, "a dry run is refused as the change is")
        garden = local.post("/library/api/settings", base_url=LOCAL, headers={"X-TagPup": "1"},
                            json={"values": {library_settings.HIDDEN_TAG: "Private/Garden"}})
        self.assertEqual(200, garden.status_code, garden.get_data(as_text=True))
        self.assertEqual(1, garden.get_json()["hidden_photos"], "the reply says what the new tag hides")
        self.assertEqual(self.everyone - {self.made["garden"]}, self.viewer_sees())

    def test_a_tag_made_in_another_case_is_the_hidden_tag_already_there(self):
        """A contributor makes the tag private (or PRIVATE/Garden) beside Private: it is the node already there, as a tag
        written on a photo is, never a twin differing only in case. A twin filed a photo whose tag was saved as private under
        it, not under the hidden tag, and the photo was shown to viewers. The admin typing private/garden in Settings stores
        the node's own spelling."""
        contributor, _ = self.signed_in("tern")
        for typed, tag in (("private", "Private"), ("PRIVATE/Garden", "Private/Garden"), ("PRIVATE/Shed", "Private/Shed")):
            made = contributor.post("/library/api/taxonomy/create", base_url=REMOTE, headers={"X-TagPup": "1"},
                                    json={"name": typed})
            self.assertEqual(200, made.status_code, made.get_data(as_text=True))
            self.assertEqual(tag, made.get_json()["tag"])
        conn = db.connect(db.readonly_uri(self.library.path), uri=True)
        try:
            tree = [tag for (tag,) in conn.execute("SELECT tag FROM tag_taxonomy")]
        finally:
            conn.close()
        self.assertEqual(["Private"], [tag for tag in tree if tag.lower() == "private"], "no twin of the hidden tag")
        self.assertEqual(["Private/Shed"], [tag for tag in tree if tag.lower() == "private/shed"])
        harbour = os.path.join(self.home.root, "harbour.jpg")
        held = os.stat(harbour)
        saved = contributor.post("/library/api/photos/write", base_url=REMOTE, headers={"X-TagPup": "1"}, json={
            "op": "set", "changes": {harbour: {
                "id": self.made["harbour"], "stamp": {"mtime": held.st_mtime, "size": held.st_size},
                "tags": ["Places/Coast", "private"], "base": {"tags": ["Places/Coast", "Private"], "title": ""}}}})
        self.assertEqual(200, saved.status_code, saved.get_data(as_text=True))
        self.assertEqual(self.everyone - self.hidden, self.viewer_sees(), "the photo saved as private is still withheld")
        changed = library_settings.change(self.library, {library_settings.HIDDEN_TAG: "private/garden"})
        self.assertIsNone(changed.refused, changed.refused)
        self.assertEqual("Private/Garden", self.held())

    def test_a_tag_renamed_moved_or_merged_to_another_case_of_the_hidden_tag_goes_to_it(self):
        """The admin renames Places to private, merges Places/Coast into PRIVATE/garden, moves Shelf to places/shelf: each
        goes to the node already there (refused as a tag that exists, joined, moved under it), never a twin differing only
        in case, which a photo's tag saved in that case is filed under instead of the hidden tag."""
        renamed = tag_actions.rename(self.library, self.node("Places"), "private", field_values.opened())
        self.assertIn("already exists", renamed.refused or "")
        merged = tag_actions.merge(self.library, "Places/Coast", "PRIVATE/garden", field_values.opened())
        self.assertEqual("Private/Garden", merged.details["into"])
        shelf = tag_actions.create(self.library, "Shelf")
        moved = tag_actions.delete(self.library, shelf.details["id"], "move", "places/shelf", field_values.opened())
        self.assertIsNone(moved.refused, moved.refused)
        conn = db.connect(db.readonly_uri(self.library.path), uri=True)
        try:
            tree = {tag for (tag,) in conn.execute("SELECT tag FROM tag_taxonomy")}
        finally:
            conn.close()
        self.assertEqual({"Places", "Places/Coast", "Places/shelf"}, {tag for tag in tree if tag.lower().startswith("places")},
                         "moved into Places, not a twin of it")

    def test_an_empty_hidden_tag_renamed_carries_the_setting_and_its_undo_is_refused(self):
        """The admin renames the hidden tag while no photo carries it: the setting follows in the tree's transaction, so a
        photo tagged with the new name is withheld. History does not undo that carry alone (the tree's edit is not in the
        journal): undone, it named a tag no node holds, and a photo tagged since was shown. Renamed back, it follows back."""
        made = tag_actions.create(self.library, "Vault")
        self.assertTrue(made.ok, made)
        changed = library_settings.change(self.library, {library_settings.HIDDEN_TAG: "Vault"})
        self.assertIsNone(changed.refused, changed.refused)
        shown = set(self.everyone)
        self.assertEqual(shown, self.viewer_sees())
        conn = db.connect(db.readonly_uri(self.library.path), uri=True)
        try:
            before = conn.execute("SELECT MAX(id) FROM changes").fetchone()[0]
        finally:
            conn.close()
        renamed = tag_actions.rename(self.library, self.node("Vault"), "Locker", field_values.opened())
        self.assertTrue(renamed.ok, renamed)
        self.assertEqual("Locker", self.held(), "the setting follows the tag it names")
        conn = db.connect(db.readonly_uri(self.library.path), uri=True)
        try:
            carried = [row[0] for row in conn.execute("SELECT id FROM changes WHERE id > ?", (before,))]
        finally:
            conn.close()
        self.assertEqual(1, len(carried), "the setting's change alone: no file held the tag")
        undone = journal_service.undo(self.library, carried[0], apply=True, fields=field_values.opened())
        self.assertTrue(undone.refused, "the carry was undone alone")
        self.assertEqual("Locker", self.held())
        back = tag_actions.rename(self.library, self.node("Locker"), "Vault", field_values.opened())
        self.assertTrue(back.ok, back)
        self.assertEqual("Vault", self.held(), "renamed back, the setting follows it back")
        self.assertEqual(shown, self.viewer_sees())

    def test_a_viewers_faces_are_found_by_their_key_not_by_every_hidden_photo(self):
        """A viewer opens People: the faces listed are checked a chunk at a time by their primary key. Driven instead by
        idx_faces_photo_id, the planner walked every withheld photo against the chunk: 16 s for 2,000 faces on the largest
        library, whose hidden branch stood in at 44,573 photos (read-only, 2026-12-11)."""
        ran = []
        conn = db.connect(db.readonly_uri(self.library.path), uri=True)
        try:
            store.withhold(conn, "Private")
            conn.set_trace_callback(ran.append)
            # A page of faces as People asks for them, most of the ids no face of this small library.
            page = [self.face, self.open_face] + list(range(1000, 1498))
            self.assertEqual({self.face}, store.withheld_faces(conn, page))
            conn.set_trace_callback(None)
            looked = [sql for sql in ran if "FROM faces" in sql]
            self.assertEqual(1, len(looked), ran)
            plan = " ".join(row[-1] for row in conn.execute("EXPLAIN QUERY PLAN " + looked[0]))
        finally:
            conn.close()
        self.assertIn("SEARCH faces USING INTEGER PRIMARY KEY", plan)

    def test_a_library_holding_no_such_tag_reads_as_it_did(self):
        conn = db.connect(db.readonly_uri(self.library.path), uri=True)
        try:
            store.withhold(conn, "Nowhere/Kept")
            self.assertEqual(set(), store.withheld_among(conn, self.everyone))
            self.assertEqual(len(self.everyone), store.count(conn, store.Source(store.ALL)))
        finally:
            conn.close()


if __name__ == "__main__":
    unittest.main()
