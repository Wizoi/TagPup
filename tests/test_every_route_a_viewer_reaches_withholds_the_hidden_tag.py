"""The guard of the hidden tag (Views, V43; docs/plans/logins-roles-and-public-access.md, cut 5): every route a viewer at
the remote door reaches -- each (rule, method) of tagpup.web.auth.NEEDS whose need is VIEW, in both apps -- is asked as a
viewer of a library whose hidden tag holds photos, and its reply names none of them: no id, file name, folder, tag or
person of theirs. A route added to VIEW must say here how a viewer asks it (ASKS), or why it carries nothing of a photo
(CARRIES_NOTHING); a new route that read photos or faces past store.library_view showed them, and no test failed. Each ask
must tell a contributor something hidden, or its rule is named in TELLS_NOBODY with why: an ask reaching none of the hidden
photos proves nothing of what the rule withholds from a viewer.
"""
import os
import io
import re
import zipfile
import sys
import unittest

from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import face_rows  # noqa: E402
import photo_rows  # noqa: E402
from test_the_remote_door import REMOTE, RemoteDoor  # noqa: E402

from tagpup.services import accounts  # noqa: E402
from tagpup.services import settings as library_settings  # noqa: E402
from tagpup.services import tags as tag_actions  # noqa: E402
from tagpup.store import db  # noqa: E402
from tagpup.store import people as people_store  # noqa: E402
from tagpup.web import auth  # noqa: E402

#: The library's hidden tag, a name no default spells, so a reply naming it names this library's.
HIDDEN = "Sequestered"
JUNE = {"EXIF:DateTimeOriginal": "2020:06:14 10:00:00"}
#: The day only hidden photos were taken: Today's picks of it are theirs for a contributor.
MARCH = {"EXIF:DateTimeOriginal": "2019:03:02 09:00:00"}
#: Where the hidden photos' and faces' ids start: numbers no count, size or stamp of the fixture is.
FIRST_HIDDEN_PHOTO, FIRST_HIDDEN_FACE = 4610400, 5820400

#: The rules a viewer reaches that are not asked, each with why it carries nothing of a photo.
CARRIES_NOTHING = {
    **{(rule, "GET"): "the page's own code, style or icons: the same file for every library and every person"
       for rule in auth._PAGE_FILES.split()},
    ("/api/signout", "POST"): "ends the person's session; its reply is a status",
    ("/api/usage", "POST"): "what a page saw, reported; its reply is 204 and empty (test_recording_what_family_look_at "
                            "holds a hidden photo out of what is written)",
    ("/passkeys", "GET"): "the passkeys page's own html: the same file for every person",
    ("/account", "GET"): "My account's own html: the same file for every person",
    ("/api/account", "GET"): "the person's own login, name, email and sessions: nothing of a photo",
    ("/api/account/details", "POST"): "the person's own name and email set; its reply is a status",
    ("/api/account/password", "POST"): "the person's own password changed; its reply is a status and a count",
    ("/api/account/sign-out-elsewhere", "POST"): "the person's other sessions ended; its reply is a status and a count",
    ("/api/account/sessions", "GET"): "the person's own sessions: when, by which door and in what browser",
    ("/api/account/sessions/end", "POST"): "one of the person's own sessions ended; its reply is a count and those left",
    ("/api/account/confirm", "POST"): "the person's own session confirmed by their password; its reply is a status",
    ("/api/account/confirm/passkey/options", "POST"): "a passkey ceremony's options: the site's name and the ids of "
                                                      "the person's own passkeys",
    ("/api/account/confirm/passkey", "POST"): "the person's own session confirmed by their passkey; its reply is a "
                                              "status",
    ("/api/passkeys", "GET"): "the person's own passkeys: names they gave and dates, nothing of a photo",
    ("/api/passkeys/options", "POST"): "a passkey ceremony's options: the site's name and the person's login",
    ("/api/passkeys/add", "POST"): "a passkey added to the person's own; its reply is a status and its id",
    ("/api/passkeys/remove", "POST"): "one of the person's own passkeys removed; its reply is a status",
    ("/api/collections/create", "POST"): "a collection of the person's own made; its reply is its id and the name asked (a hidden photo is one the library lacks: test_a_person_keeps_collections)",
    ("/api/collections/rename", "POST"): "a collection of the person's own renamed; its reply is a status (a hidden photo is one the library lacks: test_a_person_keeps_collections)",
    ("/api/collections/delete", "POST"): "a collection of the person's own deleted; its reply is a status (a hidden photo is one the library lacks: test_a_person_keeps_collections)",
    ("/api/collections/add", "POST"): "a collection of the person's own added to; its reply is a count (a hidden photo is one the library lacks: test_a_person_keeps_collections)",
    ("/api/collections/remove", "POST"): "a collection of the person's own taken from; its reply is a count (a hidden photo is one the library lacks: test_a_person_keeps_collections)",
    ("/api/collections/members", "GET"): "who the person's own collection is shared with, and the family accounts it may be: names and logins, nothing of a photo",
    ("/api/collections/members", "POST"): "a member of the person's own collection set or taken off; its reply is a count",
    ("/api/collections/favorite", "POST"): "the person's own Favorites hearted or not; its reply is a count and which of the asked ids are hearted (a hidden photo is one the library lacks: test_a_person_keeps_collections)",
}

#: The rules asked whose reply tells nobody, a contributor either, anything of the hidden photos, each with why: every other
#: asked rule must tell a contributor something hidden, or its ask proves nothing of what it withholds from a viewer.
TELLS_NOBODY = {
    ("/api/me", "GET"): "the person signed in and their role",
    ("/api/databases", "GET"): "the libraries the person may open, by name",
    ("/api/rules", "GET"): "what may be set: the same rules for every library",
    ("/api/server", "GET"): "the server's version and the work it is busy with, by kind",
    ("/api/sync", "GET"): "when the library was last in step with its folders",
    ("/api/folder/index-status", "GET"): "the indexer's progress on the folder asked: a status, a percent and a sentence",
    ("/api/clip/convert-plan", "GET"): "what a clip needs to play, an action and a sentence, never its name; the clip is "
                                       "found as /api/video-file finds it (_clip_asked), whose ask reaches the hidden clip",
}

#: How a viewer asks each rule: [(query or JSON body, the secrets the ask itself names, which a reply may repeat)], each
#: built from the fixture (`t`). A rule taking an id is asked for each hidden one, and answers it as no photo of the library.
ASKS = {
    ("/api/me", "GET"): lambda t: [({}, ())],
    ("/api/databases", "GET"): lambda t: [({}, ())],
    ("/api/rules", "GET"): lambda t: [({}, ())],
    ("/api/server", "GET"): lambda t: [({}, ())],
    ("/api/sync", "GET"): lambda t: [({}, ())],
    ("/api/folder/index-status", "GET"): lambda t: [({"path": t.folder}, ("Hollowmere",))],
    ("/api/library/cards", "GET"): lambda t: [({"ids": ",".join(str(i) for i in sorted(t.every_id))}, ())],
    ("/api/library/covers", "GET"): lambda t: [
        ({"section": "keywords", "rows": '[{"id": "k", "kind": "keyword", "value": "%s"}]' % HIDDEN}, (HIDDEN,)),
        ({"section": "folders", "rows": '[{"id": "f", "kind": "folder", "value": "%s", "recursive": true}]'
          % t.folder.replace("\\", "\\\\")}, ("Hollowmere",)),
        ({"section": "people", "rows": '[{"id": "p", "kind": "person", "value": "%s"}]' % t.kin}, t.person_words)],
    ("/api/library/recent-folders", "GET"): lambda t: [
        ({}, ()), ({"limit": "96"}, ()), ({"limit": "1", "offset": "1"}, ()),
        ({"among": '{"kind": "keyword_only", "value": "%s"}' % HIDDEN}, (HIDDEN,)),
        ({"among": '{"kind": "person", "value": "%s"}' % t.kin}, t.person_words)],
    ("/api/library/find", "GET"): lambda t: [({"path": path}, (word,)) for path, word in t.hidden_paths],
    ("/api/library/ids", "GET"): lambda t: [
        ({"kind": "all"}, ()), ({"kind": "keyword", "value": HIDDEN}, (HIDDEN,)),
        ({"kind": "folder", "folder": t.folder, "recursive": "1"}, ("Hollowmere",)),
        ({"kind": "person", "value": t.kin}, t.person_words), ({"kind": "year", "value": "2020"}, ())],
    ("/api/library/ids", "POST"): lambda t: [({"kind": "all"}, ()), ({"kind": "keyword", "value": HIDDEN}, (HIDDEN,))],
    ("/api/library/navigator", "GET"): lambda t: [({"section": section}, ()) for section in
                                                  ("folders", "keywords", "people", "dates")],
    ("/api/library/photo", "GET"): lambda t: t.by_hidden_photo(),
    ("/api/library/selection/tally", "POST"): lambda t: [({"selection": {"ids": sorted(t.every_id)}}, ())],
    # And as stored, the Faces page's pixels for its face boxes: the route's other copy.
    ("/api/photo-file", "GET"): lambda t: t.by_hidden_photo()
    + [(dict(asked, stored="1"), echoed) for asked, echoed in t.by_hidden_photo()],
    ("/api/photo-thumb", "GET"): lambda t: t.by_hidden_photo(),
    # And as its playable copy, the route's other copy of a hidden clip's bytes.
    ("/api/video-file", "GET"): lambda t: t.by_hidden_photo()
    + [(dict(asked, copy="playable"), echoed) for asked, echoed in t.by_hidden_photo()],
    ("/api/clip/convert-plan", "GET"): lambda t: t.by_hidden_photo(),
    ("/api/face-crop", "GET"): lambda t: [({"id": face}, (str(face),)) for face in sorted(t.hidden_faces)],
    ("/api/photo-faces", "GET"): lambda t: [({"path": path}, (word,)) for path, word in t.hidden_paths]
    + [({"path": t.coast}, ())],
    ("/api/face-matches", "GET"): lambda t: [({"id": t.open_face}, ())]
    + [({"id": face}, (str(face),)) for face in sorted(t.hidden_faces)],
    ("/api/people", "GET"): lambda t: [({}, ()), ({"include_hidden": "1"}, ())],
    ("/api/tags", "GET"): lambda t: [({}, ())],
    ("/api/taxonomy/tree", "GET"): lambda t: [({}, ())],
    ("/api/people-faces", "GET"): lambda t: [({}, ())],
    ("/api/people-face-samples", "GET"): lambda t: [({}, ())],
    ("/api/today", "GET"): lambda t: [({"md": "06-14", "year": "2026"}, ()), ({"md": "01-01", "year": "2026"}, ()),
                                      ({"md": "03-02", "year": "2026"}, ())],
    ("/api/today/cloud", "GET"): lambda t: [({"window": "06-01..06-30,2000..2030", "raw": "1"}, ()),
                                            ({"window": "06-01..06-30,2000..2030"}, ()),
                                            ({"window": "01-01..12-31,2000..2030", "raw": "1"}, ())],
    # Each person's own collection holds the hidden photos, by id and through their folder (kept()): asked by both ids.
    ("/api/collections", "GET"): lambda t: t.kept() and [({}, ()), ({"photos": ",".join(str(i) for i in sorted(t.every_id))}, ())],
    # The folder is named to the viewer whose own item it is, missing: they added it while they could see it.
    ("/api/collections/photos", "GET"): lambda t: [(dict(asked, id=str(each)), ("Hollowmere",)) for each in t.kept()
                                                   for asked in ({}, {"cloud": "1", "order": "taken-desc"})],
    # Each person's own Favorites holds every photo, hearted before the tag hid them: asked by every id.
    ("/api/collections/favorites", "GET"): lambda t: t.kept() and [({"ids": ",".join(str(i) for i in sorted(t.every_id))}, ())],
    # The admin's album of a collection holding every photo by id and the hidden folder, published to family.
    ("/api/albums", "GET"): lambda t: t.album() and [({}, ())],
    ("/api/albums/one", "GET"): lambda t: [({"id": str(t.album())}, ())],
    # Its ZIP: the names of the files in it are what it tells (`named` reads them).
    ("/api/albums/download", "GET"): lambda t: [({"id": str(t.album())}, ())],
}


class EveryRouteAViewerReaches(RemoteDoor):
    def setUp(self):
        super().setUp()
        self.folder = os.path.join(self.home.root, "Hollowmere")
        os.makedirs(self.folder)
        self.coast = os.path.join(self.home.root, "coast.jpg")
        quillwort, marram, kelp = (os.path.join(self.folder, name + ".jpg") for name in ("quillwort", "marram", "kelp"))
        samphire = os.path.join(self.home.root, "samphire.jpg")
        for path in (self.coast, quillwort, marram, samphire, kelp):
            Image.new("RGB", (60, 30)).save(path)
        eelgrass = os.path.join(self.folder, "eelgrass.mp4")
        with open(eelgrass, "wb") as clip:
            clip.write(bytes(64))
        self.kin = HIDDEN + "/Kin/Odile Brackwater"
        self.person_words = ("Odile", "Brackwater", HIDDEN)
        likeness = face_rows.vector_of(4242)
        conn = db.connect(self.library.path)
        try:
            coast = photo_rows.add_read(conn, self.coast, dict(JUNE, **{"XMP:Subject": ["Places/Coast"]}))
            self.open_face = face_rows.add_face(conn, self.coast, box=(5, 5, 25, 25), embedding=likeness)
            # The hidden rows' ids start far from any number the fixture's replies hold otherwise.
            for table, first in (("photos", FIRST_HIDDEN_PHOTO), ("faces", FIRST_HIDDEN_FACE)):
                conn.execute("DELETE FROM sqlite_sequence WHERE name = ?", (table,))
                conn.execute("INSERT INTO sqlite_sequence (name, seq) VALUES (?, ?)", (table, first))
            self.hidden = {
                photo_rows.add_read(conn, quillwort, dict(JUNE, **{"XMP:Subject": [HIDDEN + "/Lanternfish"]})),
                photo_rows.add_read(conn, marram, dict(JUNE, **{"XMP:Subject": [HIDDEN, "Places/Coast"]})),
                photo_rows.add_read(conn, samphire, dict(JUNE)),
                photo_rows.add_read(conn, kelp, dict(MARCH, **{"XMP:Subject": [HIDDEN + "/Lanternfish"]})),
                photo_rows.add_read(conn, eelgrass, dict(MARCH, **{"XMP:Subject": [HIDDEN]}))}
            self.hidden_faces = {face_rows.add_face(conn, quillwort, box=(5, 5, 25, 25), embedding=likeness)}
            conn.commit()
        finally:
            conn.close()
        self.assertTrue(min(self.hidden) > FIRST_HIDDEN_PHOTO and coast < FIRST_HIDDEN_PHOTO)
        node = self.node(HIDDEN)
        for made in (tag_actions.set_flags(self.library, node, has_face=1, hidden=None),
                     tag_actions.create(self.library, self.kin)):
            self.assertTrue(made.ok, made)
        conn = db.connect(self.library.path)
        try:
            # The person filed under the hidden tag is named on a face of a photo whose file is not keyworded with them.
            self.hidden_faces.add(face_rows.add_face(conn, samphire, box=(5, 5, 25, 25), name="Odile Brackwater",
                                                     name_source="manual", embedding=likeness))
            people_store.rebuild(conn)
            conn.commit()
        finally:
            conn.close()
        changed = library_settings.change(self.library, {library_settings.HIDDEN_TAG: HIDDEN})
        self.assertIsNone(changed.refused, changed.refused)
        self.assertEqual(5, changed.details["hidden_photos"])
        self.every_id = self.hidden | {coast, self.photo_id}
        self.hidden_paths = [(quillwort, "quillwort"), (marram, "marram"), (samphire, "samphire"), (kelp, "kelp"),
                             (eelgrass, "eelgrass")]
        self.secrets = ([HIDDEN, "Lanternfish", "Hollowmere", "quillwort", "marram", "samphire", "kelp", "eelgrass", "Odile",
                         "Brackwater"]
                        + [str(each) for each in self.hidden | self.hidden_faces])

    def kept(self):
        if getattr(self, "_kept", None):
            return self._kept
        """A collection of the viewer's and one of the contributor's, each holding every photo by id and the hidden folder,
        written by the service as it writes one kept before the tag hid them, the contributor's shared with the viewer
        (Can add: docs/plans/shared-collections.md): their ids."""
        from tagpup.services import collections
        made = []
        for login in ("wren", "tern"):
            collection_id = collections.create(self.library, login, "Kept")["id"]
            collections.add(self.library, login, collection_id, sorted(self.every_id))
            collections.add(self.library, login, collection_id, folder=self.folder)
            collections.favorite(self.library, login, sorted(self.every_id), True)
            made.append(collection_id)
        wren = next(p["id"] for p in accounts.people(self.accounts) if p["login"] == "wren")
        collections.set_member(self.library, "tern", made[1], wren, collections.ADD)
        self._kept = made
        return made

    def album(self):
        """The admin's collection of every photo by id and the hidden folder, published as an album: its id."""
        if getattr(self, "_album", None):
            return self._album
        from tagpup.services import albums, collections
        made = collections.create(self.library, "warden", "Kept")["id"]
        collections.add(self.library, "warden", made, sorted(self.every_id))
        collections.add(self.library, "warden", made, folder=self.folder)
        albums.publish(self.library, "warden", made, {"cover": max(self.hidden), "people": True}, admin=True)
        self._album = made
        return made

    def node(self, tag):
        conn = db.connect(db.readonly_uri(self.library.path), uri=True)
        try:
            return conn.execute("SELECT id FROM tag_taxonomy WHERE tag = ?", (tag,)).fetchone()[0]
        finally:
            conn.close()

    def by_hidden_photo(self):
        return [({"id": photo_id}, (str(photo_id),)) for photo_id in sorted(self.hidden)]

    @staticmethod
    def said(reply):
        """A reply's words: a ZIP's the names of the files it holds and its note's text, any other reply's its body."""
        if reply.mimetype != "application/zip":
            return reply.get_data(as_text=True)
        with zipfile.ZipFile(io.BytesIO(reply.get_data())) as archive:
            return "\n".join(archive.namelist() + [archive.read(name).decode("utf-8", "replace")
                                                     for name in archive.namelist() if name.endswith(".txt")])

    @staticmethod
    def picture(reply):
        return bool(reply.mimetype) and reply.mimetype.startswith(("image/", "video/"))

    def named(self, body, echoed):
        """The secrets `body` names that the ask did not: a word without case, an id as a whole number."""
        found = []
        for secret in self.secrets:
            if secret in echoed:
                continue
            pattern = r"(?<!\d)%s(?!\d)" % secret if secret.isdigit() else re.escape(secret)
            if re.search(pattern, body, 0 if secret.isdigit() else re.IGNORECASE):
                found.append(secret)
        return found

    def test_every_view_route_names_nothing_of_the_hidden_photos_to_a_viewer(self):
        """A viewer signed in to each app asks every rule they may: no reply names a hidden photo's id, file, folder or
        tag, a hidden face's id, or the person filed under the hidden tag. A contributor asking the same is told them (the
        fixture holds what the guard looks for)."""
        asked = set()
        told_a_contributor = set()
        self.person("tern", {"library.db": "contributor"})
        app = self.app()
        rules = {(rule.rule, method) for rule in app.url_map.iter_rules() for method in rule.methods}
        viewer, _ = self.signed_in("wren", app=app)
        contributor, _ = self.signed_in("tern", app=app)
        for (rule, method), need in sorted(auth.NEEDS.items()):
            if need != auth.VIEW or (rule, method) not in rules or (rule, method) in CARRIES_NOTHING:
                continue
            self.assertIn((rule, method), ASKS, "%s %s is a viewer's: say here how a viewer asks it, or why it "
                                                "carries nothing of a photo" % (method, rule))
            asked.add((rule, method))
            for ask, echoed in ASKS[(rule, method)](self):
                with self.subTest(rule=rule, method=method, ask=ask):
                    replies = {}
                    for who, client in (("viewer", viewer), ("contributor", contributor)):
                        if method == "POST":
                            replies[who] = client.post("/library" + rule, base_url=REMOTE, json=ask,
                                                       headers={"X-TagPup": "1"})
                        else:
                            # Buffered: a streamed answer is closed, as the server closes it (a Download's turn ends).
                            replies[who] = client.get("/library" + rule, base_url=REMOTE, query_string=ask, buffered=True)
                    reply = replies["viewer"]
                    self.assertLess(reply.status_code, 500, self.said(reply)[:300])
                    self.assertNotEqual(403, reply.status_code, "a viewer's route refused a viewer")
                    if self.picture(reply):
                        self.assertFalse(echoed, "a hidden photo's picture was served to a viewer")
                    else:
                        body = self.said(reply)
                        self.assertEqual([], self.named(body, echoed), body[:400])
                    theirs = replies["contributor"]
                    if self.picture(theirs) or self.named(self.said(theirs), echoed):
                        told_a_contributor.add((rule, method))
        self.assertTrue(asked, "no route asked")
        self.assertEqual(set(), set(ASKS) - asked, "an ask of a rule no app holds, or no longer a viewer's")
        # An ask that tells a contributor nothing hidden proves nothing of what it withholds from a viewer: the fixture or
        # the ask does not reach what the rule reads. Each such rule is named in TELLS_NOBODY, with why.
        self.assertEqual(set(), asked - told_a_contributor - set(TELLS_NOBODY),
                         "told a contributor nothing hidden: make its ask reach the hidden photos, or say in TELLS_NOBODY why")
        self.assertEqual(set(), set(TELLS_NOBODY) & told_a_contributor, "named in TELLS_NOBODY, yet tells a contributor")


if __name__ == "__main__":
    unittest.main()
