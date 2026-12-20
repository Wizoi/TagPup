"""Somebody names a face in a folder Suggest has analysed, and starts Photo Analysis again: the photos the new person is
in are offered them.

A photo's suggestion was kept for good once made: a run skipped every photo with one, so its people chips stayed as the
first run left them, and a person named afterwards was never offered on the photos already analysed (#5386). A photo is
analysed again when the people the library knows -- its named faces, who each is, and the tag each person is filed under
-- are not those its suggestion was made with; one analysed with them is not analysed again. A run that began before the
naming compared its photos with the people it read as it began, and so leaves them for the next run, which offers the
new person; nothing loops.

The run is the library's own (SuggestionRuns.run), the suggester the one a run is handed (model_for_run), CLIP stood in
for (tests/stand_in_models.py) and each photo's vector given; the face is named through the Faces page's own write
(tagpup.services.faces.name_face). Fictional names.
"""
import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tagpup.core import paths  # noqa: E402
from tagpup.jobs.suggestions import SuggestionRuns  # noqa: E402
from tagpup.services import faces as faces_service  # noqa: E402
from tagpup.services.search import PhotoIndex  # noqa: E402
from tagpup.store import db, taxonomy  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import photo_rows  # noqa: E402
import stand_in_models  # noqa: E402
from face_rows import FACE_MODEL, add_face, person_of  # noqa: E402
from service_fixture import TempLibrary  # noqa: E402

ROWAN, ODA = [1.0, 0.0, 0.0], [0.0, 1.0, 0.0]
ROWAN_TAG, ODA_TAG = "People/Rowan Thackeray", "People/Oda Castellane"


class FaceModel(stand_in_models.Faces):
    """Every photo of the folder has its faces on file: nothing is detected."""

    def ready(self):
        """The run's turn on the graphics card: nothing to wait for here."""

    def detect_and_embed_faces(self, path):
        raise AssertionError("a photo with its faces on file was detected again: %s" % path)


class Vectors:
    """Each photo's CLIP vector, as the library keeps it: alike no word and no neighbour."""
    model_key = "stand-in"

    def of(self, photo, decoded=None):
        return [0.0, 0.0, 1.0]


class Work:
    """What Start Photo Analysis hands the folder's run: the folder's photos as its scan lists them, and the run's model
    (model_for_run, as the runtime readies it); `suggested` the photos it was asked to suggest for, each run's apart.
    `meanwhile`, called once the model has read who the library knows, is what somebody does while the run is going."""

    def __init__(self, case, meanwhile=None):
        self.case, self.meanwhile, self.suggested = case, meanwhile, []

    def photos(self):
        return {paths.key(path): {"path": path, "raw_metadata": {}, "year": None, "tags": []}
                for path in self.case.folder_photos}

    def begin(self):
        index = PhotoIndex(self.case.lib.library.path)
        index.load()
        self.case.addCleanup(index.close)
        model = stand_in_models.run_for(index, FaceModel(), dim=3)
        model.embeddings = Vectors()
        suggest = model.suggest

        def counted(photo, meta):
            self.suggested.append(paths.key(photo))
            return suggest(photo, meta)
        model.suggest = counted
        if self.meanwhile:
            self.meanwhile()
        return model


class APersonNamedSinceTheFolderWasAnalysed(unittest.TestCase):
    def setUp(self):
        self.lib = TempLibrary(self)
        self.folder = os.path.join(self.lib.photos, "Picnic")
        self.picnic = {name: paths.stored(os.path.join(self.folder, name)) for name in ("a.jpg", "b.jpg", "c.jpg")}
        self.folder_photos = list(self.picnic.values())
        self.lib.add_folder(*self.folder_photos)
        self.runs = SuggestionRuns(self.lib.library.path)
        conn = db.connect(self.lib.library.path)
        try:
            taxonomy.add_path(conn, "People", root_has_face=1)
            taxonomy.add_path(conn, ROWAN_TAG)
            taxonomy.add_path(conn, ODA_TAG)
            # Rowan is known from a photo of another folder; Oda is in the tree, her face named nowhere yet.
            self.face(conn, os.path.join(self.lib.photos, "Earlier", "known.jpg"), ROWAN, name="Rowan Thackeray")
            self.face(conn, self.picnic["a.jpg"], ODA)                  # Oda, not yet named
            self.face(conn, self.picnic["b.jpg"], ROWAN)                # Rowan, unnamed: offered Rowan from the first run
            self.oda_on_c = self.face(conn, self.picnic["c.jpg"], ODA)   # the face the owner will name Oda
            conn.commit()
        finally:
            conn.close()

    def face(self, conn, path, vector, name=None):
        """A face on file as the index keeps it, its vector under the library's face model."""
        photo_rows.add_unread(conn, path)
        return add_face(conn, path, "[0, 0, 100, 100]", np.asarray(vector, dtype=np.float32).tobytes(), model=FACE_MODEL,
                        prob=0.99, name=name, tag_id=person_of(conn, name) if name else None,
                        name_source="manual" if name else None)

    def name_oda(self):
        """The owner names c.jpg's face Oda on the Faces page."""
        conn = db.connect(db.readonly_uri(self.lib.library.path), uri=True)
        try:
            oda = person_of(conn, "Oda Castellane")
        finally:
            conn.close()
        self.assertEqual(1, faces_service.name_face(self.lib.library, self.oda_on_c, oda).changed)

    def analyse(self, meanwhile=None):
        """Start Photo Analysis on the folder, to its end: (the photos it suggested for, {photo: the people offered})."""
        work = Work(self, meanwhile)
        self.runs.run(self.folder, work)
        status = self.runs.status(self.folder)
        self.assertEqual("completed", status["status"], status.get("message"))
        offered = {name: sorted(person["name"] for person in status["suggestions"][path]["people"])
                   for name, path in self.picnic.items()}
        return sorted(os.path.basename(photo) for photo in work.suggested), offered

    def test_the_photos_the_new_person_is_in_are_offered_them_at_the_next_start(self):
        suggested, offered = self.analyse()
        self.assertEqual(["a.jpg", "b.jpg", "c.jpg"], suggested)
        self.assertEqual({"a.jpg": [], "b.jpg": [ROWAN_TAG], "c.jpg": []}, offered)

        self.name_oda()
        suggested, offered = self.analyse()
        # Each photo analysed before the naming is analysed again: a.jpg is offered Oda, whose face it shows; c.jpg, whose
        # face is the one named, is not offered her by it (a face is never matched with a face of its own photo); b.jpg
        # keeps Rowan.
        self.assertEqual(["a.jpg", "b.jpg", "c.jpg"], suggested)
        self.assertEqual({"a.jpg": [ODA_TAG], "b.jpg": [ROWAN_TAG], "c.jpg": []}, offered)

        # Analysed with the people the library knows now: the next start analyses nothing again.
        suggested, offered = self.analyse()
        self.assertEqual([], suggested)
        self.assertEqual({"a.jpg": [ODA_TAG], "b.jpg": [ROWAN_TAG], "c.jpg": []}, offered)

    def test_a_photo_first_analysed_after_the_naming_is_analysed_once(self):
        self.analyse()
        self.name_oda()
        # A photo added to the folder after the naming, showing Oda too.
        conn = db.connect(self.lib.library.path)
        try:
            later = paths.stored(os.path.join(self.folder, "d.jpg"))
            self.face(conn, later, ODA)
            conn.commit()
        finally:
            conn.close()
        self.picnic["d.jpg"] = later
        self.folder_photos.append(later)
        suggested, offered = self.analyse()
        self.assertEqual(["a.jpg", "b.jpg", "c.jpg", "d.jpg"], suggested)
        self.assertEqual([ODA_TAG], offered["d.jpg"])
        suggested, _offered = self.analyse()
        self.assertEqual([], suggested)

    def test_a_person_added_with_no_face_named_changes_nothing_to_analyse(self):
        self.analyse()
        conn = db.connect(self.lib.library.path)
        try:
            taxonomy.add_path(conn, "People/Wren Ashdown")   # in the tree, no face of hers named
            conn.commit()
        finally:
            conn.close()
        suggested, _offered = self.analyse()
        self.assertEqual([], suggested, "a person nobody's face is named offers nobody")

    def test_a_face_named_while_the_run_is_going_is_offered_by_the_next_run(self):
        self.analyse()
        # The run read who the library knows as it began; the naming comes after, while it works through the folder.
        suggested, offered = self.analyse(meanwhile=self.name_oda)
        self.assertEqual([], suggested, "nothing had changed when the run began")
        self.assertEqual([], offered["a.jpg"])
        suggested, offered = self.analyse()
        self.assertEqual(["a.jpg", "b.jpg", "c.jpg"], suggested)
        self.assertEqual([ODA_TAG], offered["a.jpg"])
        suggested, _offered = self.analyse()
        self.assertEqual([], suggested, "a run once caught up analyses nothing again")


if __name__ == "__main__":
    unittest.main()
