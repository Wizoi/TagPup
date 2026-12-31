"""A public link someone other than the admin makes is capped, and the owner's phone is told of every link made public
(Integration, I105; docs/plans/door-hardening.md, DV5).

Wren, a viewer the admin allows to share, puts a whole folder of 150 photos in a collection from her session at the
private address and makes a link of it: with no end it is refused, and with 30 days but no passcode; with 30 days and a
passcode it is made, and the owner's phone is told that a link to 150 photos was made public, once, after the write.
Her collection grown past 500 photos, Update link is refused and the link holds what it held; a new collection of more
than 500 is refused however it is asked. The admin's link of the same folder has no end, no passcode and no cap, and is
told too; an album the admin publishes unlisted is told with the photos it shows.

Each in a home of its own through Flask's test client; rows seeded as the indexer stores them (tests/photo_rows.py);
fictional names only.
"""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import photo_rows  # noqa: E402
import test_a_stranger_opens_a_public_link as links  # noqa: E402 -- its fixture, none of its tests run here
from test_the_remote_door import REMOTE, SIGNED  # noqa: E402
from test_this_pc_acts_as_its_owner import LOCAL  # noqa: E402

from tagpup.config import data_dir  # noqa: E402
from tagpup.services import alerts, link_tokens, share_links  # noqa: E402
from tagpup.store import db  # noqa: E402

PASSCODE = "lantern-hall"


class ALinkSomeoneElseMakes(links.PublicLinks):
    allow = links.WhoMakesALink.allow

    def setUp(self):
        super().setUp()
        self.told = []
        self.enterContext(mock.patch.object(alerts, "tell", side_effect=self.phone_told))
        self.assertEqual(200, self.allow("wren", True)[0])
        self.hall = self.seeded("Hall", 0, 150)

    def phone_told(self, kind, n=None):
        """What the owner's phone is told, with how many live links another read sees then: told after the write."""
        live = sum(share["live"] for share in share_links.listed(data_dir())["shares"])
        self.told.append((kind, n, live))
        return True

    def seeded(self, folder, start, many):
        """`many` photos of `folder` as the indexer records them, each with its DocumentID; the folder's path."""
        conn = db.connect(self.library.path)
        try:
            for n in range(start, start + many):
                photo_rows.add_read(conn, os.path.join(self.home.root, folder, "lantern-%03d.jpg" % n),
                                    {"XMP-xmpMM:DocumentID": "xmp.did:%s-%d" % (folder, n)})
            conn.commit()
        finally:
            conn.close()
        return os.path.join(self.home.root, folder)

    def holding(self, client, name, folder, base_url=REMOTE):
        collection = self.made(client, name, base_url=base_url)
        status, body = self.post(client, "/add", {"id": collection, "folder": folder}, base_url=base_url)
        self.assertEqual((200, 1), (status, body.get("added")), body)
        return collection

    def refused(self, reply, sentence):
        self.assertEqual((400, sentence), (reply[0], reply[1].get("error")), reply)

    def listed(self, share_id):
        return next(share for share in share_links.listed(data_dir())["shares"] if share["id"] == share_id)

    def test_a_sharers_folder_link_ends_within_thirty_days_and_a_big_one_needs_a_passcode(self):
        hall = self.holding(self.wren, "Hall", self.hall)
        self.refused(self.make(self.wren, collection=hall, base_url=REMOTE, days=None), link_tokens.ENDS_WITHIN)
        self.refused(self.make(self.wren, collection=hall, base_url=REMOTE, days=30), link_tokens.NEEDS_A_PASSCODE)
        self.assertEqual([], share_links.listed(data_dir())["shares"], "nothing made")
        self.assertEqual([], self.told, "nor told")

        status, made = self.make(self.wren, collection=hall, base_url=REMOTE, days=30, passcode=PASSCODE)
        self.assertEqual((200, 150, True), (status, made.get("count"), made.get("passcode")), made)
        self.assertEqual([(alerts.LINK_MADE_PUBLIC, 150, 1)], self.told, "the phone told once, after the write")

        self.seeded("Hall", 150, 360)
        reply = self.wren.post("/library/api/shares/update", base_url=REMOTE, headers=SIGNED, json={"id": made["id"]})
        self.refused((reply.status_code, reply.get_json()), link_tokens.AT_MOST)
        self.assertEqual((True, 150), (self.listed(made["id"])["live"], self.listed(made["id"])["count"]),
                         "the link holds what it held")
        again = self.holding(self.wren, "Hall again", self.hall)
        self.refused(self.make(self.wren, collection=again, base_url=REMOTE, days=7, passcode=PASSCODE),
                     link_tokens.AT_MOST)
        self.assertEqual(1, len(self.told), "a refusal tells nothing")

    def test_a_link_grown_by_update_is_told_and_one_grown_past_the_open_size_says_the_way_out(self):
        few = self.holding(self.wren, "Few", self.seeded("Few", 0, 1))
        status, made = self.make(self.wren, collection=few, base_url=REMOTE, days=30)
        self.assertEqual((200, 1), (status, made.get("count")), made)
        status, offered = self.get(self.wren, "/photos", id=few)
        self.assertEqual({"days": 30, "most": 500, "open": 100}, offered["link_limits"], "what her sheet may offer")
        status, mine = self.get(self.warden, "/photos", id=self.made(self.warden, "Mine"))
        self.assertIsNone(mine["link_limits"], "the admin has none")

        def update():
            reply = self.wren.post("/library/api/shares/update", base_url=REMOTE, headers=SIGNED, json={"id": made["id"]})
            return reply.status_code, reply.get_json()

        self.assertEqual(200, update()[0])
        self.assertEqual(1, len(self.told), "nothing gained, nothing told")
        self.seeded("Few", 1, 98)
        self.assertEqual(200, update()[0])
        self.assertEqual([(alerts.LINK_MADE_PUBLIC, 1, 1), (alerts.LINK_MADE_PUBLIC, 99, 1)], self.told)
        self.seeded("Few", 99, 12)
        self.refused(update(), link_tokens.NEEDS_A_NEW_LINK)
        self.assertEqual(99, self.listed(made["id"])["count"], "the link holds what it held")
        self.assertEqual(2, len(self.told), "a refusal tells nothing")

    def test_the_admins_link_has_no_cap_and_is_told_and_so_is_an_album_made_public(self):
        self.seeded("Hall", 150, 360)
        hall = self.holding(self.warden, "Hall", self.hall)
        status, made = self.make(self.warden, collection=hall, base_url=REMOTE, days=None)
        self.assertEqual((200, 510, None, False), (status, made.get("count"), made.get("expires_at"), made.get("passcode")),
                         made)
        self.assertEqual([(alerts.LINK_MADE_PUBLIC, 510, 1)], self.told)

        reply = self.local.post("/library/api/albums/publish", base_url=LOCAL, headers=SIGNED,
                                json={"id": self.beach, "visibility": "unlisted"})
        self.assertEqual(200, reply.status_code, reply.get_data(as_text=True))
        album = next(share for share in share_links.listed(data_dir())["shares"] if share["album"])
        self.assertEqual([(alerts.LINK_MADE_PUBLIC, 510, 1), (alerts.LINK_MADE_PUBLIC, album["count"], 2)], self.told)
        self.assertEqual(3, album["count"], "the album's photos as its link shows them")
        reply = self.local.post("/library/api/albums/edit", base_url=LOCAL, headers=SIGNED,
                                json={"id": self.beach, "title": "Beach in June"})
        self.assertEqual(200, reply.status_code, reply.get_data(as_text=True))
        self.assertEqual(2, len(self.told), "an album edited keeps its link: nothing new made public")


if __name__ == "__main__":
    unittest.main()
