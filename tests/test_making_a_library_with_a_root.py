"""Making a library with its root (scenario D7; docs/plans/set-roots-for-a-library.md, cut B). The owner presses + in
the picker, names the library and its root and browses to the root's folder; the server writes this machine's map, makes
the library and sets the root on it in one change of its History; Manage folders opens at the root, a folder under it is
added and its photos are held as the root's rows.

How it fails, each a test, on a map shaped like the owner's (one outer root, two roots inside it): a root refused (a
name or a folder that is not one) makes nothing; a root at another root's place under another name, or of a root's name
at another place, is refused by the map, nothing made (one inside or over another's is kept: the deeper root wins), and
one of the same name at the same folder is shared; interrupted after the map is written (before the library, or before
its change commits) the map's entry is harmless and the next create sets the root; two creates at once with one root
name at two folders make one, the second refused by the map with nothing made; the same create twice (a second tab, a
retry after a lost reply) is answered as made and sets the root once; a library of that name there already, holding
photos under the folder, is not converted by a create. A home of the test's own; Flask's test client; fictional names.
"""
import os
import shutil
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import photo_rows  # noqa: E402
import roots_library as rl  # noqa: E402
import web_client  # noqa: E402
from test_file_journal import Crash, crash_at  # noqa: E402

from tagpup import config  # noqa: E402
from tagpup.core import paths  # noqa: E402
from tagpup.core.library import Library  # noqa: E402
from tagpup.core.result import Result  # noqa: E402
from tagpup.services import libraries as library_actions  # noqa: E402
from tagpup.services import roots as roots_service  # noqa: E402
from tagpup.services import settings as library_settings  # noqa: E402
from tagpup.store import db, journal  # noqa: E402
from tagpup.store import roots as store_roots  # noqa: E402

WINDOWS = os.name == "nt"
NAME = "harbour"


@unittest.skipUnless(WINDOWS, "spellings below are Windows paths")
class MakingALibraryWithARoot(unittest.TestCase):
    def setUp(self):
        self.app, self.home = web_client.app_for(self, "tagpup")
        self.client = self.app.test_client()
        self.photos = os.path.join(self.home.root, "Harbour Photos")
        rl.make_jpeg(os.path.join(self.photos, "2025 Regatta", "IMG_0001.jpg"))
        rl.make_jpeg(os.path.join(self.photos, "2025 Coast", "IMG_0002.jpg"))

    def create(self, library="harbour_lib", name=NAME, folder=None):
        root = None if name is None else {"name": name, "folder": folder or self.photos}
        return self.client.post("/library/api/databases/create", json={"db_name": library, "root": root})

    def rows(self, library, sql, params=()):
        conn = db.connect(db.readonly_uri(self.home.library(library + ".db")), uri=True)
        try:
            return conn.execute(sql, params).fetchall()
        finally:
            conn.close()

    def set_changes(self, library, name=NAME):
        return self.rows(library, "SELECT id FROM changes WHERE operation = ?", ("set root: %s" % name,))

    def live_map(self):
        """This machine's map as the owner's is shaped, each root made with a library of its own: `pictures` over the
        folders of `cross-country` and `parkrun`, each holding a photo. {name: folder}."""
        self.pictures = os.path.join(self.home.root, "Pictures")
        places = {"pictures": self.pictures, "cross-country": os.path.join(self.pictures, "Cross Country"),
                  "parkrun": os.path.join(self.pictures, "Parkrun")}
        for name, place in places.items():
            rl.make_jpeg(os.path.join(place, "2025 Meet", "IMG_%s.jpg" % name))
        for name, place in places.items():
            reply = self.create(library=self.library_of(name), name=name, folder=place)
            self.assertEqual(200, reply.status_code, reply.data)
        self.assertEqual({name: (place,) for name, place in places.items()}, self.map())
        return places

    @staticmethod
    def library_of(name):
        return name.replace("-", "_") + "_lib"

    @staticmethod
    def map():
        return {key: tuple(value) for key, value in config.machine_roots().items()}

    def made(self, library):
        return os.path.exists(self.home.library(library + ".db"))

    # ---- the owner's flow --------------------------------------------------------------------------------------------

    def test_a_library_made_with_its_root_holds_a_folder_added_under_it_as_the_roots_rows(self):
        reply = self.create()
        self.assertEqual(200, reply.status_code, reply.data)
        self.assertEqual({"success": True, "db_name": "harbour_lib", "root": NAME, "folder": self.photos},
                         reply.get_json())
        db_path = self.home.library("harbour_lib.db")
        self.assertIn(self.photos, config.machine_roots()[NAME])
        self.assertEqual([NAME], [each["name"] for each in store_roots.listing(db_path)])
        self.assertEqual(1, len(self.set_changes("harbour_lib")), "the root is one change of the library's History")
        self.assertEqual([("@%s" % NAME,)], self.rows("harbour_lib", "SELECT value FROM settings WHERE key = ?",
                                                     (library_settings.ROOTS,)), "the root's place is the folder sync walks")
        library = Library(db_path)
        # A new root holds no indexed photo: the whole of it is ignored until a folder of it is added (2026-09-26).
        self.assertEqual(self.photos, library_settings.of(library).values[library_settings.IGNORED])
        regatta = os.path.join(self.photos, "2025 Regatta")

        # Manage folders, opened at the root: the folder ticked and added, the root taken off the ignored list and its
        # other folder holding photos put on in its place (owner, 2026-12-04, #3690).
        added = library_actions.add(library, [regatta], lambda folders: Result(details={"queued": folders}))
        self.assertIsNone(added.refused, added.refused)
        self.assertEqual([self.photos], added.details["unignored"])
        coast = os.path.join(self.photos, "2025 Coast")
        self.assertEqual([coast], library_settings.of(library).ignored)
        self.assertEqual([("@%s/2025 Regatta" % NAME,)], self.rows("harbour_lib", "SELECT path FROM added_folders"))
        photo = os.path.join(regatta, "IMG_0001.jpg")
        conn = db.connect(db_path)
        try:
            photo_rows.add_read(conn, photo, rl.read(photo))
            conn.commit()
        finally:
            conn.close()
        self.assertEqual([("@%s/2025 Regatta/IMG_0001.jpg" % NAME,)], self.rows("harbour_lib", "SELECT path FROM photos"))
        self.assertEqual([], roots_service.check(library))
        self.assertEqual(200, self.client.get("/harbour_lib/api/databases").status_code)

    def test_a_library_made_without_a_root_is_made_as_before(self):
        reply = self.create(name=None)
        self.assertEqual({"success": True, "db_name": "harbour_lib"}, reply.get_json())
        self.assertEqual([], store_roots.listing(self.home.library("harbour_lib.db")))
        self.assertEqual({}, config.machine_roots())

    def test_a_new_library_makes_its_root_inside_another_librarys_root(self):
        """The owner's map: a library of each inner root beside the outer root's library. A photo under an inner root's
        folder is the inner root's row in its library and the outer root's in the outer root's library."""
        places = self.live_map()
        photo = os.path.join(places["cross-country"], "2025 Meet", "IMG_cross-country.jpg")
        for name, row in (("cross-country", "@cross-country/2025 Meet/IMG_cross-country.jpg"),
                          ("pictures", "@pictures/Cross Country/2025 Meet/IMG_cross-country.jpg")):
            with self.subTest(name=name):
                db_path = self.home.library(self.library_of(name) + ".db")
                self.assertEqual([name], [each["name"] for each in store_roots.listing(db_path)])
                added = library_actions.add(Library(db_path), [os.path.dirname(photo)],
                                            lambda folders: Result(details={"queued": folders}))
                self.assertIsNone(added.refused, added.refused)
                conn = db.connect(db_path)
                try:
                    photo_rows.add_read(conn, photo, rl.read(photo))
                    conn.commit()
                finally:
                    conn.close()
                self.assertEqual([(row,)], self.rows(self.library_of(name), "SELECT path FROM photos"))
                self.assertEqual([], roots_service.check(Library(db_path)))

    def test_a_new_library_shares_a_root_kept_inside_another(self):
        places = self.live_map()
        reply = self.create(library="meets_lib", name="parkrun", folder=places["parkrun"])
        self.assertEqual(200, reply.status_code, reply.data)
        self.assertEqual(["parkrun"], [each["name"] for each in store_roots.listing(self.home.library("meets_lib.db"))])
        self.assertEqual(1, len(self.set_changes("meets_lib", "parkrun")))
        self.assertEqual({name: (place,) for name, place in places.items()}, self.map(), "the map's one place shared")

    def test_where_a_root_may_be_kept_is_the_maps_rule(self):
        """placeable -- what set_root and a create ask before anything is written -- says what the map says, for every
        name and place on a nested map: config.add_machine_root (which refuses a name kept at another place, and every
        map paths.check_locations refuses, the rule each load of the map applies). For a name the map does not keep, it
        is check_locations' verdict. services/roots writes no rule of its own."""
        places = self.live_map()
        kept = self.map()
        candidates = sorted(set(places.values()) | {
            self.home.root, os.path.join(places["cross-country"], "2025 Meet"), os.path.join(self.pictures, "Holidays"),
            os.path.join(self.home.root, "Elsewhere")})
        for each in candidates:
            os.makedirs(each, exist_ok=True)
        copy = os.path.join(self.home.root, "machine_roots_copy.json")
        verdicts = set()
        for name in sorted(places) + ["holidays"]:
            for place in candidates:
                with self.subTest(name=name, place=place):
                    shutil.copyfile(config.machine_roots_path(), copy)
                    try:
                        config.add_machine_root(name, place, path=copy)
                        writer = None
                    except config.MachineMapError as problem:
                        writer = str(problem)
                    if name not in kept:
                        try:
                            paths.check_locations({**kept, name: [place]})
                            rule = None
                        except paths.RootsError as problem:
                            rule = str(problem)
                        self.assertEqual(writer is None, rule is None, (writer, rule))
                    asked, _placed = roots_service.placeable(name, place, rl.machine())
                    self.assertEqual(writer is None, asked.refused is None, (writer, asked.refused))
                    verdicts.add(writer is None)
        self.assertEqual({True, False}, verdicts, "the pairs hold both a place the map keeps and one it refuses")
        self.assertEqual(kept, self.map(), "placeable wrote the map")

    # ---- how it fails ------------------------------------------------------------------------------------------------

    def test_a_root_refused_makes_nothing(self):
        for name, folder, said in (
                ("Harbour Photos", self.photos, "a root's name"),
                (NAME, os.path.join(self.home.root, "Not There"), "not"),
                (NAME, "Harbour Photos", "not an absolute folder")):
            with self.subTest(name=name, folder=folder):
                reply = self.create(name=name, folder=folder)
                self.assertEqual(400, reply.status_code, reply.data)
                self.assertIn(said, reply.get_json()["error"])
                self.assertFalse(self.made("harbour_lib"), "a refused root made the library")
                self.assertEqual({}, config.machine_roots())
        self.assertEqual(400, self.client.post("/library/api/databases/create",
                                               json={"db_name": "harbour_lib", "root": "harbour"}).status_code)

    def test_another_librarys_root_of_another_name_is_refused_and_one_of_the_same_name_is_shared(self):
        """Refused by the map's rule (paths.check_locations, config.add_machine_root): another root's place under another
        name, and a root's name at another place. Not refused: a place inside another root's (live_map made two)."""
        places = self.live_map()
        kept = self.map()
        holidays = os.path.join(self.pictures, "Holidays")
        rl.make_jpeg(os.path.join(holidays, "IMG_0005.jpg"))
        for name, folder, said in (("holidays", places["pictures"], "is listed under 'pictures' and under 'holidays'"),
                                   ("holidays", places["parkrun"], "is listed under 'parkrun' and under 'holidays'"),
                                   ("parkrun", holidays, "keeps a root called parkrun at")):
            with self.subTest(name=name, folder=folder):
                reply = self.create(library="coast_lib", name=name, folder=folder)
                self.assertEqual(400, reply.status_code, reply.data)
                self.assertIn(said, reply.get_json()["error"])
                self.assertFalse(self.made("coast_lib"))
        self.assertEqual(kept, self.map())
        shared = self.create(library="coast_lib", name="pictures", folder=places["pictures"])
        self.assertEqual(200, shared.status_code, shared.data)
        self.assertEqual(["pictures"], [each["name"] for each in store_roots.listing(self.home.library("coast_lib.db"))])
        self.assertEqual(kept, self.map(), "a shared root is the map's one place")

    def test_interrupted_after_the_map_the_next_create_sets_the_root(self):
        db_path = self.home.library("harbour_lib.db")

        def written_then_crash(name, location):
            config.add_machine_root(name, location)
            raise Crash("map written")

        cut_short = roots_service.Machine(config.machine_roots, written_then_crash, config.machine_roots_path)
        with self.assertRaises(Crash):
            library_actions.create(db_path, root=(NAME, self.photos), machine=cut_short)
        self.assertFalse(os.path.exists(db_path), "the library was made before the map")
        self.assertIn(NAME, config.machine_roots(), "a map entry for a root no library has is harmless")

        with mock.patch.object(journal, "_reached", side_effect=crash_at("forward written")):
            with self.assertRaises(Crash):
                library_actions.create(db_path, root=(NAME, self.photos), machine=rl.machine())
        self.assertEqual([], store_roots.listing(db_path), "the root's change was committed in part")
        self.assertEqual(200, self.client.get("/harbour_lib/api/databases").status_code, "every request is refused")

        again = self.create()
        self.assertEqual(200, again.status_code, again.data)
        self.assertEqual([NAME], [each["name"] for each in store_roots.listing(db_path)])
        self.assertEqual(1, len(self.set_changes("harbour_lib")))

    def test_two_creates_at_once_with_one_root_name_at_two_folders_make_one(self):
        """The second create read the map before the first wrote it: the map refuses it, nothing made."""
        coast = os.path.join(self.home.root, "Coast Photos")
        rl.make_jpeg(os.path.join(coast, "IMG_0003.jpg"))
        read_before = roots_service.Machine(lambda: {}, config.add_machine_root, config.machine_roots_path)
        places = self.live_map()
        second = library_actions.create(self.home.library("coast_lib.db"), root=("parkrun", coast), machine=read_before)
        self.assertTrue(second.refused.startswith("The library was not made: "), second.refused)
        self.assertFalse(self.made("coast_lib"))
        self.assertEqual((places["parkrun"],), self.map()["parkrun"])

    def test_the_same_create_twice_sets_the_root_once(self):
        """A second tab, or a retry after a reply was lost: the library holds the root already, at that place, and is
        answered as made, its root set once."""
        places = self.live_map()
        library = self.library_of("parkrun")
        twice = self.create(library=library, name="parkrun", folder=places["parkrun"])
        self.assertEqual(200, twice.status_code, twice.data)
        self.assertEqual({"success": True, "db_name": library, "root": "parkrun", "folder": places["parkrun"]},
                         twice.get_json())
        self.assertEqual(1, len(self.set_changes(library, "parkrun")))
        again = library_actions.create(self.home.library(library + ".db"), root=("parkrun", places["parkrun"]),
                                       machine=rl.machine())
        self.assertIsNone(again.refused, again.refused)
        self.assertEqual((0, None), (again.changed, again.details.get("change")))

    def test_a_library_holding_the_root_on_a_map_that_does_not_place_it_is_not_moved_by_a_create(self):
        """A PC whose map does not place the library's root (a new PC, a map emptied): a create naming the root at
        another folder would write the map there, every row of the library then opened at an unchecked folder. It is
        refused, the map untouched: moving a root is Roots' Change location, which looks at the photos first. At the
        folder the map places it, the create is answered as made."""
        self.assertEqual(200, self.create().status_code)
        db_path = self.home.library("harbour_lib.db")
        regatta = os.path.join(self.photos, "2025 Regatta")
        self.assertIsNone(library_actions.add(Library(db_path), [regatta],
                                              lambda folders: Result(details={"queued": folders})).refused)
        photo = os.path.join(regatta, "IMG_0001.jpg")
        conn = db.connect(db_path)
        try:
            photo_rows.add_read(conn, photo, rl.read(photo))
            conn.commit()
        finally:
            conn.close()
        self.assertEqual([("@%s/2025 Regatta/IMG_0001.jpg" % NAME,)], self.rows("harbour_lib", "SELECT path FROM photos"))
        os.remove(config.machine_roots_path())
        elsewhere = os.path.join(self.home.root, "Other Photos")
        rl.make_jpeg(os.path.join(elsewhere, "IMG_0009.jpg"))

        moved = self.create(folder=elsewhere)
        self.assertEqual(400, moved.status_code, moved.data)
        self.assertIn("Change location", moved.get_json()["error"])
        self.assertEqual({}, config.machine_roots(), "the map was written at a folder nobody checked")
        self.assertEqual(1, len(self.set_changes("harbour_lib")))

        config.add_machine_root(NAME, self.photos)
        again = self.create()
        self.assertEqual(200, again.status_code, again.data)
        self.assertEqual({NAME: (self.photos,)}, self.map())

    def test_a_library_there_already_holding_photos_under_the_folder_is_not_converted_by_a_create(self):
        self.assertEqual(200, self.create(name=None).status_code)
        photo = os.path.join(self.photos, "2025 Regatta", "IMG_0001.jpg")
        conn = db.connect(self.home.library("harbour_lib.db"))
        try:
            photo_rows.add_read(conn, photo, rl.read(photo))
            conn.commit()
        finally:
            conn.close()
        reply = self.create()
        self.assertEqual(400, reply.status_code, reply.data)
        self.assertIn("holds 1 photo(s) under", reply.get_json()["error"])
        self.assertEqual([(photo,)], self.rows("harbour_lib", "SELECT path FROM photos"))
        self.assertEqual({}, config.machine_roots())


if __name__ == "__main__":
    unittest.main()
