"""The admin tightens a link's length or an alarm's mark, and the next use reads it (Integration, I135;
docs/plans/security-page.md, SP4b).

At this PC the admin lowers the longest link a sharer makes to 10 days: Wren's Share sheet is then offered 10 days at
most and 7 as its default (the longest lifetime within both), her next 30-day link is refused in the words of 10 days,
and the link she made before keeps its end, and Update link on it is refused in words that say to make a new one. The public link's default lowered to 1 day is what a link made with no
lifetime chosen is given, at the admin's sheet and hers; 3 days, no lifetime offered, is refused, naming those that
are. A drop link past a lowered longest is refused in its words, and the gathering's link made before keeps its date.
The day's mark of full-size photos lowered to 50 tells the phone at the 51st; a contributor's day past a lowered 50
photos is told; the phone's hour lowered to 3 alerts of a kind pauses the fourth, and a change of a value still tells
it; a budget of none is refused, and one raised to 10 an hour and 40 a day taken, no more. Each test in a home of its own, through Flask's test client; rows seeded as the
indexer stores them; fictional names only.
"""
import datetime
import os
import shutil
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import photo_rows  # noqa: E402
import test_a_link_someone_else_makes_is_capped_and_told as capped  # noqa: E402 -- its fixture, none of its tests run here
import test_a_stranger_opens_a_public_link as links  # noqa: E402 -- the same
from test_the_owners_phone_is_told_in_one_plain_sentence import SERVER, TOPIC, Clock, Ntfy  # noqa: E402
from test_the_remote_door import REMOTE, SIGNED  # noqa: E402
from test_this_pc_acts_as_its_owner import LOCAL  # noqa: E402

from tagpup.config import data_dir  # noqa: E402
from tagpup.services import (alerts, days_changes, https_json, link_tokens, security_settings, share_links,  # noqa: E402
                             usage)
from tagpup.services.sources import drop  # noqa: E402
from tagpup.store import accounts, db, gather  # noqa: E402

SET = "/api/activity/security/set"
INSTANT = "%Y-%m-%dT%H:%M:%SZ"


def soon(days):
    return (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=days)).strftime(INSTANT)


def ends_in_days(expires_at):
    """The days from now to a link's end, rounded: a link made now for 7 days says 7."""
    ends = datetime.datetime.fromisoformat(expires_at)
    return round((ends - datetime.datetime.now(datetime.timezone.utc)) / datetime.timedelta(days=1))


class AHome(links.PublicLinks):
    """Wren a viewer the admin allows to share, Tern a contributor, the admin at this PC's own browser."""
    allow = links.WhoMakesALink.allow
    seeded = capped.ALinkSomeoneElseMakes.seeded
    holding = capped.ALinkSomeoneElseMakes.holding
    listed = capped.ALinkSomeoneElseMakes.listed

    def setUp(self):
        super().setUp()
        self.assertEqual(200, self.allow("wren", True)[0])

    def tightened(self, key, value):
        """The admin at this PC sets `key` to `value`: the reply's status and body."""
        reply = self.local.post(SET, base_url=LOCAL, json={"key": key, "value": value})
        return reply.status_code, reply.get_json()

    def tighten(self, key, value):
        status, said = self.tightened(key, value)
        self.assertEqual((200, 1), (status, said.get("changed")), said)
        return said

    def sheet(self, client, collection, base_url=REMOTE):
        """What the Share sheet of `collection` is offered: its lifetimes and its limits."""
        status, body = self.get(client, "/photos", base_url=base_url, id=collection)
        self.assertEqual(200, status, body)
        return body["link_lifetimes"]["default"], body["link_limits"]


class ALoweredLinkLength(AHome):
    def test_a_sharers_sheet_and_next_link_follow_a_lowered_longest_and_a_link_made_before_keeps_its_end(self):
        few = self.holding(self.wren, "Few", self.seeded("Few", 0, 1))
        status, before = self.make(self.wren, collection=few, base_url=REMOTE, days=30)
        self.assertEqual(200, status, before)

        self.tighten("sharer_days", 10)
        dunes = self.holding(self.wren, "Dunes", self.seeded("Dunes", 0, 1))
        default, limits = self.sheet(self.wren, dunes)
        self.assertEqual((7, 10), (default, limits["days"]), "at most 10 days, and the longest lifetime within it")
        self.assertEqual((30, None), self.sheet(self.local, self.another_beach(), base_url=LOCAL),
                         "the admin's sheet has no cap")
        refused = self.make(self.wren, collection=dunes, base_url=REMOTE, days=30)
        self.assertEqual((400, "A link you make ends within 10 days"), (refused[0], refused[1].get("error")),
                         "refused in the words of the value now")
        self.assertEqual(link_tokens.ends_within(data_dir()), refused[1]["error"], "the sentence is made from it")
        status, made = self.make(self.wren, collection=dunes, base_url=REMOTE, days=7)
        self.assertEqual(200, status, made)
        self.assertEqual((before["expires_at"], 30), (self.listed(before["id"])["expires_at"],
                                                      ends_in_days(before["expires_at"])),
                         "the link made before keeps its end")
        updated = self.wren.post("/library/api/shares/update", base_url=REMOTE, headers=SIGNED, json={"id": before["id"]})
        self.assertEqual((400, "A link you make ends within 10 days: this one ends later, so revoke it and make a new one"),
                         (updated.status_code, updated.get_json().get("error")),
                         "not given more photos for longer than a link made now may last, and the way on said")
        self.assertEqual(link_tokens.outlasts(data_dir()), updated.get_json()["error"])
        self.assertEqual(before["expires_at"], self.listed(before["id"])["expires_at"], "and still its own end")

    def test_a_lowered_default_is_what_a_link_with_no_lifetime_chosen_is_given_and_one_not_offered_is_refused(self):
        status, said = self.tightened("link_default_days", 3)
        self.assertEqual(400, status, said)
        self.assertEqual("A public link's lifetime unless another is chosen is 1 day, 7 days or 30 days.", said["error"],
                         "names the lifetimes offered")
        self.assertEqual(400, self.tightened("link_default_days", 31)[0], "longer than its default")

        self.tighten("link_default_days", 1)
        self.assertEqual((1, None), self.sheet(self.local, self.beach, base_url=LOCAL))
        status, mine = self.make(collection=self.beach)
        self.assertEqual(200, status, mine)
        self.assertEqual(1, ends_in_days(mine["expires_at"]), "no lifetime chosen: the default now")
        few = self.holding(self.wren, "Few", self.seeded("Few", 0, 1))
        self.assertEqual(1, self.sheet(self.wren, few)[0], "a sharer's default is the lesser")
        status, hers = self.make(self.wren, collection=few, base_url=REMOTE)
        self.assertEqual((200, 1), (status, ends_in_days(hers["expires_at"])), hers)
        self.assertEqual(1, share_links.default_days(data_dir()))


class ALoweredDropLongest(AHome):
    def test_a_drop_link_past_a_lowered_longest_is_refused_in_its_words_and_the_one_made_before_keeps_its_date(self):
        gathering = gather.write(gather.file_in(self.home.data), lambda conn: gather.add_gathering(
            conn, "library.db", "Events/Lakeside picnic", "2026-07-04T15:00:00Z", "2026-07-04T23:00:00Z",
            "America/Chicago", ("drop",), self.admin, "2026-07-01T09:00:00Z"))

        def made(days):
            reply = self.local.post("/api/drop/make", base_url=LOCAL, headers=SIGNED,
                                    json={"gathering": gathering, "closes_at": soon(days)})
            return reply.status_code, reply.get_json()

        status, before = made(20)
        self.assertEqual(200, status, before)
        self.tighten("drop_most_days", 14)
        refused = made(20)
        self.assertEqual((400, drop.closes(data_dir())), (refused[0], refused[1].get("error")))
        self.assertIn("within 14 days,", refused[1]["error"], "the sentence says the value now")
        self.assertEqual([before["closes_at"]], [link["closes_at"] for link in drop.listed(data_dir())["links"]],
                         "the link made before keeps its date")
        self.assertEqual(200, made(13)[0])


class ALoweredMark(AHome):
    def test_the_phone_is_told_at_a_lowered_mark_of_full_size_photos_and_of_a_contributors_day(self):
        told = []
        self.enterContext(mock.patch.object(alerts, "tell", side_effect=lambda kind, n=None: told.append((kind, n))
                                            or True))
        self.enterContext(mock.patch.object(usage._Writer, "_start", return_value="not started"))
        self.enterContext(mock.patch.object(usage, "_taken", usage._Taken()))
        self.tighten("most_full", 50)
        for photo in range(51):
            usage.served((usage.PERSON, "wren"), usage.FULL, ("photo", photo), home=data_dir(), library=self.library)
        self.assertEqual([(alerts.SECURITY_CHANGED, None), (alerts.MANY_DOWNLOADS, 51)], told,
                         "the change told, then past 50, once")

        days_changes.forget()
        self.addCleanup(days_changes.forget)
        self.tighten("many_photos_a_day", 50)
        conn = db.connect(self.library.path)
        try:
            ids = []
            for n in range(51):
                path = os.path.join(self.home.root, "pier_%03d.jpg" % n)
                shutil.copyfile(self.photo, path)
                ids.append(photo_rows.add_read(conn, path, {}))
            conn.commit()
        finally:
            conn.close()
        reply = self.tern.post("/library/api/library/bulk-edit", base_url=REMOTE, headers=SIGNED,
                               json={"op": "tags", "selection": {"ids": ids}, "params": {"add": ["Trips/Dunes"]}})
        self.assertEqual(200, reply.status_code, reply.get_data(as_text=True))
        self.assertEqual((alerts.MANY_CHANGES, None), told[-1], "a contributor's day past 50 photos")


class ALoweredBudget(AHome):
    def test_a_lowered_hour_pauses_the_fourth_alert_of_a_kind_and_a_change_still_tells_and_none_is_refused(self):
        ntfy = Ntfy()
        self.enterContext(mock.patch.object(https_json, "ask", ntfy.ask))
        self.addCleanup(ntfy.held.set)
        self.assertEqual(1, alerts.save(data_dir(), SERVER, TOPIC).changed)
        sender = alerts.Sender(data_dir, clock=Clock())
        sender.start()
        self.addCleanup(sender.stop)
        self.assertTrue(self.tighten("per_hour", 3)["told"])
        self.assertEqual([True, True, True, False], [alerts.tell(alerts.REQUEST_TO_JOIN) for _ in range(4)])
        self.assertTrue(self.tighten("per_day", 10)["told"], "a change is told, the budget spent or not")
        said = ntfy.messages(5)
        joined = alerts.sentence(alerts.REQUEST_TO_JOIN)
        self.assertEqual([alerts.sentence(alerts.SECURITY_CHANGED), joined, joined, joined + alerts.PAUSED_HOUR,
                          alerts.sentence(alerts.SECURITY_CHANGED)], said)
        for none in (0, 2):
            self.assertEqual(400, self.tightened("per_hour", none)[0], "never fewer than 3: none would silence it")
        self.assertEqual(400, self.tightened("per_day", 0)[0])
        self.tighten("per_hour", 10)
        self.tighten("per_day", 40)
        self.assertEqual((10, 40), tuple(security_settings.value(key, accounts.file_in(data_dir()))
                                         for key in ("per_hour", "per_day")),
                         "more alerts loosen nothing: raised past the default (Q2)")
        self.assertEqual("The phone's alerts of one kind in an hour is 3 to 10, in whole numbers.",
                         self.tightened("per_hour", 11)[1]["error"])
        self.assertEqual(400, self.tightened("per_day", 41)[0])
        self.assertEqual([alerts.sentence(alerts.SECURITY_CHANGED)] * 2, ntfy.messages(7)[5:],
                         "each change told, and sent before the test ends")


if __name__ == "__main__":
    unittest.main()
