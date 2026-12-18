"""tagpup.web: what every app does alike, through Flask's test client.

The library a URL names, the picker every page shares, each page's own files (Browse's and the Faces page's), the
refusal of a request from anywhere but this machine, one process answering each door on its port, and the requests
log. Each was a copy in each of the two old servers, and then in each of two apps, TagPup's and the Faces page's, until the
Faces page joined TagPup (DECISIONS 2026-12-11).

Lifted: test_a_mistyped_library_is_not_created and test_multiple_databases (the library a URL names, made by Create,
read through its prefix; the folder-index flow stayed with test_database_context_isolation). Mutation: dropping
web/libraries.py's listing of the data folder in resolve() fails the 404 tests below.
"""
import gc
import json
import os
import re
import sys
import tempfile
import unittest
import uuid
from unittest import mock
from urllib.parse import urljoin

from werkzeug.test import Client

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import own_home  # noqa: E402
import web_client  # noqa: E402
from face_rows import add_face, add_people  # noqa: E402

from tagpup import config as tagpup_config  # noqa: E402
from tagpup.core.library import Library  # noqa: E402
from tagpup.logs import REQUESTS  # noqa: E402
from tagpup.store import db as tagpup_db  # noqa: E402
from tagpup.store.taxonomy import TagTaxonomy  # noqa: E402
from tagpup.web import app as web  # noqa: E402
from tagpup.web import security  # noqa: E402
from tagpup.web import state  # noqa: E402
from tagpup.runtime import Runtime  # noqa: E402


def which_library(app):
    """A route of the test's own, so a test can ask any app which library a request was served from."""
    @app.get("/api/which-library")
    def which():
        return {"path": state.require().path}
    return app.test_client()


class TheLibraryAUrlNames(unittest.TestCase):
    def setUp(self):
        self.app, self.home = web_client.app_for(self)
        self.client = self.app.test_client()

    def test_the_first_part_of_the_url_names_the_library(self):
        reply = self.client.get("/library/api/databases")
        self.assertEqual(200, reply.status_code)
        self.assertIn("library", reply.get_json()["databases"])

    def test_a_name_that_is_no_library_is_404_and_makes_none(self):
        """A typo in the address bar once made an empty library, which then sat in the library list."""
        name = "no_such_library_" + uuid.uuid4().hex[:8]
        for path in ("/%s/api/tags" % name, "/%s/faces/" % name):
            reply = self.client.get(path)
            self.assertEqual(404, reply.status_code, path)
            self.assertIn(b"There is no library called " + name.encode(), reply.data)
        self.assertFalse(os.path.exists(self.home.library(name + ".db")), "a library was created by a typo")

    def test_a_name_that_reaches_outside_the_data_folder_is_404_and_opens_nothing(self):
        """A page the owner opens can embed <img src="http://localhost:8090/..%5Coutside/">: the name was joined into a path
        unchecked and the file it reached was opened and migrated before any guard ran. A share's name made the PC look
        it up (#4292). Only a library the data folder lists is a library."""
        outside = os.path.join(self.home.root, "outside.db")
        open(outside, "wb").close()
        looked = []
        real_exists = os.path.exists

        def exists(path):
            if str(path).startswith(("\\\\", "//")):
                looked.append(path)
                return False
            return real_exists(path)

        names = ("..\\outside", "..%5Coutside", os.path.splitext(outside)[0],
                 "\\\\fileserver\\share\\outside", "%5C%5Cfileserver%5Cshare%5Coutside")
        with mock.patch("os.path.exists", side_effect=exists):
            for name in names:
                reply = self.client.get("/%s/api/tags" % name)
                self.assertEqual(404, reply.status_code, name)
        self.assertEqual(0, os.path.getsize(outside), "a file outside the data folder was opened as a library")
        self.assertEqual([], looked, "a share was looked up for a library's name")

    def test_asking_who_the_people_roots_are_creates_nothing(self):
        created = self.home.library("no_such_library_" + uuid.uuid4().hex[:8] + ".db")
        self.assertIn("people", TagTaxonomy(db_path=created).people_roots())
        self.assertFalse(os.path.exists(created))

    def test_the_library_served_is_the_one_named_and_the_startup_file_wherever_it_lives(self):
        client = which_library(self.app)
        for name in ("library", "regatta"):
            open(self.home.library(name + ".db"), "ab").close()
            reply = client.get("/%s/api/which-library" % name)
            self.assertEqual(Library(self.home.library(name + ".db")), Library(reply.get_json()["path"]), name)
        # A server started on a library outside data/ serves that file, not an empty namesake made in data/.
        elsewhere = os.path.join(self.home.root, "elsewhere", "harbour.db")
        os.makedirs(os.path.dirname(elsewhere))
        open(elsewhere, "wb").close()
        app = web.create_app(startup=Library(elsewhere), runtime=Runtime())
        app.testing = True
        client = which_library(app)
        for url in ("/api/which-library", "/harbour/api/which-library"):
            reply = client.get(url)
            self.assertEqual(Library(elsewhere), Library(reply.get_json()["path"]), url)
        self.assertFalse(os.path.exists(self.home.library("harbour.db")), "an empty namesake was made in data/")

    def test_a_created_library_has_its_schema_and_is_routed_by_its_prefix_apart_from_the_others(self):
        # A server started on a test library serves and makes test libraries (test_x.db for x).
        app, home = web_client.app_for(self, startup="test_multiple_db_startup.db")
        client = app.test_client()
        code_folder = tempfile.mkdtemp(prefix="tagpup_code_folder_")
        self.addCleanup(own_home.remove, code_folder)
        with mock.patch.object(tagpup_config, "CODE_ROOT", code_folder):
            self.assertIn("multiple_db_startup", client.get("/api/databases").get_json()["databases"])
            for name in ("created_db_1", "created_db_2"):
                reply = client.post("/api/databases/create", json={"db_name": name})
                self.assertEqual((200, name), (reply.status_code, reply.get_json()["db_name"]), reply.data)
                self.assertIn(name, client.get("/api/databases").get_json()["databases"])
            self.assertEqual(404, client.post("/api/databases/select", json={"db_name": "x"}).status_code)
            self.assertEqual([], os.listdir(code_folder), "creating a library wrote beside the code")
            self.assertEqual(["data"], os.listdir(home.root), "creating a library wrote a file in the home")
        paths = {name: os.path.join(home.data, "test_%s.db" % name) for name in ("created_db_1", "created_db_2")}
        conn = tagpup_db.connect(tagpup_db.readonly_uri(paths["created_db_1"]), uri=True)
        tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        conn.close()
        self.assertLessEqual({"photos", "faces", "tag_taxonomy"}, tables)
        # One person in each; each prefix answers with its own library's.
        for number, (name, path) in enumerate(paths.items(), 1):
            person = ("Alice", "Bob")[number - 1]
            conn = tagpup_db.connect(path)
            conn.execute("INSERT INTO photos (path, mtime, size) VALUES (?, ?, ?)", ("C:/photo.jpg", 1.0, 100))
            add_people(conn, "C:/photo.jpg", [person])
            add_face(conn, "C:/photo.jpg", box="[]", name=person)
            conn.commit()
            conn.close()
        self.assertEqual(["Alice"], [each["name"] for each in client.get("/created_db_1/api/people").get_json()])
        self.assertEqual(["Bob"], [each["name"] for each in client.get("/created_db_2/api/people").get_json()])

    def test_a_created_library_is_not_left_open(self):
        """Creating a library opened it for its schema and never closed it: on Windows it could not be moved or
        deleted until a garbage-collection pass. Collection is off here, so the old behaviour fails every time."""
        was_enabled = gc.isenabled()
        gc.disable()
        try:
            self.assertEqual(200, self.client.post("/library/api/databases/create", json={"db_name": "second"}).status_code)
            try:
                os.remove(self.home.library("second.db"))
            except PermissionError:
                self.fail("the new library is still held open by the server")
        finally:
            if was_enabled:
                gc.enable()

    def test_a_request_naming_none_goes_to_the_startup_library(self):
        self.assertEqual(200, self.client.get("/api/databases").status_code)

    def test_a_bare_page_request_is_sent_to_the_startup_librarys_page(self):
        reply = self.client.get("/?mode=faces")
        self.assertEqual(302, reply.status_code)
        self.assertEqual("/library/?mode=faces", reply.headers["Location"])

    def test_a_library_is_made_by_create_and_never_by_a_typo(self):
        reply = self.client.post("/library/api/databases/create", json={"db_name": "second"})
        self.assertEqual(200, reply.status_code, reply.data)
        self.assertTrue(os.path.exists(self.home.library("second.db")))
        self.assertEqual(200, self.client.get("/second/api/databases").status_code)

    def test_a_pages_name_is_refused_as_a_library(self):
        reply = self.client.post("/library/api/databases/create", json={"db_name": "api"})
        self.assertEqual(400, reply.status_code)
        # The shape every page reads: the Faces page reads data.success on every reply.
        self.assertEqual(False, reply.get_json()["success"])
        self.assertIn("error", reply.get_json())

    def test_a_json_reply_is_never_kept_by_the_browser(self):
        reply = self.client.get("/library/api/databases")
        self.assertIn("no-store", reply.headers["Cache-Control"])


class ThePage(unittest.TestCase):
    def test_browse_and_the_faces_page_are_each_served_with_their_own_files_uncached(self):
        """One app: Browse at a library's address, the Faces page at its /faces/, each asking for its files relative to
        itself, so each is served its own main.js and style.css and the shared modules under its own address."""
        client = web_client.app_for(self)[0].test_client()
        for page, folder in (("/library/", "tagpup"), ("/library/faces/", "faces")):
            with self.subTest(page=page):
                reply = client.get(page)
                self.assertEqual(200, reply.status_code)
                with open(os.path.join(tagpup_config.CODE_ROOT, "web", folder, "index.html"), "rb") as handle:
                    self.assertEqual(handle.read(), reply.data)
                self.assertIn("no-store", reply.headers["Cache-Control"])
                for name in ("main.js", "style.css"):
                    reply = client.get(urljoin(page, name))
                    self.assertEqual(200, reply.status_code, name)
                    with open(os.path.join(tagpup_config.CODE_ROOT, "web", folder, name), "rb") as handle:
                        self.assertEqual(handle.read(), reply.data, "%s%s is not the page's own" % (page, name))
                for name in ("api", "library", "paths", "vocabulary"):
                    self.assertEqual(200, client.get(urljoin(page, "common/%s.js" % name)).status_code, name)

    def test_each_page_wears_its_own_tab_icon_and_the_icons_are_served_uncached(self):
        """Browse and the Faces page wear TagPup's .ico and Status its own (tools/make_icons.py), and the server sends it
        , the sprite (web/common/icons.js) and the header's dog tag picture (web/common/chrome.js) relative to the page, never cached; a name that is not one is not found."""
        icons = os.path.join(tagpup_config.CODE_ROOT, "web", "common", "icons")
        client = web_client.app_for(self)[0].test_client()
        for page, ico in (("/library/", "tagpup.ico"), ("/library/faces/", "tagpup.ico"), ("/activity/", "status.ico")):
            html = client.get(page).get_data(as_text=True)
            self.assertEqual(["common/icons/" + ico], re.findall(r'<link rel="icon" href="([^"]+)"', html), page)
            for name, mimetype in ((ico, "image/x-icon"), ("icons.svg", "image/svg+xml"), ("tagpup-mark.png", "image/png")):
                reply = client.get(urljoin(page, "common/icons/" + name))
                self.assertEqual((200, mimetype), (reply.status_code, reply.mimetype), page + name)
                self.assertIn("no-store", reply.headers["Cache-Control"], name)
                with open(os.path.join(icons, name), "rb") as handle:
                    self.assertEqual(handle.read(), reply.data, name)
            for bad in ("icons/..%2Ficons.svg", "icons/none.png", "icons/a.b.svg", "icons/none.svg", "fonts/icons.svg",
                        "icons/IBMPlexSans-Regular.woff2"):
                self.assertEqual(404, client.get(page + "common/" + bad).status_code, page + bad)


class ThePhonesPage(unittest.TestCase):
    """The phone's page beside TagPup's (docs/plans/phone-viewer.md): mobile.html, its style, and the manifest that
    lets the phone keep it on its home screen, each under the library's URL as the desktop page is."""

    FILES = {"mobile.html": "text/html", "mobile.css": "text/css", "manifest.webmanifest": "application/manifest+json",
             "mobile-icon-192.png": "image/png", "mobile-icon-512.png": "image/png",
             "mobile-icon-maskable-512.png": "image/png"}

    def setUp(self):
        self.app, _home = web_client.app_for(self)
        self.client = self.app.test_client()

    def test_each_file_is_served_uncached_as_what_it_is(self):
        for name, mimetype in self.FILES.items():
            reply = self.client.get("/library/" + name)
            self.assertEqual(200, reply.status_code, name)
            self.assertEqual(mimetype, reply.mimetype, name)
            self.assertIn("no-store", reply.headers["Cache-Control"], name)
            with open(os.path.join(tagpup_config.CODE_ROOT, "web", "tagpup", name), "rb") as handle:
                self.assertEqual(handle.read(), reply.data, name)
        self.assertEqual(200, self.client.get("/library/mobile.js").status_code)

    def test_the_faces_page_has_no_phone_page_of_its_own(self):
        for name in self.FILES:
            self.assertEqual(404, self.client.get("/library/faces/" + name).status_code, name)

    def test_a_bare_phone_page_is_sent_to_the_startup_librarys_phone_page(self):
        for name in ("mobile.html", "mobile.css", "manifest.webmanifest"):
            reply = self.client.get("/" + name)
            self.assertEqual((302, "/library/" + name), (reply.status_code, reply.headers["Location"]), name)

    def test_the_manifest_is_a_page_file_and_not_a_library_name(self):
        app, _home = web_client.app_for(self, startup=None)
        reply = app.test_client().get("/manifest.webmanifest")
        self.assertEqual(200, reply.status_code, reply.data[:80])
        self.assertEqual("application/manifest+json", reply.mimetype)

    def test_the_manifest_and_the_page_wear_the_themes_colours(self):
        """background_color and theme_color are the theme's --bg-primary and --bg-secondary (web/common/theme.css), and
        mobile.html's theme-color meta is the second: one palette, so the app's frame is not a different dark."""
        web = os.path.join(tagpup_config.CODE_ROOT, "web")
        with open(os.path.join(web, "common", "theme.css"), encoding="utf-8") as handle:
            css = handle.read()
        with open(os.path.join(web, "tagpup", "mobile.html"), encoding="utf-8") as handle:
            html = handle.read()
        primary = re.search(r"--bg-primary:\s*(#[0-9a-fA-F]+)", css).group(1)
        secondary = re.search(r"--bg-secondary:\s*(#[0-9a-fA-F]+)", css).group(1)
        manifest = json.loads(self.client.get("/library/manifest.webmanifest").data)
        self.assertEqual((primary, secondary), (manifest["background_color"], manifest["theme_color"]))
        meta = re.search(r'<meta name="theme-color" content="([^"]+)"', html).group(1)
        self.assertEqual(secondary, meta)

    def test_the_manifest_keeps_the_phone_on_the_library_it_was_added_from(self):
        """Its start address is relative, so a page added to the home screen from /<library>/ opens that library's page;
        the scope is the site, so every library's phone page (the picker goes to another) stays in the app; each icon
        it names is there."""
        url = "/library/manifest.webmanifest"
        manifest = json.loads(self.client.get(url).data)
        self.assertEqual("/library/mobile.html", urljoin(url, manifest["start_url"]))
        self.assertEqual("/", urljoin(url, manifest["scope"]))
        for other in ("/library/mobile.html", "/another/mobile.html"):
            self.assertTrue(other.startswith(urljoin(url, manifest["scope"])), other)
        self.assertEqual(200, self.client.get(urljoin(url, manifest["start_url"])).status_code)
        self.assertEqual(["192x192", "512x512", "512x512"], [icon["sizes"] for icon in manifest["icons"]])
        self.assertEqual(["any", "any", "maskable"], [icon.get("purpose", "any") for icon in manifest["icons"]])
        for icon in manifest["icons"]:
            reply = self.client.get(urljoin(url, icon["src"]))
            self.assertEqual((200, "image/png"), (reply.status_code, reply.mimetype), icon["src"])


class ThePagesModules(unittest.TestCase):
    """A page is ES modules: its own beside index.html, and the shared ones in
    web/common/, which every page imports as common/<name>.js relative to itself."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix="tagpup_code_")
        self.addCleanup(folder.cleanup)
        self.root = folder.name
        self.page = os.path.join(self.root, "web", "tagpup")
        os.makedirs(self.page)
        os.makedirs(os.path.join(self.root, "web", "common"))
        for folder, name, text in ((self.page, "index.html", "<html></html>"),
                                   (self.page, "main.js", "import './common/api.js';"),
                                   (os.path.join(self.root, "web", "common"), "api.js", "export const api = {};"),
                                   (self.root, "secret.js", "not a page's")):
            with open(os.path.join(folder, name), "w", encoding="utf-8") as handle:
                handle.write(text)
        self.app, _home = web_client.app_for(self, pages=self.page)
        self.client = self.app.test_client()

    def test_a_pages_module_is_served_as_a_script_uncached(self):
        for url, text in (("/library/main.js", b"import './common/api.js';"),
                          ("/library/common/api.js", b"export const api = {};")):
            reply = self.client.get(url)
            self.assertEqual(200, reply.status_code, url)
            self.assertEqual(text, reply.data, url)
            self.assertEqual("application/javascript", reply.mimetype, url)
            self.assertIn("no-store", reply.headers["Cache-Control"], url)

    def test_a_module_that_is_not_there_is_not_found(self):
        self.assertEqual(404, self.client.get("/library/missing.js").status_code)
        self.assertEqual(404, self.client.get("/library/common/main.js").status_code)

    def test_nothing_outside_the_folders_is_reached(self):
        for url in ("/library/..%2Fsecret.js", "/library/common/..%2F..%2Fsecret.js",
                    "/library/main.backup.js", "/library/common/%2E%2E.js"):
            self.assertEqual(404, self.client.get(url).status_code, url)

    def test_a_page_opened_without_a_library_still_finds_the_shared_modules(self):
        # At / the page imports /common/api.js: `common` names no library (tagpup.core.library.ROUTES).
        app, _home = web_client.app_for(self, startup=None, pages=self.page)
        reply = app.test_client().get("/common/api.js")
        self.assertEqual(200, reply.status_code)
        self.assertEqual(b"export const api = {};", reply.data)


class OnlyThisMachine(unittest.TestCase):
    def setUp(self):
        self.app, _home = web_client.app_for(self)
        self.client = self.app.test_client()

    def test_another_host_is_refused(self):
        reply = self.client.get("/library/api/databases", headers={"Host": "photos.example.com"})
        self.assertEqual(403, reply.status_code)

    def test_a_page_from_elsewhere_is_refused(self):
        reply = self.client.get("/library/api/databases", headers={"Origin": "http://evil.example"})
        self.assertEqual(403, reply.status_code)

    def test_this_machine_is_answered_under_each_of_its_names(self):
        for host in ("localhost:8080", "127.0.0.1", "[::1]:8080"):
            reply = self.client.get("/library/api/databases", headers={"Host": host, "Origin": "http://" + host})
            self.assertEqual(200, reply.status_code, host)


class OneProcessItsDoors(unittest.TestCase):
    def test_each_port_reaches_its_own_door_and_every_page_is_at_the_local_one(self):
        """One process, as tagpup_web.main serves it: this PC's door on its port, the remote door on its own; both pages
        at this PC's, and no page at the remote door for no one signed in."""
        local, home = web_client.app_for(self)
        remote = web.create_app(startup=Library(home.library("library.db")), runtime=Runtime(), door=security.REMOTE_DOOR)
        remote.testing = True
        both = Client(web.by_port({8090: local, 8091: remote}))
        for page, folder in (("/library/", "tagpup"), ("/library/faces/", "faces")):
            reply = both.get(page, environ_overrides={"SERVER_PORT": "8090"})
            self.assertEqual(200, reply.status_code, page)
            with open(os.path.join(tagpup_config.CODE_ROOT, "web", folder, "index.html"), "rb") as handle:
                self.assertEqual(handle.read(), reply.data, page)
            self.assertNotEqual(200, both.get(page, environ_overrides={"SERVER_PORT": "8091"}).status_code, page)
        self.assertEqual(404, both.get("/library/", environ_overrides={"SERVER_PORT": "9999"}).status_code)


class TheRequestsLog(unittest.TestCase):
    def setUp(self):
        self.app, _home = web_client.app_for(self)

    def test_a_slow_request_is_logged_with_its_time(self):
        original = web.SLOW_REQUEST_SECONDS
        web.SLOW_REQUEST_SECONDS = 0.0
        self.addCleanup(setattr, web, "SLOW_REQUEST_SECONDS", original)
        with self.assertLogs(REQUESTS, level="WARNING") as logged:
            self.app.test_client().get("/library/api/databases")
        self.assertRegex(logged.output[0], r"slow: GET /library/api/databases took \d")

    def test_a_request_that_fails_is_logged_with_its_traceback(self):
        @self.app.get("/api/boom")
        def boom():
            raise RuntimeError("the disk fell over")

        self.app.testing = False   # else the test client raises instead of answering 500
        with self.assertLogs(REQUESTS, level="ERROR") as logged:
            reply = self.app.test_client().get("/library/api/boom")
        self.assertEqual(500, reply.status_code)
        self.assertIn("the disk fell over", "\n".join(logged.output))


if __name__ == "__main__":
    unittest.main()
