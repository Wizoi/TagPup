"""The owner names a gathering's folder at its start as a new one, made only by the first Save (Integration, I47;
docs/plans/gather-redesign.md, S5; DECISIONS 2026-12-18, "Gather is a folder that does not exist yet"): named, it is
checked as Create folder checks a name and nothing is made, the Gathering saying the folder to be (`planned`); a second
gathering naming the same new folder is refused at its start, and one naming a folder that stands there already is
offered that folder; Cancel before any Save leaves nothing to remove. The first Save makes the folder, adds it to the
library and files the kept photos into it; an update cutting a Save off between making the folder and pointing the
gathering at it, the Save replayed once, still makes one folder and files each photo once, and so do two Saves at once;
a folder someone else made at that name before the Save is said, never filed into, until the owner chooses it, and
Choose the folder takes it as it stands (added to the library, held by nothing before), twice at once adding it once,
while a folder elsewhere still has to be the library's, a folder at that name removed again before Choose is refused and
never made, and another library's gathering adds nothing to this one; the parent's share away at Save is said and
nothing is made. Before its first Save it is an event's gathering, not a
backfill's: its name is the new folder's, it is offered no suggested folders (its photos out of its dates are kept or
rejected under Outside the dates; the owner, 2026-12-19), and a family's OneDrive folder brings only the photos near its
dates.

Google is faked at tagpup.services.https_json (the I39 file's AGathering); a library in a home of its own, Flask's test
client. Fictional names only.
"""
import datetime
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import photo_rows  # noqa: E402
import test_a_gathering_fetched_reviewed_and_imported as i39  # noqa: E402
from test_a_gathering_fetched_reviewed_and_imported import LOCAL, AGathering  # noqa: E402

from tagpup import runtime as runtimes  # noqa: E402
from tagpup.core.result import Result  # noqa: E402
from tagpup.files import shares  # noqa: E402
from tagpup.services import gather_clusters, gatherings, libraries, photos  # noqa: E402
from tagpup.services.sources import drop  # noqa: E402
from tagpup.store import gather  # noqa: E402
from tagpup.store import roots as store_roots  # noqa: E402

NIGHT = "Harbour Night"


class ANewFolderNamed(AGathering):
    """The I39 library (Pictures/Harbour Day held), a gathering named with the new folder Pictures/Harbour Night."""

    def setUp(self):
        super().setUp()
        self.planned = os.path.join(self.vl.pictures, NIGHT)
        self.account = self.connect("google", "g-1", "wren@example.org")

    def named(self, name=NIGHT, expect=200, parent=None):
        return self.post("create", expect, folder=self.vl.pictures if parent is None else parent, new_folder=name,
                         window_start="2026-11-22T00:00:00Z", window_end="2026-11-23T00:00:00Z", zone="Europe/London",
                         sources=[])

    def kept(self, count):
        """A gathering named with Harbour Night, `count` photos fetched from Google and every one kept."""
        self.gathering = self.named()["gathering"]["id"]
        self.picks(count)
        self.add_picker(self.account)
        self.wait()
        kept = [c["id"] for c in self.queue()]
        self.post("decide", id=self.gathering, candidates=kept, status="approved")
        return kept

    def save(self, expect=200):
        with mock.patch.object(runtimes, "index_folder", return_value=lambda folder, report: Result()):
            return self.post("import", expect, id=self.gathering)

    def row(self):
        return gather.read(gather.file_in(self.home.data), lambda conn: conn.execute(
            "SELECT folder IS NOT NULL, planned IS NOT NULL FROM gatherings WHERE id = ?", (self.gathering,)).fetchone())

    def shown(self):
        return self.get("one", id=self.gathering)["gathering"]


class TheOwnerNamesANewFolder(ANewFolderNamed):

    def test_named_it_is_the_folder_to_be_and_nothing_is_made(self):
        shown = self.named()["gathering"]
        self.assertEqual((self.planned, None, NIGHT), (shown["planned"], shown["folder"], shown["folder_name"]),
                         "named with the new folder, not a backfill")
        self.assertFalse(os.path.exists(self.planned), "nothing made until the first Save")
        listed = self.check(self.client.get("/harbour/api/gather", base_url=LOCAL))["gatherings"]
        self.assertEqual(self.planned, listed[0]["planned"])

    def test_its_drop_link_is_listed_with_the_new_folder(self):
        gathering = self.named()["gathering"]["id"]
        closes = (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=2)).strftime("%Y-%m-%dT%H:%M:%SZ")
        drop.make(self.home.data, gathering, closes)
        self.assertEqual([self.planned], [row["folder"] for row in drop.listed(self.home.data)["links"]])

    def test_a_name_or_place_create_folder_refuses_is_refused_at_the_start(self):
        self.assertIn("not a name Windows takes", self.named("Harbour: Night", 400)["error"])
        elsewhere = os.path.join(self.home.root, "Elsewhere")
        os.makedirs(elsewhere)
        self.assertEqual(photos.NOT_THE_LIBRARYS, self.named(parent=elsewhere, expect=400)["error"])
        self.assertEqual(photos.NO_FOLDER_NAME, self.named("  ", 400)["error"])
        self.assertFalse(os.path.exists(self.planned))

    def test_a_new_folder_is_made_inside_a_container_never_inside_a_gallery(self):
        """Pictures holds no photo directly (a container); Harbour Day holds the library's rows (a gallery)."""
        refused = self.named(parent=self.folder, expect=400)["error"]
        self.assertEqual(photos.PARENT_IS_A_GALLERY % self.folder, refused)
        self.assertFalse(os.path.exists(os.path.join(self.folder, NIGHT)))
        self.assertEqual(photos.PARENT_IS_A_GALLERY % self.folder, photos.make_folder(self.vl.library, self.folder, NIGHT).refused)
        self.assertFalse(os.path.exists(os.path.join(self.folder, NIGHT)))
        self.assertEqual(self.planned, self.named()["gathering"]["planned"], "inside the container it is planned")

    def test_a_second_gathering_naming_the_same_new_folder_opens_the_first(self):
        first = self.named()["gathering"]["id"]
        refused = self.named(expect=409)
        self.assertEqual((gatherings.ONE_OPEN, first), (refused["error"], refused["gathering"]))

    def test_a_folder_standing_at_that_name_is_offered_not_gathered_into(self):
        os.makedirs(self.planned)
        refused = self.named(expect=409)
        self.assertEqual(self.planned, refused["folder"])
        self.assertEqual(gatherings.PLANNED_THERE % (NIGHT, self.vl.pictures), refused["error"])

    def test_cancelled_before_any_save_nothing_was_made_and_the_name_is_free_again(self):
        self.gathering = self.named()["gathering"]["id"]
        cancelled = self.post("cancel", id=self.gathering)
        self.assertEqual(0, cancelled["files"])
        self.assertFalse(os.path.exists(self.planned))
        self.assertEqual(self.planned, self.named()["gathering"]["planned"], "a cancelled one holds no name")


class BeforeItsFirstSaveItIsAnEventsGathering(ANewFolderNamed):

    def test_its_photos_out_of_its_dates_are_offered_no_folder(self):
        """Named Harbour Night inside Pictures: an afternoon of the night itself and one three days later, each as
        many photos as a backfill's suggestion needs (eight): the late ones wait under Outside the dates, and the
        suggested folders, asked while it is open (a page from before the update), are none."""
        self.gathering = self.named()["gathering"]["id"]
        for n in range(gather_clusters.FEWEST_ITEMS):
            self.services.add("picker", "day-%d" % n, "DAY_%d.jpg" % n, i39.jpeg(self.sent, "d%d.jpg" % n, (25 * n, 90, 60)),
                              "2026-11-22T1%d:00:00.000Z" % n)
            self.services.add("picker", "late-%d" % n, "LATE_%d.jpg" % n,
                              i39.jpeg(self.sent, "l%d.jpg" % n, (25 * n, 200, 220)), "2026-11-25T12:0%d:00.000Z" % n)
        self.add_picker(self.account)
        self.wait()
        self.assertEqual(8, sum(c["original_name"].startswith("LATE_") for c in self.queue()), "the late ones are queued")
        self.assertEqual([], self.get("suggestions", id=self.gathering)["suggestions"],
                         "an event's photos out of its dates were offered a folder")


class AFamilysFolderForANewFolder(i39.AOneDrive, ANewFolderNamed):
    """A gathering named with a new folder, a Microsoft account connected (the I39 file's fake Graph): `account`."""

    def test_only_the_photos_near_its_dates_come_before_its_first_save(self):
        dated = i39.TheOwnerChoosesAFamilysFolderOfYears.DATED
        drive = self.services
        party = drive.folder_in(drive.ROOT, "Family shared")
        for shade, (name, (taken, created, _near)) in zip(range(30, 250, 35), dated.items()):
            drive.file_in(party, name, i39.jpeg(self.sent, name, (shade, 80, 80)), taken, created)
        self.gathering = self.named()["gathering"]["id"]
        self.add_onedrive(self.account, party)   # added, then its own Fetch pressed (S4)
        self.wait()
        self.assertEqual(sorted(name for name, (_taken, _created, near) in dated.items() if near),
                         sorted(c["original_name"] for c in self.queue()), "near its dates, as an event's")


class TheFirstSaveMakesTheFolder(ANewFolderNamed):

    def test_it_is_made_added_and_filed_into_and_the_gathering_points_at_it(self):
        self.kept(2)
        saved = self.save()
        self.assertEqual(2, saved["changed"])
        self.assertEqual(["IMG_0000.jpg", "IMG_0001.jpg"], sorted(os.listdir(self.planned)))
        self.assertTrue(libraries.holds(self.vl.library, self.planned))
        shown = self.shown()
        self.assertEqual((self.planned, NIGHT, None), (shown["folder"], shown["folder_name"], shown["planned"]))
        self.assertEqual(0, self.save()["changed"], "a second Save has nothing more to file")

    def test_an_update_mid_save_replayed_once_makes_one_folder_and_files_each_once(self):
        """The server is updated between making the folder and pointing the gathering at it; the page waits out the
        503 and replays the Save once."""
        kept = self.kept(2)
        real = gather.point_at
        with mock.patch.object(gather, "point_at", side_effect=SystemExit("the server stopped for its update")):
            with self.assertRaises(SystemExit):
                self.save()
        self.assertTrue(os.path.isdir(self.planned))
        self.assertEqual((1, 1), self.row(), "marked as making it: the folder there is its own")
        with mock.patch.object(gather, "point_at", side_effect=real) as pointed:
            saved = self.save()
        self.assertEqual((2, 1), (saved["changed"], pointed.call_count))
        self.assertEqual(["IMG_0000.jpg", "IMG_0001.jpg"], sorted(os.listdir(self.planned)))
        self.assertEqual([NIGHT], [n for n in os.listdir(self.vl.pictures) if n.startswith("Harbour N")])
        self.assertEqual({"imported": 2}, {k: v for k, v in self.shown()["counts"].items() if v}, kept)

    def test_named_inside_a_folder_that_became_a_gallery_the_first_save_is_refused_and_makes_nothing(self):
        self.kept(1)
        photo_rows.hold(self.vl.conn, self.vl.pictures)   # a photo indexed directly in Pictures since it was named
        self.vl.conn.commit()
        said = self.save(400)
        self.assertEqual(photos.PARENT_IS_A_GALLERY % self.vl.pictures, said["error"])
        self.assertFalse(os.path.exists(self.planned))
        self.assertEqual((0, 1), self.row(), "not marked as making it: still the folder to be")

    def test_cut_off_before_the_folder_was_added_the_next_save_adds_it(self):
        self.kept(1)
        with mock.patch.object(libraries, "add", side_effect=SystemExit("the server stopped for its update")):
            with self.assertRaises(SystemExit):
                self.save()
        self.assertFalse(libraries.holds(self.vl.library, self.planned))
        self.assertEqual(1, self.save()["changed"])
        self.assertTrue(libraries.holds(self.vl.library, self.planned))
        self.assertEqual(self.planned, self.shown()["folder"])

    def test_made_but_not_added_is_said_without_a_folder_to_offer_and_the_next_save_adds_it(self):
        self.kept(1)
        refused = Result()
        refused.refuse("the share did not answer")
        with mock.patch.object(libraries, "add", return_value=refused):
            said = self.save(400)
        self.assertNotIn("folder", said, "only a folder that stood there before is offered (the 409)")
        self.assertTrue(said["error"].endswith(gatherings.SAVE_AGAIN), said["error"])
        self.assertNotIn("import into it", said["error"], "the next Save adds it, the owner adds nothing")
        self.assertTrue(os.path.isdir(self.planned))
        self.assertEqual(1, self.save()["changed"])
        self.assertTrue(libraries.holds(self.vl.library, self.planned))

    def test_two_saves_at_once_make_one_folder(self):
        self.kept(2)
        real, beside = photos.make_folder, []

        def second_save_first(library, parent, name):   # the other Save makes the folder while this one is about to
            if not beside:
                beside.append(None)
                beside[0] = gatherings.saved_into(library, self.home.data, self.gathering)
            return real(library, parent, name)
        with mock.patch.object(photos, "make_folder", side_effect=second_save_first):
            saved = self.save()
        self.assertEqual((1, self.planned), (beside[0].changed, beside[0].details["folder"]), "the other made it")
        self.assertEqual(2, saved["changed"], "this one found it made, its own, and filed into it")
        self.assertEqual([NIGHT], [n for n in os.listdir(self.vl.pictures) if n.startswith("Harbour N")])
        self.assertEqual((1, 0), self.row())


class TheFolderIsNotThereToMake(ANewFolderNamed):

    def test_one_made_at_that_name_by_someone_else_is_said_until_the_owner_chooses_it(self):
        self.kept(1)
        os.makedirs(self.planned)
        refused = self.save(409)
        self.assertEqual((self.planned, gatherings.PLANNED_THERE % (NIGHT, self.vl.pictures)),
                         (refused["folder"], refused["error"]))
        self.assertEqual([], os.listdir(self.planned), "never filed into unasked")
        self.assertEqual((0, 1), self.row())
        self.assertFalse(libraries.holds(self.vl.library, self.planned), "made in Explorer: no row, not added")
        chosen = self.post("folder", id=self.gathering, folder=self.planned)   # the offer, as the page fills it in
        self.assertEqual((1, self.planned, None), (chosen["changed"], chosen["gathering"]["folder"],
                                                   chosen["gathering"]["planned"]))
        self.assertTrue(libraries.holds(self.vl.library, self.planned), "added as a first Save adds the folder it made")
        self.assertEqual(1, self.save()["changed"])
        self.assertEqual(["IMG_0000.jpg"], os.listdir(self.planned))

    def test_two_chooses_at_once_add_the_folder_once_and_point_once(self):
        self.kept(1)
        os.makedirs(self.planned)
        self.save(409)
        real, beside = libraries.add, []

        def second_choose_first(library, folders, queue):   # the other press adds it while this one is about to
            if not beside:
                beside.append(None)
                beside[0] = gatherings.point_at(library, self.home.data, self.gathering, self.planned)
            return real(library, folders, queue)
        with mock.patch.object(libraries, "add", side_effect=second_choose_first):
            chosen = self.post("folder", id=self.gathering, folder=self.planned)
        self.assertEqual((1, 0), (beside[0]["changed"], chosen["changed"]), "pointed once, the second finds it so")
        self.assertEqual((self.planned, None), (chosen["gathering"]["folder"], chosen["gathering"]["planned"]))
        self.assertEqual(1, self.save()["changed"])
        self.assertEqual(["IMG_0000.jpg"], os.listdir(self.planned))

    def test_a_folder_at_that_name_removed_again_before_choose_is_refused_and_not_made(self):
        self.kept(1)
        os.makedirs(self.planned)
        self.save(409)
        os.rmdir(self.planned)   # removed in Explorer while the offer stood on the page
        refused = self.post("folder", 400, id=self.gathering, folder=self.planned)
        self.assertEqual(gatherings.NOT_HELD, refused["error"])
        self.assertFalse(os.path.exists(self.planned), "never made by a Choose")
        self.assertFalse(libraries.holds(self.vl.library, self.planned))
        self.assertEqual((0, 1), self.row(), "still named with it: the next Save makes it")
        self.assertEqual(1, self.save()["changed"])

    def test_a_folder_elsewhere_must_still_be_the_librarys(self):
        self.kept(1)
        os.makedirs(self.planned)
        elsewhere = os.path.join(self.vl.pictures, "Harbour Dawn")
        os.makedirs(elsewhere)
        refused = self.post("folder", 400, id=self.gathering, folder=elsewhere)
        self.assertEqual(gatherings.NOT_HELD, refused["error"])
        self.assertFalse(libraries.holds(self.vl.library, elsewhere), "only the gathering's own planned folder is added")
        self.assertEqual((0, 1), self.row())

    def test_another_librarys_gathering_named_with_it_adds_nothing_here(self):
        os.makedirs(self.planned)
        to_row = store_roots.to_row(self.vl.conn, self.planned)
        other = gather.write(gather.file_in(self.home.data), lambda conn: gather.add_gathering(
            conn, "other-library.db", None, "2026-11-22T00:00:00Z", "2026-11-23T00:00:00Z", "Europe/London", [], 0,
            "2026-12-15T00:00:00Z", planned=to_row))
        self.post("folder", 400, id=other, folder=self.planned)
        self.assertFalse(libraries.holds(self.vl.library, self.planned), "another library's name adds nothing here")

    def test_the_parents_share_away_at_save_is_said_and_nothing_is_made(self):
        self.kept(1)
        with mock.patch.object(shares, "folder_state", return_value="unanswered"):
            refused = self.save(503)
        self.assertIn("not answering", refused["error"])
        self.assertFalse(os.path.exists(self.planned))
        self.assertEqual((0, 1), self.row(), "nothing marked: the next Save begins again")
        self.assertEqual(1, self.save()["changed"])

    def test_the_parent_removed_between_the_look_and_the_make_leaves_no_mark(self):
        """The look finds no folder; the parent is gone before the make; then someone makes a folder at that name."""
        self.kept(1)

        def gone(library, parent, name):
            refused = Result()
            refused.refuse("The parent folder is not there")
            return refused
        with mock.patch.object(photos, "make_folder", side_effect=gone):
            self.assertIn("parent folder", self.save(400)["error"])
        self.assertEqual((0, 1), self.row(), "the mark let go with nothing made")
        os.makedirs(self.planned)
        self.assertEqual(self.planned, self.save(409)["folder"], "a folder made after is another's, said")
        self.assertEqual([], os.listdir(self.planned), "never filed into unasked")

    def test_a_make_that_lands_late_on_a_slow_share_is_the_gatherings_own(self):
        """The first Save's mkdir answers "unanswered" and the share makes the folder after: the mark stays, so the next
        Save adds it, points the gathering at it and files into it (not a 409 for its own folder)."""
        self.kept(1)

        def late(library, parent, name):
            os.makedirs(os.path.join(parent, name))   # the mkdir lands after SHARE_WAIT
            return shares.folder_refusal(os.path.join(parent, name), "unanswered")
        with mock.patch.object(photos, "make_folder", side_effect=late):
            self.assertIn("not answering", self.save(503)["error"])
        self.assertEqual((1, 1), self.row(), "marked still: the folder may stand")
        self.assertEqual(1, self.save()["changed"], "the next Save adds it and files into it")
        self.assertEqual((1, 0), self.row())
        self.assertEqual(["IMG_0000.jpg"], os.listdir(self.planned))


if __name__ == "__main__":
    unittest.main()
