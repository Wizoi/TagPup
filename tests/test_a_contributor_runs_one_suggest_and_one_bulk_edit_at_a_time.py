"""Scenario V84 (Views/AI, Integration): a contributor's session starts Suggest on every folder the library holds, one
after another, and nine bulk edits; the owner's Suggest and bulk edit still start (tagpup.jobs.suggestions, _why_not;
tagpup.services.batches.claim).

A person who is not the admin -- the admin's phone at the public address among them -- runs one Suggest at a time and
none while three are under way in the server; the admin and this PC start theirs beside them. They hold one photo batch
at a time, running or waiting, so the owner's own bulk edit waits behind one of theirs, never behind nine. A refusal is
409 with a sentence that names no folder, library or person. Each test in a home of its own, through Flask's test client;
the runs are left in flight (their threads wait to be run), and the names are fictional.
"""
import contextlib
import os
import sys
import threading
import types
import unittest
from unittest import mock

from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_the_remote_door import REMOTE, SIGNED, RemoteDoor  # noqa: E402
from waiting import wait_until  # noqa: E402
import photo_rows  # noqa: E402

from tagpup.core import actor  # noqa: E402
from tagpup.jobs import suggestions as suggestion_jobs  # noqa: E402
from tagpup.services import accounts, batches  # noqa: E402
from tagpup.store import db  # noqa: E402
from tagpup.web import security  # noqa: E402

LOCAL = "http://localhost"


class InFlight:
    """A run's thread that is never run: the run stays under way, as one waiting for the card does."""

    def __init__(self, target=None, args=(), name=None, daemon=None):
        pass

    def start(self):
        pass


class AContributorAndTheOwner(RemoteDoor):
    FOLDERS = 5

    def setUp(self):
        super().setUp()
        batches.reopen()        # a test that drained a server in this process leaves batches stopped
        for login in ("tern", "plover", "dunlin"):
            self.person(login, {"library.db": accounts.CONTRIBUTOR})
        self.tern, _ = self.signed_in("tern")
        self.local = self.app(security.LOCAL_DOOR).test_client()
        self.folders = []
        conn = db.connect(self.library.path)
        try:
            for n in range(self.FOLDERS):
                folder = os.path.join(self.home.root, "Regatta %d" % n)
                os.makedirs(folder)
                photo = os.path.join(folder, "start.jpg")
                Image.new("RGB", (60, 30)).save(photo)
                photo_rows.add_read(conn, photo, {})
                self.folders.append(folder)
            conn.commit()
        finally:
            conn.close()
        threads = mock.patch.object(suggestion_jobs, "threading",
                                    types.SimpleNamespace(Lock=threading.Lock, Thread=InFlight))
        threads.start()
        self.addCleanup(threads.stop)
        self.addCleanup(suggestion_jobs.forget, self.library)

    def suggest(self, client, folder, base_url=REMOTE):
        return client.post("/library/api/folder/suggest-start", base_url=base_url, headers=SIGNED,
                           json={"folder_path": folder})

    def bulk_tag(self, client, tag, base_url=REMOTE):
        return client.post("/library/api/library/bulk-edit", base_url=base_url, headers=SIGNED,
                           json={"op": "tags", "selection": {"ids": [self.photo_id]}, "params": {"add": [tag]}})

    def refused(self, reply):
        self.assertEqual(409, reply.status_code, reply.get_data(as_text=True))
        return reply.get_json()["error"]

    def test_a_contributor_s_second_suggest_says_one_is_under_way_and_the_owner_s_still_start(self):
        replies = [self.suggest(self.tern, folder) for folder in self.folders]
        self.assertEqual([200] + [409] * (self.FOLDERS - 1), [each.status_code for each in replies])
        self.assertEqual({suggestion_jobs.ONE_OF_YOURS}, {each.get_json()["error"] for each in replies[1:]})
        again = self.suggest(self.tern, self.folders[0])
        self.assertEqual((200, "preparing"), (again.status_code, again.get_json()["status"]), "their own run's status")
        admin, _ = self.signed_in("warden")
        for folder in self.folders[1:]:
            self.assertEqual(200, self.suggest(admin, folder).status_code, "the admin is held to no count")
        self.assertEqual(self.FOLDERS, suggestion_jobs.running_in(self.library.key))

    def test_three_contributors_under_way_leave_the_owner_s_slot_and_the_capped_admin_counts_as_one(self):
        capped = self.capped_admin()
        plover, _ = self.signed_in("plover")
        for client, folder in ((self.tern, self.folders[0]), (capped, self.folders[1]), (plover, self.folders[2])):
            reply = self.suggest(client, folder)
            self.assertEqual(200, reply.status_code, reply.get_data(as_text=True))
        self.assertEqual(self.refused(self.suggest(capped, self.folders[3])), suggestion_jobs.ONE_OF_YOURS)
        dunlin, _ = self.signed_in("dunlin")
        self.assertEqual(self.refused(self.suggest(dunlin, self.folders[3])), suggestion_jobs.BUSY)
        self.assertEqual(200, self.suggest(self.local, self.folders[3], base_url=LOCAL).status_code, "this PC's own")
        for sentence in (suggestion_jobs.ONE_OF_YOURS, suggestion_jobs.BUSY):
            self.assertNotIn("Regatta", sentence)
            self.assertNotIn("library", sentence.lower())

    def test_nine_bulk_edits_from_a_contributor_leave_the_owner_s_edit_next_in_line(self):
        # The contributor's first edit is being written: its turn held, as a request's claim holds it.
        turn = contextlib.ExitStack()
        with actor.acting(actor.Actor("tern", False)):
            turn.enter_context(batches.claim(self.library, "bulk tags", 1))
        self.addCleanup(turn.close)
        theirs = []

        def eight_more():
            for n in range(8):
                theirs.append(self.bulk_tag(self.tern, "Trips/Coast %d" % n))
        sender = threading.Thread(target=eight_more)
        sender.start()
        self.addCleanup(sender.join, 60)
        wait_until(lambda: len(theirs) == 8, what="the contributor's eight more are answered at once")
        self.assertEqual([409] * 8, [each.status_code for each in theirs])
        self.assertEqual({batches.ONE_OF_YOURS}, {each.get_json()["error"] for each in theirs})

        owners = []
        owner = threading.Thread(target=lambda: owners.append(self.bulk_tag(self.local, "Trips/Lakes", base_url=LOCAL)))
        owner.start()
        self.addCleanup(owner.join, 60)
        wait_until(lambda: batches.running_here() == 2, what="the owner's edit waits behind the one")
        self.assertEqual([("running", 0), ("queued", 1)],
                         [(each["state"], each["position"]) for each in batches.listing(self.library)])
        turn.close()
        owner.join(60)
        self.assertEqual(200, owners[0].status_code, owners[0].get_data(as_text=True))
        self.assertEqual(1, owners[0].get_json()["changed"])


if __name__ == "__main__":
    unittest.main()
