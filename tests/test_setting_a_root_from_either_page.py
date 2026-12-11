"""The owner sets a root on a library from either page's Roots dialog, and removes it (docs/plans/set-roots-for-a-library.md,
cut C; tagpup/web/roots_routes.py over tagpup.services.roots.set_root / remove_root).

A library that holds photos by this PC's paths (as app_store and dance_school do) is given the root `pictures` from TagPup's
page: a dry run first, with what it would convert, then the change; its photos read back as before and the dialog lists
the root; the removal puts the rows back. What can go wrong on the way, each through the real server: an index running
(refused with the run named, nothing written, never a RootsChanged stop part-way), a crash between the map's write and
the library's change (the map entry is harmless, the next add goes through), two libraries holding one folder under a
root of one name (shared) and of two (refused by the map), a root inside another's place (allowed: the deeper wins), a
share that does not answer (503 with the sentence), and another address (403). Test libraries in homes of their own,
shaped like the owner's: `pictures` with a root inside it.
"""
import json
import os
import sys
import threading
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import own_home  # noqa: E402
import roots_library as rl  # noqa: E402

from tagpup import config  # noqa: E402
from tagpup import runtime as runtimes  # noqa: E402
from tagpup.files import shares  # noqa: E402
from tagpup.services import batches  # noqa: E402
from tagpup.services import settings as library_settings  # noqa: E402
from tagpup.jobs import indexing as indexing_jobs  # noqa: E402
from tagpup.store import roots_convert  # noqa: E402
from tagpup.web import app as web  # noqa: E402
from tagpup.web import roots_gate, roots_ingress  # noqa: E402

WINDOWS = os.name == "nt"


@unittest.skipUnless(WINDOWS, "spellings below are Windows paths")
class SettingARootFromEitherPage(unittest.TestCase):
    """`plain` holds 6 photos under Pictures and 2 elsewhere, every one by this PC's path; `second` holds the same
    Pictures folder."""

    def setUp(self):
        self.home = own_home.for_test(self, prefix="roots_from_pages_")
        self.side = rl.Side(self.home, "plain", real=2, bulk=0, outside=2)
        self.second = rl.Side(self.home, "second", real=2, bulk=0, outside=0, share=self.side)
        self.runtime = runtimes.Runtime()
        self.apps = {}
        for kind in ("tagpup", "tuner"):
            app = web.create_app(kind, startup=self.side.library, runtime=self.runtime)
            app.testing = True
            self.apps[kind] = app.test_client()

    def post(self, path, body, library="plain", app="tagpup"):
        return self.apps[app].post("/%s%s" % (library, path), json=body)

    def get(self, path, library="plain", app="tagpup", **kwargs):
        return self.apps[app].get("/%s%s" % (library, path), **kwargs)

    def add(self, name="pictures", location=None, apply=True, library="plain", app="tagpup"):
        return self.post("/api/roots/add", {"root": name, "location": location or self.side.pictures, "dry_run": not apply},
                         library, app)

    def rows(self, side=None):
        return json.dumps((side or self.side).dump(leave_out=("job_runs",)), default=repr, sort_keys=True)

    def mapped(self):
        return config.machine_roots()

    def listed(self, library="plain", app="tagpup"):
        return [entry["name"] for entry in self.get("/api/roots", library, app).get_json()["roots"]]

    def paths_read(self):
        return sorted(photo["path"] for photo in self.get("/api/photos", app="tuner").get_json())

    def test_set_from_tagpup_then_removed_from_tagtuner_each_a_dry_run_first(self):
        rows, read = self.rows(), self.paths_read()
        self.assertEqual([], self.listed())
        looked = self.add(apply=False)
        self.assertEqual(200, looked.status_code, looked.get_json())
        looked = looked.get_json()
        self.assertEqual((True, True, 0, 6), (looked["success"], looked["dry_run"], looked["changed"],
                                              looked["converted"]["photos.path"]))
        self.assertEqual((rows, {}), (self.rows(), self.mapped()), "a dry run wrote")

        made = self.add().get_json()
        self.assertEqual((True, False, 6), (made["success"], made["dry_run"], made["changed"]))
        self.assertEqual([self.side.pictures], list(self.mapped()["pictures"]))
        self.assertEqual(["pictures"], self.listed())
        self.assertEqual(["pictures"], self.listed(app="tuner"), "TagTuner's dialog lists what TagPup's set")
        self.assertEqual(6, sum(1 for path in self.side.raw_paths("photos", "path") if path.startswith("@pictures/")))
        self.assertEqual(read, self.paths_read(), "the photos read back at the same places")

        again = self.add()
        self.assertEqual(400, again.status_code, "the same add a second time (another tab) is refused, not repeated")
        self.assertIn("has a root called pictures already", again.get_json()["error"])

        looked = self.post("/api/roots/remove", {"root": "pictures", "dry_run": True}, app="tuner").get_json()
        self.assertEqual((True, 6), (looked["success"], looked["converted"]["photos.path"]))
        self.assertEqual(["pictures"], self.listed())
        gone = self.post("/api/roots/remove", {"root": "pictures", "dry_run": False}, app="tuner").get_json()
        self.assertEqual((True, 6), (gone["success"], gone["changed"]))
        self.assertEqual([], self.listed())
        self.assertEqual(0, sum(1 for path in self.side.raw_paths("photos", "path") if path.startswith("@")))
        self.assertIn("pictures", self.mapped(), "the map keeps the root: another library may hold it, an undo needs it")
        self.assertEqual(read, self.paths_read())

    def test_an_index_running_refuses_it_with_the_run_named_and_nothing_is_written(self):
        rows = self.rows()
        self.runtime.index_queues.of(self.side.library)
        with mock.patch.object(indexing_jobs.IndexQueue, "busy", lambda queue: True):
            for apply in (False, True):
                reply = self.add(apply=apply)
                self.assertEqual(409, reply.status_code)
                self.assertIn("an index run is running or queued", reply.get_json()["error"])
            removal = self.post("/api/roots/remove", {"root": "pictures", "dry_run": False})
            self.assertEqual(409, removal.status_code)
        self.assertEqual((rows, {}), (self.rows(), self.mapped()))

    def test_a_batch_of_photo_files_running_refuses_a_set_a_removal_and_a_move_with_the_batch_named(self):
        """A bulk edit of 3,000 photos is under way in this process: setting the root, removing it and moving it are
        refused 409 with the batch named, and nothing is written (a run holding the paths as they were would otherwise
        stop part-way at its next write, store.roots.RootsChanged)."""
        named = "a photo batch of 3,000 photos (tag) is running"
        rows = self.rows()
        with batches.claim(self.side.library, "tag", 3000):
            for apply in (False, True):
                reply = self.add(apply=apply)
                self.assertEqual(409, reply.status_code, reply.get_json())
                self.assertIn(named, reply.get_json()["error"])
            self.assertEqual([named], self.get("/api/roots").get_json()["busy"], "the dialog says it before")
        self.assertEqual((rows, {}), (self.rows(), self.mapped()))

        self.assertTrue(self.add().get_json()["success"])
        rows, mapped = self.rows(), self.mapped()
        elsewhere = os.path.join(os.path.dirname(self.side.pictures), "Moved")
        os.makedirs(elsewhere)
        with batches.claim(self.side.library, "tag", 3000):
            removal = self.post("/api/roots/remove", {"root": "pictures", "dry_run": False})
            self.assertEqual(409, removal.status_code, removal.get_json())
            self.assertIn(named, removal.get_json()["error"])
            moved = self.post("/api/roots/change-location", {"root": "pictures", "location": elsewhere,
                                                              "override": True, "dry_run": False})
            self.assertEqual(409, moved.status_code, moved.get_json())
            self.assertIn(named, moved.get_json()["error"])
        self.assertEqual((rows, mapped), (self.rows(), self.mapped()))

    def test_undoing_a_set_or_a_removal_from_history_is_refused_while_an_index_runs_then_forgets_the_roots(self):
        """Undo from History of the set, and of the removal, while an index of the library runs: refused with the run
        named, the rehearsal too, and nothing written (never a RootsChanged stop part-way through the index). Once it
        ends, the undo goes through, and what this process kept of the library's roots is let go."""
        set_change = self.add().get_json()["change"]
        removal = self.post("/api/roots/remove", {"root": "pictures", "dry_run": False}).get_json()["change"]
        for change, app in ((removal, "tuner"), (set_change, "tagpup")):
            rows, mapped = self.rows(), self.mapped()
            self.runtime.index_queues.of(self.side.library)
            with mock.patch.object(indexing_jobs.IndexQueue, "busy", lambda queue: True):
                for apply in (False, True):
                    reply = self.post("/api/history/%d/undo" % change, {"apply": apply}, app=app)
                    self.assertFalse(reply.get_json()["success"], reply.get_json())
                    self.assertIn("an index run is running or queued", reply.get_json()["error"])
            self.assertEqual((rows, mapped), (self.rows(), self.mapped()), "a refused undo wrote")
            with mock.patch.object(roots_gate, "forget", wraps=roots_gate.forget) as gate, \
                    mock.patch.object(roots_ingress, "forget", wraps=roots_ingress.forget) as ingress:
                undone = self.post("/api/history/%d/undo" % change, {"apply": True}, app=app)
            self.assertEqual(200, undone.status_code, undone.get_json())
            self.assertEqual((1, 1), (gate.call_count, ingress.call_count), "the roots kept here are let go")
        self.assertEqual([], self.listed())
        self.assertEqual(0, sum(1 for path in self.side.raw_paths("photos", "path") if path.startswith("@")))

    def test_a_crash_between_the_maps_write_and_the_change_leaves_a_harmless_map_entry(self):
        real = roots_convert.change

        def crash(*args, **kwargs):
            if kwargs.get("apply"):
                raise RuntimeError("the process was killed here")
            return real(*args, **kwargs)
        with mock.patch.object(roots_convert, "change", crash), self.assertRaises(RuntimeError):
            self.add()
        self.assertEqual([self.side.pictures], list(self.mapped()["pictures"]), "the map was written first")
        self.assertEqual([], self.listed())
        self.assertEqual(200, self.get("/api/photos", app="tuner").status_code, "a map entry no library has is harmless")
        self.assertEqual(6, self.add().get_json()["changed"], "the add made again goes through")

    def test_two_libraries_holding_one_folder_share_a_root_of_one_name_and_the_map_refuses_two(self):
        self.assertEqual(200, self.add().status_code)
        rows = self.rows(self.second)
        other = self.add("harbour", library="second")
        self.assertEqual(400, other.status_code)
        self.assertIn("cannot keep the root harbour there", other.get_json()["error"])
        self.assertEqual(rows, self.rows(self.second))
        shared = self.add(library="second")
        self.assertEqual((200, 6), (shared.status_code, shared.get_json()["changed"]))
        listed = self.get("/api/roots").get_json()["roots"][0]
        self.assertEqual(["second"], listed["shared_with"])

    def test_a_root_inside_another_is_allowed_and_the_deeper_one_holds_its_rows(self):
        trips = os.path.join(self.side.pictures, "Trips")
        inner = self.add("trips", trips)
        self.assertEqual((200, 2), (inner.status_code, inner.get_json()["changed"]), inner.get_json())
        outer = self.add()
        self.assertEqual((200, 4), (outer.status_code, outer.get_json()["changed"]), "the outer takes only the rest")
        self.assertEqual(["pictures", "trips"], self.listed())
        held = self.side.raw_paths("photos", "path")
        self.assertEqual((2, 4), (sum(1 for path in held if path.startswith("@trips/")),
                                  sum(1 for path in held if path.startswith("@pictures/"))))
        # The inner removed while the outer holds its place: its rows would be left native inside the outer's place,
        # and the refusal names the outer and what to do about it.
        inner_gone = self.post("/api/roots/remove", {"root": "trips", "dry_run": False})
        self.assertEqual(400, inner_gone.status_code)
        self.assertIn("row(s) would be left wrong for the library's roots (roots check); the root pictures is set "
                      "around the place of the root trips: remove it, or undo its set, first", inner_gone.get_json()["error"])
        # The outer first, then the inner; set again the other way round, the inner is refused as a count.
        for name in ("pictures", "trips"):
            self.assertEqual(200, self.post("/api/roots/remove", {"root": name, "dry_run": False}).status_code, name)
        self.assertEqual(200, self.add().status_code)
        again = self.add("trips", trips)
        self.assertEqual(400, again.status_code)
        self.assertIn("row(s) held under another of the library's roots", again.get_json()["error"])

    def test_a_check_holds_no_lock_and_another_writer_goes_on_during_it(self):
        """Opening Remove... or pressing Check counts what the change would convert. A dry run of the whole change held
        the library's write lock across its rewrite and rolled it back: 64.9 s on a copy of photo_index, every writer of
        the library waiting and a CLI writer failing "database is locked". A change of the library's settings is made
        while each check counts, and is through before the check ends."""
        self.assertEqual(200, self.add().status_code)
        real, through, writers = roots_convert._early, [], []

        def another_writer():
            changed = library_settings.change(self.side.library, {
                library_settings.IGNORED: os.path.join(self.side.pictures, "Not these %d" % len(through))}, apply=True)
            through.append(changed.refused)

        def counting(*args, **kwargs):
            writer = threading.Thread(target=another_writer, daemon=True)
            writers.append(writer)
            writer.start()
            writer.join(5)
            through.append("waited" if writer.is_alive() else "through")
            return real(*args, **kwargs)
        with mock.patch.object(roots_convert, "_early", counting):
            removal = self.post("/api/roots/remove", {"root": "pictures", "dry_run": True})
        self.assertEqual(200, self.post("/api/roots/remove", {"root": "pictures", "dry_run": False}).status_code)
        with mock.patch.object(roots_convert, "_early", counting):
            again = self.add(apply=False)
        for writer in writers:   # a writer that waited for the check goes through once it ends
            writer.join(30)
        self.assertEqual((200, 200), (removal.status_code, again.status_code), (removal.get_json(), again.get_json()))
        self.assertEqual([None, "through", None, "through"], through)

    def test_a_checks_counts_are_what_the_change_converts_with_one_root_inside_another(self):
        trips = os.path.join(self.side.pictures, "Trips")
        for name, place in (("trips", trips), ("pictures", None)):
            looked = self.add(name, place, apply=False).get_json()
            made = self.add(name, place).get_json()
            self.assertEqual(made["converted"], looked["converted"], name)
            self.assertTrue(made["converted"]["photos.path"], name)
        for name in ("pictures", "trips"):
            looked = self.post("/api/roots/remove", {"root": name, "dry_run": True}).get_json()
            made = self.post("/api/roots/remove", {"root": name, "dry_run": False}).get_json()
            self.assertEqual(made["converted"], looked["converted"], name)

    def test_a_share_that_does_not_answer_is_503_with_the_sentence(self):
        with mock.patch.object(shares, "folder_state", lambda *args, **kwargs: "unanswered"):
            reply = self.add()
        self.assertEqual(503, reply.status_code)
        self.assertEqual(False, reply.get_json()["success"])
        self.assertIn("is not answering just now", reply.get_json()["error"])
        self.assertEqual({}, self.mapped())

    def test_answered_to_this_pc_only(self):
        for path in ("/api/roots/add", "/api/roots/remove"):
            reply = self.apps["tagpup"].post("/plain%s" % path, json={"root": "pictures", "location": self.side.pictures,
                                                                      "dry_run": False},
                                             environ_overrides={"REMOTE_ADDR": "10.0.0.7"})
            self.assertEqual(403, reply.status_code, path)
        self.assertEqual({}, self.mapped())


if __name__ == "__main__":
    unittest.main()
