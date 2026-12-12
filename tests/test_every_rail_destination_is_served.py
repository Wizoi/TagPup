"""Every destination the rail names is an address that is served (docs/plans/workbench-cut-3-the-rail.md, cut 3a;
DECISIONS 2026-12-08, THE RAIL OF DESTINATIONS: no entry before its page exists).

The rail's entries are web/common/rail.js's RAIL_ENTRIES, one a line, and every one is an address of the one server
(DECISIONS 2026-12-11, FACES IS A PAGE OF TAGPUP): an entry naming a page is gone to under the library's address at that
page's path (rail.js PAGE_PATHS: TagPup's page at /<library>/, the Faces page at /<library>/faces/, the workbench at
/<library>/workbench/), which the server must serve as a page, its view (`#today`, `#tags`) read by a module of that
page; an entry naming a path is served as it is. From Status, which names no library, a page's address with none
(rail.js pageAddress) must still lead to a page: the server's choice of one. Asked through Flask's test client, in a
home of its own.
"""
import os
import re
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import web_client  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAIL = os.path.join(ROOT, "web", "common", "rail.js")
#: Each page's folder, where a view's hash must be read.
PAGE_FOLDERS = {page: os.path.join(ROOT, "web", page) for page in ("tagpup", "faces", "workbench")}
FIELD = re.compile(r"(\w+): (?:'([^']*)'|\"([^\"]*)\"|(true|false))")


def rail_source():
    with open(RAIL, encoding="utf-8") as handle:
        return handle.read()


def rail_entries():
    """RAIL_ENTRIES as {field: value} dicts, in the rail's order."""
    table = rail_source().split("export const RAIL_ENTRIES = Object.freeze([", 1)[1].split("]);", 1)[0]
    entries = []
    for line in table.splitlines():
        line = line.strip()
        if line.startswith("{"):
            entries.append({name: a or b or c for name, a, b, c in FIELD.findall(line)})
    return entries, table.count("id:")


def page_paths():
    """rail.js PAGE_PATHS: each page's path under a library's address."""
    table = rail_source().split("const PAGE_PATHS = Object.freeze({", 1)[1].split("})", 1)[0]
    return dict(re.findall(r"(\w+): '([^']*)'", table))


def reads_the_hash(page, hash_):
    """Does a module of `page`, other than the rail, name `hash_`?"""
    folder = PAGE_FOLDERS[page]
    for name in os.listdir(folder):
        if name.endswith(".js"):
            with open(os.path.join(folder, name), encoding="utf-8") as handle:
                if "'%s'" % hash_ in handle.read():
                    return True
    return False


class EveryRailDestinationIsServed(unittest.TestCase):
    def setUp(self):
        self.entries, ids = rail_entries()
        self.assertEqual(len(self.entries), ids, "an entry of RAIL_ENTRIES is not on a line of its own")
        self.assertGreaterEqual(len(self.entries), 4, "the table was not read")
        self.paths = page_paths()
        self.assertEqual({"tagpup", "faces", "workbench"}, set(self.paths), "PAGE_PATHS was not read")
        app, _home = web_client.app_for(self)
        self.client = app.test_client()

    def test_each_entry_is_a_page_of_the_library_or_a_path_the_server_serves(self):
        for entry in self.entries:
            with self.subTest(entry=entry["id"]):
                named = [kind for kind in ("path", "page") if entry.get(kind)]
                self.assertEqual(1, len(named), "an entry names a page or a path")
                address = entry.get("path") or "/library" + self.paths[entry["page"]]
                reply = self.client.get(address)
                self.assertEqual(200, reply.status_code, address)
                self.assertIn("text/html", reply.content_type)
                if not entry.get("hash"):
                    continue
                if entry["page"] == "workbench":
                    with open(os.path.join(ROOT, "web", "workbench", "views.js"), encoding="utf-8") as handle:
                        views = handle.read().split("export const VIEWS = {", 1)[1].split("};", 1)[0]
                    self.assertRegex(views, r"\b%s:" % entry["hash"].lstrip("#"), "the page has no view %s" % entry["hash"])
                else:
                    self.assertTrue(reads_the_hash(entry["page"], entry["hash"]),
                                    "no module of the %s page reads %s" % (entry["page"], entry["hash"]))

    def test_a_page_asked_on_no_library_leads_to_a_page(self):
        # Status names no library: with none opened in this browser, each page's address names none, and the server
        # answers with a page that has one or asks for one -- never a 404.
        for page, path in self.paths.items():
            with self.subTest(page=page):
                reply = self.client.get(path, follow_redirects=True)
                self.assertEqual(200, reply.status_code, path)
                self.assertIn("text/html", reply.content_type)


if __name__ == "__main__":
    unittest.main()
