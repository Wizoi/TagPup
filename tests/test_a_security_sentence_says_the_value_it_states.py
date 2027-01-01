"""Every sentence the server tells that states a security value says the value it is made from, never a number typed
beside it (Integration, I132; docs/plans/security-page.md, SP3a).

What asks the admin to confirm before an invite, an email, a passkey, signing out another device or opening the public
address (the flows themselves: tests/test_a_way_in_confirmed_in_place.py, I61) says the same length as the code keeps
(RECENT_SIGN_IN, said by tagpup.core.durations), and so does a link's lifetime not offered. Wren, a viewer the admin lets share, asks a link past her longest and is
told that longest; and once the admin has changed it (SP4b's value, patched here where it lives today), her next ask is
refused in the new value's words and the reply her Share sheet reads offers the new limits, as the admin's sheet is
offered the lifetimes a link may take and the one chosen unless another is. A drop link's closing date past its longest
is refused in that longest's words, whatever it is now.

Each in a home of its own through Flask's test client; rows seeded as the indexer stores them; fictional names only.
"""
import ast
import datetime
import os
import re
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_a_stranger_opens_a_public_link as links  # noqa: E402 -- its fixture, none of its tests run here
from test_the_remote_door import REMOTE  # noqa: E402

from tagpup.core import durations  # noqa: E402
from tagpup.core.result import Refused  # noqa: E402
import own_home  # noqa: E402
from tagpup.services import accounts, alerts, oauth_clients, public_door, security_settings  # noqa: E402
from tagpup.services import share_links  # noqa: E402
from tagpup.services.sources import drop  # noqa: E402

#: The example instant drop.closes() shows how a date is written: its digits are no value.
EXAMPLE = "2026-12-31T23:59:59Z"


def numbers_left(sentence, *said):
    """The digits `sentence` holds once each of `said` is taken out: a number typed beside the value."""
    for words in said:
        sentence = sentence.replace(words, "", 1)
    return re.findall(r"[0-9]+", sentence.replace(EXAMPLE, ""))


class TheConfirmSentences(unittest.TestCase):
    def test_each_asks_within_the_length_the_code_keeps_and_types_no_other_number(self):
        recently = durations.said(accounts.RECENT_SIGN_IN)
        for name, sentence in (("CONFIRM_TO_ADD_A_PASSKEY", accounts.CONFIRM_TO_ADD_A_PASSKEY),
                               ("CONFIRM_TO_REMOVE_A_PASSKEY", accounts.CONFIRM_TO_REMOVE_A_PASSKEY),
                               ("SIGN_IN_AGAIN", accounts.SIGN_IN_AGAIN),
                               ("SIGN_IN_TO_SET_AN_EMAIL", accounts.SIGN_IN_TO_SET_AN_EMAIL),
                               ("SIGN_IN_TO_INVITE", accounts.SIGN_IN_TO_INVITE),
                               ("CONFIRM_TO_SIGN_OUT_ELSEWHERE", accounts.CONFIRM_TO_SIGN_OUT_ELSEWHERE),
                               ("SIGN_IN_AGAIN_TO_SIGN_OUT_ELSEWHERE", accounts.SIGN_IN_AGAIN_TO_SIGN_OUT_ELSEWHERE),
                               ("CONFIRM_TO_OPEN", public_door.CONFIRM_TO_OPEN),
                               ("SIGN_IN_TO_SET_GOOGLE", oauth_clients.SIGN_IN_TO_SET_GOOGLE)):
            with self.subTest(name):
                self.assertIn("in the %s after" % recently, sentence)
                self.assertEqual([], numbers_left(sentence, recently))

    def test_no_sentence_of_the_server_types_the_length_of_that_window(self):
        """A confirm sentence added anywhere and not listed above is found here."""
        typed = re.compile(r"[0-9]+ (second|minute|hour)s? after (you|they) (sign|confirm)")
        found = []
        for folder, _, files in os.walk(os.path.dirname(os.path.dirname(accounts.__file__))):
            for name in (name for name in files if name.endswith(".py")):
                with open(os.path.join(folder, name), encoding="utf-8") as source:
                    tree = ast.parse(source.read())
                bare = {id(node.value) for node in ast.walk(tree) if isinstance(node, ast.Expr)}
                found += ["%s:%d" % (name, node.lineno) for node in ast.walk(tree)
                          if isinstance(node, ast.Constant) and isinstance(node.value, str)
                          and id(node) not in bare and typed.search(node.value)]
        self.assertEqual([], found)

    def test_a_link_of_a_lifetime_not_offered_is_told_each_one_that_is(self):
        offered = [durations.said(days * durations.DAY) for days in share_links.EXPIRY_DAYS if days is not None]
        for words in offered:
            self.assertIn(words, share_links.HOW_LONG)
        self.assertEqual([], numbers_left(share_links.HOW_LONG, *offered))
        self.assertIn("until it is revoked", share_links.HOW_LONG, "None among them: a link with no end")


class ADropLinksClosingDate(unittest.TestCase):
    def test_past_its_longest_it_is_refused_in_the_words_of_the_longest_it_is_now(self):
        data = own_home.for_test(self).data
        now = datetime.datetime.now(datetime.timezone.utc)
        for longest in (security_settings.DROP_LONGEST.days, 7):
            with self.subTest(longest=longest), mock.patch.object(security_settings, "DROP_LONGEST",
                                                                  longest * durations.DAY):
                past = (now + datetime.timedelta(days=longest, hours=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
                with self.assertRaises(Refused) as told:
                    drop._closing(data, past)
                words = durations.said(longest * durations.DAY)
                self.assertEqual(drop.closes(data), str(told.exception))
                self.assertIn("within %s," % words, str(told.exception))
                self.assertEqual([], numbers_left(str(told.exception), words))


class ASharersLongestLink(links.PublicLinks):
    """Wren shares a collection of kites from her session at the private address (I132)."""
    allow = links.WhoMakesALink.allow

    def setUp(self):
        super().setUp()
        self.enterContext(mock.patch.object(alerts, "tell", return_value=True))
        self.assertEqual(200, self.allow("wren", True)[0])
        self.kites = self.made(self.wren, "Kites")
        status, body = self.post(self.wren, "/add", {"id": self.kites, "photos": [self.ids["Garden/rose.jpg"]]})
        self.assertEqual((200, 1), (status, body.get("added")), body)

    def asked(self, days):
        return self.make(self.wren, collection=self.kites, base_url=REMOTE, days=days)

    def test_past_it_she_is_told_it_and_a_changed_one_reaches_her_next_ask_and_her_sheet(self):
        status, told = self.asked(None)
        self.assertEqual((400, "A link you make ends within %s" % durations.said(
            security_settings.SHARER_LONGEST)), (status, told.get("error")), told)
        with mock.patch.object(security_settings, "SHARER_LONGEST", 7 * durations.DAY), \
                mock.patch.object(security_settings, "LINK_DEFAULT", 7 * durations.DAY):
            status, told = self.asked(30)
            self.assertEqual((400, "A link you make ends within 7 days"), (status, told.get("error")), told)
            status, opened = self.get(self.wren, "/photos", id=self.kites)
            self.assertEqual(7, opened["link_limits"]["days"], "the sheet offers no more than her longest now")
            self.assertEqual({"days": list(share_links.EXPIRY_DAYS), "default": 7}, opened["link_lifetimes"])
            status, opened = self.get(self.warden, "/photos", id=self.made(self.warden, "Lanterns"))
            self.assertEqual((None, {"days": list(share_links.EXPIRY_DAYS), "default": 7}),
                             (opened["link_limits"], opened["link_lifetimes"]), "the admin's sheet: no cap, the same")
            status, made = self.asked(7)
            self.assertEqual(200, status, made)

    def test_a_lifetime_not_offered_is_refused_with_each_that_is(self):
        status, told = self.asked(3)
        self.assertEqual((400, share_links.HOW_LONG), (status, told.get("error")), told)


if __name__ == "__main__":
    unittest.main()
