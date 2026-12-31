"""A day of changes far above normal is told (Data, D31; docs/plans/door-hardening.md, DC3).

A contributor edits more than 500 photos in a day through the routes their pages post to: the owner's phone is told
once, in the one sentence of that kind, and nothing is refused. Photos are counted, not changes: the same photos edited
again add nothing. The admin's bulk edit of as many, and this PC's, tell nothing. A new day counts afresh. The names are
fictional.
"""
import datetime
import os
import shutil
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import photo_rows  # noqa: E402
from test_the_remote_door import REMOTE, SIGNED, RemoteDoor  # noqa: E402

from tagpup.files import field_values  # noqa: E402
from tagpup.services import accounts, alerts, tagging  # noqa: E402
from tagpup.services import journal as journal_service  # noqa: E402
from tagpup.store import db  # noqa: E402

PHOTOS = 600
SOME = 400


class ADayOfManyChanges(RemoteDoor):
    def setUp(self):
        super().setUp()
        journal_service.forget_days_changes()
        self.addCleanup(journal_service.forget_days_changes)
        self.person("tern", {"library.db": accounts.CONTRIBUTOR})
        self.tern, _ = self.signed_in("tern")
        self.warden, _ = self.signed_in("warden")
        self.paths = [os.path.join(self.home.root, "pier_%03d.jpg" % n) for n in range(PHOTOS)]
        conn = db.connect(self.library.path)
        try:
            self.ids = []
            for path in self.paths:
                shutil.copyfile(self.photo, path)
                self.ids.append(photo_rows.add_read(conn, path, {}))
            conn.commit()
        finally:
            conn.close()

    def bulk(self, client, tag, count=PHOTOS):
        reply = client.post("/library/api/library/bulk-edit", base_url=REMOTE, headers=SIGNED,
                            json={"op": "tags", "selection": {"ids": self.ids[:count]}, "params": {"add": [tag]}})
        self.assertEqual(200, reply.status_code, reply.get_data(as_text=True))

    def changes_of(self, login):
        conn = db.connect(db.readonly_uri(self.library.path), uri=True)
        try:
            return conn.execute("SELECT COUNT(*) FROM changes WHERE actor IS ?", (login,)).fetchone()[0]
        finally:
            conn.close()

    def test_a_contributors_day_past_500_photos_is_told_once_and_the_admins_is_not(self):
        with mock.patch.object(alerts, "tell", return_value=True) as told:
            self.bulk(self.warden, "Trips/Coast")
            tagging.change_tags(self.library, self.paths, ["Trips/Hills"], [], field_values.opened())
            told.assert_not_called()

            self.bulk(self.tern, "Trips/Dunes", SOME)
            self.bulk(self.tern, "Trips/Marsh", SOME)       # 800 writes of 400 photos: not yet
            told.assert_not_called()

            self.bulk(self.tern, "Trips/Fen")
            told.assert_called_once_with(alerts.MANY_CHANGES)

            self.bulk(self.tern, "Trips/Moor")
            told.assert_called_once()
            self.assertEqual(4, self.changes_of("tern"), "nothing is refused")

            tomorrow = datetime.date.today() + datetime.timedelta(days=1)
            with mock.patch.object(journal_service, "_today", return_value=tomorrow):
                self.bulk(self.tern, "Trips/Heath")
            self.assertEqual(2, told.call_count)


if __name__ == "__main__":
    unittest.main()
