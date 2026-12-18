"""A gathering's fetch meets a service that fails, and each source stops alone with a sentence (Integration, I40;
docs/plans/event-gathering.md, F5): a download cut off part way through a file stops its source for Fetch again while
the next source is fetched; a photo whose Date Taken is no date ("0000:00:00 00:00:00") is dated by the service; the
library away while a cut-off fetch's candidates are checked is said and the sources go on; a source removed while its
service is away is not written over; an error no one foresaw stops its own source alone. What a service answers is
said for what it means: a 429 or a 5xx is later, a 401 is sign in again, Google's 403 is its links run out, an item gone
at the service is tried again by Fetch again (never "done" without it); Google's 400 is "not finished picking" only as
Google says so; a OneDrive folder is fetched over its second page, and a next page's link that ran out lists the folder
again from its start. The token goes only to the service's own hosts: a redirect is followed only to them. An update's drain
stops a fetch where it was and forgets what waited; a connection that needs signing in mid-fetch stops its source, said;
a Picker video cut off before its check keeps its "compressed copy" when checked, approved meanwhile or not.

The downloads go through the real https_json.download, the far end faked at its opener (FakeService): each file
answered 200, or what a test scripts for one URL (a status, a redirect, a cut mid-file, the network gone). The listings
and the sign-in flow are faked as in tests/test_a_gathering_fetched_reviewed_and_imported (Services). A library in a
home of its own, Flask's test client; the fetch runs on the job's own thread, waited for. Fictional names; the hosts are
the services' public download hosts, the only ones a token may go to.
"""
import collections
import email.message
import http.client
import io
import os
import sys
import threading
import unittest
import urllib.error
import urllib.parse
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import corpus  # noqa: E402
import waiting  # noqa: E402
from test_a_gathering_fetched_reviewed_and_imported import AGathering, exif_jpeg, jpeg  # noqa: E402

from tagpup.core.result import Unavailable  # noqa: E402
from tagpup.files import holding  # noqa: E402
from tagpup.jobs import gather_fetch as fetch_job  # noqa: E402
from tagpup.services import connected_accounts, gather_duplicates, gather_fetch, gather_import  # noqa: E402
from tagpup.services import gatherings, https_json  # noqa: E402
from tagpup.services.sources import google_picker  # noqa: E402
from tagpup.store import gather, gather_review  # noqa: E402

REAL_DOWNLOAD = https_json.download
GOOGLE_FILES = "https://lh3.googleusercontent.com/"
ONEDRIVE_FILES = "https://harbour.files.1drv.com/"


def statuses_of_connections(case):
    """The status of the case's Google connection, as Connected accounts lists it."""
    return [row["status"] for row in connected_accounts.listed(case.home.data) if row["id"] == case.google]


class Cut:
    """An answer of 200 whose body stops half way with `error`."""

    def __init__(self, error):
        self.error = error


class _Reply:
    def __init__(self, data, error=None):
        self.status, self._data, self._error, self._read = 200, data, error, False

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def read(self, size=-1):
        if self._error is not None:
            if self._read:
                raise self._error
            self._read = True
            return self._data[:len(self._data) // 2]
        piece, self._data = (self._data, b"") if size < 0 else (self._data[:size], self._data[size:])
        return piece


class FakeService:
    """The far end of https_json's opener: each file of `services` answered 200, unless `script[url]` holds what that
    URL answers next: a status (int), ("moved", status, location), a Cut, an exception raised at once (the network
    gone), or a function called first whose return is one of those. Each request kept as (host, its Authorization)."""

    def __init__(self, services):
        self.services, self.script, self.asked = services, collections.defaultdict(list), []

    def open(self, request, timeout=None):
        url = request.full_url
        self.asked.append((urllib.parse.urlsplit(url).netloc, request.get_header("Authorization")))
        base = url[:-2] if url.endswith("=d") else url
        answer = self.script[base].pop(0) if self.script[base] else None
        if callable(answer):
            answer = answer()
        if answer is None:
            return _Reply(self.services.files[base])
        if isinstance(answer, Cut):
            return _Reply(self.services.files[base], answer.error)
        if isinstance(answer, BaseException):
            raise answer
        headers = email.message.Message()
        if isinstance(answer, tuple):
            _moved, answer, location = answer
            headers["Location"] = location
        raise urllib.error.HTTPError(url, answer, "answered", headers, io.BytesIO(b"{}"))


class RealDownloads(AGathering):
    def setUp(self):
        super().setUp()
        self.enterContext(mock.patch.object(https_json, "download", REAL_DOWNLOAD))
        self.far = FakeService(self.services)
        self.enterContext(mock.patch.object(https_json, "_OPENER", self.far))
        self.google = self.connect("google", "g-1", "wren@example.org")
        self.onedrive = self.connect("microsoft", "m-1", "wren@example.org")

    def pick(self, n, data=None, taken=None):
        url = GOOGLE_FILES + "pick-%d" % n
        self.services.files[url] = data or jpeg(self.sent, "p%d.jpg" % n, (40 + 50 * n, 90, 200 - 30 * n))
        self.services.picked.append(("pick-%d" % n, "IMG_%04d.jpg" % n, url, taken or "2026-11-22T1%d:00:00.000Z" % n))
        return url

    def file(self, n):
        url = ONEDRIVE_FILES + "od-%d" % n
        self.services.files[url] = jpeg(self.sent, "o%d.jpg" % n, (200 - 40 * n, 30, 60 + 40 * n))
        self.services.folder.append(("od-%d" % n, "IMG_01%02d.jpg" % n, url, "2026-11-22T12:%02d:00Z" % n))
        return url

    def add_both(self):
        with mock.patch.object(fetch_job.Fetcher, "ask"):   # added, then fetched in one run, the Picker's first
            self.add_picker(self.google)
            self.post("sources/add", id=self.gathering, source="onedrive", account=self.onedrive, folder="folder-1")
        self.post("fetch", id=self.gathering)
        self.wait()

    def states(self):
        return {s["source"]: (s["state"], s["said"]) for s in self.added()}

    def names(self):
        return sorted(c["original_name"] for c in self.queue())

    def unsettled(self):
        return gather.read(gather.file_in(self.home.data), lambda conn: conn.execute(
            "SELECT COUNT(*) FROM candidates WHERE signature IS NULL").fetchone()[0])


class ADownloadCutOffPartWay(RealDownloads):

    def test_its_source_stops_for_fetch_again_and_the_next_source_is_fetched(self):
        first = self.pick(0)
        self.pick(1)
        self.file(0)
        self.far.script[first] = [Cut(http.client.IncompleteRead(b"half"))]
        self.add_both()
        state, said = self.states()["google_picker"]
        self.assertEqual("stopped", state)
        self.assertIn("Fetch again later", said)
        self.assertEqual(("done", None), self.states()["onedrive"])
        self.assertEqual(["IMG_0100.jpg"], self.names())
        parts = os.path.join(gather_import.holding_folder(gather.file_in(self.home.data)), holding.PARTS)
        self.assertEqual([], os.listdir(parts), "nothing half held")

        self.post("fetch", id=self.gathering)
        self.wait()
        self.assertEqual(("done", None), self.states()["google_picker"])
        self.assertEqual(["IMG_0000.jpg", "IMG_0001.jpg", "IMG_0100.jpg"], self.names())

    def test_a_reset_or_a_timeout_part_way_is_the_service_away_and_a_full_disk_is_not(self):
        url = self.pick(0)
        for error in (http.client.IncompleteRead(b"half"), ConnectionResetError(10054, "reset"), TimeoutError("late")):
            self.far.script[url] = [Cut(error)]
            with self.assertRaises(Unavailable, msg=type(error).__name__):
                REAL_DOWNLOAD(url, lambda stream: stream.read(1 << 16) + stream.read(1 << 16))

        def full(stream):
            stream.read(16)
            raise OSError(28, "No space left on device")
        with self.assertRaises(OSError) as raised:
            REAL_DOWNLOAD(url, full)
        self.assertEqual(28, raised.exception.errno, "what the taking raises of its own goes on")


class APickedPhotoWhoseDateIsNoDate(RealDownloads):

    def test_it_is_dated_by_the_service_and_the_fetch_goes_on(self):
        self.pick(0, exif_jpeg(30, "0000:00:00 00:00:00"), "2026-11-22T10:00:00.000Z")
        self.pick(1, exif_jpeg(90, "2026:02:30 10:00:00"), "2026-11-22T11:00:00.000Z")
        self.add_picker(self.google)
        self.wait()
        self.assertEqual(("done", None), self.states()["google_picker"])
        self.assertEqual(["2026-11-22T10:00:00Z", "2026-11-22T11:00:00Z"], sorted(c["taken_at"] for c in self.queue()))
        self.assertEqual(0, self.unsettled())


class TheLibraryAwayWhileACutOffFetchIsChecked(RealDownloads):

    def test_the_fetch_says_so_goes_on_and_checks_them_next_time(self):
        self.pick(0)
        with mock.patch.object(gather_fetch, "arrive", side_effect=KeyboardInterrupt), \
                mock.patch.object(fetch_job.Fetcher, "ask"):
            self.add_picker(self.google)
            with self.assertRaises(KeyboardInterrupt):   # the process killed between the arrival and its check
                gather_fetch.fetch(self.vl.library, self.home.data, self.gathering, lambda: False)
        self.assertEqual(1, self.unsettled())
        away = Unavailable("The library cannot be read just now")
        with mock.patch.object(gather_duplicates, "in_library", side_effect=away):
            result = gather_fetch.fetch(self.vl.library, self.home.data, self.gathering, lambda: False)
        self.assertEqual([gather_fetch.UNCHECKED], [what for what, _why in result.errors])
        self.assertIn("cannot be read", result.errors[0][1])
        self.assertEqual("done", self.states()["google_picker"][0], "the source went on: its item was taken in")
        self.assertEqual(1, self.unsettled())

        self.post("fetch", id=self.gathering)
        self.wait()
        self.assertEqual(0, self.unsettled())


class ASourceRemovedWhileItsServiceIsAway(RealDownloads):

    def test_nothing_is_written_for_it_and_the_next_source_is_fetched(self):
        first = self.pick(0)
        self.file(0)

        def removed_then_away():
            gatherings.remove_source(self.vl.library, self.home.data, self.gathering, "google_picker", self.google)
            return urllib.error.URLError("no route to host")
        self.far.script[first] = [removed_then_away]
        self.add_both()
        self.assertEqual({"onedrive": ("done", None)}, self.states())
        self.assertEqual(["IMG_0100.jpg"], self.names())


class AnErrorNoOneForesaw(RealDownloads):

    def test_it_stops_its_own_source_said_and_the_next_is_fetched(self):
        self.pick(0)
        self.file(0)
        real, calls = gather_fetch.arrive, []

        def broken(*args):
            calls.append(1)
            if len(calls) == 1:
                raise LookupError("unforeseen")
            return real(*args)
        with mock.patch.object(gather_fetch, "arrive", broken), self.assertLogs(gather_fetch.logger, "ERROR"):
            self.add_both()
        self.assertEqual({"google_picker": ("stopped", gather_fetch.BROKE), "onedrive": ("done", None)}, self.states())


class AGatheringFinishedWhileAFileIsTakenIn(RealDownloads):

    def test_the_file_is_not_taken_and_the_source_stops_said(self):
        """A Finish that lands between a file downloaded and its candidate's write (the finish route refuses while the
        fetch runs; this is the write's own guard): nothing is added, nothing is left in holding."""
        self.pick(0)
        real = gather_import.take_in

        def finished_first(gather_path, gathering_id, *args, **kwargs):
            gather.write(gather_path, lambda conn: gather_review.finish(conn, gathering_id, "2026-11-23T09:00:00Z"))
            return real(gather_path, gathering_id, *args, **kwargs)
        with mock.patch.object(gather_fetch.gather_import, "take_in", finished_first):
            with mock.patch.object(fetch_job.Fetcher, "ask"):
                self.add_picker(self.google)
            self.post("fetch", id=self.gathering)
            self.wait()
        self.assertEqual(("stopped", gather_import.FINISHED), self.states()["google_picker"])
        gather_path = gather.file_in(self.home.data)
        self.assertEqual(0, gather.read(gather_path, lambda conn: conn.execute(
            "SELECT COUNT(*) FROM candidates WHERE gathering_id = ?", (self.gathering,)).fetchone()[0]))
        folder = gather_import.holding_folder(gather_path)
        self.assertEqual([], holding.held_names(folder))
        self.assertEqual([], os.listdir(os.path.join(folder, holding.PARTS)), "nothing left for the sweep")

    def test_the_whole_run_ends_and_no_other_source_is_begun(self):
        self.pick(0)
        self.file(0)
        real, real_begin, begun = gather_import.take_in, gather_fetch._Run._begin, []

        def finished_first(gather_path, gathering_id, *args, **kwargs):
            gather.write(gather_path, lambda conn: gather_review.finish(conn, gathering_id, "2026-11-23T09:00:00Z"))
            return real(gather_path, gathering_id, *args, **kwargs)

        def noted(run, conn):
            begun.append(run.source)
            return real_begin(run, conn)
        with mock.patch.object(gather_fetch.gather_import, "take_in", finished_first), \
                mock.patch.object(gather_fetch._Run, "_begin", noted):
            self.add_both()
        self.assertEqual(["google_picker"], begun, "the second source was never begun")
        self.assertNotEqual("fetching", self.states()["onedrive"][0])
        self.assertEqual([], self.names(), "nothing downloaded for it")


class TheServiceAnswersOtherThanTheFile(RealDownloads):

    def test_a_429_or_a_5xx_is_later_and_fetch_again_takes_the_rest(self):
        for status in (429, 503):
            with self.subTest(status=status):
                first = self.pick(len(self.services.picked))
                self.far.script[first] = [status]
                self.add_picker(self.google)
                self.wait()
                state, said = self.states()["google_picker"]
                self.assertEqual("stopped", state)
                self.assertIn("Fetch again later", said)
                self.post("fetch", id=self.gathering)
                self.wait()
                self.assertEqual(("done", None), self.states()["google_picker"])
                self.assertEqual(len(self.services.picked), len(self.queue()))

    def test_a_401_says_sign_in_again(self):
        first = self.pick(0)
        self.far.script[first] = [401, 401]
        self.add_picker(self.google)
        self.wait()
        self.assertEqual(("stopped", connected_accounts.REFUSED_SIGN_IN % "Google"), self.states()["google_picker"])
        self.assertEqual(["needs_sign_in"], statuses_of_connections(self))
        self.assertEqual(2, sum(1 for host, _token in self.far.asked if host == "lh3.googleusercontent.com"),
                         "asked again once, with the token refreshed")

    def test_a_401_to_a_token_is_answered_by_one_refresh_and_the_fetch_goes_on(self):
        first = self.pick(0)
        self.far.script[first] = [401]
        self.add_picker(self.google)
        self.wait()
        self.assertEqual(("done", None), self.states()["google_picker"])
        self.assertEqual(["IMG_0000.jpg"], self.names())
        self.assertEqual(["connected"], statuses_of_connections(self))
        tokens = [token for host, token in self.far.asked if host == "lh3.googleusercontent.com"]
        self.assertEqual(2, len(set(tokens)), "the second asked with a refreshed token")

    def test_a_401_to_a_onedrive_link_sent_no_token_is_the_link_run_out_not_the_sign_in(self):
        first = self.file(0)
        self.file(1)
        self.far.script[first] = [401]
        self.post("sources/add", id=self.gathering, source="onedrive", account=self.onedrive, folder="folder-1")
        self.wait()
        self.assertEqual(("stopped", gather_fetch.LINKS_RAN_OUT % "Microsoft"), self.states()["onedrive"])
        self.assertIn("Fetch again", gather_fetch.LINKS_RAN_OUT)
        self.assertEqual(["connected"], [row["status"] for row in connected_accounts.listed(self.home.data)
                                         if row["id"] == self.onedrive], "the connection is not marked")
        self.post("fetch", id=self.gathering)
        self.wait()
        self.assertEqual(("done", None), self.states()["onedrive"])
        self.assertEqual(["IMG_0100.jpg", "IMG_0101.jpg"], self.names(), "the page listed again, its links new")

    def test_a_finished_gathering_is_fetched_no_more_and_said_as_the_pages_say_it(self):
        self.post("finish", id=self.gathering)
        said = gather_fetch.fetch(self.vl.library, self.home.data, self.gathering, lambda: False)
        self.assertEqual(gatherings.FINISHED, said.refused)

    def test_googles_links_run_out(self):
        first = self.pick(0)
        self.far.script[first] = [403]
        self.add_picker(self.google)
        self.wait()
        self.assertEqual(("stopped", gather_fetch.EXPIRED), self.states()["google_picker"])

    def test_an_item_gone_at_the_service_is_tried_again_and_the_rest_come_in(self):
        gone = self.file(0)
        self.file(1)
        self.far.script[gone] = [404]
        self.post("sources/add", id=self.gathering, source="onedrive", account=self.onedrive, folder="folder-1")
        self.wait()
        self.assertEqual(("stopped", gather_fetch.NOT_FETCHED % 1), self.states()["onedrive"])
        self.assertEqual(["IMG_0101.jpg"], self.names())
        self.post("fetch", id=self.gathering)
        self.wait()
        self.assertEqual(("done", None), self.states()["onedrive"])
        self.assertEqual(["IMG_0100.jpg", "IMG_0101.jpg"], self.names())


class TheTokenGoesOnlyToTheServicesOwnHosts(RealDownloads):

    def test_a_redirect_is_followed_to_googles_file_host_and_not_elsewhere(self):
        moved, away = self.pick(0), self.pick(1)
        self.services.files[GOOGLE_FILES + "moved"] = self.services.files[moved]
        self.far.script[moved] = [("moved", 302, GOOGLE_FILES + "moved")]
        self.far.script[away] = [("moved", 302, "https://files.example.org/elsewhere")]
        self.add_picker(self.google)
        self.wait()
        self.assertEqual(("stopped", gather_fetch.NOT_FETCHED % 1), self.states()["google_picker"])
        self.assertEqual(["IMG_0000.jpg"], self.names())
        self.assertNotIn("files.example.org", {host for host, _token in self.far.asked}, "never followed")
        self.assertTrue(all(token for host, token in self.far.asked), "the token sent to Google's own hosts")

    def test_a_personal_onedrives_file_is_downloaded_from_its_own_host(self):
        url = "https://my.microsoftpersonalcontent.com/personal/a1b2/_layouts/15/download.aspx?UniqueId=od-7"
        self.services.files[url] = jpeg(self.sent, "o7.jpg", (70, 140, 210))
        self.services.folder.append(("od-7", "IMG_0107.jpg", url, "2026-11-22T12:07:00Z"))
        self.post("sources/add", id=self.gathering, source="onedrive", account=self.onedrive, folder="folder-1")
        self.wait()
        self.assertEqual(("done", None), self.states()["onedrive"])
        self.assertEqual(["IMG_0107.jpg"], self.names())
        self.assertEqual([None], [token for host, token in self.far.asked if host == "my.microsoftpersonalcontent.com"],
                         "no token sent there")

    def test_an_item_named_on_another_host_is_refused_and_nothing_sent(self):
        self.services.files["https://files.example.org/pick-9"] = jpeg(self.sent, "x.jpg", (9, 9, 9))
        self.services.picked.append(("pick-9", "IMG_0009.jpg", "https://files.example.org/pick-9",
                                     "2026-11-22T10:00:00.000Z"))
        self.add_picker(self.google)
        self.wait()
        state, said = self.states()["google_picker"]
        self.assertEqual("stopped", state)
        self.assertEqual(https_json.NOT_ITS_OWN % "files.example.org", said)
        self.assertEqual([], self.far.asked, "nothing asked of it, no token sent")


class AListingTheServiceAnswersOtherwise(RealDownloads):

    def listing(self, answers):
        """https_json.ask answering the listings from `answers(url)` first (None: the fake services' own)."""
        own = https_json.ask

        def ask(url, form=None, bearer=None, timeout=None, **rest):
            return answers(url) or own(url, form, bearer, timeout, **rest)
        self.enterContext(mock.patch.object(https_json, "ask", ask))

    def test_googles_400_is_not_finished_picking_only_when_google_says_so(self):
        said = {"status": "FAILED_PRECONDITION"}
        self.listing(lambda url: (400, {"error": said}) if url.startswith(google_picker.MEDIA_ITEMS) else None)
        self.add_picker(self.google)
        self.wait()
        self.assertEqual(("waiting", gather_fetch.NOT_READY), self.states()["google_picker"])
        said["status"] = "INVALID_ARGUMENT"
        self.post("fetch", id=self.gathering)
        self.wait()
        self.assertEqual(("stopped", gather_fetch.REFUSED_SESSION), self.states()["google_picker"])

    def test_a_listing_answered_401_says_sign_in_again(self):
        self.listing(lambda url: (401, {}) if url.startswith(google_picker.MEDIA_ITEMS) else None)
        self.add_picker(self.google)
        self.wait()
        self.assertEqual(("stopped", connected_accounts.REFUSED_SIGN_IN % "Google"), self.states()["google_picker"])
        self.assertEqual(["needs_sign_in"], statuses_of_connections(self))

    def test_a_onedrive_folder_over_two_pages_and_a_next_link_that_ran_out(self):
        first, second = self.file(0), self.file(1)
        next_link = "https://graph.microsoft.com/v1.0/me/drive/items/folder-1/children?$skiptoken=2"
        answered = []

        def pages(url):
            if not url.startswith("https://graph.microsoft.com/"):
                return None
            answered.append(url)
            if url == next_link:
                if answered.count(next_link) == 1:
                    return 410, {}   # the link ran out: the folder is listed again
                return 200, {"value": [self.child(1, second)]}
            return 200, {"value": [self.child(0, first)], "@odata.nextLink": next_link}
        self.listing(pages)
        self.post("sources/add", id=self.gathering, source="onedrive", account=self.onedrive, folder="folder-1")
        self.wait()
        self.assertEqual(("done", None), self.states()["onedrive"])
        self.assertEqual(["IMG_0100.jpg", "IMG_0101.jpg"], self.names())
        self.assertEqual(4, len(answered), "the folder, its next page (ran out), the folder again, its next page")
        self.assertEqual(2, sum(1 for host, _token in self.far.asked if host == "harbour.files.1drv.com"),
                         "each file downloaded once: the first seen when the folder was listed again")

    def child(self, n, url):
        """A photo as Graph lists it, taken on the event's day (a chosen folder on an event's gathering brings only
        those near its dates: onedrive.listed)."""
        return {"id": "od-%d" % n, "name": "IMG_01%02d.jpg" % n, "file": {},
                "photo": {"takenDateTime": "2026-11-22T1%d:00:00Z" % n},
                "fileSystemInfo": {"createdDateTime": "2026-11-22T1%d:00:00Z" % n},
                "@microsoft.graph.downloadUrl": url}


class AnUpdateStopsAFetch(RealDownloads):

    def test_the_source_stops_where_it_was_and_nothing_asked_waits_on(self):
        self.pick(0)
        self.pick(1)
        other = self.post("create", folder=self.held_folder("Harbour Night"), window_start="2026-11-22T00:00:00Z",
                          window_end="2026-11-23T00:00:00Z", zone="Europe/London", sources=[])["gathering"]["id"]
        self.addCleanup(fetch_job.FETCHER.start)
        original, drain = gather_fetch._Run._take, []

        def drained(run, *args):
            original(run, *args)
            if not drain:   # after the first item: another gathering asked for, then the update's drain
                fetch_job.FETCHER.ask(self.vl.library, self.home.data, other)
                drain.append(threading.Thread(target=fetch_job.FETCHER.stop, args=(30,)))
                drain[0].start()
                waiting.wait_until(fetch_job.FETCHER.busy, what="the drain under way")
        with mock.patch.object(gather_fetch._Run, "_take", drained):
            self.add_picker(self.google)
            self.wait()
        drain[0].join(30)
        self.assertEqual(("stopped", gather_fetch.STOPPED_HERE), self.states()["google_picker"])
        self.assertEqual(["IMG_0000.jpg"], self.names())
        self.assertFalse(fetch_job.FETCHER.fetching(other), "nothing waits to be fetched by a job that has stopped")
        self.post("fetch", 409, id=self.gathering)

        fetch_job.FETCHER.start()   # the new version's server: the owner presses Fetch again
        self.post("fetch", id=self.gathering)
        self.wait()
        self.assertEqual(("done", None), self.states()["google_picker"])
        self.assertEqual(["IMG_0000.jpg", "IMG_0001.jpg"], self.names())


class AConnectionNeedsSigningInMidFetch(RealDownloads):

    def test_its_source_stops_said_and_what_came_in_stays(self):
        self.pick(0)
        self.pick(1)
        real, asked = connected_accounts.access_token, []
        needs = connected_accounts.NotUsable(connected_accounts.NEEDS_SIGN_IN % ("Google", "wren@example.org"))

        def token(data_folder, account_id):
            asked.append(1)
            if len(asked) > 2:   # the listing's and the first item's, then signed out at Google
                raise needs
            return real(data_folder, account_id)
        with mock.patch.object(connected_accounts, "access_token", token):
            self.add_picker(self.google)
            self.wait()
        self.assertEqual(("stopped", str(needs)), self.states()["google_picker"])
        self.assertEqual(["IMG_0000.jpg"], self.names())


class APickedVideoCutOffBeforeItsCheck(RealDownloads):

    def test_it_keeps_its_compressed_copy_when_checked_approved_meanwhile(self):
        url = GOOGLE_FILES + "clip-0"
        self.services.files[url] = corpus.clip_of(next(iter(corpus.SHAPES)))
        own = https_json.ask

        def video(url_, form=None, bearer=None, timeout=None, **rest):
            if url_.startswith(google_picker.MEDIA_ITEMS):
                return 200, {"mediaItems": [{"id": "clip-0", "type": "VIDEO", "createTime": "2026-11-22T10:00:00Z",
                                             "mediaFile": {"baseUrl": url, "filename": "VID_0001.mp4"}}]}
            return own(url_, form, bearer, timeout, **rest)
        self.enterContext(mock.patch.object(https_json, "ask", video))
        self.services.files[url + "=dv"] = self.services.files[url]
        with mock.patch.object(gather_duplicates, "settle", side_effect=KeyboardInterrupt), \
                mock.patch.object(fetch_job.Fetcher, "ask"):
            self.add_picker(self.google)
            with self.assertRaises(KeyboardInterrupt):   # killed after its arrival was written, before its check
                gather_fetch.fetch(self.vl.library, self.home.data, self.gathering, lambda: False)
        candidate = self.queue()[0]["id"]
        self.post("decide", id=self.gathering, candidates=[candidate], status="approved")
        self.post("fetch", id=self.gathering)
        self.wait()
        self.assertEqual(0, self.unsettled(), "approved meanwhile, it is checked too")
        self.assertTrue(self.queue()[0]["compressed"], "still a compressed copy")


if __name__ == "__main__":
    unittest.main()
