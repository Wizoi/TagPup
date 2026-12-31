"""This PC acts as its owner (Apps, I32; docs/plans/collections.md, "This PC signed in as the owner").

The owner tags a photo at this PC: History and the photo's last change name the home's admin, and so does the event of
recording turned off there, while /api/me still says this PC and what this PC looks at is never recorded. The family
at the remote door are as they were, a stranger there is no one whatever headers or Host they send, and the public door
the same. A disabled admin is not whom this PC acts as; with no accounts file, or one that cannot be read, this PC's
page works as before accounts, unnamed, never a 503; a request at the local door from another address is never
the admin, and the server listens on this PC only, whatever is asked of it. Each test in a home of its own, through Flask's test client; the names
are fictional.
"""
import os
import sys
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_the_remote_door import PASSWORD, REMOTE, SIGNED, RemoteDoor  # noqa: E402

from PIL import Image  # noqa: E402

import own_home  # noqa: E402
import page_writes  # noqa: E402
import photo_rows  # noqa: E402
import tagpup_web  # noqa: E402
from tagpup import config  # noqa: E402
from tagpup.core import actor  # noqa: E402
from tagpup.services import accounts  # noqa: E402
from tagpup.services import journal as journal_service  # noqa: E402
from tagpup.services import roots as roots_service  # noqa: E402
from tagpup.services import usage  # noqa: E402
from tagpup.store import accounts as accounts_store  # noqa: E402
from tagpup.store import db  # noqa: E402
from tagpup.web import app as web  # noqa: E402
from tagpup.web import security  # noqa: E402

LOCAL = "http://localhost"


class ThisPCActsAsItsOwner(RemoteDoor):
    def setUp(self):
        super().setUp()
        self.person("tern", {"library.db": accounts.CONTRIBUTOR})
        self.tern, _ = self.signed_in("tern")
        self.warden, _ = self.signed_in("warden")
        self.local = self.app(security.LOCAL_DOOR).test_client()

    def tag(self, client, tag, base_url=LOCAL, headers=SIGNED, **kwargs):
        """`client` tags the photo; the reply."""
        return client.post("/library/api/photos/write", base_url=base_url, headers=headers,
                           json={"op": "tags", "group": tag, "changes": {self.photo: {"id": self.photo_id, "add": [tag]}}},
                           **kwargs)

    def tagged(self, client, tag, base_url=LOCAL, **kwargs):
        reply = self.tag(client, tag, base_url, **kwargs)
        self.assertEqual(200, reply.status_code, reply.get_data(as_text=True))
        return self.newest()

    def newest(self):
        return self.actor_of(None)

    def actor_of(self, change_id):
        """The newest change's id (`change_id` None), or the login change `change_id` records."""
        conn = db.connect(db.readonly_uri(self.library.path), uri=True)
        try:
            if change_id is None:
                return conn.execute("SELECT MAX(id) FROM changes").fetchone()[0]
            return conn.execute("SELECT actor FROM changes WHERE id = ?", (change_id,)).fetchone()[0]
        finally:
            conn.close()

    def listed(self, client, base_url=LOCAL):
        reply = client.get("/library/api/history", base_url=base_url)
        self.assertEqual(200, reply.status_code, reply.get_data(as_text=True))
        return {change["id"]: change for change in reply.get_json()["changes"]}

    def last(self, client, base_url=LOCAL):
        reply = client.get("/library/api/history/last-change?photo=%d" % self.photo_id, base_url=base_url)
        self.assertEqual(200, reply.status_code, reply.get_data(as_text=True))
        return reply.get_json()["last"]

    def me(self, client=None):
        reply = (client or self.local).get("/library/api/me", base_url=LOCAL)
        self.assertEqual(200, reply.status_code, reply.get_data(as_text=True))
        return reply.get_json()

    def gone(self):
        for suffix in ("", "-wal", "-shm"):
            if os.path.exists(self.accounts + suffix):
                os.remove(self.accounts + suffix)


class AtTheThreeDoors(ThisPCActsAsItsOwner):
    def test_a_change_at_this_pc_is_the_admins_and_the_family_and_strangers_are_as_they_were(self):
        this_pcs = self.tagged(self.local, "Meadow")
        self.assertEqual("warden", self.actor_of(this_pcs), "the login, as a signed-in change records it")
        self.assertEqual("Ada Warden", self.listed(self.local)[this_pcs]["actor"])
        self.assertEqual("Ada Warden", self.listed(self.warden, REMOTE)[this_pcs]["actor"], "the admin away sees it as theirs")
        self.assertEqual("Ada Warden", self.last(self.local)["by"])
        said = self.me()
        self.assertEqual((True, None, "This PC"), (said["this_pc"], said["login"], said["display_name"]),
                         "this PC still: no Account, no Sign out")

        terns = self.tagged(self.tern, "Kite", REMOTE)
        self.assertEqual("tern", self.actor_of(terns))
        self.assertEqual([terns], list(self.listed(self.tern, REMOTE)), "a contributor lists their own alone")
        self.assertEqual("Tern Holloway", self.last(self.tern, REMOTE)["by"], "their own last change")
        self.tagged(self.local, "Heather")
        self.assertEqual("Tern Holloway", self.last(self.tern, REMOTE)["by"], "this PC's later change is not told to them")

        forged = {"X-TagPup": "1", "X-Forwarded-For": "127.0.0.1", "Tailscale-User-Login": "warden"}
        for public in (False, True):
            stranger = self.app(public=public).test_client()
            with self.subTest(public=public):
                self.assertEqual(401, self.tag(stranger, "Gull", REMOTE, headers=forged).status_code)
                self.assertEqual(401, stranger.get("/library/api/history", base_url=REMOTE, headers=forged).status_code)
                self.assertEqual(403, stranger.get("/library/api/history", base_url=LOCAL, headers=forged).status_code,
                                 "this PC's own name at a remote door is refused, never this PC")
        self.assertEqual(terns + 1, self.newest(), "no stranger's change written: Heather's the last")

    def test_what_this_pc_looks_at_is_not_recorded_though_it_acts_as_the_admin(self):
        """The usage recorder decides by the door, not by no one acting: this PC acts as the admin now."""
        reply = self.local.post("/library/api/usage", base_url=LOCAL, json={"seen": [self.photo_id]})
        self.assertEqual(204, reply.status_code)
        self.assertIsNone(usage.flush(usage.file_of(self.library)))
        self.assertFalse(os.path.exists(usage.file_of(self.library)))

    def test_recording_turned_off_at_this_pc_is_the_admins_event(self):
        before = len(accounts.events(self.accounts))
        reply = self.local.post("/library/api/usage/recording", base_url=LOCAL, json={"on": False})
        self.assertEqual(200, reply.status_code, reply.get_data(as_text=True))
        made = [(person_id, kind, detail) for _at, person_id, kind, _address, detail, *_ in accounts.events(self.accounts)[before:]]
        self.assertEqual([(self.admin, accounts.RECORDING_OFF, None)], made, "the admin's, not 'by this PC'")


class UndoingThisPCsChangesAway(ThisPCActsAsItsOwner):
    """A change made at this PC is the owner's own: the admin capped at the public door undoes an ordinary one (a
    tag), as any change they made there, but never one of a kind only the admin makes (a root set), which the admin
    at the private address undoes (journal.ADMIN_ONLY)."""

    def setUp(self):
        super().setUp()
        self.this_pcs_tag = self.tagged(self.local, "Meadow")
        pictures = os.path.join(self.home.root, "pictures")
        os.makedirs(pictures)
        pier = os.path.join(pictures, "pier.jpg")
        Image.new("RGB", (60, 30)).save(pier)
        conn = db.connect(self.library.path)
        try:
            photo_rows.add_read(conn, pier, {})
            conn.commit()
        finally:
            conn.close()
        machine = roots_service.Machine(config.machine_roots, config.add_machine_root, config.machine_roots_path)
        with actor.acting(actor.Actor("warden", True)):   # as a request at this PC records it (auth.acting)
            made = roots_service.set_root(self.library, "pictures", pictures, machine, apply=True)
        self.assertIsNone(made.refused, made.refused)
        self.this_pcs_root = self.newest()
        dawn = os.path.join(self.home.root, "dawn.jpg")
        exif = Image.Exif()
        exif[0x8769] = {0x9003: "2024:05:01 06:30:00"}   # DateTimeOriginal, in the Exif IFD
        Image.new("RGB", (60, 30)).save(dawn, exif=exif)
        conn = db.connect(self.library.path)
        try:
            photo_rows.add_read(conn, dawn, {"EXIF:DateTimeOriginal": "2024:05:01 06:30:00"})
            conn.commit()
        finally:
            conn.close()
        shifted = self.local.post("/library/api/library/bulk-edit", base_url=LOCAL, headers=SIGNED,
                                  json=page_writes.shift([dawn], 30))
        self.assertEqual(200, shifted.status_code, shifted.get_data(as_text=True))
        self.this_pcs_shift = self.newest()
        self.assertEqual("time shift", self.operation_of(self.this_pcs_shift))
        self.assertEqual(("warden", "warden", "warden"), (self.actor_of(self.this_pcs_tag),
                         self.actor_of(self.this_pcs_root), self.actor_of(self.this_pcs_shift)))

    def undo(self, client, change_id):
        return client.post("/library/api/history/%d/undo" % change_id, base_url=REMOTE, headers=SIGNED,
                           json={"apply": True})

    def test_the_capped_admin_undoes_this_pcs_tag_but_not_its_root(self):
        capped = self.capped_admin()
        for admins in (self.this_pcs_root, self.this_pcs_shift):
            with self.subTest(change=self.operation_of(admins)):
                refused = self.undo(capped, admins)
                self.assertNotEqual(200, refused.status_code)
                self.assertIn(journal_service.ADMINS_TO_UNDO, refused.get_data(as_text=True))
                self.assertEqual(journal_service.ADMINS_TO_UNDO, self.listed(capped, REMOTE)[admins]["why_not"],
                                 "History offers no Undo for it")
                self.assertEqual("applied", self.status_of(admins), "nothing undone")
        undone = self.undo(capped, self.this_pcs_tag)
        self.assertEqual(200, undone.status_code, undone.get_data(as_text=True))
        self.assertEqual(1, undone.get_json()["changed"])

    def test_the_admin_at_the_private_address_undoes_both(self):
        for change in (self.this_pcs_shift, self.this_pcs_root, self.this_pcs_tag):
            with self.subTest(change=change):
                undone = self.undo(self.warden, change)
                self.assertEqual(200, undone.status_code, undone.get_data(as_text=True))
                self.assertEqual("undone", self.status_of(change))

    def test_a_contributors_own_tag_is_theirs_to_undo_as_before(self):
        terns = self.tagged(self.tern, "Kite", REMOTE)
        undone = self.undo(self.tern, terns)
        self.assertEqual(200, undone.status_code, undone.get_data(as_text=True))
        self.assertEqual("undone", self.status_of(terns))

    def test_a_kind_no_table_names_is_refused_to_all_but_the_admin(self):
        """Default deny: a change whose kind journal.UNDO_CHECKS does not hold (only a test makes one) is the
        admin's to undo, even to the contributor who made it."""
        terns = self.tagged(self.tern, "Kite", REMOTE)
        conn = db.connect(self.library.path)
        try:
            conn.execute("UPDATE changes SET operation = ? WHERE id = ?", ("a kind no table names", terns))
            conn.commit()
        finally:
            conn.close()
        self.assertEqual(journal_service.ADMINS_TO_UNDO, self.listed(self.tern, REMOTE)[terns]["why_not"])
        self.assertNotEqual(journal_service.ADMINS_TO_UNDO, self.listed(self.warden, REMOTE)[terns]["why_not"])

    def operation_of(self, change_id):
        conn = db.connect(db.readonly_uri(self.library.path), uri=True)
        try:
            return conn.execute("SELECT operation FROM changes WHERE id = ?", (change_id,)).fetchone()[0]
        finally:
            conn.close()

    def status_of(self, change_id):
        conn = db.connect(db.readonly_uri(self.library.path), uri=True)
        try:
            return conn.execute("SELECT status FROM changes WHERE id = ?", (change_id,)).fetchone()[0]
        finally:
            conn.close()


class ThisPCsReadOfTheAccounts(ThisPCActsAsItsOwner):
    def test_a_burst_of_requests_reads_the_accounts_file_once(self):
        reads = mock.Mock(wraps=accounts_store.read)
        with mock.patch.object(accounts_store, "read", reads):
            for _ in range(20):
                self.me()
            changed = self.tagged(self.local, "Meadow")
        self.assertEqual("warden", self.actor_of(changed))
        self.assertEqual(1, reads.call_count)

    def test_this_pcs_tailnet_name_is_this_pc_and_acts_as_the_admin(self):
        """`tailscale serve` connects from this PC's own address with the tailnet name the owner's phone used, a
        name in TAGPUP_ALLOWED_HOSTS: this PC (the standing decision, tailnet = this PC), so the admin."""
        name = "pc.example-tailnet.ts.net"
        with mock.patch.dict(os.environ, {"TAGPUP_ALLOWED_HOSTS": name}):
            changed = self.tagged(self.local, "Meadow", base_url="http://" + name,
                                  environ_base={"REMOTE_ADDR": "127.0.0.1"})
        self.assertEqual("warden", self.actor_of(changed))


class WhenThereIsNoAdminToActAs(ThisPCActsAsItsOwner):
    def test_a_disabled_admin_is_not_whom_this_pc_acts_as(self):
        """A second admin is made and signs in, and the first is disabled: this PC acts as the second from its next
        request, the first's kept lookup let go by the write."""
        self.assertEqual("warden", self.actor_of(self.tagged(self.local, "Heather")))
        other = accounts.add_person(self.accounts, "osprey", "Osprey Lindqvist", is_admin=True).details["person_id"]
        accounts.accept_invite(self.accounts, accounts.invite(self.accounts, other).details["token"], PASSWORD, "test")
        disabled = accounts.disable(self.accounts, self.admin, by=other)
        self.assertEqual((None, 1), (disabled.refused, disabled.changed))
        changed = self.tagged(self.local, "Meadow")
        self.assertEqual("osprey", self.actor_of(changed), "the first admin who is not disabled")

    def test_with_no_accounts_file_this_pcs_page_works_unnamed(self):
        self.gone()
        self.assertTrue(self.me()["this_pc"])
        changed = self.tagged(self.local, "Meadow")
        self.assertIsNone(self.actor_of(changed))
        self.assertIsNone(self.listed(self.local)[changed]["actor"])
        self.assertIsNone(self.last(self.local), "no name made up")
        self.assertFalse(os.path.exists(self.accounts), "nothing made the file")

    def test_an_accounts_file_that_cannot_be_read_leaves_this_pc_unnamed_never_a_503(self):
        self.gone()
        with open(self.accounts, "wb") as broken:
            broken.write(b"not a database at all, " * 64)
        with self.assertLogs("tagpup.services.accounts", "WARNING"):
            changed = self.tagged(self.local, "Meadow")
        self.assertIsNone(self.actor_of(changed))
        self.assertTrue(self.me()["this_pc"])

    def test_a_locked_accounts_file_holds_this_pcs_request_only_briefly(self):
        """Another process holds the accounts file: this PC's request waits accounts.OWNER_READ_WAIT, not the busy
        timeout, and acts as no one."""
        holder = db.connect(self.accounts)
        try:
            holder.execute("PRAGMA locking_mode=EXCLUSIVE")
            holder.execute("BEGIN EXCLUSIVE")
            holder.execute("UPDATE people SET display_name = display_name")
            started = time.monotonic()
            with self.assertLogs("tagpup.services.accounts", "WARNING"):
                said = self.me()
            took = time.monotonic() - started
        finally:
            holder.rollback()
            holder.close()
        self.assertTrue(said["this_pc"])
        self.assertLess(took, 5, "held only briefly")

    def test_the_local_door_asked_from_another_address_is_never_the_admin(self):
        """A second guard beside the loopback sockets: a request from another machine's address at the local door has
        none of this PC's powers (security.guard) and acts as no one."""
        away = {"REMOTE_ADDR": "192.0.2.7"}
        changed = self.tagged(self.local, "Meadow", environ_base=away)
        self.assertIsNone(self.actor_of(changed))


class TheServerListensOnThisPcOnly(unittest.TestCase):
    def test_the_local_door_binds_only_loopback_whatever_is_asked(self):
        asked = []

        def listening(family, host, port, **_how):
            asked.append(host)
            return mock.Mock(**{"getsockname.return_value": (host, port)})

        with mock.patch.object(web, "_listening", listening):
            for listen in (web.LOCAL, "lan", "everywhere"):
                with self.subTest(listen=listen):
                    try:
                        web.bind(8090, listen)
                    except ValueError:
                        self.assertNotEqual(web.LOCAL, listen)
        self.assertIn("127.0.0.1", asked)
        self.assertLessEqual(set(asked), {"127.0.0.1", "::1"}, "a socket beyond this PC")

    def test_the_start_takes_no_option_that_widens_it(self):
        own_home.for_test(self)
        with mock.patch.object(tagpup_web.tagpup_config, "ffmpeg_problem", return_value=None), \
                mock.patch("sys.stdout"), mock.patch("sys.stderr"), self.assertRaises(SystemExit):
            tagpup_web.main(["--check", "--listen", "lan"])


if __name__ == "__main__":
    unittest.main()
