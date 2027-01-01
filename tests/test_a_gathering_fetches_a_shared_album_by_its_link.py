"""The owner pastes an iCloud shared album's public link into a gathering, and its Fetch brings in the album's photos and
videos (Integration, I62; docs/plans/icloud-shared-album-link.md, SA1): a family member texts the link, the admin
pastes it, presses Fetch, and a week later presses again after more were added, only the new ones coming in. Each
item names both who sent it (the contributor Apple names) and who added it (the admin who pasted the link: SA2's
candidates.added_by), in the queue and in the provenance of the photo it becomes, also once the album is removed.

The link is a key to photos of children (Security 1-6): only the one shape is taken, refused before anything is sent
(a Drive or Google link, a bare word, text around it, a token holding a path); the token goes only to Apple's album
hosts, a 330 followed once and only to one of them, a download only to Apple's content hosts and only `https`; the
listing is read up to 16 MiB and 5,000 items, a download stopped past the size it stated.

Apple is faked at the transport: https_json's opener (FakeApple), so the real `ask` and `download` run, every request
that reached Apple kept. A library in a home of its own, Flask's test client; the fetch on the job's own thread,
waited for. Fictional names; the token is a distinctive fixture, looked for wherever it must never be.
"""
import collections
import email.message
import io
import json
import logging
import os
import sys
import unittest
import urllib.error
import urllib.parse
from unittest import mock

from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import corpus  # noqa: E402
from test_a_gathering_fetch_stops_and_says_why import _Reply  # noqa: E402
from test_a_gathering_fetched_reviewed_and_imported import LOCAL, AGathering, jpeg  # noqa: E402

from tagpup.core import actor, sealing  # noqa: E402
from tagpup.core.result import Refused, Unavailable  # noqa: E402
from tagpup.files import holding  # noqa: E402
from tagpup.jobs import gather_fetch as fetch_job  # noqa: E402
from tagpup.services import accounts, gather_duplicates, gather_fetch, gather_import, gatherings, https_json  # noqa: E402
from tagpup.services.sources import icloud_link  # noqa: E402
from tagpup import runtime as runtimes  # noqa: E402
from tagpup.core.result import Result  # noqa: E402
from tagpup.store import gather, gather_imports  # noqa: E402
from tagpup.web import auth  # noqa: E402

REAL_ASK, REAL_DOWNLOAD = https_json.ask, https_json.download
#: The fixture's token: of Apple's shape (a `B`, then two digits naming host p26), and distinctive, so that any copy
#: of it anywhere is found.
SECRET = "KestrelWharf7Lantern9"
TOKEN = "B0Q" + SECRET
LINK = "https://www.icloud.com/sharedalbum/#" + TOKEN
ALBUM_HOST = "p26-sharedstreams.icloud.com"
FILE_HOST = "cvws.icloud-content.com"


def held(n, ending=".jpg"):
    """The name item `n` of FakeApple is held under: its whole guid and the ending its bytes say."""
    return "0E2C8D1F-0000-4000-8000-%012d%s" % (n, ending)


class FakeApple:
    """Apple's album endpoints, as https_json's opener reaches them: `webstream` on the album's host, `webasseturls`,
    and the downloads on its content host. Each item added is a new version of the album (its `streamCtag`): asked with
    an older tag, only the items added since are listed. `script[endpoint]` holds what that endpoint (`webstream`,
    `webasseturls`, `download`) answers next instead: a status, ("330", host), a dict (answered 200 as it is) or a
    callable called first. Every request kept in `asked` as (host, the last part of its path)."""

    def __init__(self, token=TOKEN):
        self.token, self.home = token, icloud_link.host_of(token)
        self.photos, self.files, self.added_in = [], {}, []
        self.name, self.version = "Beach Week", 0
        self.paths, self.bodies = {}, []
        self.script, self.asked = collections.defaultdict(list), []

    def add(self, n, data, taken="2026-11-22T10:00:00Z", sender="Ava Lindqvist", video=False, stated=None):
        """Item `n` added to the album, its derivative `data` (and a smaller one), Apple naming `sender`."""
        guid = "0E2C8D1F-0000-4000-8000-%012d" % n
        checksum = "ck%04d" % n
        self.files[checksum] = data
        # Apple's path is a bare id, no ending, a query after it: the shape nobody has seen, taken as the worst case
        self.paths[checksum] = "/S/AQ%04d/Bx%dQ7?o=Asig%d&e=1890000000" % (n, n, n)
        derivatives = {"720p" if video else "2049": {"checksum": checksum, "fileSize": str(stated or len(data)),
                                                    "width": "1280" if video else "2049", "height": "720" if video else "1536"},
                       "360p" if video else "342": {"checksum": checksum + "s", "fileSize": "900", "width": "342",
                                                    "height": "256"}}
        if video:   # the poster frame: the largest in pixels, never the one downloaded
            derivatives["PosterFrame"] = {"checksum": checksum + "p", "fileSize": "99", "width": "1920", "height": "1080"}
        photo = {"photoGuid": guid, "batchGuid": "batch-1", "dateCreated": taken, "batchDateCreated": taken,
                 "contributorFirstName": (sender or "").split(" ")[0], "contributorFullName": sender,
                 "caption": "", "derivatives": derivatives}
        if video:
            photo["mediaAssetType"] = "video"
        if taken is None:
            del photo["dateCreated"]
        self.version += 1
        self.photos.insert(0, photo)   # newest added first, as Apple lists them
        self.added_in.insert(0, self.version)
        return guid

    def ctag(self, version=None):
        return "ctag-%d" % (self.version if version is None else version)

    def open(self, request, timeout=None):
        url = request.full_url
        parts = urllib.parse.urlsplit(url)
        endpoint = "download" if parts.hostname == FILE_HOST else parts.path.rsplit("/", 1)[1]
        self.asked.append((parts.hostname, endpoint))
        answer = self.script[endpoint].pop(0) if self.script[endpoint] else None
        if callable(answer):
            answer = answer(request)
        if isinstance(answer, tuple):   # a 330 naming a host, as Apple's JSON body does
            return self._status(url, 330, {"X-Apple-MMe-Host": answer[1]})
        if isinstance(answer, int):
            return self._status(url, answer, {})
        if isinstance(answer, dict):
            return _Reply(json.dumps(answer).encode("utf-8"))
        if isinstance(answer, bytes):
            return _Reply(answer)
        if isinstance(answer, _Reply):   # a download cut part-way
            return answer
        if endpoint == "download":
            return _Reply(self.files[parts.path.split("/")[2].replace("AQ", "ck")])
        body = json.loads(request.data)
        self.bodies.append((endpoint, body))
        if endpoint == "webstream":
            return _Reply(json.dumps(self.stream(body.get("streamCtag"))).encode("utf-8"))
        return _Reply(json.dumps(self.urls(body["photoGuids"])).encode("utf-8"))

    def stream(self, ctag):
        since = int(ctag.rsplit("-", 1)[1]) if ctag else 0
        photos = [photo for photo, version in zip(self.photos, self.added_in) if version > since]
        return {"streamName": self.name, "userFirstName": "Ava", "streamCtag": self.ctag(),
                "itemsReturned": str(len(photos)), "photos": photos}

    def urls(self, guids):
        items = {}
        for photo in self.photos:
            if photo["photoGuid"] in guids:
                for derivative in photo["derivatives"].values():
                    checksum = derivative["checksum"]
                    if checksum in self.paths:
                        items[checksum] = {"url_expiry": "2026-11-22T11:00:00Z", "url_location": FILE_HOST,
                                           "url_path": self.paths[checksum]}
        return {"items": items, "locations": {FILE_HOST: {"scheme": "https", "hosts": [FILE_HOST]}}}

    def _status(self, url, status, body):
        raise urllib.error.HTTPError(url, status, "answered", email.message.Message(),
                                     io.BytesIO(json.dumps(body).encode("utf-8")))

    def endpoints(self):
        return [endpoint for _host, endpoint in self.asked]


class AppleAtTheTransport(unittest.TestCase):
    """Apple faked at https_json's opener, the real `ask` and `download` running."""

    def setUp(self):
        super().setUp()
        self.apple = FakeApple()
        self.enterContext(mock.patch.object(https_json, "_OPENER", self.apple))
        self.enterContext(mock.patch.object(https_json, "ask", REAL_ASK))
        self.enterContext(mock.patch.object(https_json, "download", REAL_DOWNLOAD))


class AnAlbumInAGathering(AGathering):
    """A gathering of the harbour library's folder, Apple faked at the transport (FakeApple), the admin at this PC."""

    def setUp(self):
        super().setUp()
        self.apple = FakeApple()
        self.enterContext(mock.patch.object(https_json, "_OPENER", self.apple))
        self.enterContext(mock.patch.object(https_json, "ask", REAL_ASK))
        self.enterContext(mock.patch.object(https_json, "download", REAL_DOWNLOAD))
        self.place = icloud_link.place_of(TOKEN)

    def photo(self, n, taken="2026-11-22T10:00:00Z", sender="Ava Lindqvist", **rest):
        """Item `n` added to the album: a JPEG of its own picture holding no date of its own."""
        return self.apple.add(n, jpeg(self.sent, "a%d.jpg" % n, (40 + 50 * n, 90, 200 - 30 * n)), taken, sender, **rest)

    def paste(self, link=LINK, expect=200, gathering=None):
        return self.post("sources/add", expect, id=self.gathering if gathering is None else gathering,
                         source="icloud_link", link=link)

    def fetch(self, again=False, expect=200, gathering=None):
        """The album's own Fetch pressed (`again`: the owner's press on a done one), waited for."""
        reply = self.post("fetch", expect, id=self.gathering if gathering is None else gathering, source="icloud_link",
                          account=0, folder=self.place, again=again)
        self.wait()
        return reply

    def album(self, gathering=None):
        shown = self.get("one", id=self.gathering if gathering is None else gathering)["gathering"]["added"]
        return next(source for source in shown if source["source"] == "icloud_link")

    def downloads(self):
        return self.apple.endpoints().count("download")


class TheOwnerPastesAnAlbumsLink(AnAlbumInAGathering):

    def test_pasted_fetched_and_a_week_later_only_the_new_ones_come_in_each_sent_by_apples_contributor(self):
        self.photo(0)
        self.photo(1, sender="Noor Halvorsen")
        added = self.paste()["source"]
        self.assertEqual(("icloud_link", 0, "waiting", self.place, "Beach Week"),
                         (added["source"], added["account_id"], added["state"], added["folder"], added["folder_name"]))
        self.assertEqual(["webstream"], self.apple.endpoints(), "the album asked once for its name, nothing fetched")
        self.fetch()
        album = self.album()
        self.assertEqual(("done", None, 2, None), (album["state"], album["said"], album["fetched"], album["connection"]))
        queue = self.queue()
        self.assertEqual(["Ava Lindqvist", "Noor Halvorsen"], sorted(c["contributor"] for c in queue))
        self.assertEqual({True}, {c["compressed"] for c in queue}, "Apple's reduced copies")
        self.assertEqual([held(0), held(1)], sorted(c["original_name"] for c in queue))

        self.photo(2, sender="Ava Lindqvist")   # a week later, one more added
        self.fetch(again=True)
        self.assertEqual(("done", 1), (self.album()["state"], self.album()["fetched"]))
        self.assertEqual(3, self.downloads(), "only the new one downloaded")
        self.assertEqual([None, None, "ctag-2"], [body["streamCtag"] for endpoint, body in self.apple.bodies
                                                  if endpoint == "webstream"], "asked since the tag the done run kept")
        self.assertEqual(3, len(self.queue()))
        contributors = {(c["display_name"], c["source"]) for c in self.get("one", id=self.gathering)["gathering"]["contributors"]}
        self.assertEqual({("Ada Warden", "icloud_link"), ("Ava Lindqvist", "icloud_link"),
                          ("Noor Halvorsen", "icloud_link")}, contributors, "the admin who pasted it, and Apple's two")

    def test_an_imported_item_names_apples_contributor_and_the_admin_who_pasted_it_after_the_album_is_removed(self):
        self.photo(0)
        self.paste()
        self.fetch()
        [item] = self.queue()
        self.assertEqual(("Ava Lindqvist", "Ada Warden", "Beach Week"), (item["contributor"], item["added_by"], item["album"]))
        self.assertEqual(1, self.post("sources/remove", id=self.gathering, source="icloud_link", account=0,
                                      folder=self.place)["changed"])
        [item] = self.queue()
        self.assertEqual(("Ava Lindqvist", "Ada Warden", None), (item["contributor"], item["added_by"], item["album"]),
                         "both still named; the album's name went with its source row")
        self.post("decide", id=self.gathering, candidates=[item["id"]], status="approved")
        with mock.patch.object(runtimes, "index_folder", return_value=lambda folder, report: Result()):
            self.assertEqual(1, self.post("import", id=self.gathering)["changed"])
        photo_id = self.queue(status="imported")[0]["imported_photo_id"]
        names = {each["id"]: each["display_name"] for each in self.get("one", id=self.gathering)["gathering"]["contributors"]}
        credited = gather.read(gather.file_in(self.home.data), lambda conn: gather_imports.provenance_of(
            conn, self.vl.library.file_key, photo_id))
        self.assertEqual([("Ava Lindqvist", "icloud_link", 1), ("Ada Warden", "icloud_link", 0)],
                         [(names[contributor], source, photographer) for contributor, source, _name, photographer in credited],
                         "Apple's contributor the photographer, the admin who pasted the link named beside them")

    def test_an_album_pasted_where_no_admin_is_known_is_added_by_this_pc_never_by_the_album(self):
        """The product's first run, no admin made yet (or the accounts file not read at once): this PC acts as no one,
        and the paste still answers. Who added each item is this PC, never a contributor named after the album."""
        self.photo(0)
        with mock.patch.object(accounts, "this_pcs_owner", return_value=None):
            self.paste()
        self.fetch()
        [item] = self.queue()
        self.assertEqual(("Ava Lindqvist", "This PC", "Beach Week"),
                         (item["contributor"], item["added_by"], item["album"]))
        names = {each["display_name"] for each in self.get("one", id=self.gathering)["gathering"]["contributors"]}
        self.assertEqual({"Ava Lindqvist", actor.THIS_PC_NAME}, names, "no contributor named Beach Week")

    def test_an_item_apple_names_no_contributor_for_is_still_said_to_come_to_the_album_added_by_the_admin(self):
        """Every album item is added by the admin who pasted the link (candidates.added_by by its source); one Apple
        names no contributor for has the admin as its sender too, no one else being known."""
        self.photo(0, sender=None)
        self.paste()
        self.fetch()
        [item] = self.queue()
        self.assertEqual(("Ada Warden", "Ada Warden", "Beach Week"), (item["contributor"], item["added_by"], item["album"]))

    def test_the_same_album_twice_is_refused_and_any_other_text_before_apple_is_asked(self):
        self.photo(0)
        self.paste()
        self.assertEqual(gatherings.ALBUM_THERE, self.paste(expect=400)["error"])
        self.assertEqual(["webstream"], self.apple.endpoints(), "the second refused before Apple was asked")
        for paste in ("https://photos.app.goo.gl/AbCdEfGh12345", "hello", "Look: " + LINK, None):
            with self.subTest(paste=paste):
                self.assertEqual(icloud_link.NOT_A_LINK, self.paste(paste, expect=400)["error"])
        self.assertEqual(["webstream"], self.apple.endpoints())
        self.assertEqual(1, len(self.sources()))

    def test_one_album_in_two_gatherings_is_two_sources_and_the_second_skips_what_the_first_holds(self):
        self.photo(0)
        self.paste()
        self.fetch()
        other = self.post("create", folder=self.held_folder("Harbour Night"), window_start="2026-11-22T00:00:00Z",
                          window_end="2026-11-23T00:00:00Z", zone="Europe/London", sources=[])["gathering"]["id"]
        self.paste(gathering=other)
        self.fetch(gathering=other)
        second = self.album(other)
        self.assertEqual(("done", 0, 1), (second["state"], second["fetched"], second["seen"]))
        self.assertEqual([self.gathering], [held["id"] for held in second["held"]["gatherings"]], "held by the first")
        self.assertEqual(1, self.downloads())

    def test_a_dead_albums_paste_is_refused_said_and_apple_away_is_later(self):
        self.apple.script["webstream"] = [404, 503]
        self.assertEqual(icloud_link.ALBUM_OFF, self.paste(expect=400)["error"])
        self.paste(expect=503)
        self.assertEqual([], self.sources(), "nothing kept")

    def test_the_link_is_added_only_by_an_admin_at_this_pc_or_the_private_door(self):
        self.assertEqual(auth.ADMIN, auth.NEEDS[("/api/gather/sources/add", "POST")])
        self.assertEqual(auth.ADMIN, auth.NEEDS[("/api/gather/fetch", "POST")])


class HowAnAlbumsFetchFails(AnAlbumInAGathering):
    """Each way a fetch of an album meets Apple failing or changing, said, what came in kept."""

    def cursor(self):
        return gather.read(gather.file_in(self.home.data), lambda conn: json.loads(conn.execute(
            "SELECT cursor FROM source_cursors WHERE source = 'icloud_link'").fetchone()[0]))

    def fetched_once(self, count=2):
        for n in range(count):
            self.photo(n)
        self.paste()
        self.fetch()
        self.assertEqual("done", self.album()["state"])

    def test_public_website_turned_off_stops_it_said_and_what_came_in_and_the_seal_stay(self):
        self.fetched_once()
        self.apple.script["webstream"] = [404]
        self.fetch(again=True)
        album = self.album()
        self.assertEqual(("stopped", icloud_link.ALBUM_OFF), (album["state"], album["said"]))
        self.assertNotIn("later", album["said"])
        self.assertEqual(2, len(self.queue()), "what came in stays")
        self.assertIn("link", self.cursor(), "the sealed link kept until the owner removes the album")
        self.photo(5)   # turned back on, one more added: Fetch goes on
        self.fetch()
        self.assertEqual(("done", 3), (self.album()["state"], len(self.queue())))

    def test_apple_away_or_asking_to_wait_is_fetch_again_later_and_nothing_waits_on_the_job(self):
        self.photo(0)
        self.paste()
        for answer, said in ((503, "Fetch again later"), (429, "Apple asked TagPup to wait: Fetch again later.")):
            self.apple.script["webstream"] = [answer]
            self.fetch()
            with self.subTest(answer=answer):
                self.assertEqual("stopped", self.album()["state"])
                self.assertIn(said, self.album()["said"])
        self.apple.script["download"] = [429]
        self.fetch()
        self.assertIn("Apple asked TagPup to wait", self.album()["said"])
        self.fetch()
        self.assertEqual(("done", 1), (self.album()["state"], len(self.queue())), "the place kept: Fetch goes on")

    def test_a_download_address_that_ran_out_is_asked_again_once_then_counted_failed(self):
        self.photo(0)
        self.photo(1)
        self.paste()
        self.apple.script["download"] = [403]   # the first item's address ran out
        self.fetch()
        self.assertEqual(("done", 2), (self.album()["state"], len(self.queue())))
        self.assertEqual(2, self.apple.endpoints().count("webasseturls"), "the page's addresses asked again, once")
        self.photo(2)
        self.photo(3)
        self.apple.script["download"] = [410, 410, 410]   # refused, asked again, refused again: then the page goes on
        self.fetch(again=True)
        album = self.album()
        self.assertEqual(("stopped", gather_fetch.NOT_FETCHED % 2, 2), (album["state"], album["said"], album["failed"]))
        self.assertEqual("ctag-2", self.cursor()["ctag"], "not done: the tag kept where the last done run left it")
        self.fetch()
        self.assertEqual(("done", 4), (self.album()["state"], len(self.queue())))

    def test_a_run_cut_part_way_goes_on_from_its_listing_nothing_twice_and_the_tag_kept_only_at_its_end(self):
        self.fetched_once()
        for n in (2, 3, 4):   # a week later, three more added
            self.photo(n)
        taken, original = [], gather_fetch._Run._take

        def counted(run, *args):
            original(run, *args)
            taken.append(1)
        with mock.patch.object(fetch_job.Fetcher, "ask"):   # the owner's press taken; its run below
            self.post("fetch", id=self.gathering, source="icloud_link", account=0, folder=self.place, again=True)
        with mock.patch.object(gather_fetch._Run, "_take", counted):   # an update's drain cuts it after one item
            result = gather_fetch.fetch(self.vl.library, self.home.data, self.gathering, lambda: len(taken) >= 1,
                                        ("icloud_link", 0, self.place))
        self.assertEqual(1, result.changed)
        self.assertEqual(("stopped", gather_fetch.STOPPED_HERE), (self.album()["state"], self.album()["said"]))
        self.assertEqual("ctag-2", self.cursor()["ctag"], "a cut run keeps no tag of its own")
        self.fetch()   # the new version's server: the owner presses Fetch
        self.assertEqual(("done", 5), (self.album()["state"], len(self.queue())))
        self.assertEqual(5, self.downloads(), "nothing downloaded twice")
        self.assertEqual("ctag-5", self.cursor()["ctag"])

    def test_an_answer_of_0_items_after_a_full_one_is_nothing_new_said_and_changes_nothing(self):
        self.fetched_once()
        self.fetch(again=True)   # nothing added: Apple's own "nothing since your tag", the same tag back
        self.assertEqual(("done", None), (self.album()["state"], self.album()["said"]))
        self.apple.script["webstream"] = [{"streamName": "Beach Week", "streamCtag": "ctag-9", "itemsReturned": "0",
                                           "photos": []}]   # an hour later, the album answers empty
        self.fetch(again=True)
        self.assertEqual(("done", icloud_link.EMPTIED), (self.album()["state"], self.album()["said"]))
        self.assertEqual(2, len(self.queue()), "nothing removed or marked")
        self.assertEqual({"pending"}, {c["status"] for c in self.queue()})
        self.assertEqual("ctag-2", self.cursor()["ctag"], "a 0-item answer never advances the tag")

    def test_only_the_events_dates_come_in_and_an_item_of_no_date_is_kept(self):
        self.photo(0, taken="2026-11-22T10:00:00Z")
        self.photo(1, taken="2026-06-01T10:00:00Z")   # months before the event
        self.photo(2, taken=None)                       # no date at all
        self.paste()
        self.fetch()
        self.assertEqual(sorted([held(0), held(2)]), sorted(c["original_name"] for c in self.queue()))
        self.assertEqual(2, self.downloads(), "the one outside the dates never downloaded")
        dated = {c["original_name"]: c["taken_at"] for c in self.queue()}
        self.assertEqual((True, None), (dated[held(0)].startswith("2026-11-22T10:00:00"), dated[held(2)]))

    def test_dates_widened_after_a_done_fetch_bring_in_the_album_items_they_now_cover(self):
        self.photo(0, taken="2026-11-22T10:00:00Z")
        self.photo(1, taken="2026-11-18T10:00:00Z")   # days before the event as first dated
        self.paste()
        self.fetch()
        self.assertEqual([held(0)], [c["original_name"] for c in self.queue()])
        self.assertNotIn("ctag", self.cursor(), "an item left out by its date: no tag past it")
        self.post("dates", id=self.gathering, window_start="2026-11-17T00:00:00Z", window_end="2026-11-23T00:00:00Z",
                  zone="Europe/London")   # the owner widens the event's dates
        self.fetch(again=True)
        self.assertEqual(("done", 1), (self.album()["state"], self.album()["fetched"]))
        self.assertEqual([held(0), held(1)], sorted(c["original_name"] for c in self.queue()))
        self.assertEqual(2, self.downloads(), "the first never downloaded twice")
        self.assertEqual("ctag-2", self.cursor()["ctag"], "every item listed in the dates: the tag kept")

    def test_a_video_comes_as_its_720p_copy_dated_by_apple_where_it_holds_no_date(self):
        clip = corpus.clip_of(next(iter(corpus.SHAPES)))
        self.apple.add(0, clip, taken="2026-11-22T09:30:00Z", video=True)
        self.paste()
        self.fetch()
        video = self.queue()[0]
        self.assertEqual(("video", held(0, ".mp4"), True), (video["kind"], video["original_name"], video["compressed"]))
        self.assertEqual(len(clip), video["size"], "the 720p copy, never the poster frame")
        taken = gather.read(gather.file_in(self.home.data), lambda conn: conn.execute(
            "SELECT taken_at, taken_from FROM candidates").fetchone())
        self.assertEqual(("2026-11-22T09:30:00Z", gather_fetch.FROM_SERVICE), tuple(taken), "Apple's date, the clip holding none")

    def test_an_answer_past_5000_items_is_looked_at_for_5000_and_keeps_no_tag(self):
        self.photo(0)
        listing = self.apple.stream(None)
        listing["photos"] += [{"photoGuid": "old-%d" % n, "dateCreated": "2020-01-01T10:00:00Z",
                               "derivatives": {"2049": {"checksum": "c%d" % n, "fileSize": "10"}}} for n in range(6000)]
        self.paste()
        self.apple.script["webstream"] = [listing]
        self.fetch()
        self.assertEqual(("done", None), (self.album()["state"], self.album()["said"]))
        self.assertEqual(1, len(self.queue()), "the first 5,000 looked at, the one of the event's dates taken")
        self.assertNotIn("ctag", self.cursor(), "more listed than looked at: listed in full next time")

    def test_a_file_sending_more_than_it_stated_is_counted_failed_and_nothing_of_it_held(self):
        self.photo(0, stated=100)   # Apple states 100 bytes; the file sends more
        self.photo(1)
        self.paste()
        self.fetch()
        album = self.album()
        self.assertEqual(("stopped", gather_fetch.NOT_FETCHED % 1, 1), (album["state"], album["said"], album["failed"]))
        self.assertEqual([held(1)], [c["original_name"] for c in self.queue()])
        parts = os.path.join(gather_import.holding_folder(gather.file_in(self.home.data)), holding.PARTS)
        self.assertEqual([], os.listdir(parts), "nothing half held")

    def test_a_name_is_the_items_id_and_what_its_bytes_say_whatever_the_address_ends_in(self):
        """Apple's `url_path` ends in a bare id with a query (FakeApple): no ending to take a name from."""
        self.photo(0)
        self.apple.add(1, corpus.clip_of(next(iter(corpus.SHAPES))), video=True)   # an MP4
        self.apple.add(2, corpus.clip_of([name for name in corpus.SHAPES if name.startswith("mov")][0]), video=True)
        screenshot = io.BytesIO()   # Apple may serve a screenshot as a PNG: a kind the library takes
        Image.new("RGB", (8, 8), (10, 120, 30)).save(screenshot, "PNG")
        self.apple.add(3, screenshot.getvalue())
        self.paste()
        self.fetch()
        queue = {c["original_name"]: c["kind"] for c in self.queue()}
        self.assertEqual({held(0): "photo", held(1, ".mp4"): "video", held(2, ".mov"): "video", held(3, ".png"): "photo"},
                         queue)
        self.assertEqual(("done", 4, 0), (self.album()["state"], self.album()["fetched"], self.album()["failed"]))

    def test_bytes_the_library_does_not_take_are_said_not_taken_the_run_is_done_and_the_next_asks_only_since_its_tag(self):
        heic = (20).to_bytes(4, "big") + b"ftypheic" + bytes(4) + b"heicmif1" + bytes(200)
        self.apple.add(0, heic)
        self.apple.add(1, b"<html>sorry</html>" * 20)
        self.apple.add(2, b"\xff\xd8")   # shorter than a head, of no whole kind
        self.photo(3)
        self.paste()
        self.fetch()
        album = self.album()
        self.assertEqual(("done", 0, 1), (album["state"], album["failed"], album["fetched"]), "final: not 'Fetch again'")
        self.assertEqual(gather_fetch.NOT_TAKEN % (3, icloud_link.NOT_TAKEN_OTHER + "; " + icloud_link.NOT_TAKEN_HEIF),
                         album["said"], "how many, and why, once each")
        self.assertEqual([held(3)], [c["original_name"] for c in self.queue()])
        parts = os.path.join(gather_import.holding_folder(gather.file_in(self.home.data)), holding.PARTS)
        self.assertEqual([], os.listdir(parts), "nothing half held")
        self.fetch(again=True)
        self.assertEqual([None, None, "ctag-4"],[body["streamCtag"] for endpoint, body in self.apple.bodies
                                            if endpoint == "webstream"], "the tag kept: asked since it, nothing downloaded again")
        self.assertEqual(4, self.downloads())

    def test_a_download_cut_after_its_first_bytes_leaves_nothing_held_and_comes_whole_the_next_time(self):
        self.photo(0)
        data = self.apple.files["ck0000"]
        self.apple.script["download"] = [lambda request: _Reply(data, error=OSError("the connection was reset"))]
        self.paste()
        self.fetch()
        self.assertEqual(([], "stopped"), ([c["original_name"] for c in self.queue()], self.album()["state"]))
        parts = os.path.join(gather_import.holding_folder(gather.file_in(self.home.data)), holding.PARTS)
        self.assertEqual([], os.listdir(parts), "nothing half held")
        self.fetch(again=True)
        self.assertEqual([held(0)], [c["original_name"] for c in self.queue()])

    def test_a_seal_that_will_not_open_here_says_paste_it_again_and_asks_apple_nothing(self):
        self.photo(0)
        self.paste()
        self.apple.asked.clear()
        with mock.patch.object(sealing, "unseal", side_effect=sealing.Unsealable("another Windows user")):
            self.fetch()
        self.assertEqual(("stopped", icloud_link.PASTE_AGAIN), (self.album()["state"], self.album()["said"]))
        self.assertEqual([], self.apple.asked)


class TheLinkIsNeverWrittenNorSaid(AnAlbumInAGathering):
    """Security 1 and 2: the token is in the cursor's seal alone."""

    def test_no_file_of_the_home_no_reply_and_no_log_line_holds_the_token(self):
        lines = []

        class Kept(logging.Handler):
            def emit(self, record):
                lines.append(self.format(record) + (logging.Formatter().formatException(record.exc_info)
                                                    if record.exc_info else ""))
        root = logging.getLogger()
        handler, level = Kept(logging.DEBUG), root.level
        root.addHandler(handler)
        root.setLevel(logging.DEBUG)
        self.addCleanup(root.setLevel, level)
        self.addCleanup(root.removeHandler, handler)

        self.photo(0)
        self.photo(1)
        self.photo(2)
        self.apple.script["webstream"] = [("330", "p42-sharedstreams.icloud.com")]   # a hop at the paste
        replies = [self.paste()]
        with mock.patch.object(gather_duplicates, "settle", side_effect=RuntimeError("unforeseen")):
            self.fetch()   # an error no one foresaw: logged with its trace
        self.assertEqual(gather_fetch.BROKE, self.album()["said"])
        self.apple.script["download"] = [404, 404]   # the next item refused, its page asked again, refused again
        self.fetch()
        self.assertEqual(("stopped", 1), (self.album()["state"], self.album()["failed"]))
        self.apple.script["webstream"] = [500]   # Apple away
        self.fetch()
        self.assertIn("Fetch again later", self.album()["said"])
        replies += [self.get("one", id=self.gathering), self.get("candidates", id=self.gathering),
                    self.check(self.client.get("/harbour/api/gather", base_url=LOCAL, query_string={"folder": self.folder}))]

        secret = SECRET.encode("ascii")
        for reply in replies:
            self.assertNotIn(SECRET, json.dumps(reply))
        self.assertTrue(lines, "the log was heard")
        self.assertEqual([], [line for line in lines if SECRET in line])
        held = []
        for folder, _dirs, names in os.walk(self.home.root):
            for name in names:
                self.assertNotIn(SECRET, name)
                with open(os.path.join(folder, name), "rb") as handle:
                    if secret in handle.read():
                        held.append(os.path.relpath(os.path.join(folder, name), self.home.root))
        self.assertEqual([], held, "no file of the home holds it: the gather file, its journal, the library, the logs")
        remote = gather.read(gather.file_in(self.home.data), lambda conn: [row[0] for row in conn.execute(
            "SELECT remote_id FROM candidates ORDER BY id")])
        self.assertEqual({self.place}, {each.split(":")[0] for each in remote}, "an item's remote id is <place>:<guid>")
        self.assertEqual(TOKEN, icloud_link.opened(gather.read(gather.file_in(self.home.data), lambda conn: json.loads(
            conn.execute("SELECT cursor FROM source_cursors WHERE source = 'icloud_link'").fetchone()[0]))["link"]),
            "the seal opens on this PC")


class APastedLink(unittest.TestCase):
    """Security 4: the one shape taken, everything else refused before anything is sent."""

    def test_only_the_shared_album_shape_is_taken_and_the_rest_refused_said(self):
        self.assertEqual(TOKEN, icloud_link.parsed(LINK))
        self.assertEqual(TOKEN, icloud_link.parsed("  " + LINK + "\n"), "blanks of a paste let go")
        refused = [
            "https://www.icloud.com/iclouddrive/0abcDEF#Holiday",          # an iCloud Drive link
            "https://photos.app.goo.gl/AbCdEfGh12345",                      # a Google one
            "https://1drv.ms/f/s!AbCdEfGh12345",                             # a OneDrive one
            TOKEN,                                                          # a bare word
            "Look at these! " + LINK,                                       # text around it
            LINK + " from Ava",
            "http://www.icloud.com/sharedalbum/#" + TOKEN,                  # not https
            "https://icloud.com/sharedalbum/#" + TOKEN,                     # another host
            "https://www.icloud.com.evil.example/sharedalbum/#" + TOKEN,
            "https://ava@www.icloud.com/sharedalbum/#" + TOKEN,             # a user, a port
            "https://www.icloud.com:8443/sharedalbum/#" + TOKEN,
            "https://www.icloud.com/sharedalbum/?x=1#" + TOKEN,             # a query
            "https://www.icloud.com/sharedalbum/",                          # no token
            "https://www.icloud.com/sharedalbum/#B0Q",                      # too short
            "https://share.icloud.com/photos/0abcDEF",                      # a shape no one has pasted yet
            None, 42,
        ]
        for paste in refused:
            with self.subTest(paste=paste), self.assertRaises(Refused) as said:
                icloud_link.parsed(paste)
            self.assertEqual(icloud_link.NOT_A_LINK, str(said.exception))

    def test_a_token_holding_a_path_is_refused_first(self):
        for bad in ("B0Q/../" + SECRET, "B0Q.." + SECRET, "B0Q%2e%2e" + SECRET, "B0Q#" + SECRET, "B0Q@" + SECRET,
                    "B0Q" + SECRET + ";x", "B0Q_" + SECRET, "B0Q-" + SECRET):
            with self.subTest(token=bad), self.assertRaises(Refused):
                icloud_link.parsed("https://www.icloud.com/sharedalbum/#" + bad)

    def test_the_album_host_comes_from_the_token_never_the_paste(self):
        self.assertEqual(ALBUM_HOST, icloud_link.host_of(TOKEN))
        self.assertEqual("p01-sharedstreams.icloud.com", icloud_link.host_of("A1" + SECRET))
        self.assertIsNone(icloud_link.host_of("Bzz" + SECRET), "a partition past 999 names no host of Apple's")
        with self.assertRaises(Refused):
            icloud_link.parsed("https://www.icloud.com/sharedalbum/#Bzz" + SECRET)


class TheTokenGoesOnlyToApplesAlbumHosts(AppleAtTheTransport):
    """Security 3: hosts, the one 330 hop, the addresses composed."""

    def test_a_330_is_followed_once_to_an_album_host_of_apples(self):
        self.apple.add(0, b"x")
        self.apple.script["webstream"] = [("330", "p42-sharedstreams.icloud.com")]
        album = icloud_link.listed(TOKEN, None, None)
        self.assertEqual("p42-sharedstreams.icloud.com", album.host, "the album's own host, asked there after")
        self.assertEqual([ALBUM_HOST, "p42-sharedstreams.icloud.com"], [host for host, _e in self.apple.asked])

    def test_a_330_naming_another_host_or_a_second_330_is_refused_and_nothing_sent_there(self):
        for named in ("p42-sharedstreams.icloud.com.evil.example", "127.0.0.1", "www.icloud.com", ALBUM_HOST, None):
            self.apple.asked.clear()
            self.apple.script["webstream"] = [("330", named)]
            with self.subTest(host=named), self.assertRaises(Unavailable):
                icloud_link.listed(TOKEN, None, None)
            self.assertEqual([ALBUM_HOST], [host for host, _e in self.apple.asked], "nothing sent to %s" % named)
        self.apple.asked.clear()
        self.apple.script["webstream"] = [("330", "p42-sharedstreams.icloud.com"), ("330", "p43-sharedstreams.icloud.com")]
        with self.assertRaises(Unavailable):
            icloud_link.listed(TOKEN, None, None)
        self.assertEqual(2, len(self.apple.asked), "one hop, never two")

    def test_an_address_off_apples_content_hosts_or_of_another_shape_is_left_out_unasked(self):
        guid = self.apple.add(0, b"x")
        for location, path in (("127.0.0.1", "/S/AQ0000/IMG.JPG"), ("cvws.icloud-content.com.evil.example", "/S/x"),
                               ("cvws.icloud-content.com:8443", "/S/x"), ("ava@cvws.icloud-content.com", "/S/x"),
                               (FILE_HOST, "//evil.example/S/x"), (FILE_HOST, "/S/x#y"), (FILE_HOST, "/S/x\\y"),
                               (FILE_HOST, "/S/a@b"), (FILE_HOST, "S/x")):
            self.apple.script["webasseturls"] = [{"items": {"ck0000": {"url_location": location, "url_path": path}}}]
            with self.subTest(location=location, path=path):
                self.assertEqual({}, icloud_link.addresses(TOKEN, ALBUM_HOST, [guid]))
        self.assertEqual({"ck0000": "https://" + FILE_HOST + self.apple.paths["ck0000"]},
                         icloud_link.addresses(TOKEN, ALBUM_HOST, [guid]), "Apple's signed address, query and all")

    def test_a_download_goes_only_to_apples_content_hosts_and_only_over_https(self):
        for url in ("http://" + FILE_HOST + "/S/AQ0000/IMG.JPG", "https://127.0.0.1/S/AQ0000/IMG.JPG",
                    "https://cvws.icloud-content.com.evil.example/S/AQ0000/IMG.JPG"):
            with self.subTest(url=url), self.assertRaises((Refused, Unavailable)):
                https_json.download(url, lambda stream: stream.read(), hosts=icloud_link.serves_files)
        self.assertEqual([], self.apple.asked, "nothing reached the transport")


class TheListingsLimits(AppleAtTheTransport):
    """Security 5: the listing read up to 16 MiB and 5,000 items; a download past what it stated."""

    def test_an_answer_past_16_mib_stops_saying_the_album_is_too_large(self):
        self.apple.script["webstream"] = [b"{" + b" " * icloud_link.MOST_LISTING + b"}"]
        with self.assertRaises(Refused) as said:
            icloud_link.listed(TOKEN, None, None)
        self.assertEqual(icloud_link.TOO_LARGE, str(said.exception))
        self.assertEqual(1 << 20, https_json.MOST_BYTES, "every other caller's cap unchanged")

    def test_a_6000_item_answer_is_looked_at_for_5000(self):
        photos = [{"photoGuid": "g-%d" % n, "dateCreated": "2026-11-22T10:00:00Z",
                   "derivatives": {"2049": {"checksum": "c%d" % n, "fileSize": "10", "width": "2", "height": "2"}}}
                  for n in range(6000)]
        self.apple.script["webstream"] = [{"streamName": "Big", "streamCtag": "t", "photos": photos}]
        album = icloud_link.listed(TOKEN, None, None)
        self.assertEqual((6000, icloud_link.MOST_ITEMS), (album.listed, len(album.items)))
        self.assertEqual("g-0", album.items[0].guid, "the added last kept: Apple lists them first")

    def test_a_download_sending_more_than_it_stated_is_stopped(self):
        item = icloud_link.Item("g", None, "c", 10, None)
        stream = icloud_link.capped(io.BytesIO(b"x" * 11), item)
        with self.assertRaises(icloud_link.TooLarge):
            while stream.read(4):
                pass
        self.assertEqual(b"x" * 10, icloud_link.capped(io.BytesIO(b"x" * 10), item).read())

    def test_a_video_is_its_720p_copy_never_its_poster_frame_and_an_item_with_no_date_is_kept(self):
        self.apple.add(0, b"clip", video=True, taken=None)
        self.apple.add(1, b"photo", taken="2026-01-01T10:00:00Z")   # long before the window
        self.apple.add(2, b"photo2", taken="2026-11-22T23:30:00Z")   # within the window's margin
        album = icloud_link.listed(TOKEN, None, ("2026-11-22T00:00:00Z", "2026-11-23T00:00:00Z"))
        self.assertEqual([("ck0002", "2026-11-22T23:30:00Z"), ("ck0000", None)],
                         [(item.checksum, item.taken) for item in album.items])
        self.assertEqual(("Beach Week", "ctag-3", 3), (album.name, album.ctag, album.listed))


if __name__ == "__main__":
    unittest.main()
