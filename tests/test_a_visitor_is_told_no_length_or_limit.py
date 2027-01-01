"""A visitor not signed in is told what to do, never how long a thing lasts or how many tries it takes (Integration,
I133; docs/plans/security-page.md, SP3b).

The values a visitor could read a number of (an invite's and a phone link's lifetime, how long a device stays signed
in, how many wrong passwords or passcodes lock it, how long a sign-in is kept) are the admin's, shown on Admin >
Security and changed there: a page or a reply that typed one would say a number the server no longer keeps. So the
sign-in pages at both remote doors (the private address and the public one), a public link's page and a drop link's,
the sentences typed in the scripts each of those pages runs (its module and every module it imports, as the door
serves them), and every reply a visitor meets on them -- a wrong password until the login is locked, an invite
unknown or past its end, a phone link unknown, the providers offered, a public link's passcode and a drop link's
guessed until the guesser is locked out -- say what to do.

What stays: a form's rule of a count of characters or bytes (a password's shortest, accounts.MIN_PASSWORD, fixed and
typed in the form as what to do; a drop's largest file, said from its reply) is what to do, not how long, and these
patterns read no count of characters; "Try again in a minute" (accounts.PROVIDER_AWAY) is advice, no value kept.

Each in a home of its own through Flask's test client; rows as the real writers make them; fictional names only.
"""
import datetime
import html.parser
import os
import re
import sys
import unittest
import urllib.parse
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_a_stranger_opens_a_public_link as links  # noqa: E402 -- its fixture, none of its tests run here
from test_the_remote_door import PASSWORD, REMOTE, SIGNED  # noqa: E402
from test_this_pc_acts_as_its_owner import LOCAL  # noqa: E402

from tagpup.services import accounts, security_settings, share_links  # noqa: E402
from tagpup.store import gather  # noqa: E402
from tagpup.web import app as web  # noqa: E402

#: The pages anyone may open at a remote door (tagpup.web.auth.NEEDS, PUBLIC), but the signed-in person's own.
PAGES = [rule for rule in web.SIGNIN_PAGES if rule not in ("/account", "/passkeys")]

#: A count: digits, or a number's word.
_COUNT = r"(?:\d[\d,.]*|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|fifteen|twenty|thirty|" \
         r"sixty|ninety|hundred)"
#: A length: a count and a unit of time ("7 days", "10-minute"), or one of a unit ("a year"; "a second" is an ordinal
#: in these pages' words: "a second press").
LENGTH = re.compile(r"\b(?:%s[\s-]+(?:seconds?|minutes?|hours?|days?|weeks?|months?|years?)|an?\s+(?:minute|hour|day|"
                    r"week|month|year)(?!'s)\b)" % _COUNT, re.IGNORECASE)
#: A limit on tries: digits and what is counted ("5 tries", "20 failures").
LIMIT = re.compile(r"\b%s\s+(?:wrong\s+)?(?:tries|attempts|failures|guesses)\b" % _COUNT, re.IGNORECASE)

GUESSER = {"X-Forwarded-For": "192.0.2.77", **SIGNED}


class _Visible(html.parser.HTMLParser):
    """The text a visitor reads in a page: its words, and what a control says of itself (a placeholder, a label)."""
    SAID = ("placeholder", "title", "aria-label", "alt", "value")

    def __init__(self):
        super().__init__()
        self.text, self._hidden = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self._hidden += 1
        self.text.extend(value for name, value in attrs if name in self.SAID and value)

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self._hidden -= 1

    def handle_data(self, data):
        if not self._hidden and data.strip():
            self.text.append(data)


def visible(page):
    reader = _Visible()
    reader.feed(page)
    return " ".join(" ".join(reader.text).split())


#: A module's source a page runs (`<script src>`) and what it imports ('./x.js', '../common/y.js').
_SCRIPT = re.compile(r"""<script\b[^>]*\bsrc=["']([^"']+)["']""", re.IGNORECASE)
_IMPORT = re.compile(r"""\b(?:from|import)\s*["'](\.{1,2}/[^"']+)["']""")


def literals(source):
    """The string literals of a script, its comments skipped: the words a page's code can put on screen. A reading of
    the characters, not a parser: a regular expression holding a quote is read as the start of a string, which can only
    add words to check."""
    found, at = [], 0
    while at < len(source):
        if source.startswith("//", at):
            ends = source.find("\n", at)
            at = len(source) if ends < 0 else ends
        elif source.startswith("/*", at):
            ends = source.find("*/", at + 2)
            at = len(source) if ends < 0 else ends + 2
        elif source[at] in "'\"`":
            quote, end, said = source[at], at + 1, []
            while end < len(source) and source[end] != quote:
                said.append(source[end:end + 2] if source[end] == "\\" else source[end])
                end += 2 if source[end] == "\\" else 1
            found.append("".join(said))
            at = end + 1
        else:
            at += 1
    return found


def scripts_said(client, rule, page):
    """Each sentence (a literal holding a space) typed in the modules `page`, served at `rule`, runs: its scripts and,
    through them, every module they import, each asked of the door as a browser would."""
    pending, read, said = [urllib.parse.urljoin(rule, src) for src in _SCRIPT.findall(page)], set(), []
    while pending:
        module = pending.pop()
        if module in read:
            continue
        read.add(module)
        served = client.get(module, base_url=REMOTE)
        assert served.status_code == 200, (module, served.status_code)
        source = served.get_data(as_text=True)
        said.extend((module, each) for each in literals(source) if " " in each)
        pending.extend(urllib.parse.urljoin(module, name) for name in _IMPORT.findall(source))
    return said


def sentences(answer):
    """Each string of a JSON answer holding a space (a sentence, not a key or a token), or its text."""
    found, pending = [], [answer.get_json(silent=True)]
    if pending[0] is None:
        return [answer.get_data(as_text=True)]
    while pending:
        each = pending.pop()
        if isinstance(each, dict):
            pending.extend(each.values())
        elif isinstance(each, list):
            pending.extend(each)
        elif isinstance(each, str) and " " in each:
            found.append(each)
    return found


def stated(text):
    """What of `text` states a length or a limit."""
    return LENGTH.findall(text) + LIMIT.findall(text)


class AVisitorNotSignedIn(links.PublicLinks):
    def setUp(self):
        super().setUp()
        self.doors = {"the private address": self.app().test_client(), "the public address": self.public}
        self.told = []   # (where, sentence) of every reply a visitor met

    def met(self, where, answer):
        self.told.extend((where, sentence) for sentence in sentences(answer))
        return answer

    def tell_nothing_of_a_length(self):
        said = [(where, sentence, stated(sentence)) for where, sentence in self.told]
        self.assertTrue(self.told, "the visitor was told something")
        self.assertEqual([], [each for each in said if each[2]], "what to do, never how long or how many")

    def read_page(self, client, rule, headers=None):
        """A page a visitor opens: its visible words, then the sentences of the scripts it runs, none stating a number."""
        page = client.get(rule, base_url=REMOTE, headers=headers)
        self.assertEqual(200, page.status_code)
        text = visible(page.get_data(as_text=True))
        self.assertGreater(len(text), 40, "the page's own words were read")
        self.assertEqual([], stated(text), text)
        typed = scripts_said(client, rule, page.get_data(as_text=True))
        if _SCRIPT.search(page.get_data(as_text=True)):   # about, privacy, terms and help run none
            self.assertGreater(len(typed), 3, "its scripts' sentences were read")
        self.assertEqual([], [(module, each) for module, each in typed if stated(each)])

    def test_the_sign_in_pages_at_either_remote_door_say_what_to_do_never_how_long(self):
        for door, client in self.doors.items():
            for rule in PAGES:
                with self.subTest(door=door, page=rule):
                    self.read_page(client, rule)

    def test_a_wrong_password_until_the_login_locks_and_an_invite_or_phone_link_gone_say_no_number(self):
        for door, client in self.doors.items():
            for n in range(accounts.ACCOUNT_LIMIT.failures + 2):
                self.met(door, client.post("/api/signin", base_url=REMOTE, headers=GUESSER,
                                           json={"login": "wren", "password": "a wrong guess %d" % n}))
            unknown = "Q" * 43
            self.met(door, client.post("/api/welcome", base_url=REMOTE, headers=SIGNED,
                                       json={"token": unknown, "password": PASSWORD}))
            with mock.patch.object(security_settings, "INVITE_LIFETIME", -datetime.timedelta(seconds=1)):
                made = accounts.add_person(self.accounts, "kestrel-" + door.split()[1], "Kestrel Ambrose")
                ended = accounts.invite(self.accounts, made.details["person_id"]).details["token"]
            gone = self.met(door, client.post("/api/welcome", base_url=REMOTE, headers=SIGNED,
                                              json={"token": ended, "password": PASSWORD}))
            self.assertNotEqual(200, gone.status_code, "an invite past its end signs nobody in")
            self.met(door, client.get("/api/signin/providers", base_url=REMOTE))
        self.met("the public address", self.public.post("/api/add-phone/passkey/options", base_url=REMOTE,
                                                        headers=SIGNED, json={"token": "Q" * 43}))
        self.assertIn(accounts.FAILED, [sentence for _where, sentence in self.told])
        self.tell_nothing_of_a_length()

    def test_a_public_links_passcode_and_a_drop_links_guessed_until_locked_say_no_number(self):
        _token, made = self.link(passcode="gull point")
        with self.subTest(page="a public link's"):
            self.read_page(self.public, made["path"], headers=GUESSER)
        self.met("a public link", self.open(made["path"] + "/data", headers=GUESSER))
        refused = [self.met("a public link", self.public.post(
            made["path"] + "/passcode", base_url=REMOTE, headers=GUESSER, json={"passcode": "gull pond"})).status_code
            for _ in range(share_links.PASSCODE_TRIES.failures + 1)]
        self.assertEqual(429, refused[-1], "the guesser is locked out")

        gathering = gather.write(gather.file_in(self.home.data), lambda conn: gather.add_gathering(
            conn, "library.db", "Events/Lakeside picnic", "2026-07-04T15:00:00Z", "2026-07-04T23:00:00Z",
            "America/Chicago", ("drop",), self.admin, "2026-07-01T09:00:00Z"))
        closes = (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=7)).strftime("%Y-%m-%dT%H:%M:%SZ")
        dropped = self.local.post("/api/drop/make", base_url=LOCAL, headers=SIGNED,
                                  json={"gathering": gathering, "closes_at": closes})
        self.assertEqual(200, dropped.status_code, dropped.get_data(as_text=True))
        base = "/s/%s/drop/" % dropped.get_json()["token"]
        with self.subTest(page="a drop link's"):
            self.read_page(self.public, base.rstrip("/"), headers=GUESSER)
        self.met("a drop link", self.public.get(base + "data", base_url=REMOTE, headers=GUESSER))
        self.met("a drop link", self.public.post(base + "guest", base_url=REMOTE, headers=GUESSER,
                                                 json={"name": "Marta Quillfeather"}))
        refused = [self.met("a drop link", self.public.post(
            base + "passcode", base_url=REMOTE, headers=GUESSER, json={"passcode": "not its passcode"})).status_code
            for _ in range(share_links.PASSCODE_LIMIT.failures + 1)]
        self.assertEqual(429, refused[-1], "the guesser is locked out")
        self.assertIn(share_links.TOO_MANY, [sentence for _where, sentence in self.told])
        self.tell_nothing_of_a_length()


if __name__ == "__main__":
    unittest.main()
