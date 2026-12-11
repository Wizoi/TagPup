"""Work a person asks for at the remote door that runs later names them (docs/plans/logins-roles-and-public-access.md,
"Who made a change"; tagpup.core.actor).

The admin presses Index at the remote door: the folder waits on the library's index queue and runs on its own thread,
with no request, yet the run's row names them and the indexer it starts is told whom it works for. A folder asked again
while it is indexed is indexed once more as whoever asked it first. A contributor's tag removal whose files a settle's
thread finishes (a restart, a stop half way) has its faces followed on the contributor's behalf, so the unnaming it makes
is theirs in History. This PC's own work names nobody. Each test in a home of its own; the names are fictional.
"""
import os
import sys
import threading
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import photo_rows  # noqa: E402
from PIL import Image  # noqa: E402
from test_the_remote_door import REMOTE, SIGNED, RemoteDoor  # noqa: E402

from tagpup import config  # noqa: E402
from tagpup.core import actor  # noqa: E402
from tagpup.core.result import Result  # noqa: E402
from tagpup.services import face_people, file_changes  # noqa: E402
from tagpup.services import accounts  # noqa: E402
from tagpup.services import indexing as indexing_service  # noqa: E402
from tagpup.services import roots as roots_service  # noqa: E402
from tagpup.store import db  # noqa: E402


class NotInATest(RuntimeError):
    """The indexer is not started in a test: its start is where what it is told is read."""


class QueuedWorkNamesWhoAsked(RemoteDoor):
    def setUp(self):
        super().setUp()
        pictures = os.path.join(self.home.root, "pictures")
        self.harbour = os.path.join(pictures, "harbour")
        os.makedirs(self.harbour)
        boat = os.path.join(self.harbour, "boat.jpg")
        Image.new("RGB", (40, 30)).save(boat)
        conn = db.connect(self.library.path)
        try:
            photo_rows.add_read(conn, boat, {})
            conn.commit()
        finally:
            conn.close()
        machine = roots_service.Machine(config.machine_roots, config.add_machine_root, config.machine_roots_path)
        made = roots_service.set_root(self.library, "pictures", pictures, machine, apply=True)
        self.assertIsNone(made.refused, made.refused)
        self.person("tern", {"library.db": accounts.CONTRIBUTOR})
        self.told = []

        def start(command, **kwargs):
            self.told.append(kwargs["env"].get(actor.ENV))
            raise NotInATest(command[1])
        started = mock.patch.object(indexing_service.processes, "start", side_effect=start)
        started.start()
        self.addCleanup(started.stop)

    def rows(self, sql, params=()):
        conn = db.connect(db.readonly_uri(self.library.path), uri=True)
        try:
            return conn.execute(sql, params).fetchall()
        finally:
            conn.close()

    def index_runs(self):
        return self.rows("SELECT actor FROM job_runs WHERE job = 'index' ORDER BY id")

    def test_an_index_the_admin_starts_at_the_remote_door_names_them_on_the_queues_thread(self):
        warden, _ = self.signed_in("warden")
        reply = warden.post("/library/api/folder/index-start", base_url=REMOTE, headers=SIGNED,
                            json={"folder_path": self.harbour})
        self.assertEqual(200, reply.status_code, reply.get_data(as_text=True))
        self.runtime.index_queues.of(self.library).wait()
        self.assertEqual([("warden",)], self.index_runs(), "the run's row names who pressed Index")
        self.assertEqual(["warden"], self.told, "the indexer is told whom it indexes for")
        self.assertIsNone(actor.current(), "no request leaves its person behind on the thread")

    def test_this_pcs_index_names_nobody(self):
        queue = self.runtime.index_queues.of(self.library)
        self.assertTrue(queue.start([self.harbour], lambda folder, report: indexing_service.index_folder(
            self.library, folder, os.getcwd(), report)).ok)
        queue.wait()
        self.assertEqual([(None,)], self.index_runs())
        self.assertEqual([None], self.told)

    def test_a_folder_asked_again_while_it_is_indexed_is_indexed_again_as_its_first_asker(self):
        queue = self.runtime.index_queues.of(self.library)
        running, release = threading.Event(), threading.Event()
        seen = []

        def index(folder, report):
            seen.append(actor.login())
            if len(seen) == 1:
                running.set()
                release.wait(10)
            return Result(attempted=1)
        with actor.acting(actor.Actor("warden", True)):
            queue.start([self.harbour], index)
        self.assertTrue(running.wait(10))
        for who in ("tern", "warden"):   # asked again while it runs: by the contributor first, then the admin
            with actor.acting(actor.Actor(who, who == "warden")):
                queue.start([self.harbour], index)
        release.set()
        queue.wait()
        self.assertEqual(["warden", "tern"], seen)
        self.assertEqual([("warden",), ("tern",)], self.index_runs())

    def test_a_contributors_removal_finished_by_a_settles_thread_unnames_on_their_behalf(self):
        tern, _ = self.signed_in("tern")
        reply = tern.post("/library/api/photos/write", base_url=REMOTE, headers=SIGNED,
                          json={"op": "tags", "group": "t", "changes": {self.photo: {"id": self.photo_id, "add": ["Kite"]}}})
        self.assertEqual(200, reply.status_code, reply.get_data(as_text=True))
        theirs = self.rows("SELECT MAX(id) FROM changes WHERE actor = 'tern'")[0][0]
        self.assertIsNotNone(theirs)
        followed = []

        def follow(library, change_id, undone=False, undo=None):
            followed.append((change_id, actor.login()))
            return Result()
        with mock.patch.object(face_people, "follow_change", side_effect=follow):
            # A settle's thread: no request, so this PC's, as tagpup.services.file_changes.settle_once runs it.
            thread = threading.Thread(target=file_changes._faces_follow, args=(self.library, theirs))
            thread.start()
            thread.join(10)
            # Finished in the admin's request: still the contributor's removal, and the admin's powers kept.
            with actor.acting(actor.Actor("warden", True)):
                file_changes._faces_follow(self.library, theirs)
                self.assertEqual("warden", actor.login())
        self.assertEqual([(theirs, "tern"), (theirs, "tern")], followed)


if __name__ == "__main__":
    unittest.main()
