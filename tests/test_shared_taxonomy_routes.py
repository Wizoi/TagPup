"""The tag tree's routes, which the shared tag editor calls from every page (docs/ARCHITECTURE.md, phase 7.6): one
blueprint, registered by the factory, like the picker; an edit made through them is the library's, seen by any server
on it, and the rewrites the Faces page makes forget TagPup's cached scans of the photos they rewrote.
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import web_client  # noqa: E402

from tagpup.store import db, taxonomy  # noqa: E402
from tagpup.web import app as web  # noqa: E402
from tagpup.web import tagpup_routes, taxonomy_routes  # noqa: E402
from tagpup.runtime import Runtime  # noqa: E402

TREE_ROUTES = ("/api/taxonomy/tree", "/api/taxonomy/create", "/api/taxonomy/update",
               "/api/taxonomy/delete-check", "/api/taxonomy/delete-confirm", "/api/taxonomy/rename")


def routes_of(app):
    return {rule.rule: app.view_functions[rule.endpoint] for rule in app.url_map.iter_rules()}


class TheTreesRoutes(unittest.TestCase):
    def test_the_app_has_the_trees_routes_from_one_blueprint(self):
        found = routes_of(web.create_app(runtime=Runtime()))
        for route in TREE_ROUTES:
            self.assertIn(route, found, "the app does not serve %s" % route)
            self.assertEqual(taxonomy_routes.__name__, found[route].__module__, "%s is not the shared blueprint's" % route)

    def test_an_edit_is_the_librarys_seen_by_another_server_on_it(self):
        faces, home = web_client.app_for(self)
        tagpup = web.create_app(startup=faces.config["STARTUP_LIBRARY"], runtime=Runtime())
        tagpup.testing = True
        made = faces.test_client().post("/library/api/taxonomy/create",
                                        json={"name": "Places/Harbour", "parent_id": None, "has_face": 0})
        self.assertEqual(200, made.status_code, made.data)
        self.assertEqual("Places/Harbour", made.get_json()["tag"])
        for which, app in (("the server that made it", faces), ("another", tagpup)):
            tags = [node["tag"] for node in app.test_client().get("/library/api/taxonomy/tree").get_json()]
            self.assertIn("Places/Harbour", tags, which)

    def test_a_rename_from_the_tags_page_forgets_tagpups_scans(self):
        # TagPup's cached scans are the process's: a rename made from another page
        # rewrote the photos they describe as well.
        faces, _home = web_client.app_for(self)
        library = faces.config["STARTUP_LIBRARY"]
        client = faces.test_client()
        node = client.post("/library/api/taxonomy/create",
                           json={"name": "Places/Harbour", "parent_id": None, "has_face": 0}).get_json()
        cache = tagpup_routes.folders.of(library)
        self.addCleanup(tagpup_routes.folders.forget, library)
        cache.put("D:/Library/2020", {"d:/library/2020/a.jpg": {"tags": ["Places/Harbour"]}})

        renamed = client.post("/library/api/taxonomy/rename", json={"tag_id": node["id"], "new_name": "Quay"})

        self.assertEqual(200, renamed.status_code, renamed.data)
        self.assertEqual(0, renamed.get_json()["photos_affected"])
        self.assertIsNone(cache.get("D:/Library/2020"), "TagPup's scan still says what the photos held")

    def test_a_refusal_is_the_shape_both_pages_read(self):
        faces, _home = web_client.app_for(self)
        reply = faces.test_client().post("/library/api/taxonomy/create", json={"name": "Places|Harbour"})
        self.assertEqual(400, reply.status_code)
        self.assertEqual(False, reply.get_json()["success"])


class TheFacesPagesRewritesForgetTagPupsScans(unittest.TestCase):
    """The Faces page's tag merge, person rename and tag delete rewrite photos, as the tree's rename does; TagPup's cached scans of the
    library went on describing them as they were.

    Lifted: four tests (a merge applied, a merge not applied, a person rename, and a source-text test that the modules call one
    helper). Mutations, each failing here: a merge or a person rename that does not forget; a dry run that does. They cited no
    finding numbers."""

    def test_each_rewrite_forgets_them_and_a_dry_run_does_not(self):
        faces, _home = web_client.app_for(self)
        library = faces.config["STARTUP_LIBRARY"]
        client, cache = faces.test_client(), tagpup_routes.folders.of(library)
        self.addCleanup(tagpup_routes.folders.forget, library)
        db.write_with_connection(library.path, lambda conn: taxonomy.add_node(conn, "People/Hazel Brookmire", root_has_face=1),
                                 label="a person")
        harbour = client.post("/library/api/taxonomy/create", json={"name": "Places/Harbour"}).get_json()["id"]

        def held():
            cache.put("D:/Library/2020", {"d:/library/2020/a.jpg": {"tags": ["Places/Harbour"]}})
            return cache.get("D:/Library/2020") is not None

        merge = {"from": "Places/Harbour", "into": "Places/Quay"}
        for what, post in (
                ("a merge applied", lambda: client.post("/library/api/tags/merge", json=dict(merge, apply=True))),
                ("a person rename", lambda: client.post("/library/api/person/rename",
                                                        json={"old_name": "Hazel Brookmire", "new_name": "Hazel Quillane"})),
                ("a delete", lambda: client.post("/library/api/taxonomy/delete-confirm",
                                                 json={"tag_id": harbour, "action": "remove"}))):
            self.assertTrue(held())
            reply = post()
            self.assertEqual(200, reply.status_code, (what, reply.data))
            self.assertIsNone(cache.get("D:/Library/2020"), "%s: TagPup's scan still says what the photos held" % what)
        self.assertTrue(held())
        self.assertEqual(200, client.post("/library/api/tags/merge", json=merge).status_code)
        self.assertIsNotNone(cache.get("D:/Library/2020"), "a dry run forgot the scans")


class TheSharedStylesheets(unittest.TestCase):
    def test_each_page_is_served_the_editors_look(self):
        app, _home = web_client.app_for(self)
        reply = app.test_client().get("/library/common/tag-editor.css")
        self.assertEqual(200, reply.status_code)
        self.assertEqual("text/css", reply.mimetype)
        self.assertIn("no-store", reply.headers["Cache-Control"])
        self.assertEqual(404, app.test_client().get("/library/common/..%2Fstyle.css").status_code)


class ARefusedResultIsAnsweredAsItsKind(unittest.TestCase):
    """A refusal that is not a plain one keeps its status through the Faces page's tag merge (#2764)."""

    def merge_refused(self, kind):
        from unittest import mock

        from tagpup.core.result import CONFIRM, Result
        from tagpup.services import tags as tags_service
        faces, _home = web_client.app_for(self)
        result = Result()
        result.refuse("Not now.", kind, ways=["password"] if kind == CONFIRM else None)
        with mock.patch.object(tags_service, "merge", return_value=result):
            return faces.test_client().post("/library/api/tags/merge", json={"from": "A/B", "into": "A/C"})

    def test_a_confirm_refusal_that_says_no_ways_cannot_be_made(self):
        from tagpup.core.result import CONFIRM, Result
        with self.assertRaises(ValueError):
            Result.refusing("Not now.", CONFIRM)
        self.assertEqual([], Result.refusing("Not now.", CONFIRM, ways=[]).details["ways"], "none to offer is a way too")

    def test_each_kind_of_refusal_is_answered_as_its_row_says(self):
        from tagpup.web import responses
        for kind, (status, said) in responses.STATUS.items():
            with self.subTest(kind):
                reply = self.merge_refused(kind)
                self.assertEqual(status, reply.status_code)
                self.assertEqual("Not now.", reply.get_json()["error"])
                for key in said:
                    self.assertTrue(reply.get_json()[key])


if __name__ == "__main__":
    unittest.main()
