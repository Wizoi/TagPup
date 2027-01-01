"""Every route of the three doors' apps that answers bytes (not JSON) is in tagpup.web.bytes_served's one table, counted
(SERVED), or says why it is not (APART); a page's own files, which the page makers serve (tagpup.web.app._page_routes,
tagpup.web.libraries.page_blueprint), are the code's and never a photo. Each key of both tables is a rule some door
serves, and none is in both; each person's route counted is one tagpup.web.security.FILE_READS refuses to another
site's page, so the two lists of a photo's byte routes cannot drift apart. A route answers bytes when its view, or a
helper of its own module it calls, builds a Response, sends a file, or answers through tagpup.web.responses' image,
photo or ranged, or a page of its own. A ZIP counted (usage.ZIP: streamed, no length) sends a bytes_served.Counted, or
its bytes would be counted as none (docs/plans/door-hardening.md, DV8).
"""
import inspect
import os
import re
import sys
import unittest

from flask import Response

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import own_home  # noqa: E402

from tagpup.runtime import Runtime  # noqa: E402
from tagpup.services import usage  # noqa: E402
from tagpup.web import app as web  # noqa: E402
from tagpup.web import bytes_served, security  # noqa: E402

#: What a view answering bytes holds.
BYTES = re.compile(r"\bResponse\(|responses\.(image|photo|ranged)\(|send_file\(|send_from_directory\(|(?<!def )\bpage\(")
#: The page makers: the views they make serve the code's own files.
MAKERS = ("_page_routes.<locals>.", "page_blueprint.<locals>.")
#: A call of a name: a helper of the view's own module, followed one level.
CALL = re.compile(r"(?<![.\w])([A-Za-z_]\w*)\(")


def _source(function):
    try:
        return inspect.getsource(function)
    except (OSError, TypeError):
        return ""


def _sources(view):
    """The view's source and each helper of its own module it calls."""
    source = _source(view)
    module = sys.modules.get(view.__module__)
    helpers = [getattr(module, name) for name in set(CALL.findall(source)) if inspect.isfunction(getattr(module, name, None))]
    return [source] + [_source(helper) for helper in helpers]


def _answers_bytes(view):
    return any(BYTES.search(each) for each in _sources(view))


class EveryRouteThatServesBytes(unittest.TestCase):
    def setUp(self):
        own_home.for_test(self)
        runtime = Runtime()
        self.apps = [web.create_app(runtime=runtime, door=security.LOCAL_DOOR),
                     web.create_app(runtime=runtime, door=security.REMOTE_DOOR),
                     web.create_app(runtime=runtime, door=security.REMOTE_DOOR, public=True)]

    def rules(self):
        found = {}
        for app in self.apps:
            for rule in app.url_map.iter_rules():
                found.setdefault(rule.rule, app.view_functions[rule.endpoint])
        return found

    def test_is_counted_or_says_why(self):
        unsaid = sorted(rule for rule, view in self.rules().items()
                        if not view.__qualname__.startswith(MAKERS) and _answers_bytes(view)
                        and rule not in bytes_served.SERVED and rule not in bytes_served.APART)
        self.assertEqual([], unsaid, "a route that serves bytes is counted (bytes_served.SERVED) or says why not (APART)")

    def test_each_key_is_a_route_and_in_one_table(self):
        rules = self.rules()
        self.assertEqual([], sorted(set(bytes_served.SERVED) - set(rules)), "a counted key no door serves")
        self.assertEqual([], sorted(set(bytes_served.APART) - set(rules)), "a key set apart that no door serves")
        self.assertEqual(set(), set(bytes_served.SERVED) & set(bytes_served.APART))

    def test_each_zip_counted_sends_its_bytes_through_counted(self):
        rules = self.rules()
        answer = bytes_served.showing(bytes_served.sent(Response(b""), True), 1)   # an answer says what it sent
        zips = [rule for rule, (_whose, what) in bytes_served.SERVED.items() if what({}, {"n": 0}, answer)[0] == usage.ZIP]
        self.assertEqual(["/api/albums/download", "/s/<token>/download"], sorted(zips))
        self.assertEqual([], [rule for rule in zips if not any("Counted(" in each for each in _sources(rules[rule]))])

    def test_each_persons_route_counted_is_a_file_read_another_site_may_not_embed(self):
        persons = [rule for rule, (whose, _what) in bytes_served.SERVED.items() if whose == bytes_served.PERSON]
        self.assertEqual([], [rule for rule in persons if not any(
            rule == read or rule.startswith(read + "/") for read in security.FILE_READS)])


if __name__ == "__main__":
    unittest.main()
