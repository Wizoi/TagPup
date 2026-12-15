"""The admin shares a collection (Integration, I36; docs/plans/public-share-links.md, cut 2b, the admin's side): Make
link answers the address to give, the public door's and never this PC's, and a stranger opens that address; a
collection opened tells its admin of its live link and how many photos Update link would add (photos, not clips, the
hidden tag withholding as the link does); photos dropped into a shared folder wait until Update link, which keeps the
address and the id, and the stranger then sees them; two Update presses at once are one after the other, the second
changing nothing; a link revoked from the list, or whose collection was deleted, while its sheet is open elsewhere is
told ended and its items are left as they were; the list says which links have a passcode; a viewer and the capped admin
of the public door may not update. Each in a home of its own through Flask's test client; rows seeded as the indexer
stores them (tests/photo_rows.py); fictional names only.
"""
import os
import sys
import unittest
import urllib.parse
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_a_stranger_opens_a_public_link import PublicLinks  # noqa: E402
from test_the_remote_door import HOST, PASSWORD, REMOTE, SIGNED  # noqa: E402
from test_this_pc_acts_as_its_owner import LOCAL  # noqa: E402

from tagpup.services import accounts, link_tokens, photos, share_links  # noqa: E402
from tagpup.web import share_routes  # noqa: E402


class TheAdminSharesACollection(PublicLinks):
    def setUp(self):
        super().setUp()
        # A collection of the folder Shore (dune, pier, Rocks/gull, vault): live, as the owner's folders are.
        self.shore_kept = self.made(self.local, "Shore walks", base_url=LOCAL)
        status, body = self.post(self.local, "/add", {"id": self.shore_kept, "folder": self.shore}, base_url=LOCAL)
        self.assertEqual(200, status, body)

    def update(self, share_id, client=None, base_url=LOCAL, library="library"):
        reply = (client or self.local).post("/%s/api/shares/update" % library, base_url=base_url, headers=SIGNED,
                                            json={"id": share_id})
        return reply.status_code, reply.get_json()

    def second_admin(self):
        """A second admin of the home, signed in at the private door."""
        other = accounts.add_person(self.accounts, "osprey", "Osprey Lindqvist", is_admin=True).details["person_id"]
        accounts.accept_invite(self.accounts, accounts.invite(self.accounts, other).details["token"], PASSWORD, "test")
        return self.signed_in("osprey")[0]

    def address(self, share_id, client=None, base_url=LOCAL):
        reply = (client or self.local).get("/library/api/shares/address", base_url=base_url, query_string={"id": share_id})
        return reply.status_code, reply.get_json()

    def link_of(self, collection_id):
        return self.opened(self.local, collection_id, base_url=LOCAL)["link"]

    def listed(self):
        return {link["id"]: link for link in self.local.get("/api/shares", base_url=LOCAL).get_json()["shares"]}

    def copies(self, share_id):
        folder = os.path.join(self.home.data, "collections", "shared", str(share_id))
        return sum(len(files) for _folder, _subs, files in os.walk(folder))

    def test_the_address_the_sheet_gives_is_the_public_doors_and_a_stranger_opens_it(self):
        names = {"TAGPUP_REMOTE_HOSTS": "pc.example-tailnet.ts.net:8443," + HOST, "TAGPUP_PUBLIC_HOST": HOST}
        with mock.patch.dict(os.environ, names):
            _token, made = self.link(title="Beach days")
        address = urllib.parse.urlsplit(made["address"])
        self.assertEqual(("https", HOST, made["path"]), (address.scheme, address.netloc, address.path),
                         "the public door's name, not the private address nor this PC's")
        self.assertIsNone(made["note"])
        page = self.public.get(address.path, base_url="https://" + address.netloc)
        self.assertEqual(200, page.status_code)
        told = self.open(address.path + "/data").get_json()
        self.assertEqual(("Beach days", 3), (told["title"], told["count"]))
        self.assertEqual("/s/", made["path"][:3])

    def test_the_private_doors_name_is_never_given_to_strangers(self):
        # One tunnel name for the family's sign-in, listed first and with no port; or only the private name: neither
        # is the public door's, so with TAGPUP_PUBLIC_HOST unset the sheet gives the path alone, and says why.
        for names in ({"TAGPUP_REMOTE_HOSTS": "family.example.org," + HOST},
                      {"TAGPUP_REMOTE_HOSTS": "pc.example-tailnet.ts.net:8443"}):
            with self.subTest(names=names), mock.patch.dict(os.environ, names):
                os.environ.pop("TAGPUP_PUBLIC_HOST", None)
                _token, unnamed = self.link(collection=self.another_beach())
                self.assertEqual((None, share_routes.NO_PUBLIC_NAME), (unnamed["address"], unnamed["note"]))

    def test_the_sheet_opened_again_gives_the_address_its_admin_was_given(self):
        token, made = self.link(collection=self.shore_kept)
        self.assertNotIn(token, str(self.link_of(self.shore_kept)), "the collection's read carries no address")
        with mock.patch.dict(os.environ, {"TAGPUP_PUBLIC_HOST": HOST}):
            status, again = self.address(made["id"])
        self.assertEqual((200, made["path"], REMOTE + made["path"]), (status, again["path"], again["address"]))
        self.assertEqual(200, self.open(again["path"] + "/data").status_code, "the stranger opens it")
        self.add_photo("Shore/kite.jpg", {})
        self.assertEqual(200, self.update(made["id"])[0])
        self.assertEqual(made["path"], self.address(made["id"])[1]["path"], "Update link keeps the address")
        self.assertEqual(200, self.address(made["id"], client=self.warden, base_url=REMOTE)[0], "the admin signed in")
        for client in (self.wren, self.tern, self.signed_in("warden", app=self.app(public=True))[0]):
            self.assertEqual(403, self.address(made["id"], client=client, base_url=REMOTE)[0])
        self.assertEqual(404, self.address(made["id"], client=self.second_admin(), base_url=REMOTE)[0], "another admin's link")
        self.assertEqual(404, self.address("x")[0])
        key = os.path.join(self.home.data, "collections", "share-links.key")
        with open(key, "rb") as handle:
            kept = handle.read()
        self.assertNotIn(token.encode("ascii"), kept)
        os.remove(key)
        self.assertEqual((400, link_tokens.NO_ADDRESS), (lambda s, b: (s, b["error"]))(*self.address(made["id"])),
                         "the key gone: said, never a wrong address")
        with open(key, "wb") as handle:
            handle.write(kept)
        self.local.post("/api/shares/revoke", base_url=LOCAL, headers=SIGNED, json={"id": made["id"]})
        self.assertEqual((400, link_tokens.ENDED), (lambda s, b: (s, b["error"]))(*self.address(made["id"])))
        _token, remade = self.link(collection=self.shore_kept)
        self.assertNotEqual(made["path"], remade["path"], "Revoke and a new link: a new address")
        self.assertEqual(remade["path"], self.address(remade["id"])[1]["path"])

    def test_a_collection_opened_tells_its_admin_of_its_link_and_a_viewers_has_none(self):
        self.assertIsNone(self.link_of(self.beach))
        _token, made = self.link(title="Beach days", passcode="sandcastle", days=7)
        link = self.link_of(self.beach)
        self.assertEqual((made["id"], "Beach days", True, False, 3, 0),
                         (link["id"], link["title"], link["passcode"], link["show_name"], link["count"], link["new"]))
        self.assertEqual(made["expires_at"], link["expires_at"])
        self.assertTrue(self.listed()[made["id"]]["passcode"])
        own = self.made(self.wren, "Wren's")
        self.post(self.wren, "/add", {"id": own, "photos": [self.ids["Garden/rose.jpg"]]})
        self.assertIsNone(self.opened(self.wren, own)["link"])

    def test_photos_dropped_into_a_shared_folder_wait_for_update_link_and_keep_the_address(self):
        token, made = self.link(collection=self.shore_kept)
        self.assertEqual(4, made["count"])
        for n in range(1, 5):
            self.assertEqual(200, self.open("/s/%s/t/%d" % (token, n)).status_code)
        self.assertEqual(4, self.copies(made["id"]))
        before = self.opened(self.local, self.shore_kept, base_url=LOCAL)["ids"]
        kite = self.add_photo("Shore/Rocks/kite.jpg", {"EXIF:DateTimeOriginal": "2020:06:01 10:00:00"})   # between the two
        lamp = self.add_photo("Shore/lamp.jpg", {"XMP:Subject": ["Lantern"]})   # the hidden tag: never shared
        self.assertEqual(1, self.link_of(self.shore_kept)["new"], "the new photo, not the hidden one")
        self.assertEqual(4, self.open(made["path"] + "/data").get_json()["count"], "frozen until Update link")
        self.assertNotIn("version", self.open(made["path"] + "/data").get_json(), "never updated: none")
        status, updated = self.update(made["id"])
        self.assertEqual((200, {"added": 1, "removed": 0, "count": 5}), (status, {k: updated[k] for k in ("added", "removed", "count")}))
        self.assertEqual(0, self.link_of(self.shore_kept)["new"])
        told = self.open(made["path"] + "/data").get_json()
        self.assertEqual(5, told["count"], "the same address shows it")
        self.assertRegex(told["version"], r"^[0-9a-f]{12}$", "a word, not when it was updated")
        shared = [i for i in self.opened(self.local, self.shore_kept, base_url=LOCAL)["ids"] if i != lamp]
        unchanged = sum(1 for n in range(4) if before[n] == shared[n])
        self.assertLess(unchanged, 4, "the new photo falls among the others, so items move")
        self.assertEqual(unchanged, self.copies(made["id"]), "a kept picture whose item changed is dropped, the others kept")
        self.assertEqual(200, self.open("/s/%s/i/%d" % (token, shared.index(kite) + 1)).status_code)
        real_now = share_links._now
        with mock.patch.object(share_links, "_now", lambda: real_now() + share_links.datetime.timedelta(seconds=5)):
            status, again = self.update(made["id"])
        self.assertEqual((200, 0, 0, 5), (status, again["added"], again["removed"], again["count"]), "nothing left to add")
        self.assertNotEqual(told["version"], self.open(made["path"] + "/data").get_json()["version"], "each Update a new one")
        self.post(self.local, "/remove", {"id": self.shore_kept, "item": self.opened(self.local, self.shore_kept, base_url=LOCAL)["folders"][0]["item"]}, base_url=LOCAL)
        self.post(self.local, "/add", {"id": self.shore_kept, "photos": [kite]}, base_url=LOCAL)
        status, shrunk = self.update(made["id"])
        self.assertEqual((200, 0, 4, 1), (status, shrunk["added"], shrunk["removed"], shrunk["count"]))
        self.assertEqual(404, self.open("/s/%s/i/2" % token).status_code, "no item past its new end")

    def test_a_photo_the_index_gave_no_document_id_is_left_out_and_a_collection_of_only_those_refused(self):
        # A row of no DocumentID, as the indexer stores a photo whose file holds none and whose bake has not run.
        bare = super(PublicLinks, self).add_photo("Shore/driftwood.jpg", {})
        status, body = self.post(self.local, "/add", {"id": self.beach, "photos": [bare]}, base_url=LOCAL)
        self.assertEqual(200, status, body)
        status, made = self.make()
        self.assertEqual((200, 3), (status, made.get("count")), made)
        status, updated = self.update(made["id"])
        self.assertEqual((200, 0, 0, 3), (status, updated.get("added"), updated.get("removed"), updated.get("count")))
        only = self.made(self.local, "Driftwood", base_url=LOCAL)
        status, body = self.post(self.local, "/add", {"id": only, "photos": [bare]}, base_url=LOCAL)
        self.assertEqual(200, status, body)
        status, said = self.make(collection=only)
        self.assertEqual((400, share_links.NO_IDENTITY), (status, said.get("error")))

    def test_a_photo_of_no_document_id_dropped_into_a_shared_folder_is_never_told_new(self):
        status, made = self.make(collection=self.shore_kept)
        self.assertEqual(200, status, made)
        super(PublicLinks, self).add_photo("Shore/driftwood.jpg", {})   # as the indexer stores one with no DocumentID
        self.assertEqual(0, self.link_of(self.shore_kept)["new"], "Update link would add nothing")
        status, updated = self.update(made["id"])
        self.assertEqual((200, 0), (status, updated.get("added")))
        self.assertEqual(0, self.link_of(self.shore_kept)["new"])

    def test_two_update_presses_at_once_are_one_after_the_other(self):
        _token, made = self.link(collection=self.shore_kept)
        self.add_photo("Shore/kite.jpg", {})
        real, answers = photos.shared_photos, []

        def while_the_first_reads(library, photo_ids):
            found = real(library, photo_ids)
            if not answers:
                answers.append(None)
                answers.append(share_links.update(self.library, made["id"], "warden"))   # the second press, answered first
            return found
        with mock.patch.object(photos, "shared_photos", while_the_first_reads):
            first = share_links.update(self.library, made["id"], "warden")
        self.assertEqual({"added": 1, "removed": 0, "count": 5}, answers[1])
        self.assertEqual({"added": 0, "removed": 0, "count": 5}, first, "the second write changed nothing")

    def test_revoked_from_the_list_or_its_collection_deleted_while_its_sheet_is_open(self):
        token, made = self.link(collection=self.shore_kept)
        self.add_photo("Shore/kite.jpg", {})
        real = photos.shared_photos

        def revoked_meanwhile(library, photo_ids):
            share_links.revoke(self.home.data, made["id"])   # the list, in another tab
            return real(library, photo_ids)
        with mock.patch.object(photos, "shared_photos", revoked_meanwhile):
            status, said = self.update(made["id"])
        self.assertEqual((400, link_tokens.ENDED), (status, said["error"]))
        self.assertEqual(4, self.listed()[made["id"]]["count"], "its items as they were")
        self.assertFalse(self.listed()[made["id"]]["live"])
        self.assertEqual(410, self.open("/s/%s/data" % token).status_code, "the stranger sees it ended")
        self.assertIsNone(self.link_of(self.shore_kept), "the sheet opened again offers a new link")
        _token, other = self.link(collection=self.beach)
        self.post(self.local, "/delete", {"id": self.beach}, base_url=LOCAL)
        self.assertEqual(404, self.make()[0], "Make link on a collection deleted meanwhile")
        self.assertEqual((400, link_tokens.ENDED), (lambda s, b: (s, b["error"]))(*self.update(other["id"])),
                         "Update link on it: ended with it")

    def test_only_the_admin_updates_and_a_link_of_another_library_is_none(self):
        _token, made = self.link()
        for client in (self.wren, self.tern, self.signed_in("warden", app=self.app(public=True))[0]):
            self.assertEqual(403, self.update(made["id"], client=client, base_url=REMOTE)[0])
        self.assertEqual(200, self.update(made["id"], client=self.warden, base_url=REMOTE)[0], "the admin signed in")
        status, said = self.update(made["id"], client=self.second_admin(), base_url=REMOTE)
        self.assertEqual((404, link_tokens.NO_SUCH), (status, said["error"]), "another admin's link is not theirs to update")
        self.assertEqual(404, self.update(made["id"] + 100)[0])
        self.assertEqual(404, self.update("1")[0])
        # The admin of two libraries posts the link's id under the other one: none there, and the link as it was.
        self.add_photo("Shore/kite.jpg", {})
        status, said = self.update(made["id"], library="meadow")
        self.assertEqual((404, link_tokens.NO_SUCH), (status, said["error"]))
        self.assertEqual(3, self.listed()[made["id"]]["count"], "its items untouched")

    def test_a_collection_opened_tells_of_its_link_only_to_this_pc_and_an_admin_not_capped(self):
        _token, made = self.link()
        self.assertEqual(made["id"], self.opened(self.warden, self.beach)["link"]["id"], "the admin signed in")
        public_admin = self.signed_in("warden", app=self.app(public=True))[0]
        status, opened = self.get(public_admin, "/photos", base_url=REMOTE, id=str(self.beach))
        self.assertEqual((200, None), (status, opened["link"]), "the admin capped at the public door is told nothing of it")


if __name__ == "__main__":
    unittest.main()
