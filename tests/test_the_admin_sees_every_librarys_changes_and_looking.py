"""The admin looks for who changed something without knowing which library it was in, while one library is being synced and
another is held (Integration, I66; docs/plans/admin-redesign.md, AR10): /api/activity/changes is every library's History as
one list, newest first, and /api/activity/looked what people looked at, by days, over all of them. Through Flask's test
client, in a home of its own; the changes are made through the route the pages post to, by people signed in.
"""
import datetime
import os
import sys
import unittest
from unittest import mock

from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import photo_rows  # noqa: E402
import test_the_admin_reads_what_the_home_is_now as status  # noqa: E402
import test_the_remote_door as doors  # noqa: E402

from tagpup.core.library import Library  # noqa: E402
from tagpup.services import accounts, activity, usage  # noqa: E402
from tagpup.store import db, file_journal  # noqa: E402
from tagpup.web import activity_routes, history_routes  # noqa: E402

CHANGES, LOOKED = "/api/activity/changes", "/api/activity/looked"
TODAY = datetime.date.today().isoformat()
YESTERDAY = (datetime.date.today() - datetime.timedelta(days=1)).isoformat()
NOW = datetime.datetime(2026, 3, 30, 10, 0, tzinfo=datetime.timezone.utc)


class TwoLibraries(status.AHomeBeingUpdated):
    """`library` and `meadow`, each holding a photo of a folder of one name; Robin contributes to both, Tern to `meadow`."""

    def setUp(self):
        self.at = YESTERDAY + " 06:00:00"      # when the journal records a change was made
        for target, name, fake in ((file_journal, "_now", lambda: self.at), (activity, "LOOK_WAIT", 0.05),
                                   (usage, "_now", lambda: NOW)):
            patcher = mock.patch.object(target, name, fake)
            patcher.start()
            self.addCleanup(patcher.stop)
        super().setUp()
        self.photos = {name: self.photo_in(name) for name in ("library", "meadow")}
        self.robin_id = self.person("robin", {"library.db": accounts.CONTRIBUTOR, "meadow.db": accounts.CONTRIBUTOR})
        self.person("tern", {"meadow.db": accounts.CONTRIBUTOR})

    def photo_in(self, name, folder="Kite day", file="kite.jpg", size=(60, 30)):
        """(path, id) of a photo in `folder`, held by the library `name`."""
        path = os.path.join(self.home.root, name + " photos", folder, file)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        Image.new("RGB", size).save(path)
        conn = db.connect(self.home.library(name + ".db"))
        try:
            photo_id = photo_rows.add_read(conn, path, {})
            conn.commit()
        finally:
            conn.close()
        return path, photo_id

    def tagged(self, login, name, tag, at, **more):
        """`login`, signed in, tags the photo of the library `name` at the time `at`."""
        self.at = at
        path, photo_id = self.photos[name]
        reply = self.signed_in(login)[0].post(
            "/%s/api/photos/write" % name, base_url=doors.REMOTE, headers=doors.SIGNED,
            json={"op": "tags", "changes": {path: {"id": photo_id, "add": [tag]}}, **more})
        self.assertEqual(200, reply.status_code, reply.get_data(as_text=True))

    def looks(self, *rows):
        """Rows as the usage file's writer writes them (usage.report, then its flush, which keys them by the library's
        file_key): (library, photo id, who, day), each seen once."""
        place = usage.file_of(self.library)
        for name, photo_id, who, day in rows:
            moment = datetime.datetime.fromisoformat(day + "T10:00:00+00:00")
            with mock.patch.object(usage, "_now", lambda: moment):
                usage.report(who, Library(self.home.library(name + ".db")), {"seen": [photo_id]})
                usage.flush(place)

    def said(self, path, unread=()):
        """The reply, having named the libraries `unread` alone as not read, each with why."""
        found = self.asked(self.here(), path)
        self.assertEqual(list(unread), [each["name"] for each in found["unread"]])
        self.assertTrue(all(each["error"] for each in found["unread"]))
        return found


class WhoChangedThat(TwoLibraries):
    def setUp(self):
        super().setUp()
        self.tagged("tern", "meadow", "Kites", YESTERDAY + " 21:00:00")
        self.tagged("robin", "library", "Trips/Coast", TODAY + " 00:00:01", group="drain-1")
        self.tagged("tern", "meadow", "Trips/Pier", TODAY + " 00:00:02")
        self.tagged("robin", "library", "Trips/Pier", TODAY + " 00:00:03", group="drain-1")
        self.tagged("warden", "meadow", "Trips/Coast", TODAY + " 00:00:04")

    def lines(self, query="", **asked):
        return [(line["library"], line["actor"], line["latest"][-8:])
                for line in self.said(CHANGES + "?what=add to all selected" + query, **asked)["changes"]]

    def test_the_admin_finds_it_without_knowing_the_library_and_undoes_it_there(self):
        """A write in chunks is one line, at its last chunk: placed by its first, it would be under Tern's."""
        wardens, robins, terns = (("meadow", "Ada Warden", "00:00:04"), ("library", "Robin Holloway", "00:00:03"),
                                  ("meadow", "Tern Holloway", "00:00:02"))
        earlier = ("meadow", "Tern Holloway", "21:00:00")
        self.assertEqual([wardens, robins, terns, earlier], self.lines())
        self.assertEqual([wardens, robins, terns], self.lines("&days=1"), "today's")
        self.assertEqual([robins], self.lines("&by=robin"))
        for days in ("0", "36501", "x"):
            self.assertEqual(400, self.here().get(CHANGES + "?days=" + days).status_code, "as History refuses it")
        self.assertEqual([terns, earlier], self.lines("&by=tern"))

        found = self.said(CHANGES + "?by=robin")
        (chunked,) = found["changes"]
        self.assertEqual(TODAY + " 00:00:03", chunked["latest"])
        self.assertEqual((2, TODAY + " 00:00:01"), (chunked["writes"], chunked["created"]))
        self.assertEqual({"login": "robin", "name": "Robin Holloway"}, found["by"])
        self.assertEqual(["Ada Warden", "Robin Holloway", "Tern Holloway"], [each["name"] for each in found["people"]],
                         "whom Who offers: of both libraries, each once")
        self.assertIn("add to all selected", [each["kind"] for each in found["kinds"]])

        newest = self.said(CHANGES + "?what=add to all selected&limit=1")
        self.assertEqual((1, True, None), (len(newest["changes"]), newest["more"], newest["changes"][0]["why_not"]))
        undone = self.here().post("/%s/api/history/%d/undo" % (newest["changes"][0]["library"], newest["changes"][0]["id"]),
                                  json={"apply": True})
        self.assertEqual(200, undone.status_code, undone.get_data(as_text=True))
        self.assertEqual("undone", self.said(CHANGES + "?by=warden&what=add to all selected")["changes"][0]["status"])

    def test_however_many_are_asked_the_server_lists_no_more_than_history_does_and_says_there_are_more(self):
        with mock.patch.object(history_routes, "MOST", 3):
            found = self.said(CHANGES + "?what=add to all selected&limit=100000")
        self.assertEqual((3, True), (len(found["changes"]), found["more"]))
        self.assertFalse(self.said(CHANGES + "?what=add to all selected&limit=4")["more"], "the four there are")
        self.assertEqual(400, self.here().get(CHANGES + "?limit=many").status_code)

    def test_a_library_being_synced_answers_and_one_held_or_gone_is_named(self):
        """A sync writes in one library, another process holds the second, and a third's file went as the list was read."""
        before = self.written(self.library.path)
        syncing = db.connect(self.library.path)
        self.addCleanup(syncing.close)
        syncing.execute("BEGIN IMMEDIATE")
        self.held("meadow.db")
        gone = Library(self.home.library("tarn.db"))
        every = [self.library, Library(self.home.library("meadow.db")), gone]
        with mock.patch.object(activity_routes, "_libraries", lambda: every):
            self.assertEqual([("library", "Robin Holloway", "00:00:03")], self.lines(unread=("meadow", "tarn")))
        self.assertFalse(os.path.exists(gone.path), "a look makes no library")
        syncing.rollback()
        self.assertEqual(before, self.written(self.library.path), "a look writes nothing")


class WhatPeopleLookedAt(TwoLibraries):
    def test_someone_s_looking_is_counted_once_a_day_over_all_the_libraries(self):
        kites, meadows = self.photos["library"][1], self.photos["meadow"][1]
        second = self.photo_in("library", file="kite2.jpg")[1]
        self.looks(("library", kites, "robin", "2026-03-30"), ("library", second, "robin", "2026-03-30"),
                   ("meadow", meadows, "robin", "2026-03-30"), ("library", kites, "robin", "2026-03-28"),
                   ("library", kites, "wren", "2026-03-29"), ("meadow", meadows, "plover", "2026-03-20"),
                   ("library", kites, "wren", "2026-02-01"), ("library", 99999, "wren", "2026-03-27"))
        accounts.disable(self.accounts, self.robin_id)
        found = self.said(LOOKED)
        self.assertEqual((30, usage.DETAIL_DAYS, True), (found["days"], found["detail_days"], found["recording"]))
        self.assertEqual([("robin", "Robin Holloway", usage.DISABLED, 2, "2026-03-30"),
                          ("wren", "Wren Holloway", "", 1, "2026-03-29"), ("plover", None, usage.GONE, 1, "2026-03-20")],
                         [tuple(each[key] for key in ("login", "name", "status", "days", "last")) for each in found["people"]],
                         "a day in both libraries is one; a photo the library no longer holds is none")

        def folders(query):
            return [(each["library"], each["name"], each["photos"], each["days"], each["people"])
                    for each in self.said(LOOKED + query)["folders"]]
        self.assertEqual([("library", "Kite day", 2, 3, 2), ("meadow", "Kite day", 1, 2, 2)], folders(""),
                         "two folders of one name, each its library's")
        self.assertEqual([("library", "Kite day", 2, 1, 1)], folders("?who=wren"))
        self.assertEqual(["robin", "wren", "plover"], [each["login"] for each in self.said(LOOKED + "?who=wren")["people"]],
                         "whom Who offers")
        self.assertEqual([("library", "Kite day", 2, 4, 2), ("meadow", "Kite day", 1, 2, 2)], folders("?days=9999"),
                         "as far back as each day is kept")

    def test_a_held_library_is_named_and_what_was_looked_at_in_the_others_is_told(self):
        self.assertEqual(([], []), tuple(self.said(LOOKED)[key] for key in ("people", "folders")), "nothing recorded yet")
        self.looks(("library", self.photos["library"][1], "robin", "2026-03-30"),
                   ("meadow", self.photos["meadow"][1], "tern", "2026-03-30"))
        self.held("meadow.db")
        found = self.said(LOOKED, unread=["meadow"])
        self.assertEqual((["robin"], ["library"]),
                         ([each["login"] for each in found["people"]], [each["library"] for each in found["folders"]]))


if __name__ == "__main__":
    unittest.main()
