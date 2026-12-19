"""The owner changes a gathering's dates (Integration, I44; docs/plans/gather-redesign.md, S3; DECISIONS 2026-12-18,
"... CANCEL AND CHANGE DATES AS DRAWN"; POST /api/gather/dates): changed while a OneDrive folder is fetched, the
running fetch keeps the window and zone it began with (its second page narrowed by the old dates, nothing listed again)
and the next Look in reads the new ones; narrowed, the photos gathered already sit outside the dates with nothing
deleted, a kept one still kept and its held file there, and widened back they are inside again, no candidate row ever
rewritten; a decide and a redate at once both land, as does a redate in the middle of an import; a zone change moves a
photo across the day's edge without re-dating it; two tabs changing the dates, the last written wins and each reply
says the dates it wrote; a finished gathering, a window out of order or a zone this PC does not know is refused with a
sentence and nothing changes. Each reply counts the candidates inside and outside the dates from the write itself.

The services are faked as in tests/test_a_gathering_fetched_reviewed_and_imported (Services, AGathering): a library in a
home of its own, Flask's test client, the candidates made by the real fetch. Fictional names and example.org only.
"""
import os
import sys
import threading
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_a_gathering_fetched_reviewed_and_imported import AGathering, jpeg  # noqa: E402

from tagpup import runtime as runtimes  # noqa: E402
from tagpup.core.result import Result  # noqa: E402
from tagpup.jobs import gather_fetch as fetch_job  # noqa: E402
from tagpup.services import gather_fetch, gather_import, gatherings, https_json  # noqa: E402
from tagpup.store import gather  # noqa: E402

#: The gathering AGathering makes: the 22nd of November in London.
LONDON_DAY = ("2026-11-22T00:00:00Z", "2026-11-23T00:00:00Z", "Europe/London")
#: Some days in December, in Los Angeles.
DECEMBER = ("2026-12-04T00:00:00Z", "2026-12-07T00:00:00Z", "America/Los_Angeles")
GRAPH = "https://graph.microsoft.com/"
NEXT_PAGE = "https://graph.microsoft.com/v1.0/me/drive/items/folder-1/children?$skiptoken=2"


def dated(start, end, zone):
    return {"window_start": start, "window_end": end, "zone": zone}


class Redating(AGathering):

    def redate(self, window, expect=200, gathering=None):
        return self.post("dates", expect, id=self.gathering if gathering is None else gathering, **dated(*window))

    def window(self):
        shown = self.get("one", id=self.gathering)["gathering"]
        return shown["window_start"], shown["window_end"], shown["zone"]

    def rows(self):
        """Every candidate's row as stored: a redate writes none of them."""
        return gather.read(gather.file_in(self.home.data), lambda conn: conn.execute(
            "SELECT * FROM candidates ORDER BY id").fetchall())

    def picked(self, *taken):
        """Picks taken at each of `taken` (Google's createTime), fetched in: their ids by time taken."""
        account = self.connect("google", "g-1", "wren@example.org")
        for n, at in enumerate(taken):
            self.services.add("picker", "pick-%d" % n, "IMG_%04d.jpg" % n,
                              jpeg(self.sent, "p%d.jpg" % n, (40 + 50 * n, 90, 200 - 30 * n)), at)
        self.add_picker(account)
        self.wait()
        return [c["id"] for c in sorted(self.queue(), key=lambda c: c["taken_at"])]

    def outside(self):
        return sorted(c["id"] for c in self.queue(out_of_window=1))


class DatesChangedMidFetch(Redating):
    """A OneDrive folder of two pages: one photo of the 22nd on the first, one of the 22nd and one of December on the
    second; the dates changed to December as the first photo is taken in."""

    def setUp(self):
        super().setUp()
        self.onedrive = self.connect("microsoft", "m-1", "wren@example.org")
        children = [self.child(0, "2026-11-22T10:00:00Z"), self.child(1, "2026-11-22T11:00:00Z"),
                    self.child(2, "2026-12-05T10:00:00Z")]
        self.listed = []
        own = https_json.ask

        def ask(url, form=None, bearer=None, timeout=None, **rest):
            if not url.startswith(GRAPH):
                return own(url, form, bearer, timeout, **rest)
            self.listed.append(url)
            if url == NEXT_PAGE:
                return 200, {"value": children[1:]}
            return 200, {"value": children[:1], "@odata.nextLink": NEXT_PAGE}
        self.enterContext(mock.patch.object(https_json, "ask", ask))
        self.zones = []
        arrive = gather_fetch.arrive

        def arriving(*args):
            self.zones.append(args[6])
            return arrive(*args)
        self.enterContext(mock.patch.object(gather_fetch, "arrive", arriving))

    def child(self, n, taken):
        url = "https://files.example.org/folder/od-%d" % n
        self.services.files[url] = jpeg(self.sent, "o%d.jpg" % n, (200 - 40 * n, 30, 60 + 40 * n))
        return {"id": "od-%d" % n, "name": "IMG_01%02d.jpg" % n, "file": {}, "photo": {"takenDateTime": taken},
                "fileSystemInfo": {"createdDateTime": taken}, "@microsoft.graph.downloadUrl": url}

    def look_in(self):
        """Look in: the folder added (or started over), then fetched here, on this thread."""
        with mock.patch.object(fetch_job.Fetcher, "ask"):
            self.post("sources/add", id=self.gathering, source="onedrive", account=self.onedrive, folder="folder-1")
        return gather_fetch.fetch(self.vl.library, self.home.data, self.gathering, lambda: False)

    def test_the_running_fetch_keeps_its_dates_and_the_next_look_in_reads_the_new_ones(self):
        redated, take = [], gather_fetch._Run._take

        def redating(run, *args):
            take(run, *args)
            if not redated:
                redated.append(self.redate(DECEMBER))
        with mock.patch.object(gather_fetch._Run, "_take", redating):
            fetched = self.look_in()
        self.assertEqual((1, DECEMBER), (redated[0]["changed"], tuple(
            redated[0]["gathering"][key] for key in ("window_start", "window_end", "zone"))))
        self.assertEqual((0, 1), (redated[0]["inside"], redated[0]["outside"]),
                         "counted in the write: the one photo taken in by then is outside December")
        self.assertEqual(2, fetched.changed)
        self.assertEqual(["IMG_0100.jpg", "IMG_0101.jpg"], sorted(c["original_name"] for c in self.queue()),
                         "the second page narrowed by the dates the fetch began with: the December photo not taken")
        self.assertEqual((2, NEXT_PAGE), (len(self.listed), self.listed[-1]), "neither restarted nor listed again")
        self.assertEqual(["Europe/London"] * 2, self.zones, "each arrival dated in the zone the fetch began with")
        self.assertEqual("done", self.added()[0]["state"])
        self.assertEqual(2, len(self.outside()), "both outside the new dates, neither deleted")

        self.listed.clear()
        again = self.look_in()
        self.assertEqual(1, again.changed)
        inside = [c["original_name"] for c in self.queue(out_of_window=0)]
        self.assertEqual(["IMG_0102.jpg"], inside, "the next Look in reads the new dates")
        self.assertEqual("America/Los_Angeles", self.zones[-1])
        self.assertEqual(3, len(self.queue()))


class NarrowedThenWidenedBack(Redating):

    def test_nothing_is_deleted_a_kept_one_stays_kept_and_the_same_are_inside_again(self):
        first, second, third, fourth = self.picked(*("2026-11-22T1%d:00:00.000Z" % n for n in range(4)))
        self.post("decide", id=self.gathering, candidates=[first], status="approved")
        self.post("decide", id=self.gathering, candidates=[fourth], status="rejected")
        stored, counts = self.rows(), self.get("one", id=self.gathering)["gathering"]["counts"]

        narrowed = self.redate(("2026-11-22T11:30:00Z",) + LONDON_DAY[1:])
        self.assertEqual((1, 2, 2), (narrowed["changed"], narrowed["inside"], narrowed["outside"]))
        self.assertEqual(sorted([first, second]), self.outside())
        self.assertEqual("approved", self.queue(status="approved")[0]["status"])
        self.assertEqual(first, self.queue(status="approved")[0]["id"], "kept, though outside the dates")
        self.picture(first, "thumb")   # its held file is still there
        self.assertEqual(stored, self.rows(), "no candidate row rewritten")
        self.assertEqual(counts, narrowed["gathering"]["counts"])

        widened = self.redate(LONDON_DAY)
        self.assertEqual((1, 4, 0), (widened["changed"], widened["inside"], widened["outside"]))
        self.assertEqual([], self.outside())
        self.assertEqual([first], [c["id"] for c in self.queue(status="approved")], "still kept")
        self.assertEqual(sorted([first, second, third, fourth]), sorted(c["id"] for c in self.queue()))
        self.assertEqual(stored, self.rows())


class ARedateRacingADecideOrAnImport(Redating):

    def test_a_decide_and_a_redate_at_once_both_land(self):
        first, second = self.picked("2026-11-22T10:00:00.000Z", "2026-11-22T11:00:00.000Z")
        library, data = self.vl.library, self.home.data
        both, answers = threading.Barrier(2), {}

        def deciding():
            both.wait()
            answers["decide"] = gatherings.decide(library, data, self.gathering, [first, second], "approved")

        def redating():
            both.wait()
            answers["redate"] = gatherings.redate(library, data, self.gathering, *DECEMBER)
        threads = [threading.Thread(target=deciding), threading.Thread(target=redating)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(30)
        self.assertEqual(2, answers["decide"].changed)
        self.assertEqual((1, 0, 2), (answers["redate"]["changed"], answers["redate"]["inside"],
                                     answers["redate"]["outside"]))
        self.assertEqual(DECEMBER, self.window())
        self.assertEqual(sorted([first, second]), sorted(c["id"] for c in self.queue(status="approved")))

    def test_a_redate_in_the_middle_of_an_import_lands_and_the_photo_is_saved(self):
        first, = self.picked("2026-11-22T10:00:00.000Z")
        self.post("decide", id=self.gathering, candidates=[first], status="approved")
        copy, redated = gather_import._copy, []

        def redating(*args):
            redated.append(gatherings.redate(self.vl.library, self.home.data, self.gathering, *DECEMBER))
            return copy(*args)
        with mock.patch.object(gather_import, "_copy", redating), \
                mock.patch.object(runtimes, "index_folder", return_value=lambda folder, report: Result()):
            imported = self.post("import", id=self.gathering)
        self.assertEqual(1, imported["changed"])
        self.assertEqual(["IMG_0000.jpg"], sorted(os.listdir(self.folder)))
        self.assertEqual((1, 0, 1), (redated[0]["changed"], redated[0]["inside"], redated[0]["outside"]))
        self.assertEqual(DECEMBER, self.window())
        self.assertEqual([first], [c["id"] for c in self.queue(status="imported")])


class AZoneChangeMovesAPhotoAcrossTheDaysEdge(Redating):

    def test_the_same_day_in_another_zone_leaves_out_a_photo_of_the_evening_before(self):
        # 03:00 in London on the 22nd is 19:00 on the 21st in Los Angeles
        only, = self.picked("2026-11-22T03:00:00.000Z")
        taken = self.queue()[0]["taken_at"]
        moved = self.redate(("2026-11-22T08:00:00Z", "2026-11-23T07:59:59Z", "America/Los_Angeles"))
        self.assertEqual((1, 0, 1), (moved["changed"], moved["inside"], moved["outside"]))
        self.assertEqual("America/Los_Angeles", moved["gathering"]["zone"])
        self.assertEqual([only], self.outside())
        self.assertEqual(taken, self.queue()[0]["taken_at"], "its instant kept, not re-dated")
        back = self.redate(LONDON_DAY)
        self.assertEqual((1, 0), (back["inside"], back["outside"]))


class AZoneChangeWaitsForFileDatedPhotos(Redating):

    def test_the_zone_is_refused_while_a_photo_dated_from_its_file_is_held_and_the_dates_alone_change(self):
        only, = self.picked("2026-11-22T10:00:00.000Z")
        gather.write(gather.file_in(self.home.data), lambda conn: conn.execute(
            "UPDATE candidates SET taken_from = ? WHERE id = ?", (gather.FROM_FILE, only)))
        refused = self.redate(DECEMBER, 400)
        self.assertEqual(gatherings.ZONE_HELD, refused["error"])
        self.assertEqual(LONDON_DAY, self.window(), "nothing written")
        week = self.redate(("2026-11-20T00:00:00Z", "2026-11-27T00:00:00Z", LONDON_DAY[2]))
        self.assertEqual((1, 1, 0), (week["changed"], week["inside"], week["outside"]))
        self.assertEqual(refused["error"], self.redate(DECEMBER, 400)["error"])


class TwoTabsChangeTheDates(Redating):

    def test_the_last_written_wins_and_each_reply_says_the_dates_it_wrote(self):
        self.picked("2026-11-22T10:00:00.000Z")
        week = ("2026-11-20T00:00:00Z", "2026-11-27T00:00:00Z", "Europe/London")
        first, second = self.redate(week), self.redate(DECEMBER)
        said = lambda reply: tuple(reply["gathering"][key] for key in ("window_start", "window_end", "zone"))
        self.assertEqual((week, (1, 0)), (said(first), (first["inside"], first["outside"])))
        self.assertEqual((DECEMBER, (0, 1)), (said(second), (second["inside"], second["outside"])))
        self.assertEqual(DECEMBER, self.window())
        same = self.redate(DECEMBER)
        self.assertEqual((0, DECEMBER), (same["changed"], said(same)), "those dates already: nothing changed, said")


class ARedateRefused(Redating):

    def test_a_finished_gathering_is_refused_with_a_sentence_and_keeps_its_dates(self):
        self.post("finish", id=self.gathering)
        refused = self.redate(DECEMBER, 400)
        self.assertEqual(gatherings.FINISHED, refused["error"])
        self.assertEqual(LONDON_DAY, self.window())

    def test_a_cancelled_gathering_is_refused_as_cancelled_and_keeps_its_dates(self):
        self.post("cancel", id=self.gathering)
        refused = self.redate(DECEMBER, 400)
        self.assertEqual(gatherings.CANCELLED, refused["error"])
        self.assertEqual(LONDON_DAY, self.window())

    def test_dates_out_of_order_a_zone_unknown_or_another_gathering_change_nothing(self):
        self.assertEqual(gatherings.NO_WINDOW, self.redate((DECEMBER[1], DECEMBER[0], DECEMBER[2]), 400)["error"])
        self.assertEqual(gatherings.NO_WINDOW, self.redate(("4 December", DECEMBER[1], DECEMBER[2]), 400)["error"])
        self.assertEqual(gatherings.NO_ZONE, self.redate(DECEMBER[:2] + ("Harbour/Standard",), 400)["error"])
        self.assertEqual(gatherings.NO_SUCH, self.redate(DECEMBER, 404, gathering=self.gathering + 1)["error"])
        self.assertEqual(LONDON_DAY, self.window())


if __name__ == "__main__":
    unittest.main()
