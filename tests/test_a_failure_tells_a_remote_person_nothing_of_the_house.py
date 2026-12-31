"""A failure tells a person at a remote door nothing of the house (Integration, I101; docs/plans/door-hardening.md,
DH7): a relative opens a photo while the share it is on is away, or drops mid-read, and is told one fixed sentence with
a short reference, never the share's address, the home's folders or the photo's path; the server's log holds the
detail under that reference. A 503 is not a failure: try again is said as written and logs nothing, so a share asleep
or a flood turned away writes no line a request, naming no share at a remote door. At this PC's own door the detail is
said as it always was. Each test in a home of its own, through Flask's test client (test_the_remote_door's RemoteDoor).
"""
import os
import re
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_the_remote_door import RemoteDoor  # noqa: E402

from tagpup.core.result import Unavailable  # noqa: E402
from tagpup.files import shares  # noqa: E402
from tagpup.services import activity, journal, thumbnails  # noqa: E402
from tagpup.services import tags as tags_service  # noqa: E402
from tagpup.web import responses, security, state  # noqa: E402

#: A share as the owner's photos are on one, made up.
SHARE = r"\\nas.example\Pictures"
WENT_WRONG = re.compile(r"^Something went wrong \(ref ([0-9a-f]{4})\)$")


def dropped(path):
    """What Windows raises reading a file whose share went away mid-read: the error names the file."""
    return OSError(64, "The specified network name is no longer available", path)


class AShareAwayMidRead(RemoteDoor):
    """A viewer (wren) at the remote door, a photo of the library whose file lives on SHARE."""

    def setUp(self):
        super().setUp()
        self.on_the_share = SHARE + r"\2026\lake.jpg"

    def says_nothing_of_the_house(self, reply):
        text = reply.get_data(as_text=True)
        for told in ("nas.example", "Pictures", "lake.jpg", self.home.root, os.path.basename(self.home.root)):
            self.assertNotIn(told, text)
        return text

    def ref_in(self, reply):
        found = WENT_WRONG.match(reply.get_json()["error"])
        self.assertIsNotNone(found, reply.get_json())
        return found.group(1)

    def test_a_photo_whose_share_is_away_is_try_again_never_not_there(self):
        client, _ = self.signed_in()
        with mock.patch.object(shares, "stamp_of", return_value=shares.UNANSWERED), self.assertNoLogs(level="WARNING"):
            reply = self.get(client, "/library/api/photo-file", query_string={"id": self.photo_id})
        self.assertEqual(503, reply.status_code, "the share did not answer: no verdict on the file")
        self.assertIn("away just now: try again", self.says_nothing_of_the_house(reply), "said as written")

    def test_a_photo_whose_file_is_gone_is_not_named_back(self):
        client, _ = self.signed_in()
        os.remove(self.photo)
        reply = self.get(client, "/library/api/photo-file", query_string={"id": self.photo_id})
        self.assertEqual(404, reply.status_code)
        self.says_nothing_of_the_house(reply)

    def test_a_photo_whose_share_drops_mid_read_says_a_reference_the_log_holds(self):
        client, _ = self.signed_in()
        with mock.patch("tagpup.services.photos.open", create=True, side_effect=dropped(self.on_the_share)), \
                self.assertLogs("tagpup.web.responses", "WARNING") as logged:
            reply = self.get(client, "/library/api/photo-file", query_string={"id": self.photo_id})
        self.assertEqual(500, reply.status_code)
        self.says_nothing_of_the_house(reply)
        ref = self.ref_in(reply)
        line = [each for each in logged.output if "ref %s" % ref in each]
        self.assertEqual(1, len(line), logged.output)
        self.assertIn("nas.example", line[0], "the owner finds what failed under the reference")

    def test_a_thumbnail_whose_share_is_away_says_try_again_naming_no_share(self):
        client, _ = self.signed_in()
        away = Unavailable(shares.SHARE_AWAY_SENTENCE % SHARE)
        with mock.patch.object(thumbnails, "serve", side_effect=away), self.assertNoLogs(level="WARNING"):
            replies = [self.get(client, "/library/api/photo-thumb", query_string={"id": self.photo_id}) for _ in range(3)]
        for reply in replies:   # the page asking again while the share sleeps: no line a thumbnail a retry
            self.assertEqual(503, reply.status_code)
            self.assertEqual(str(responses.RETRY_AFTER_SECONDS), reply.headers["Retry-After"], "the page asks again")
            self.says_nothing_of_the_house(reply)
            self.assertEqual(shares.SHARE_AWAY_UNNAMED, reply.get_json()["error"])

    def test_a_request_turned_away_is_told_try_again_as_written_and_logs_nothing(self):
        busy = "TagPup is busy just now: try again in a moment."   # a turn-away's sentence, as a flood's is answered
        client, _ = self.signed_in()
        with mock.patch.object(thumbnails, "serve", side_effect=Unavailable(busy)), self.assertNoLogs(level="WARNING"):
            reply = self.get(client, "/library/api/photo-thumb", query_string={"id": self.photo_id})
        self.assertEqual((503, {"success": False, "error": busy}), (reply.status_code, reply.get_json()))

    def test_a_thumbnail_that_cannot_be_made_names_no_path(self):
        client, _ = self.signed_in()
        with mock.patch.object(thumbnails, "serve", side_effect=dropped(self.on_the_share)):
            reply = self.get(client, "/library/api/photo-thumb", query_string={"id": self.photo_id})
        self.assertEqual(500, reply.status_code)
        self.says_nothing_of_the_house(reply)

    def test_a_library_that_cannot_be_read_names_no_folder_of_the_home(self):
        client, _ = self.signed_in()
        unreadable = dropped(os.path.join(self.home.data, "library.db"))
        with mock.patch.object(tags_service, "autocomplete", side_effect=unreadable):
            reply = self.get(client, "/library/api/tags")
        self.assertEqual(500, reply.status_code)
        self.says_nothing_of_the_house(reply)

    def test_what_no_route_caught_is_answered_the_same(self):
        app = self.app()
        app.testing = False   # the server as it runs: what a route let out is the 500 handler's (app._api_failure)
        client, _ = self.signed_in(app=app)
        with mock.patch.object(state, "require", side_effect=dropped(self.on_the_share)):
            reply = self.get(client, "/library/api/library/photo", query_string={"id": self.photo_id})
        self.assertEqual(500, reply.status_code)
        self.says_nothing_of_the_house(reply)
        self.ref_in(reply)

    def test_the_admin_at_the_private_address_reads_activity_without_a_path(self):
        client, _ = self.signed_in("warden")
        with mock.patch.object(activity, "snapshot_list", side_effect=dropped(SHARE + r"\TagPup\snapshots")):
            reply = self.get(client, "/api/activity/snapshots")
        self.assertEqual(200, reply.status_code, reply.get_data(as_text=True))
        self.says_nothing_of_the_house(reply)
        for library in reply.get_json()["libraries"]:
            self.assertRegex(library["error"], WENT_WRONG)

    def test_history_that_cannot_be_read_counts_as_an_error(self):
        client, _ = self.signed_in("warden")
        unreadable = dropped(os.path.join(self.home.data, "library.db"))
        with mock.patch.object(journal, "lines", side_effect=unreadable), \
                self.assertLogs("tagpup.web.history_routes", "ERROR") as logged:
            reply = self.get(client, "/library/api/history")
        self.assertEqual(500, reply.status_code)
        self.says_nothing_of_the_house(reply)
        self.ref_in(reply)
        self.assertIn("library.db", logged.output[0], "what failed, at ERROR, for Activity's count")


class AtThisPC(RemoteDoor):
    """The owner at this PC's own door: the detail, as it always was."""

    def test_the_same_failures_say_what_failed(self):
        client = self.app(security.LOCAL_DOOR).test_client()
        on_the_share = SHARE + r"\2026\lake.jpg"
        with mock.patch("tagpup.services.photos.open", create=True, side_effect=dropped(on_the_share)):
            photo = client.get("/library/api/photo-file", query_string={"id": self.photo_id})
        self.assertEqual(500, photo.status_code)
        self.assertIn("nas.example", photo.get_json()["error"])
        with mock.patch.object(thumbnails, "serve", side_effect=Unavailable(shares.SHARE_AWAY_SENTENCE % SHARE)):
            thumb = client.get("/library/api/photo-thumb", query_string={"id": self.photo_id})
        self.assertEqual((503, shares.SHARE_AWAY_SENTENCE % SHARE), (thumb.status_code, thumb.get_json()["error"]))


if __name__ == "__main__":
    unittest.main()
