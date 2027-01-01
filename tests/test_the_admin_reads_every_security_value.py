"""The admin reads every security value, grouped by what it protects (Integration, I130; docs/plans/security-page.md, SP1).

The admin at this PC and at the private address asks GET /api/activity/security and reads every group, each value with
its default as the constant that decides it says it now: a constant changed is the next reply's, never a copy taken at
import; the reply is kept by no browser. The public address's capped admin, a viewer, a visitor not signed in and
another address at this PC's door are refused. A constant the catalogue names that is renamed or removed fails here,
and the catalogue types no number of its own. Each test in a home of its own, through Flask's test client. Fictional
names only.
"""
import ast
import contextlib
import datetime
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import own_home  # noqa: E402

from tagpup.core import durations  # noqa: E402
from tagpup.runtime import Runtime  # noqa: E402
from tagpup.services import accounts, photos, security_settings, security_values, share_links  # noqa: E402
from tagpup.services import usage  # noqa: E402
from tagpup.services import libraries as library_actions  # noqa: E402
from tagpup.services.sources import drop  # noqa: E402
from tagpup.web import activity_routes, auth, security  # noqa: E402
from tagpup.web import app as web  # noqa: E402
from test_signing_in_with_a_passkey import admin_by_passkey  # noqa: E402

HOST = "photos.example.org"
REMOTE = "https://" + HOST
PASSWORD = "a long meadow walk"
SIGNED = {"X-TagPup": "1"}
SECURITY = "/api/activity/security"
#: The plan's groups, in its order ("The groups").
GROUPS = ("sign_in", "sessions", "ways_in", "join_requests", "public_links", "guest_uploads", "flood", "alerts",
          "public_address")


@contextlib.contextmanager
def gone(module, name):
    """`module.name` renamed away for the block, as a change that renames or removes the constant leaves it."""
    kept = getattr(module, name)
    delattr(module, name)
    try:
        yield
    finally:
        setattr(module, name, kept)


def values_of(reply):
    return {value["key"]: value for group in reply["groups"] for value in group["values"]}


class AHomeWithThreeDoors(unittest.TestCase):
    def setUp(self):
        self.home = own_home.for_test(self)
        self.enterContext(mock.patch.dict(os.environ, {"TAGPUP_REMOTE_HOSTS": HOST, "TAGPUP_PUBLIC_HOST": HOST}))
        self.enterContext(accounts.cheap_hashing_for_tests())
        accounts.forget_limits()
        self.addCleanup(accounts.forget_limits)
        library_actions.create(self.home.library("library.db"))
        self.accounts = accounts.file_in(self.home.data)
        accounts.make_first_admin(self.accounts, "warden", "Ada Warden", PASSWORD)
        made = accounts.add_person(self.accounts, "tamsin", "Tamsin Holloway", grants={"library.db": accounts.VIEWER})
        token = accounts.invite(self.accounts, made.details["person_id"]).details["token"]
        accounts.accept_invite(self.accounts, token, PASSWORD, "test")
        runtime = Runtime()
        self.public, self.private, self.local = (
            web.create_app(runtime=runtime, door=door, public=public)
            for door, public in ((security.REMOTE_DOOR, True), (security.REMOTE_DOOR, False), (security.LOCAL_DOOR, False)))
        self.public.testing = self.private.testing = self.local.testing = True

    def signed_in(self, app, login):
        client = app.test_client()
        reply = client.post("/api/signin", base_url=REMOTE, headers=SIGNED, json={"login": login, "password": PASSWORD})
        self.assertEqual(200, reply.status_code, reply.get_data(as_text=True))
        return client

    def read_here(self):
        reply = self.local.test_client().get(SECURITY)
        self.assertEqual(200, reply.status_code, reply.get_data(as_text=True))
        return reply


class TheAdminReadsEveryGroup(AHomeWithThreeDoors):
    def test_at_this_pc_and_at_the_private_address_every_group_with_each_default_and_no_browser_keeps_it(self):
        here = self.read_here()
        self.assertIn("no-store", here.headers["Cache-Control"])
        said = here.get_json()
        self.assertEqual(GROUPS, tuple(group["id"] for group in said["groups"]))
        file = security_settings.beside(self.accounts)
        self.assertEqual((file, [], None, True), (said["file"], said["ignored"], said["unreadable"], said["may_edit"]),
                         "this PC's own browser is told the file's whole path, and may change a value")
        every = [value for group in said["groups"] for value in group["values"]]
        self.assertEqual(len(every), len(values_of(said)), "each key once")
        self.assertGreater(len(every), 100, "every inventoried value")
        for value in every:
            with self.subTest(value=value["key"]):
                self.assertEqual(value["default"], value["value"])
                self.assertIn(value["unit"], security_values.UNITS)
                self.assertEqual("code", value["set_in"], "no value is set in the file yet")
                self.assertEqual(value["key"] in security_settings.EDITABLE, value["editable"] is not None)
                self.assertTrue(value["label"])
                self.assertNotIn("null", value["label"], "a label is what the admin reads, not the reply's words")
                self.assertEqual(value["unit"] in (security_values.SECONDS, security_values.DAYS, security_values.LIMIT),
                                 value["said"] is not None, "a length and a limit are said in words, a number is not")
        values = values_of(said)
        limit = accounts.ACCOUNT_LIMIT
        self.assertEqual({"failures": limit.failures, "window": limit.window, "lock": limit.lock},
                         values["account_limit"]["default"])
        self.assertEqual("%d in %s, then refused for %s" % (limit.failures, durations.said(limit.window),
                                                          durations.said(limit.lock)), values["account_limit"]["said"])
        self.assertEqual(security_settings.SHORT_SESSION.total_seconds(), values["short_session"]["default"])
        self.assertEqual(durations.said(security_settings.SHORT_SESSION), values["short_session"]["said"])
        self.assertEqual(security_settings.MOST_SESSION.days, values["most_session"]["default"])
        self.assertEqual({"min": 3600, "max": security_settings.SHORT_SESSION.total_seconds(), "step": 3600,
                          "among": None}, values["short_session"]["editable"])
        self.assertEqual({"min": 7, "max": security_settings.MOST_SESSION.days, "step": 1, "among": None},
                         values["most_session"]["editable"])
        self.assertEqual("{:,} in {}".format(drop.UPLOADS_PER_LINK.failures,
                                             durations.said(drop.UPLOADS_PER_LINK.window)),
                         values["uploads_per_link"]["said"].removeprefix("at most "),
                         "a limit's count is grouped, as the page groups a count")
        self.assertEqual({"min": 1, "max": security_settings.LINK_DEFAULT.days, "step": 1,
                          "among": [days for days in share_links.EXPIRY_DAYS if days is not None]},
                         values["link_default_days"]["editable"], "a public link's default is one of its lifetimes")
        self.assertEqual(list(share_links.EXPIRY_DAYS), values["link_lifetimes"]["default"])
        self.assertEqual(security_settings.SHARER_LONGEST.days, values["sharer_days"]["default"])
        self.assertEqual((security_settings.MOST_FULL, security_settings.MOST_VIEWS, usage.MOST_LOUD),
                         tuple(values[key]["default"] for key in ("most_full", "most_views", "most_loud")))
        self.assertEqual((web.THREADS, web.MOST_BODY), (values["threads"]["default"], values["most_body"]["default"]),
                         "a value held in tagpup/web reaches the catalogue through its Held")
        setup = [values[key] for key in ("setup_code_lifetime", "setup_code_attempts", "setup_code_bits")]
        self.assertEqual((accounts.SETUP_CODE_LIFETIME.total_seconds(), accounts.SETUP_CODE_ATTEMPTS,
                          accounts.SETUP_CODE_BITS), tuple(value["default"] for value in setup),
                         "a container's setup code: its lifetime, the wrong codes that end it, its bits (I91)")
        self.assertEqual(["sign_in"] * 3, [group["id"] for group in said["groups"] for value in group["values"]
                                           if value["key"].startswith("setup_code_")])
        self.assertEqual([None] * 3, [value["editable"] for value in setup], "shown, never changed")
        self.assertEqual(durations.said(accounts.SETUP_CODE_LIFETIME), setup[0]["said"])
        self.assertEqual((photos.VIDEO_SPAN, drop.MOST_BOXES, drop.MOST_SEGMENTS),
                         tuple(values[key]["default"] for key in ("video_span", "most_boxes", "most_segments")),
                         "what bounds one video answer and the walk of a stranger's file is shown too")

        admin = self.signed_in(self.private, "warden")
        there = admin.get(SECURITY, base_url=REMOTE, headers=SIGNED)
        self.assertEqual(200, there.status_code, there.get_data(as_text=True))
        self.assertIn("no-store", there.headers["Cache-Control"])
        there = there.get_json()
        self.assertEqual(os.path.basename(file), there.pop("file"), "a remote admin is told the file's name, not its path")
        self.assertEqual(dict(said, file=None), dict(there, file=None), "the private address's admin reads what this PC does")

    def test_a_constant_changed_is_the_next_replys_never_a_copy_taken_at_import(self):
        with mock.patch.object(security_settings, "INVITE_LIFETIME", datetime.timedelta(days=3)), \
                mock.patch.object(web, "THREADS", 12):
            values = values_of(self.read_here().get_json())
        self.assertEqual((3, "3 days", 12), (values["invite_lifetime"]["default"], values["invite_lifetime"]["said"],
                                             values["threads"]["default"]))
        values = values_of(self.read_here().get_json())
        self.assertEqual((security_settings.INVITE_LIFETIME.days, web.THREADS),
                         (values["invite_lifetime"]["default"], values["threads"]["default"]))


class OthersAreRefused(AHomeWithThreeDoors):
    def test_the_public_addresss_capped_admin_a_viewer_a_visitor_and_another_address_at_this_pcs_door_read_nothing(self):
        capped = admin_by_passkey(self.signed_in(self.private, "warden"), self.public.test_client(), REMOTE)
        self.assertEqual(404, capped.get(SECURITY, base_url=REMOTE, headers=SIGNED).status_code,
                         "not served at the public address, where the admin is capped")
        carried = self.private.test_client()
        carried.set_cookie(auth.COOKIE, capped.get_cookie(auth.COOKIE, domain=HOST).value, domain=HOST)
        self.assertEqual(403, carried.get(SECURITY, base_url=REMOTE, headers=SIGNED).status_code,
                         "the capped session carried to the private address is capped there too")
        viewer = self.signed_in(self.private, "tamsin")
        self.assertEqual(403, viewer.get(SECURITY, base_url=REMOTE, headers=SIGNED).status_code, "a viewer is no admin")
        visitor = self.private.test_client().get(SECURITY, base_url=REMOTE, headers=SIGNED)
        self.assertEqual(401, visitor.status_code, "a visitor not signed in")
        self.assertNotIn("failures", visitor.get_data(as_text=True))
        elsewhere = self.local.test_client().get(SECURITY, environ_base={"REMOTE_ADDR": "192.168.1.20"})
        self.assertEqual(403, elsewhere.status_code, "this PC's door answers this PC (security.THIS_PC_ONLY)")
        self.assertEqual(auth.ADMIN, auth.NEEDS[(SECURITY, "GET")])


class TheCatalogueNamesRealConstants(AHomeWithThreeDoors):
    def test_a_constant_renamed_or_removed_fails_the_read_and_none_is_typed_twice(self):
        for module, name in ((security_settings, "SHORT_SESSION"), (share_links, "PASSCODE_TRIES"), (web, "THREADS")):
            with self.subTest(constant=name), gone(module, name):
                with self.assertRaises((AttributeError, KeyError)):
                    security_values.answer(activity_routes._held(), self.accounts, False, None)
        self.read_here()
        with open(security_values.__file__, encoding="utf-8") as handle:
            tree = ast.parse(handle.read())
        typed = [node.value for node in ast.walk(tree) if isinstance(node, ast.Constant)
                 and isinstance(node.value, (int, float)) and not isinstance(node.value, bool)]
        self.assertEqual([], typed, "a default is its constant, never a number typed again")


if __name__ == "__main__":
    unittest.main()
