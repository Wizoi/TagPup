"""A tag the owner types into a bulk edit, or into one photo's save, that the tree does not hold is a tag of the tree
once it is written; and one History's Undo puts back after its node was deleted is one again.

Every tag has an id (owner, 2026-10-10): a keyword with no node of the tag tree has no row in `photo_tags`, so it is on no
tag view, counted nowhere and not on the Tags page. The index makes the node of a keyword it reads (derived.make_nodes);
the single photo's editor asked the tree for one before its save, but Add to all selected did not, and six tags written
that way on 38 photos of a live library had no node (2026-12-03). The owner's writes now make it themselves
(tagging.give_nodes), and an undo gives the keywords it put back theirs (file_changes._undone_keywords_named, #4276).
The writes here are the page's, through their routes, on JPEGs made here whose rows are as the indexer makes them.
"""
import os
import shutil
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import page_writes  # noqa: E402
import photo_rows  # noqa: E402
import web_client  # noqa: E402

from tagpup.core.library import Library  # noqa: E402
from tagpup.store import db  # noqa: E402


class ATagTypedIntoABulkEdit(unittest.TestCase):
    def setUp(self):
        from PIL import Image

        app, self.home = web_client.app_for(self, "tagpup")
        self.client = app.test_client()
        self.library = Library(self.home.library("library.db"))
        folder = os.path.join(self.home.root, "Harbour Fair")
        os.makedirs(folder)
        self.photos = [os.path.join(folder, "p%d.jpg" % n) for n in range(3)]
        Image.new("RGB", (16, 12), (90, 110, 130)).save(self.photos[0], "JPEG")
        for photo in self.photos[1:]:
            shutil.copyfile(self.photos[0], photo)
        conn = db.connect(self.library.path)
        try:
            for photo in self.photos:
                photo_rows.add_read(conn, photo, {})
            conn.commit()
        finally:
            conn.close()

    def tree(self):
        """{tag: photos carrying it} as the Tags page reads the tree."""
        reply = self.client.get("/library/api/taxonomy/tree")
        self.assertEqual(200, reply.status_code, reply.data)
        return {node["tag"]: node["usage_count"] for node in reply.get_json()}

    def keyword_rows(self, tag):
        """How many photos the derived keyword rows say carry the node `tag`."""
        conn = db.connect(db.readonly_uri(self.library.path), uri=True)
        try:
            return conn.execute("SELECT COUNT(*) FROM photo_tags pt JOIN tag_taxonomy t ON t.id = pt.tag_id"
                                " WHERE t.tag = ?", (tag,)).fetchone()[0]
        finally:
            conn.close()

    def bulk(self, photos, add=(), remove=()):
        reply = self.client.post("/library/api/photos/write", json={
            "op": "tags", "changes": {photo: {"add": list(add), "remove": list(remove)} for photo in photos}})
        self.assertEqual(200, reply.status_code, reply.data)
        return reply.get_json()

    def test_a_new_tag_saved_on_one_photo_is_a_node(self):
        reply = self.client.post("/library/api/photos/write",
                                 json=page_writes.save(self.library, self.photos[0], tags=["Boats/Dinghy"]))
        self.assertEqual(200, reply.status_code, reply.data)
        self.assertEqual(1, self.tree().get("Boats/Dinghy"), self.tree())
        self.assertEqual(1, self.keyword_rows("Boats/Dinghy"))

    def test_a_tag_an_undo_puts_back_after_its_node_was_deleted_is_a_node_again(self):
        chosen = self.photos[:2]
        self.bulk(chosen, add=["Boats/Tall Ship"])
        self.bulk(chosen, remove=["Boats/Tall Ship"])
        taken_off = self.client.get("/library/api/history").get_json()["changes"][0]["id"]
        node = {n["tag"]: n["id"] for n in self.client.get("/library/api/taxonomy/tree").get_json()}["Boats/Tall Ship"]
        reply = self.client.post("/library/api/taxonomy/delete-confirm", json={"tag_id": node, "action": "remove"})
        self.assertEqual(200, reply.status_code, reply.data)
        self.assertNotIn("Boats/Tall Ship", self.tree())

        reply = self.client.post("/library/api/history/%d/undo" % taken_off, json={"apply": True})
        self.assertEqual(200, reply.status_code, reply.data)
        self.assertEqual(2, self.tree().get("Boats/Tall Ship"), self.tree())
        self.assertEqual(2, self.keyword_rows("Boats/Tall Ship"))

    def test_new_tags_written_to_a_selection_are_nodes_with_their_photos(self):
        chosen = self.photos[:2]
        reply = self.client.post("/library/api/photos/write", json={
            "op": "tags", "changes": {photo: {"add": ["Boats/Tall Ship", "Bunting"]} for photo in chosen}})
        self.assertEqual(200, reply.status_code, reply.data)

        tree = self.tree()
        self.assertEqual(2, tree.get("Boats/Tall Ship"), tree)
        self.assertIn("Boats", tree, "the level above is made too")
        self.assertEqual(2, tree.get("Bunting"), tree)
        self.assertEqual(2, self.keyword_rows("Boats/Tall Ship"))
        self.assertEqual(2, self.keyword_rows("Bunting"))

        # Written again to the third photo: the node is found, not made twice.
        reply = self.client.post("/library/api/photos/write", json={
            "op": "tags", "changes": {self.photos[2]: {"add": ["boats/tall ship"]}}})
        self.assertEqual(200, reply.status_code, reply.data)
        tree = self.tree()
        self.assertEqual(1, sum(1 for tag in tree if tag.lower() == "boats/tall ship"), tree)


if __name__ == "__main__":
    unittest.main()
