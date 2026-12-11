"""Every destination the rail names is an address that is served (docs/plans/workbench-cut-3-the-rail.md, cut 3a;
DECISIONS 2026-12-08, THE RAIL OF DESTINATIONS: no entry before its page exists).

The rail's entries are web/common/rail.js's RAIL_ENTRIES, one a line. An entry naming an app's page is gone to at the
address /api/apps gives for that app on this library, which that app must serve as a page, its view (`#today`) read by
a module of that page; an entry naming a path is served alike by both apps; an entry naming a page (the workbench's
Settings) is served by both apps under the library's address, its hash a view of that page's views.js. Each app is asked through Flask's test client,
in a home of its own, told both ports as the launcher tells it.
"""
import os
import re
import sys
import unittest
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import web_client  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAIL = os.path.join(ROOT, "web", "common", "rail.js")
#: Where the launcher puts each app (tagpup_web.PORTS' shape): what /api/apps is told.
PORTS = {"tagpup": 8090, "tuner": 8080}
#: Each app's page folder, where a view's hash must be read.
PAGE_FOLDERS = {"tagpup": os.path.join(ROOT, "web", "tagpup"), "tuner": os.path.join(ROOT, "web", "tuner")}
FIELD = re.compile(r"(\w+): (?:'([^']*)'|\"([^\"]*)\"|(true|false))")


def rail_entries():
    """RAIL_ENTRIES as {field: value} dicts, in the rail's order."""
    with open(RAIL, encoding="utf-8") as handle:
        text = handle.read()
    table = text.split("export const RAIL_ENTRIES = Object.freeze([", 1)[1].split("]);", 1)[0]
    entries = []
    for line in table.splitlines():
        line = line.strip()
        if line.startswith("{"):
            entries.append({name: a or b or c for name, a, b, c in FIELD.findall(line)})
    return entries, table.count("id:")


def reads_the_hash(app, hash_):
    """Does a module of `app`'s page, other than the rail, name `hash_`?"""
    folder = PAGE_FOLDERS[app]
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

    def client(self, kind):
        app, _home = web_client.app_for(self, kind)
        app.config["PORTS"] = dict(PORTS)
        return app.test_client()

    def test_each_entry_is_an_app_page_or_a_path_both_apps_serve(self):
        clients = {kind: self.client(kind) for kind in PORTS}
        for asking, client in clients.items():
            urls = client.get("/library/api/apps").get_json()["apps"]
            for entry in self.entries:
                with self.subTest(page=asking, entry=entry["id"]):
                    named = [kind for kind in ("app", "path", "page") if entry.get(kind)]
                    self.assertEqual(1, len(named), "an entry names an app, a path or a page")
                    if entry.get("page"):
                        reply = client.get("/library/%s/" % entry["page"])
                        self.assertEqual(200, reply.status_code, entry["page"])
                        self.assertIn("text/html", reply.content_type)
                        with open(os.path.join(ROOT, "web", entry["page"], "views.js"), encoding="utf-8") as handle:
                            views = handle.read().split("export const VIEWS = {", 1)[1].split("};", 1)[0]
                        self.assertRegex(views, r"\b%s:" % entry["hash"].lstrip("#"), "the page has no view %s" % entry["hash"])
                        continue
                    if entry.get("path"):
                        reply = client.get(entry["path"])
                        self.assertEqual(200, reply.status_code, entry["path"])
                        self.assertIn("text/html", reply.content_type)
                        continue
                    self.assertIn(entry["app"], urls, "/api/apps names no %s" % entry["app"])
                    address = urllib.parse.urlsplit(urls[entry["app"]])
                    self.assertEqual(PORTS[entry["app"]], address.port)
                    reply = clients[entry["app"]].get(address.path)
                    self.assertEqual(200, reply.status_code, address.path)
                    self.assertIn("text/html", reply.content_type)
                    if entry.get("hash"):
                        self.assertTrue(reads_the_hash(entry["app"], entry["hash"]),
                                        "no module of %s's page reads %s" % (entry["app"], entry["hash"]))

    def test_a_page_on_no_library_is_told_each_apps_page_on_none(self):
        # Status names no library: it asks the site's /api/apps, and each app's page on none opens the one remembered.
        urls = self.client("tuner").get("/api/apps").get_json()["apps"]
        self.assertEqual({"tagpup": "http://localhost:8090/", "tuner": "http://localhost:8080/"}, urls)


if __name__ == "__main__":
    unittest.main()
