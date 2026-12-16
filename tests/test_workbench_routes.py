"""Opening a library's workbench page, the server's half (I20; tagpup.web.workbench_routes; docs/plans/
workbench-cut-3-the-rail.md, cut 3b): both apps serve /<library>/workbench/ and every file its modules ask for, never
cached, so a page loaded after an install hand-over is the new version's; a name that is no library is refused; an
address naming no library goes to the page that chooses one; and no library may be called workbench, in any case.

Every library is made in a home of the test's own (web_client).
"""
import os
import re
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import web_client  # noqa: E402

from tagpup.services import libraries as library_actions  # noqa: E402

PAGE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web", "workbench")
IMPORT = re.compile(r"""^import\s.*?from\s+['"]\./([\w/-]+\.js)['"]""", re.M | re.S)


def files_the_page_asks_for():
    """Its page, style, stylesheets and icon from index.html, and every module main.js reaches, as the browser asks."""
    with open(os.path.join(PAGE, "index.html"), encoding="utf-8") as handle:
        html = handle.read()
    asked = ["", *re.findall(r'(?:href|src)="([\w/.-]+)"', html)]
    seen, waiting = set(), ["main.js"]
    while waiting:
        module = waiting.pop()
        if module in seen:
            continue
        seen.add(module)
        folder = os.path.dirname(module)
        with open(os.path.join(PAGE, "..", "common" if folder else "workbench", os.path.basename(module)),
                  encoding="utf-8") as handle:
            source = handle.read()
        waiting += [(folder + "/" if folder else "") + found for found in IMPORT.findall(source)]
    return sorted(set(asked) | seen)


class OpeningTheWorkbenchPage(unittest.TestCase):
    def test_both_apps_serve_the_page_and_every_file_it_asks_for_under_the_library_never_cached(self):
        asked = files_the_page_asks_for()
        self.assertIn("common/chrome.js", asked)
        self.assertIn("common/icons/tagpup.ico", asked)
        app, home = web_client.app_for(self)
        library_actions.create(home.library("meadow.db"))
        client = app.test_client()
        for library in ("library", "meadow"):
            for name in asked:
                with self.subTest(library=library, file=name):
                    reply = client.get("/%s/workbench/%s" % (library, name))
                    self.assertEqual(200, reply.status_code)
                    self.assertIn("no-store", reply.headers["Cache-Control"])
        page = client.get("/meadow/workbench/").get_data(as_text=True)
        self.assertIn('<script type="module" src="main.js">', page)

    def test_a_name_that_is_no_library_or_no_file_is_refused(self):
        app, _home = web_client.app_for(self)
        client = app.test_client()
        reply = client.get("/harbour/workbench/")
        self.assertEqual((404, "There is no library called harbour"), (reply.status_code, reply.get_data(as_text=True)))
        for name in ("nothing.js", "common/nothing.js", "common/icons/nothing.svg", "..%2Fapp.js"):
            with self.subTest(file=name):
                self.assertEqual(404, client.get("/library/workbench/" + name).status_code)

    def test_an_address_naming_no_library_goes_to_the_page_that_chooses_one(self):
        for startup in ("library.db", None):
            app, _home = web_client.app_for(self, startup=startup)
            reply = app.test_client().get("/workbench/")
            with self.subTest(startup=startup):
                self.assertEqual(302, reply.status_code)
                self.assertEqual("/?page=workbench", reply.headers["Location"])
        # A connected account's callback with no page of its own: its words go on, for the library chosen there.
        reply = app.test_client().get("/workbench/?connected=expired&service=google")
        self.assertEqual("/?connected=expired&service=google&page=workbench", reply.headers["Location"])

    def test_no_library_may_be_called_workbench(self):
        app, home = web_client.app_for(self)
        client = app.test_client()
        for name in ("workbench", "Workbench"):
            with self.subTest(name=name):
                reply = client.post("/library/api/databases/create", json={"db_name": name})
                self.assertEqual(400, reply.status_code, reply.get_data(as_text=True))
                self.assertFalse(os.path.exists(home.library(name + ".db")))
        self.assertIn('"workbench"', client.get("/library/api/rules").get_data(as_text=True),
                      "the page's New library dialog refuses it too (validate.js)")


if __name__ == "__main__":
    unittest.main()
