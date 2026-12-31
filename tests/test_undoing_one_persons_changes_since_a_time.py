"""Undoing one person's changes since a time (Data, D30; docs/plans/door-hardening.md, DC2;
tagpup.services.journal.undo_by, the CLI's `undo --by LOGIN --since TIME`).

A contributor's session strips people and tags from many photos in a few bulk edits and takes the names off faces; the
admin edits one of those photos afterwards. One call undoes the contributor's changes, newest first, each through the
one per-change undo: the files and the faces read back as they were before, the admin's later edit stays (the
contributor's change under it is refused, named by id with its reason, and the rest go on), and nothing anyone else
made is undone. A dry run lists what it would undo and writes nothing; the same call again, after an interruption part
way or after it ended, undoes nothing twice; a second run while one is under way is refused; anyone but the admin and
this PC is refused. Each test in a home of its own, the contributor's changes made through the routes their pages post
to at the remote door, the undo through the CLI as the owner types it; the names are fictional.

The session strips the people from a set of photos and then the tags of the same ones, so three photos carry two of the
contributor's keyword changes. A keyword save patches XMP alone and leaves IPTC's copy and XPKeywords as they were
(tagpup.core.fields.XMP_ONLY) while XMP holds a keyword, and writes every copy when it takes off the last: the undo of
the newer change puts back every copy the file held before it (tagpup.services.file_changes), or the older change's
undo finds the file not holding what that change left and refuses it, and every file reads back as before in all four
of its keyword fields. The login is read as sign-in reads it (case-folded): one typed as History shows it finds the
person's changes, one no account has and no change was made by is refused. A change of the library's roots the admin
made is undone by the same call, the call's own run not being in its way. A time pasted with its zone, as the accounts
file spells an instant, is read on this PC's clock.

The session may undo instead (owner, 2026-12-31: "Record + redo (Recommended)"; migration 43): it takes back three of the
contributor's changes made months before, from History, after the time; the admin then edits one of those photos. The
same call lists the three as undone by them and says so with a non-zero exit; with --apply it puts back two, each a new
change of this PC's, refuses the third and names it (the photo moved on since: never written over), and the same call
again puts back nothing twice. History says who undid each.
"""
import contextlib
import datetime
import os
import shutil
import stat
import sys
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import face_rows  # noqa: E402
import photo_rows  # noqa: E402
from test_the_remote_door import REMOTE, SIGNED, RemoteDoor  # noqa: E402

from click.testing import CliRunner  # noqa: E402

from tagpup import config  # noqa: E402
from tagpup.core import actor, paths  # noqa: E402
from tagpup.files import field_values  # noqa: E402
from tagpup.services import accounts, file_changes, job_runs, tagging  # noqa: E402
from tagpup.services import settings as library_settings  # noqa: E402
from tagpup.services import roots as roots_service  # noqa: E402
from tagpup.services import journal as journal_service  # noqa: E402
from tagpup.store import db  # noqa: E402
from tagpup_cli import cli  # noqa: E402

PERSON = "People/Wren Ashby"
TRIP = "Trips/Coast"
PIERS = 8
MONTHS_AGO = "2026-06-01 10:00:00"


class AContributorsSessionUndone(RemoteDoor):
    def setUp(self):
        super().setUp()
        self.person("tern", {"library.db": accounts.CONTRIBUTOR})
        self.tern, _ = self.signed_in("tern")
        self.warden, _ = self.signed_in("warden")
        self.photos = {"lake.jpg": self.photo_id}
        for n in range(1, PIERS + 1):
            name = "pier_%d.jpg" % n
            shutil.copyfile(self.photo, os.path.join(self.home.root, name))
        conn = db.connect(self.library.path)
        try:
            for n in range(1, PIERS + 1):
                name = "pier_%d.jpg" % n
                self.photos[name] = photo_rows.add_read(conn, os.path.join(self.home.root, name), {})
            conn.commit()
        finally:
            conn.close()
        # Before the session: this PC tagged every photo with the trip and the person, and one face is named.
        tagging.change_tags(self.library, [self.path(name) for name in self.photos], [TRIP, PERSON], [],
                            field_values.opened())
        conn = db.connect(self.library.path)
        try:
            self.face = face_rows.add_face(conn, self.path("pier_5.jpg"), name="Wren Ashby", name_source="manual")
            conn.commit()
        finally:
            conn.close()
        self.since = datetime.date.today().isoformat()
        self.before = self.held()

    def path(self, name):
        return os.path.join(self.home.root, name)

    def held(self):
        """What each photo's file holds of its tags, its row's tags, and the face's name: the library as a person sees it."""
        with field_values.opened() as fields:
            files = fields.read([self.path(name) for name in self.photos], list(tagging.KEYWORD_READ))
        rows = dict(self.rows("SELECT id, tags FROM photos"))
        return ({name: files[paths.key(self.path(name))] for name in self.photos},
                {name: rows[photo_id] for name, photo_id in self.photos.items()},
                self.rows("SELECT name, name_source FROM faces WHERE id = ?", (self.face,)))

    def rows(self, sql, params=()):
        conn = db.connect(db.readonly_uri(self.library.path), uri=True)
        try:
            return conn.execute(sql, params).fetchall()
        finally:
            conn.close()

    def newest(self):
        return self.rows("SELECT MAX(id) FROM changes")[0][0]

    def bulk(self, client, op, remove, names):
        reply = client.post("/library/api/library/bulk-edit", base_url=REMOTE, headers=SIGNED,
                            json={"op": op, "selection": {"ids": [self.photos[name] for name in names]},
                                  "params": {"remove": remove}})
        self.assertEqual(200, reply.status_code, reply.get_data(as_text=True))
        return self.newest()

    def session(self):
        """The contributor's session: the person taken off a set of photos, then the trip off the same ones and one more
        (pier_1..3 carry both changes), the face's name taken off, then the admin's later edit of one of the photos.
        Their change ids, the contributor's newest first, and the one the admin's edit follows."""
        theirs = [self.bulk(self.tern, "people", [PERSON], ["pier_1.jpg", "pier_2.jpg", "pier_3.jpg", "pier_6.jpg",
                                                            "pier_7.jpg", "pier_8.jpg"]),
                  self.bulk(self.tern, "tags", [TRIP], ["lake.jpg", "pier_1.jpg", "pier_2.jpg", "pier_3.jpg"])]
        reply = self.tern.post("/library/api/faces/unmatch-bulk", base_url=REMOTE, headers=SIGNED,
                               json={"face_ids": [self.face]})
        self.assertEqual(200, reply.status_code, reply.get_data(as_text=True))
        theirs.append(self.newest())
        under = self.bulk(self.tern, "tags", [TRIP], ["pier_4.jpg"])
        theirs.append(under)
        reply = self.warden.post("/library/api/photos/write", base_url=REMOTE, headers=SIGNED, json={
            "op": "tags", "changes": {self.path("pier_4.jpg"): {"id": self.photos["pier_4.jpg"], "add": ["Harbour"]}}})
        self.assertEqual(200, reply.status_code, reply.get_data(as_text=True))
        self.admins = self.newest()
        self.assertEqual({"tern"}, {row[0] for row in self.rows(
            "SELECT actor FROM changes WHERE id IN (%s)" % ",".join("?" * len(theirs)), theirs)})
        return theirs[::-1], under

    def cli(self, *arguments):
        result = CliRunner().invoke(cli, ["--db", self.library.path, "undo", *arguments])
        return result.exit_code, result.output

    def test_one_call_undoes_the_contributors_session_and_the_admins_later_edit_stays(self):
        theirs, under = self.session()
        stripped = self.held()
        self.assertNotEqual(self.before, stripped)
        for name in ("pier_1.jpg", "pier_2.jpg", "pier_3.jpg"):
            self.assertEqual({field: [] for field in self.before[0][name]}, stripped[0][name],
                             "%s holds no keyword in any copy: the people, then the tags, taken off" % name)

        status, said = self.cli("--by", "Tern", "--since", self.since)
        self.assertEqual(0, status, said)
        self.assertIn("Would undo %d, refuse 1 (0 undone before). Nothing changed." % (len(theirs) - 1), said)
        self.assertIn("%d  bulk tags  made" % under, said)
        self.assertIn("refused: change %d (" % self.admins, said, "the admin's later edit is named as what holds it")
        self.assertEqual(stripped, self.held(), "a dry run writes nothing")

        status, said = self.cli("--by", "tern", "--since", self.since, "--apply")
        self.assertEqual(1, status, said)
        self.assertIn("Undid %d, refused 1 (0 undone before)." % (len(theirs) - 1), said)
        files, tags, face = self.held()
        before_files, before_tags, before_face = self.before
        for name in sorted(set(self.photos) - {"pier_4.jpg"}):
            self.assertEqual(before_files[name], files[name], "%s's file reads back as before" % name)
            self.assertEqual(before_tags[name], tags[name], "%s's row reads back as before" % name)
        self.assertEqual(before_face, face, "the face is named again")
        self.assertIn("Harbour", tags["pier_4.jpg"], "the admin's later edit stays")
        self.assertNotIn(TRIP, tags["pier_4.jpg"], "the contributor's change under it is refused, not half undone")
        statuses = dict(self.rows("SELECT id, status FROM changes"))
        self.assertEqual(["undone"] * (len(theirs) - 1) + ["applied"], [statuses[c] for c in theirs if c != under] +
                         [statuses[under]])
        self.assertEqual("applied", statuses[self.admins], "nothing anyone else made is undone")
        run = job_runs.runs(self.library, journal_service.UNDO_BY, 1)[0]
        self.assertEqual((journal_service.UNDO_BY, "done", journal_service.UNDID % (len(theirs) - 1, 1)),
                         (run.job, run.outcome, run.note))
        self.assertEqual(len(theirs) - 1, run.changed["changed"], "the run counts what the journal says it undid")

        status, said = self.cli("--by", "tern", "--since", self.since, "--apply")
        self.assertIn("Undid 0, refused 1 (%d undone before)." % (len(theirs) - 1), said, "nothing undone twice")
        self.assertEqual((files, tags, face), self.held())

    def undone_in_history(self, client, change):
        reply = client.post("/library/api/history/%d/undo" % change, base_url=REMOTE, headers=SIGNED, json={"apply": True})
        self.assertEqual(200, reply.status_code, reply.get_data(as_text=True))

    def months_ago(self):
        """Both journal clocks, the files' and the rows', set months back: a change made long before the time asked."""
        stack = contextlib.ExitStack()
        for clock in ("tagpup.store.file_journal._now", "tagpup.store.journal._now"):
            stack.enter_context(mock.patch(clock, return_value=MONTHS_AGO))
        return stack

    def put_backs(self, change):
        return [row[0] for row in self.rows("SELECT id FROM changes WHERE json_extract(summary, '$.put_back') = ?"
                                            " ORDER BY id", (change,))]

    def person_off_the_named_face_undone(self):
        """The contributor took the person off pier_5, whose face is named (the face unnamed, a change of its own), months
        ago; their session undid it after the time (file and face back, both undone by them). (change, unnaming)."""
        with self.months_ago():
            unnaming = self.bulk(self.tern, "people", [PERSON], ["pier_5.jpg"])
        change = self.rows("SELECT MAX(id) FROM changes WHERE operation = 'bulk people'")[0][0]
        self.assertLess(change, unnaming, "the face is unnamed by a change of its own, once the files are written")
        self.assertEqual([(None, "manual")], self.held()[2])
        self.undone_in_history(self.tern, change)
        self.assertEqual(self.before, self.held(), "the session took the person back, and the face's name with it")
        self.assertEqual([("tern",), ("tern",)], self.rows("SELECT undone_by FROM changes WHERE id IN (?, ?)",
                                                           (change, unnaming)))
        return change, unnaming

    def test_a_person_put_back_takes_the_faces_name_off_again_and_the_unnaming_is_never_put_back_alone(self):
        change, unnaming = self.person_off_the_named_face_undone()
        status, said = self.cli("--by", "tern", "--since", self.since)
        self.assertEqual(1, status, said)
        self.assertIn("%d  bulk people  made" % change, said)
        self.assertNotIn("%d  face unnamed" % unnaming, said, "the unnaming rides with the change of files it follows")
        self.assertIn("would put back 1, refuse 0 (0 put back before)", said)

        status, said = self.cli("--by", "tern", "--since", self.since, "--apply")
        self.assertEqual(0, status, said)
        self.assertIn("Put back 1, refused 0 (0 put back before).", said)
        _files, tags, face = self.held()
        self.assertNotIn(PERSON, tags["pier_5.jpg"])
        self.assertEqual([(None, "manual")], face, "the person taken off again takes the face's name off again")
        self.assertEqual([("undone",)], self.rows("SELECT status FROM changes WHERE id = ?", (unnaming,)),
                         "the old unnaming is not put back: the put back made its own")

        [put] = self.put_backs(change)
        self.undone_in_history(self.warden, put)
        self.assertEqual(self.before, self.held(), "the put back undone in turn names the face again with it")
        status, said = self.cli("--by", "tern", "--since", self.since, "--apply")
        self.assertEqual(0, status, said)
        self.assertIn("Put back 0, refused 0 (1 put back before).", said, "the admin's undo of the put back stands")

    def test_a_person_put_back_refused_leaves_the_faces_name_as_it_is(self):
        change, unnaming = self.person_off_the_named_face_undone()
        reply = self.warden.post("/library/api/photos/write", base_url=REMOTE, headers=SIGNED, json={
            "op": "tags", "changes": {self.path("pier_5.jpg"): {"id": self.photos["pier_5.jpg"], "add": ["Harbour"]}}})
        self.assertEqual(200, reply.status_code, reply.get_data(as_text=True))
        status, said = self.cli("--by", "tern", "--since", self.since, "--apply")
        self.assertEqual(1, status, said)
        self.assertIn("Put back 0, refused 1 (0 put back before).", said)
        _files, tags, face = self.held()
        self.assertIn(PERSON, tags["pier_5.jpg"], "the photo moved on since: not written over")
        self.assertEqual(self.before[2], face, "the face keeps the name given by hand: no unnaming put back alone")
        self.assertEqual([("undone",)], self.rows("SELECT status FROM changes WHERE id = ?", (unnaming,)))

    def test_a_change_of_two_photos_put_back_in_part_is_finished_by_the_same_call_again(self):
        with self.months_ago():
            change = self.bulk(self.tern, "tags", [TRIP], ["pier_1.jpg", "pier_2.jpg"])
        self.undone_in_history(self.tern, change)
        os.chmod(self.path("pier_2.jpg"), stat.S_IREAD)
        try:
            status, said = self.cli("--by", "tern", "--since", self.since, "--apply")
        finally:
            os.chmod(self.path("pier_2.jpg"), stat.S_IREAD | stat.S_IWRITE)
        self.assertEqual(1, status, "a file is left: " + said)
        self.assertIn("refused: 1 of its photo file(s) left as they were: photo %d: " % self.photos["pier_2.jpg"], said,
                      "the file left is named by id")
        self.assertIn("Put back 0, refused 1 (0 put back before).", said)
        tags = self.held()[1]
        self.assertNotIn(TRIP, tags["pier_1.jpg"])
        self.assertIn(TRIP, tags["pier_2.jpg"])

        status, said = self.cli("--by", "tern", "--since", self.since)
        self.assertEqual(1, status, said)
        self.assertIn("would put back 1, refuse 0 (0 put back before)", said, "the file left is tried again")
        status, said = self.cli("--by", "tern", "--since", self.since, "--apply")
        self.assertEqual(0, status, said)
        self.assertIn("Put back 1, refused 0 (0 put back before).", said)
        tags = self.held()[1]
        self.assertNotIn(TRIP, tags["pier_1.jpg"])
        self.assertNotIn(TRIP, tags["pier_2.jpg"])
        self.assertEqual([1, 1], [self.rows("SELECT COUNT(*) FROM change_files WHERE change_id = ?", (put,))[0][0]
                                  for put in self.put_backs(change)], "each file written once")
        status, said = self.cli("--by", "tern", "--since", self.since, "--apply")
        self.assertEqual(0, status, said)
        self.assertIn("Put back 0, refused 0 (1 put back before).", said)

    def test_a_photo_the_admin_made_again_by_hand_counts_as_put_back_and_is_never_listed_again(self):
        with self.months_ago():
            change = self.bulk(self.tern, "tags", [TRIP], ["pier_1.jpg", "pier_2.jpg"])
        self.undone_in_history(self.tern, change)
        self.bulk(self.warden, "tags", [TRIP], ["pier_2.jpg"])
        status, said = self.cli("--by", "tern", "--since", self.since, "--apply")
        self.assertEqual(0, status, "pier_2 holds what the change gave it, by the admin's hand: " + said)
        self.assertIn("Put back 1, refused 0 (0 put back before).", said)
        tags = self.held()[1]
        self.assertNotIn(TRIP, tags["pier_1.jpg"])
        self.assertNotIn(TRIP, tags["pier_2.jpg"])
        [put] = self.put_backs(change)
        self.assertEqual(1, self.rows("SELECT COUNT(*) FROM change_files WHERE change_id = ?", (put,))[0][0],
                         "the file the admin wrote is not written again")
        for arguments in ((), ("--apply",)):
            status, said = self.cli("--by", "tern", "--since", self.since, *arguments)
            self.assertEqual(0, status, "nothing is left to put back: " + said)
            self.assertIn("(1 put back before)", said)
        self.assertEqual([put], self.put_backs(change), "nothing written twice")

        reply = self.warden.post("/library/api/photos/write", base_url=REMOTE, headers=SIGNED, json={
            "op": "tags", "changes": {self.path("pier_2.jpg"): {"id": self.photos["pier_2.jpg"], "add": ["Harbour"]}}})
        self.assertEqual(200, reply.status_code, reply.get_data(as_text=True))
        for arguments in ((), ("--apply",)):
            status, said = self.cli("--by", "tern", "--since", self.since, *arguments)
            self.assertEqual(0, status, "recorded as put back, whatever the photo is edited to later: " + said)
            self.assertIn("(1 put back before)", said)
        self.assertIn("Harbour", self.held()[1]["pier_2.jpg"], "the admin's later edit stays")

    def test_a_put_back_stopped_between_two_photos_is_finished_by_the_same_call_again(self):
        with self.months_ago():
            change = self.bulk(self.tern, "tags", [TRIP], ["pier_1.jpg", "pier_2.jpg"])
        self.undone_in_history(self.tern, change)
        carry, carried = file_changes._carry, []

        def stopped_at_the_second(*args, **kwargs):
            carried.append(args[2].path)
            if len(carried) == 2:
                raise KeyboardInterrupt
            return carry(*args, **kwargs)

        with mock.patch.object(file_changes, "_carry", side_effect=stopped_at_the_second):
            with field_values.opened() as fields:
                with self.assertRaises(KeyboardInterrupt):
                    journal_service.undo_by(self.library, "tern", journal_service.moment(self.since), apply=True,
                                            fields=fields)
        tags = self.held()[1]
        self.assertEqual(1, sum(TRIP not in tags[name] for name in ("pier_1.jpg", "pier_2.jpg")),
                         "one of the two put back before the stop")

        status, said = self.cli("--by", "tern", "--since", self.since, "--apply")
        self.assertEqual(0, status, said)
        self.assertIn("Put back 1, refused 0 (0 put back before).", said, "the rest is put back, not said done before")
        tags = self.held()[1]
        self.assertEqual([], [name for name in ("pier_1.jpg", "pier_2.jpg") if TRIP in tags[name]])
        self.assertEqual(2, sum(self.rows("SELECT COUNT(*) FROM change_files WHERE change_id = ?", (put,))[0][0]
                                for put in self.put_backs(change)), "each file written once")

    def test_a_put_back_their_session_undid_too_is_put_back_again(self):
        with self.months_ago():
            change = self.bulk(self.warden, "tags", [TRIP], ["pier_1.jpg"])
        self.undone_in_history(self.warden, change)
        status, said = self.cli("--by", "warden", "--since", self.since, "--apply")
        self.assertEqual(0, status, said)
        [put] = self.put_backs(change)
        self.undone_in_history(self.warden, put)
        self.assertIn(TRIP, self.held()[1]["pier_1.jpg"])

        status, said = self.cli("--by", "warden", "--since", self.since, "--apply")
        self.assertEqual(0, status, said)
        self.assertNotIn("%d  bulk tags" % put, said, "the put back undone rides with the change it put back")
        self.assertIn("Put back 1, refused 0 (0 put back before).", said)
        self.assertNotIn(TRIP, self.held()[1]["pier_1.jpg"])

    def test_a_change_of_the_settings_is_not_put_back_but_said_in_one_sentence(self):
        with actor.acting(actor.Actor("warden", True)):
            with self.months_ago():
                self.assertFalse(library_settings.change(self.library, {"audit.cap_gb": "40"}).refused)
            change = self.newest()
            self.assertFalse(journal_service.undo(self.library, change, apply=True).refused)
        status, said = self.cli("--by", "warden", "--since", self.since, "--apply")
        self.assertEqual(1, status, said)
        self.assertIn("refused: " + journal_service.OWN_RULE_NOT_PUT_BACK % (change, library_settings.CHANGE), said)
        self.assertEqual([], self.put_backs(change))

    def test_a_sessions_undos_of_older_changes_are_put_back_but_where_the_photo_moved_on(self):
        months_ago = "2026-06-01 10:00:00"
        with mock.patch("tagpup.store.file_journal._now", return_value=months_ago):
            older = [self.bulk(self.tern, "tags", [TRIP], ["pier_1.jpg"]),
                     self.bulk(self.tern, "tags", [TRIP], ["pier_2.jpg"]),
                     self.bulk(self.tern, "people", [PERSON], ["pier_3.jpg"])]
        made = self.held()
        for change in older:
            reply = self.tern.post("/library/api/history/%d/undo" % change, base_url=REMOTE, headers=SIGNED,
                                   json={"apply": True})
            self.assertEqual(200, reply.status_code, reply.get_data(as_text=True))
        self.assertEqual(self.before, self.held(), "the session took the three back")
        reply = self.warden.post("/library/api/photos/write", base_url=REMOTE, headers=SIGNED, json={
            "op": "tags", "changes": {self.path("pier_2.jpg"): {"id": self.photos["pier_2.jpg"], "add": ["Harbour"]}}})
        self.assertEqual(200, reply.status_code, reply.get_data(as_text=True))
        self.assertEqual([("tern",)] * 3, self.rows(
            "SELECT undone_by FROM changes WHERE id IN (?, ?, ?)", older), "each undo names who undid it")
        moved_on = self.held()

        status, said = self.cli("--by", "tern", "--since", self.since)
        self.assertEqual(1, status, "a change undone by them is left: " + said)
        for change, operation in zip(older, ("bulk tags", "bulk tags", "bulk people")):
            self.assertIn("%d  %s  made %s  undone by them %s" % (change, operation, months_ago, self.since), said)
        self.assertIn("would put back 2, refuse 1 (0 put back before)", said)
        self.assertIn("%d  bulk tags  made %s  undone by them" % (older[1], months_ago), said)
        self.assertIn("refused: Nothing can be put back: photo %d: no longer holds what the undo left"
                      % self.photos["pier_2.jpg"], said, "the photo the admin changed since is named, by id")
        self.assertNotIn("Would undo", said, "no change of theirs since then to undo: not said")
        self.assertEqual(moved_on, self.held(), "a dry run writes nothing")

        status, said = self.cli("--by", "tern", "--since", self.since, "--apply")
        self.assertEqual(1, status, "one is refused: " + said)
        self.assertIn("Put back 2, refused 1 (0 put back before).", said)
        files, tags, face = self.held()
        for name in ("pier_1.jpg", "pier_3.jpg"):
            self.assertEqual(made[0][name], files[name], "%s's file holds what the contributor's change gave it" % name)
            self.assertEqual(made[1][name], tags[name], "%s's row follows its file" % name)
        self.assertIn("Harbour", tags["pier_2.jpg"], "the admin's edit stays")
        self.assertIn(TRIP, tags["pier_2.jpg"], "the contributor's change under it is not put back over it")
        puts = self.rows("SELECT json_extract(summary, '$.put_back'), actor, status FROM changes"
                         " WHERE json_extract(summary, '$.put_back') IS NOT NULL ORDER BY id")
        self.assertEqual([(older[2], None, "applied"), (older[0], None, "applied")], puts,
                         "newest undo first, each a change of this PC's, which can be undone in turn")
        run = job_runs.runs(self.library, journal_service.UNDO_BY, 1)[0]
        self.assertEqual(journal_service.UNDID % (0, 0) + journal_service.PUT_BACK_NOTE % (2, 1), run.note)

        status, said = self.cli("--by", "tern", "--since", self.since, "--apply")
        self.assertIn("Put back 0, refused 1 (2 put back before).", said, "nothing put back twice")
        self.assertEqual((files, tags, face), self.held())

        reply = self.warden.get("/library/api/history", base_url=REMOTE)
        listed = {change["id"]: change for change in reply.get_json()["changes"]}
        self.assertEqual(["Tern Holloway"] * 3, [listed[change]["undone_by"] for change in older],
                         "History says who undid each")

    def test_stopped_part_way_the_same_call_again_undoes_the_rest_and_nothing_twice(self):
        theirs, under = self.session()
        each = journal_service.undo
        seen = []

        def stopped_at_the_second(library, change_id, **kwargs):
            seen.append(change_id)
            if len(seen) == 3:
                raise KeyboardInterrupt
            return each(library, change_id, **kwargs)

        with mock.patch.object(journal_service, "undo", side_effect=stopped_at_the_second):
            with field_values.opened() as fields:
                with self.assertRaises(KeyboardInterrupt):
                    journal_service.undo_by(self.library, "tern", journal_service.moment(self.since), apply=True,
                                            fields=fields)
        run = job_runs.runs(self.library, journal_service.UNDO_BY, 1)[0]
        self.assertEqual(("failed", journal_service.UNDO_BY_STOPPED), (run.outcome, run.note))
        self.assertEqual(under, seen[0], "the newest, the one the admin's edit follows, is tried first and refused")
        self.assertEqual("undone", dict(self.rows("SELECT id, status FROM changes"))[seen[1]])

        undone = []
        with mock.patch.object(journal_service, "undo", side_effect=lambda library, change_id, **kwargs: (
                undone.append(change_id), each(library, change_id, **kwargs))[1]):
            with field_values.opened() as fields:
                again = journal_service.undo_by(self.library, "tern", journal_service.moment(self.since), apply=True,
                                                fields=fields)
        self.assertNotIn(seen[1], undone, "the change undone before the stop is not tried again")
        self.assertEqual((len(theirs) - 2, 1, 1), (again.changed, again.details["refused"],
                                                    again.details["undone_before"]))
        self.assertEqual([("change %d" % under, again.details["changes"][0]["why"])], again.skipped)

    def test_a_photo_changed_elsewhere_since_is_left_as_it_is_and_named_and_the_rest_undone(self):
        change = self.bulk(self.tern, "tags", [TRIP], ["lake.jpg", "pier_1.jpg"])
        with field_values.opened() as fields:
            fields.write(self.path("pier_1.jpg"), {"XMP:Subject": ["Harbour"]})
        elsewhere = self.held()[0]["pier_1.jpg"]
        status, said = self.cli("--by", "tern", "--since", self.since, "--apply")
        self.assertEqual(0, status, said)
        self.assertIn("Undid 1, refused 0 (0 undone before).", said)
        self.assertIn("%d  bulk tags  made" % change, said)
        self.assertIn("undone: " + journal_service.PART_LEFT % (1, "photo %d: " % self.photos["pier_1.jpg"]), said)
        files, _tags, _face = self.held()
        self.assertEqual(self.before[0]["lake.jpg"], files["lake.jpg"], "the other photo reads back as before")
        self.assertEqual(elsewhere, files["pier_1.jpg"], "the photo changed elsewhere is left as it is")

    def test_a_second_run_while_one_is_under_way_is_refused_and_writes_nothing(self):
        self.session()
        stripped = self.held()
        held = job_runs.claim(self.library, journal_service.UNDO_BY, self.library.name, time.time())
        self.assertTrue(held)
        status, said = self.cli("--by", "tern", "--since", self.since, "--apply")
        self.assertEqual(1, status, said)
        self.assertIn(journal_service.UNDO_BY_RUNNING, said)
        self.assertEqual(stripped, self.held())

    def test_anyone_but_the_admin_and_this_pc_is_refused(self):
        self.session()
        stripped = self.held()
        with actor.acting(actor.Actor("tern", admin=False)):
            refused = journal_service.undo_by(self.library, "tern", journal_service.moment(self.since))
        self.assertEqual(journal_service.ADMINS_TO_UNDO_BY, refused.refused)
        self.assertEqual(stripped, self.held())

    def test_a_change_of_the_librarys_roots_the_admin_made_is_undone_by_the_same_call(self):
        machine = roots_service.Machine(config.machine_roots, config.add_machine_root, config.machine_roots_path)
        with actor.acting(actor.Actor("warden", admin=True)):
            made = roots_service.set_root(self.library, "pictures", self.home.root, machine, apply=True)
        self.assertIsNone(made.refused, made.refused)
        rooted = self.newest()
        self.assertEqual([("warden",)], self.rows("SELECT actor FROM changes WHERE id = ?", (rooted,)))
        status, said = self.cli("--by", "warden", "--since", self.since)
        self.assertEqual(0, status, said)
        self.assertIn("Would undo 1, refuse 0 (0 undone before).", said)
        status, said = self.cli("--by", "warden", "--since", self.since, "--apply")
        self.assertEqual(0, status, said)
        self.assertIn("Undid 1, refused 0 (0 undone before).", said)
        self.assertEqual([("undone",)], self.rows("SELECT status FROM changes WHERE id = ?", (rooted,)))

    def test_a_person_with_no_change_since_then_is_told_so_and_a_time_that_is_none_is_refused(self):
        status, said = self.cli("--by", "tern", "--since", self.since)
        self.assertEqual((0, True), (status, "No change by tern since %s 00:00:00" % self.since in said), said)
        status, said = self.cli("--by", " Tern", "--since", self.since)
        self.assertEqual((0, True), (status, "No change by tern since %s 00:00:00" % self.since in said), said)
        status, said = self.cli("--by", "nobody-at-all", "--since", self.since)
        self.assertEqual((1, True), (status, journal_service.NO_SUCH_LOGIN % ("nobody-at-all", "library") in said),
                         said)
        status, said = self.cli("--by", "tern", "--since", "yesterday")
        self.assertEqual(2, status, said)
        status, said = self.cli("--by", "tern")
        self.assertEqual(2, status, said)

    def test_a_time_pasted_with_its_zone_is_read_on_this_pcs_clock(self):
        instant = datetime.datetime(2026, 12, 30, 14, 5, tzinfo=datetime.timezone.utc)
        local = instant.astimezone().strftime("%Y-%m-%d %H:%M:%S")
        self.assertEqual(local, journal_service.moment("2026-12-30T14:05Z"))
        self.assertEqual(local, journal_service.moment("2026-12-30T02:05-12:00"))
        self.assertEqual("2026-12-30 14:05:00", journal_service.moment("2026-12-30 14:05"), "a time without a zone is this PC's")


if __name__ == "__main__":
    unittest.main()
