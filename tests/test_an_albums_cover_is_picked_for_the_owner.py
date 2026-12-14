"""Picked for you (Views, V50; docs/plans/albums.md, cut 3): the admin's album's photos best first for its cover and its
header, both in one answer of GET /api/albums/suggest, and Publish at the remote door, each test in a home of its own
through Flask's test client. The photo with three faces the detector is sure of, sharp and bright, comes first with its
reason; a header's wide photo first; the sample scored once and the thumbnail cache's shard listed once for both; the
prompt's vector made once, after the answer, by the Suggest model through the runtime and kept beside the collections
file, never again; the answer never waits for the model to load; the album's photos on a share that is away (no
thumbnail kept) and a library with no photo vectors still answer, and ask no model; the graphics card held by an index
cuts the making short and nothing is kept; a prompt file left half written is none kept and made again; a photo with
the hidden tag is never suggested; Publish writes the top suggestion as the album's choice, once, keeps what the owner
chose, and picks for a cover sent as null; two tabs asking Pick again get one answer and one prompt made; an album of
thousands scores at most 200, spread over its days. Rows are seeded as the indexer stores them; the model is a
stand-in; fictional names only.
"""
import os
import random
import sys
import threading
import time
import unittest
from unittest import mock

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_a_person_keeps_collections import Collections  # noqa: E402
from test_the_remote_door import REMOTE, SIGNED  # noqa: E402

import face_rows  # noqa: E402
import photo_rows  # noqa: E402

from tagpup import config  # noqa: E402
from tagpup.files import images, thumbs  # noqa: E402
from tagpup.ml import gpu  # noqa: E402
from tagpup.runtime import Runtime  # noqa: E402
from tagpup.services import albums, collections, thumbnails  # noqa: E402
from tagpup.services import settings as library_settings  # noqa: E402
from tagpup.store import db  # noqa: E402
from tagpup.store import embeddings as store_embeddings  # noqa: E402

DIM = 8
JULY = {"EXIF:DateTimeOriginal": "2021:07:04 15:00:00"}
AUGUST = {"EXIF:DateTimeOriginal": "2021:08:09 11:00:00"}


def axis(n):
    vector = np.zeros(DIM, dtype=np.float32)
    vector[n] = 1.0
    return vector


class Clip:
    """Suggest's CLIP model as the runtime builds it, stood in for: the prompt's words to axis 0, each asked kept."""

    def __init__(self, device=None):
        self.device = device
        self.prompts = []
        self.loading = None   # an Event the model's load waits on, when a test holds it

    def embed_text(self, text):
        if self.loading is not None:
            assert self.loading.wait(10), "the test never let the model load"
        self.prompts.append(text)
        return axis(0).tolist()


class AnAlbumsCoverIsPickedForTheOwner(Collections):
    def setUp(self):
        self.card_folder = None
        self.clip = Clip()
        super().setUp()
        self.party = os.path.join(self.home.root, "Party")
        noisy = random.Random(7)
        sharp = Image.new("L", (400, 300))
        sharp.putdata([noisy.choice((90, 140, 190)) for _ in range(400 * 300)])
        wide = Image.new("L", (900, 300))
        wide.putdata([noisy.choice((90, 140, 190)) for _ in range(900 * 300)])
        self.party_ids = {
            "cake": self.photo_at("Party/cake.jpg", sharp.convert("RGB"), JULY, vector=axis(0)),
            "candles": self.photo_at("Party/candles.jpg", Image.new("RGB", (400, 300), (12, 12, 12)), JULY,
                                     vector=axis(1)),
            "lawn": self.photo_at("Party/lawn.jpg", wide.convert("RGB"), AUGUST,
                                  vector=axis(2)),
        }
        conn = db.connect(self.library.path)
        try:
            cake = os.path.join(self.party, "cake.jpg")
            for left in (10, 140, 270):
                face_rows.add_face(conn, cake, box=(left, 60, left + 100, 160), prob=0.95)
            candles = os.path.join(self.party, "candles.jpg")
            face_rows.add_face(conn, candles, box=(10, 10, 110, 110), prob=0.55)   # one the detector is unsure of
            face_rows.add_face(conn, candles, box=(200, 10, 300, 110), prob=0.99, excluded=1,
                               excluded_reason="not a person")
            conn.commit()
        finally:
            conn.close()
        self.album = self.made(self.warden, "Party days")
        self.assertEqual(1, self.post(self.warden, "/add", {"id": self.album, "folder": self.party})[1]["added"])
        self.assertEqual(1, self.post(self.warden, "/add", {"id": self.album,
                                                             "photos": [self.ids["Shore/vault.jpg"]]})[1]["added"])
        self.assertIsNone(library_settings.change(self.library, {library_settings.HIDDEN_TAG: "Private"}).refused)
        self.addCleanup(self.prompt_settled)

    def prompt_settled(self):
        """The prompt's vector made, or given up, by the thread an ask started (albums._make_prompt_later)."""
        maker = albums._prompt_maker
        if maker is not None:
            maker.join(10)
            self.assertFalse(maker.is_alive(), "the prompt's thread ended")

    def app(self, *args, **kwargs):
        # The process's models as the runtime builds them, CLIP stood in for: no test loads a model.
        self.runtime = Runtime(build_clip=lambda settings: self.clip, build_faces=lambda settings: mock.Mock(),
                               card=self.card())
        return super().app(*args, **kwargs)

    def card(self):
        """The process's turn on the graphics card, in a folder of the test's own (never this PC's)."""
        if self.card_folder is None:
            self.card_folder = os.path.join(self.home.root, "card")
            self.server_card = gpu.Card(self.card_folder, poll=0.02, yield_poll=0.02)
            self.addCleanup(self.server_card.close)
        return self.server_card

    def photo_at(self, name, picture, metadata, vector=None):
        path = os.path.join(self.home.root, *name.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        picture.save(path, quality=95)
        conn = db.connect(self.library.path)
        try:
            photo_id = photo_rows.add_read(conn, path, metadata)
            if vector is not None:
                stamp = photo_rows.stamp_of(path)
                store_embeddings.put(conn, path, library_settings.photo_key_on(conn), stamp[0], stamp[1],
                                     vector.tobytes(), photo_rows.fingerprint_of(path))
            conn.commit()
        finally:
            conn.close()
        return photo_id

    def thumbs_kept(self):
        """Each Party photo's grid thumbnail made and kept, as the grid's first look at it makes it."""
        for photo_id in self.party_ids.values():
            thumbnails.serve(self.library, photo_id, config.locate_ffmpeg)

    def suggested(self, client=None, base_url=REMOTE):
        reply = (client or self.warden).get("/library/api/albums/suggest", base_url=base_url,
                                            query_string={"id": str(self.album)})
        return reply.status_code, reply.get_json()

    def picks(self, which, **kwargs):
        status, body = self.suggested(**kwargs)
        self.assertEqual(200, status, body)
        return [(pick["id"], pick["reason"]) for pick in body[which]]

    def prompt_file(self):
        return os.path.join(os.path.dirname(collections.file_of(self.library)), "album-prompt.json")

    def test_the_sharp_bright_photo_of_three_faces_is_the_cover_and_the_prompt_is_made_once(self):
        self.thumbs_kept()
        picks = self.picks("cover")
        self.assertEqual((self.party_ids["cake"], "sharp · bright · 3 faces"), picks[0],
                         "three faces the detector is sure of, sharp and bright, first, saying why")
        reasons = dict(picks)
        self.assertNotIn("face", reasons[self.party_ids["candles"]],
                         "a face the detector is unsure of and an excluded face count for nothing")
        self.assertIn("dark", reasons[self.party_ids["candles"]])
        self.prompt_settled()
        self.assertEqual([albums.PROMPT], self.clip.prompts, "the prompt's vector made by the Suggest model")
        self.assertTrue(os.path.exists(self.prompt_file()), "and kept beside the collections file")
        again = self.picks("cover")
        self.assertEqual((picks[0], dict(picks)), (again[0], dict(again)))
        self.prompt_settled()
        self.assertEqual([albums.PROMPT], self.clip.prompts, "never made again: the kept one is read")

    def test_the_answer_never_waits_for_the_model_to_load_and_a_later_ask_has_the_prompt(self):
        self.thumbs_kept()
        self.clip.loading = threading.Event()
        try:
            started = time.monotonic()
            status, body = self.suggested()
            self.assertEqual(200, status, body)
            self.assertLess(time.monotonic() - started, 5, "answered while the model was still loading")
            self.assertEqual(self.party_ids["cake"], body["cover"][0]["id"], "the faces and the picture still pick")
            self.assertFalse(os.path.exists(self.prompt_file()), "the prompt is not made yet")
        finally:
            self.clip.loading.set()
        self.prompt_settled()
        self.assertEqual([albums.PROMPT], self.clip.prompts, "made after the answer")
        self.assertTrue(os.path.exists(self.prompt_file()), "and kept for a later ask")

    def test_one_answer_scores_the_sample_once_for_both_and_lists_each_shard_once(self):
        self.thumbs_kept()
        looked, listed = [], []
        looks, listdir = images.looks, os.listdir

        def counted_looks(picture):
            looked.append(1)
            return looks(picture)

        def counted_listdir(folder):
            listed.append(folder)
            return listdir(folder)
        with mock.patch.object(images, "looks", counted_looks), mock.patch.object(thumbs.os, "listdir", counted_listdir):
            status, body = self.suggested()
        self.assertEqual(200, status, body)
        self.assertEqual(self.party_ids["cake"], body["cover"][0]["id"])
        self.assertEqual(self.party_ids["lawn"], body["header"][0]["id"])
        self.assertEqual(3, len(looked), "each of the three photos family see looked at once, for cover and header")
        self.assertEqual(len(listed), len(set(listed)), "each shard listed once")
        looked.clear()
        with mock.patch.object(images, "looks", counted_looks):
            self.assertEqual(200, self.album_post("/publish", {"id": self.album})[0])
        self.assertEqual(3, len(looked), "Publish scores once for both too")

    def test_the_header_puts_the_wide_photo_first(self):
        self.thumbs_kept()
        first_id, reason = self.picks("header")[0]
        self.assertEqual(self.party_ids["lawn"], first_id)
        self.assertTrue(reason.endswith("wide"), reason)

    def test_a_share_that_is_away_still_answers_from_faces_and_vectors(self):
        for name in ("cake.jpg", "candles.jpg", "lawn.jpg"):
            os.remove(os.path.join(self.party, name))   # away, and never shown: no thumbnail kept
        with mock.patch("tagpup.files.shares.stamp_of", side_effect=AssertionError("a file was looked at")):
            picks = self.picks("cover")
        self.assertEqual((self.party_ids["cake"], "3 faces"), picks[0], "the faces and the vector still count")
        self.assertEqual(3, len(picks), "the hidden photo is not among them")

    def test_a_library_with_no_photo_vectors_asks_no_model(self):
        conn = db.connect(self.library.path)
        try:
            conn.execute("DELETE FROM embeddings")
            conn.commit()
        finally:
            conn.close()
        self.thumbs_kept()
        self.assertEqual(self.party_ids["cake"], self.picks("cover")[0][0])
        self.prompt_settled()
        self.assertEqual([], self.clip.prompts, "nothing to hold against the prompt: no model asked")

    def test_the_card_held_by_an_index_cuts_the_making_short_and_the_next_ask_makes_it(self):
        self.clip.device = "cuda"
        index_card = gpu.Card(self.card_folder, poll=0.02)
        self.addCleanup(index_card.close)
        index = index_card.hold("indexing Regatta (harbour)")
        try:
            with mock.patch.object(albums, "PROMPT_WAIT", 0.2):
                picks = self.picks("cover")
                self.prompt_settled()
        finally:
            index.release()
        self.assertEqual(self.party_ids["cake"], picks[0][0], "the faces still pick")
        self.assertEqual([], self.clip.prompts, "the model never ran: the wait for the card cut at PROMPT_WAIT")
        self.assertFalse(os.path.exists(self.prompt_file()), "nothing kept")
        self.picks("cover")
        self.prompt_settled()
        self.assertEqual([albums.PROMPT], self.clip.prompts, "the index ended: the next ask makes it")

    def test_a_photo_with_the_hidden_tag_is_never_suggested_and_a_viewer_may_not_ask(self):
        self.thumbs_kept()
        for which in (albums.COVER, albums.HEADER):
            self.assertNotIn(self.ids["Shore/vault.jpg"], [photo_id for photo_id, _reason in self.picks(which)],
                             "not even to the admin, who sees it: a pick is shown to family")
        self.assertEqual(403, self.suggested(client=self.wren)[0], "the admin's, as every album change")
        none = self.warden.get("/library/api/albums/suggest", base_url=REMOTE, query_string={"id": "999999"})
        self.assertEqual(404, none.status_code, "no such collection of theirs")

    def test_publish_writes_the_top_suggestion_once_and_keeps_what_the_owner_chose(self):
        self.thumbs_kept()
        status, body = self.album_post("/publish", {"id": self.album})
        self.assertEqual((200, True), (status, body["published"]), body)
        opened = self.opened_album()
        self.assertEqual((self.party_ids["cake"], self.party_ids["lawn"]), (opened["cover"], opened["header"]),
                         "the top suggestions, written as the album's choice")
        self.assertEqual(200, self.album_post("/edit", {"id": self.album, "cover": self.party_ids["candles"]})[0])
        self.assertEqual(200, self.album_post("/publish", {"id": self.album})[0])
        self.assertEqual(self.party_ids["candles"], self.opened_album()["cover"], "a chosen cover is kept")

    def test_publish_with_the_cover_cleared_picks_one_for_it(self):
        self.thumbs_kept()
        self.assertEqual(200, self.album_post("/edit", {"id": self.album, "cover": self.party_ids["candles"]})[0])
        status, body = self.album_post("/publish", {"id": self.album, "cover": None, "header": None})
        self.assertEqual((200, True), (status, body.get("published")), body)
        opened = self.opened_album()
        self.assertEqual((self.party_ids["cake"], self.party_ids["lawn"]), (opened["cover"], opened["header"]),
                         "null at Publish means pick for me, over the cover chosen before")

    def test_a_prompt_file_left_half_written_is_none_kept_and_made_again(self):
        self.thumbs_kept()
        os.makedirs(os.path.dirname(self.prompt_file()), exist_ok=True)
        with open(self.prompt_file(), "w", encoding="utf-8") as handle:
            handle.write('{"clip-vit-b-32": {"prompt": "a sharp')   # another process's write, cut short
        self.assertEqual(self.party_ids["cake"], self.picks("cover")[0][0], "Picked for you still answers")
        status, body = self.album_post("/publish", {"id": self.album})
        self.assertEqual((200, True), (status, body.get("published")), body)
        self.prompt_settled()
        self.assertEqual([albums.PROMPT], self.clip.prompts, "the vector made again")
        self.picks("cover")
        self.prompt_settled()
        self.assertEqual([albums.PROMPT], self.clip.prompts, "and kept whole this time")

    def test_two_tabs_asking_pick_again_get_one_answer_and_one_prompt_made(self):
        self.thumbs_kept()
        other_tab, _ = self.signed_in("warden")
        self.clip.loading = threading.Event()
        try:
            first, second = self.picks("cover"), self.picks("cover", client=other_tab)
        finally:
            self.clip.loading.set()
        self.assertEqual(first, second)
        self.prompt_settled()
        self.assertEqual([albums.PROMPT], self.clip.prompts, "one prompt made, the second tab's ask starting none")

    def test_an_album_of_thousands_scores_at_most_200_spread_over_its_days(self):
        ids = list(range(1, 3001))
        taken = {photo_id: "2021:07:%02d 10:00:00" % (1 if photo_id <= 2990 else 2 + photo_id % 5)
                 for photo_id in ids}
        sample = albums._sample(ids, taken)
        self.assertEqual(albums.MOST_SCORED, len(sample))
        self.assertEqual(len(sample), len(set(sample)))
        self.assertTrue({photo_id for photo_id in ids if photo_id > 2990} <= set(sample),
                        "each small day kept whole; the big day gives the rest, through all of it")
        self.assertLess(min(sample), 100)
        self.assertGreater(max(photo_id for photo_id in sample if photo_id <= 2990), 2800)

    def album_post(self, rule, body):
        reply = self.warden.post("/library/api/albums%s" % rule, base_url=REMOTE, headers=SIGNED, json=body)
        return reply.status_code, reply.get_json()

    def opened_album(self):
        reply = self.warden.get("/library/api/albums/one", base_url=REMOTE, query_string={"id": str(self.album)})
        self.assertEqual(200, reply.status_code, reply.get_json())
        return reply.get_json()


if __name__ == "__main__":
    unittest.main()
