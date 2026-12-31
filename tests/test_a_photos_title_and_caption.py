"""A photo's title and its caption are two values (scenario F1; DECISIONS 2026-11-06, THE TITLE AND THE CAPTION ARE TWO
VALUES).

The owner types a title in the photo panel: it is saved to the title fields and never to the Description fields, which
hold the photo's caption, its extended information. A save is the own writer's patch in place (4d of
docs/PLAN_OWN_METADATA.md): a title saved writes XMP:Title alone and leaves IPTC:ObjectName as it was, the copy the
reader takes only while XMP holds none (DECISIONS 2026-11-03, A KEYWORD OR CAPTION SAVE WRITES THE XMP COPY ONLY;
fields.XMP_ONLY); a title or caption cleared writes every copy (#2433), and an undo writing a caption back writes its XMP
copy alone, IPTC's left cleared (docs/domains/files.md, "Known, by this design"). A photo with a Description and no title
shows the Description as its title, and the first save moves it into the title, leaving no copy behind; a caption that
differs from the title is never written. A cleared title is cleared, and the next save is accepted (#2581: a photo
titled only in its title fields was refused as changed on disk after its title was cleared). Undo puts the old title
back and writes no caption; Smart Rename names a photo by its title; the page and the index show the same title.
The page reads the caption by one rule (fields.caption_of; DECISIONS 2026-12-04, THE CAPTION FIELD): a titled photo's
Description, its IPTC copy where XMP holds none, its line breaks kept, the same from the library's row as from the file.
Each fails on the trunk before this change (the save wrote the Description fields and showed the Description first).
The page's title is the file's by that one rule whatever order the row stores its captions in (#2582).
Real ExifTool on JPEGs made here; rows as the indexer makes them (photo_rows.add_read); fictional names.
"""
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import page_writes  # noqa: E402
import test_stale_record_precondition as S  # noqa: E402

from tagpup.core import fields  # noqa: E402
from tagpup.files import images  # noqa: E402

TITLE_FIELDS = tuple(fields.title_fields(""))
CAPTION_FIELDS = tuple(fields.caption_fields(""))
#: The sentence a caption on a photo left with no title is refused with, as the page shows it (cut 3).
NEEDS_TITLE = "A caption needs a title: type the title first."
#: The sentence a title cleared under a caption is refused with, as the page shows it.
TITLE_UNDER_CAPTION = "A title cannot be cleared while the photo has a caption: clear the caption too, or give it a title."


def title_held(title, iptc=""):
    """The title fields a save of `title` leaves: XMP:Title written, IPTC:ObjectName holding what it held (`iptc`)."""
    return {"XMP:Title": title, "IPTC:ObjectName": iptc}


class ATitleAndACaption(S.Fresh):
    def made(self, name, seed, held, tags=("Trips/Coast",)):
        """A photo whose file holds `tags` and the fields `held` ({field: text}), and the row the indexer makes of it."""
        path = os.path.join(self.folder, name)
        S.damaged_photos.whole_jpeg(path, seed=seed)
        S.write_into(path, Subject=list(tags), **held)
        conn = S.db.connect(self.library.path)
        try:
            read = {field: value for field, value in S.in_file(path, *held).items() if field in held}
            photo_id = S.photo_rows.add_read(conn, path, {"XMP:Subject": list(tags), **read})
            conn.commit()
        finally:
            conn.close()
        return path, photo_id

    def held(self, path):
        """{field: the text the file holds, "" for none} of every title and caption field."""
        found = S.in_file(path, *TITLE_FIELDS, *CAPTION_FIELDS)
        return {field: str((fields.field_values(found.get(field)) or [""])[0]) for field in TITLE_FIELDS + CAPTION_FIELDS}

    def shown_by_the_index(self, photo_id):
        conn = S.db.connect(S.db.readonly_uri(self.library.path), uri=True)
        try:
            captions, = conn.execute("SELECT captions FROM photos WHERE id = ?", (photo_id,)).fetchone()
        finally:
            conn.close()
        return (json.loads(captions or "[]") or [""])[0]

    def saved(self, reply):
        """The save succeeded, and the record the page goes on with after its reply (edits.takeStamp): the reply as the
        page reads it (page_writes.saved), and its photo's stamp and base."""
        body = self.assertSaved(reply)
        return body, {"stamp": {"mtime": body["mtime"], "size": body["size"]}, "base": body["base"]}

    def test_a_title_is_saved_to_the_title_fields_and_a_caption_that_differs_is_never_written(self):
        caption = {field: "The whole crew rowing out past the harbour wall" for field in CAPTION_FIELDS}
        path, photo_id = self.made("a.jpg", 61, {"XMP:Title": "Pier at noon", "IPTC:ObjectName": "Pier at noon", **caption})
        record = self.record(photo_id)
        self.assertEqual("Pier at noon", record["title"], "the title is shown, not the caption")
        body, after = self.saved(self.save(record, title="Pier at dusk", tags=record["tags"] + ["Trips/Lakes"]))
        self.assertEqual({**title_held("Pier at dusk", iptc="Pier at noon"), **caption}, self.held(path))
        self.assertEqual("Pier at dusk", body["base"]["title"])
        # Two saves in a row: the second goes from the first's reply, and is accepted.
        self.saved(self.save(record, path=body["new_path"], title="Pier at dusk",
                             tags=record["tags"] + ["Trips/Lakes", "Activity/Rowing"], **after))
        self.assertEqual({**title_held("Pier at dusk", iptc="Pier at noon"), **caption}, self.held(path))
        again = self.record(photo_id)
        self.assertEqual(("Pier at dusk", "Pier at dusk"), (again["title"], self.shown_by_the_index(photo_id)),
                         "the page and the index show the same title")

    def test_a_photo_with_a_title_keeps_a_description_equal_to_it_when_its_title_is_saved_or_changed(self):
        """#2596: a photo with a title of its own keeps its Description, even one equal to the title (25 photo_index and
        51 ridge-track photos, counted 2026-11-08): the save is not the sweep. With the guard (fields.holds_title in
        tagging._caption_moved) taken out, the Description was cleared as if it were shown as the title."""
        caption = {field: "Pier at noon" for field in CAPTION_FIELDS}
        titled = {"XMP:Title": "Pier at noon", "IPTC:ObjectName": "Pier at noon"}
        path, photo_id = self.made("a.jpg", 69, {**titled, **caption})
        record = self.record(photo_id)
        body, after = self.saved(self.save(record, tags=["Trips/Coast", "Trips/Lakes"]))
        self.assertEqual({**titled, **caption}, self.held(path), "the same title saved with a tag")
        self.saved(self.save(record, path=body["new_path"], title="Pier at dusk", tags=["Trips/Coast", "Trips/Lakes"],
                             **after))
        self.assertEqual({**title_held("Pier at dusk", iptc="Pier at noon"), **caption}, self.held(path),
                         "a changed title")

    def test_a_description_without_a_title_is_shown_as_the_title_and_the_first_save_moves_it(self):
        moved = {"XMP:Description": "Harbour at dawn", "IPTC:Caption-Abstract": "Harbour at dawn",
                 "EXIF:ImageDescription": "Harbour at dawn"}
        path, photo_id = self.made("a.jpg", 62, {**moved, "EXIF:XPComment": "Taken from the end of the pier"})
        record = self.record(photo_id)
        self.assertEqual("Harbour at dawn", record["title"])
        body, after = self.saved(self.save(record, tags=record["tags"] + ["Trips/Lakes"]))
        self.assertEqual({**title_held("Harbour at dawn"), **{field: "" for field in moved},
                          "EXIF:XPComment": "Taken from the end of the pier"}, self.held(path),
                         "moved into the title, no copy left in the caption; a caption that differs is kept")
        self.assertEqual(("Harbour at dawn", "Harbour at dawn"), (self.record(photo_id)["title"], body["base"]["title"]))
        self.saved(self.save(record, path=body["new_path"], title="Harbour at dawn", tags=record["tags"], **after))

    def test_a_title_changed_or_cleared_over_a_description_shown_as_the_title_moves_it_out_too(self):
        """#2583: one rule whatever title is saved: the Description shown as the title leaves every caption field
        holding it. A cleared title came back as the Description; a changed one left the old Description behind."""
        moved = {"XMP:Description": "Harbour at dawn", "IPTC:Caption-Abstract": "Harbour at dawn"}
        kept = {"EXIF:XPComment": "Taken from the end of the pier"}
        changed, changed_id = self.made("b.jpg", 63, {**moved, **kept})
        self.saved(self.save(self.record(changed_id), title="Harbour at noon"))
        self.assertEqual({"XMP:Title": "Harbour at noon", **kept},
                         {field: text for field, text in self.held(changed).items() if text})
        self.assertEqual("Harbour at noon", self.record(changed_id)["title"])
        cleared, cleared_id = self.made("c.jpg", 68, {**moved, **kept})
        earlier = self.last_change()
        record = self.record(cleared_id)
        body, after = self.saved(self.save(record, title=""))
        self.assertEqual(kept, {field: text for field, text in self.held(cleared).items() if text})
        self.assertEqual(("", ""), (body["base"]["title"], self.record(cleared_id)["title"]), "it stays cleared")
        self.saved(self.save(record, path=body["new_path"], title="", tags=["Trips/Coast", "Trips/Lakes"], **after))
        # Undo of both saves, the latest first, puts the Description back: the page shows it as the title again. The
        # clear wrote IPTC's copy too (XMP holding none), so a patch of XMP alone would leave IPTC as the save wrote
        # it: the undo is the rewrite, and the file holds every copy it held before (fd73e8b24).
        for change in range(self.last_change(), earlier, -1):
            undone = self.client.post("/library/api/history/%d/undo" % change, json={"apply": True})
            self.assertEqual(200, undone.status_code, undone.data)
        self.assertEqual({**{field: "" for field in TITLE_FIELDS + CAPTION_FIELDS}, **moved, **kept}, self.held(cleared))
        self.assertEqual("Harbour at dawn", self.record(cleared_id)["title"])

    def last_change(self):
        conn = S.db.connect(S.db.readonly_uri(self.library.path), uri=True)
        try:
            return conn.execute("SELECT COALESCE(MAX(id), 0) FROM changes").fetchone()[0]
        finally:
            conn.close()

    def test_a_cleared_title_is_cleared_and_the_next_save_is_accepted(self):
        """#2581: titled only in XMP:Title and IPTC:ObjectName, the title cleared was written to the Description fields,
        the title stayed, the reply's base said none, and the next save was refused as changed on disk (409)."""
        path, photo_id = self.made("a.jpg", 64, {"XMP:Title": "Pier at noon", "IPTC:ObjectName": "Pier at noon"})
        record = self.record(photo_id)
        body, after = self.saved(self.save(record, title=""))
        self.assertEqual({field: "" for field in TITLE_FIELDS + CAPTION_FIELDS}, self.held(path))
        self.assertEqual(("", ""), (body["base"]["title"], self.record(photo_id)["title"]), "a reload shows no title")
        self.saved(self.save(record, path=body["new_path"], title="", tags=record["tags"] + ["Trips/Lakes"], **after))
        self.assertEqual(["Trips/Coast", "Trips/Lakes"], sorted(S.tags_in(path)))

    def test_undo_of_a_title_save_puts_the_old_title_back_and_writes_no_caption(self):
        held = {"XMP:Title": "Pier at noon", "IPTC:ObjectName": "Pier at noon",
                "XMP:Description": "The whole crew rowing out past the harbour wall"}
        path, photo_id = self.made("a.jpg", 65, held)
        before = self.held(path)
        self.saved(self.save(self.record(photo_id), title="Pier at dusk"))
        self.assertEqual("Pier at dusk", self.held(path)["XMP:Title"])
        conn = S.db.connect(S.db.readonly_uri(self.library.path), uri=True)
        try:
            change, = conn.execute("SELECT MAX(id) FROM changes").fetchone()
        finally:
            conn.close()
        undone = self.client.post("/library/api/history/%d/undo" % change, json={"apply": True})
        self.assertEqual(200, undone.status_code, undone.data)
        self.assertEqual(before, self.held(path))
        self.assertEqual("Pier at noon", self.record(photo_id)["title"])

    def test_a_row_stored_with_its_description_first_shows_the_title_and_its_save_is_accepted(self):
        """#2582: a row the indexer stored before the title came first holds `captions` [Description, Title]; the page
        showed the Description as the title while the save compared the file's Title, and refused the save (409)."""
        held = {"XMP:Title": "Pier at noon", "IPTC:ObjectName": "Pier at noon",
                "XMP:Description": "The whole crew rowing out past the harbour wall"}
        path, photo_id = self.made("a.jpg", 67, held)
        conn = S.db.connect(self.library.path)
        try:   # the order the indexer stored before DECISIONS 2026-11-06 (8,263 rows of one library, counted 2026-11-06)
            conn.execute("UPDATE photos SET captions = ? WHERE id = ?",
                         (json.dumps([held["XMP:Description"], held["XMP:Title"]]), photo_id))
            conn.commit()
        finally:
            conn.close()
        record = self.record(photo_id)
        self.assertEqual("Pier at noon", record["title"], "the page shows the file's title, not the stored first")
        body, _after = self.saved(self.save(record, tags=record["tags"] + ["Trips/Lakes"]))
        self.assertEqual(["Trips/Coast", "Trips/Lakes"], sorted(S.tags_in(path)))
        self.assertEqual({**{field: "Pier at noon" for field in TITLE_FIELDS}, "XMP:Description": held["XMP:Description"]},
                         {field: text for field, text in self.held(path).items() if text})
        self.assertEqual("Pier at noon", body["base"]["title"])

    def scanned(self, folder=None):
        """{file name: record} of a scan of `folder` (the library's), as the page opens it: the records the server keeps."""
        reply = self.api("/folder/scan", query_string={"path": folder or self.folder})
        self.assertEqual(200, reply.status_code, reply.data)
        return {record["filename"]: record for record in reply.get_json()}

    def test_the_record_kept_after_a_title_and_caption_cleared_shows_what_the_file_shows(self):
        """#3719: the folder's record kept after a save took the title the page sent and kept its caption, while the
        file holds neither. A folder the library does not hold (Just look) is served from that record until a Refresh
        (no row changed: the map's stamp holds), so the page showed the caption cleared, and a caption save from it
        would be refused as changed on disk."""
        held = {"XMP:Title": "Pier at noon", "IPTC:ObjectName": "Pier at noon",
                "XMP:Description": "The whole crew rowing out", "IPTC:Caption-Abstract": "The whole crew rowing out"}
        path = os.path.join(self.elsewhere, "a.jpg")
        S.damaged_photos.whole_jpeg(path, seed=81)
        S.write_into(path, Subject=["Trips/Coast"], **held)
        record = self.scanned(self.elsewhere)["a.jpg"]
        self.assertEqual(("Pier at noon", "The whole crew rowing out"), (record["title"], record["caption"]))
        body, _after = self.saved(self.save(record, title="", caption=""))
        self.assertEqual(("", ""), (body["base"]["title"], body["base"]["caption"]))
        kept = self.scanned(self.elsewhere)["a.jpg"]
        self.assertEqual(body["mtime"], kept["mtime"], "the record kept, not a scan made again")
        read = self.api("/folder/scan", query_string={"path": self.elsewhere, "force": "true"}).get_json()
        self.assertEqual([("", "")] * 2, [(kept["title"], kept["caption"]), (read[0]["title"], read[0]["caption"])],
                         "the record kept shows no title and no caption, as a Refresh reads it")

    def test_a_title_cleared_under_a_caption_is_refused_unless_the_caption_is_cleared_with_it(self):
        """A photo holding its own title and a caption, its title cleared alone (the phone's title box, a page that
        lets it through): its Description became the title shown (fields.title_of), and the next save from a page still
        holding title "" cleared it from every caption field (_caption_moved), the caption lost with no word. Refused,
        nothing planned or written, with the sentence the page shows; the title and the caption cleared in one save
        are not, and neither is a save that changes nothing of a photo showing its Description as its title (live:
        8,393 photo_index photos show a caption, 51 ridge-track, 585 dance_school, 1 youth-orchestra, 2026-12-04)."""
        held = {"XMP:Title": "Pier at noon", "IPTC:ObjectName": "Pier at noon",
                "XMP:Description": "The whole crew rowing out", "IPTC:Caption-Abstract": "The whole crew rowing out"}
        path, photo_id = self.made("g.jpg", 96, held)
        record = self.record(photo_id)
        before, earlier = self.held(path), self.last_change()
        refused = self.save(record, title="")
        self.assertEqual((400, TITLE_UNDER_CAPTION), (refused.status_code, page_writes.why(refused.get_json())),
                         refused.data)
        self.assertEqual((before, earlier), (self.held(path), self.last_change()), "nothing planned or written")
        self.saved(self.save(record, title="", caption=""))
        self.assertEqual(("", ""), self.shown(photo_id), "the title and the caption cleared in one save")
        shown_as_title, shown_id = self.made("h.jpg", 97, {"XMP:Description": "Harbour at dawn"})
        self.saved(self.save(self.record(shown_id), tags=["Trips/Coast", "Trips/Lakes"]))
        self.assertEqual(("Harbour at dawn", ""), self.shown(shown_id), "a tag saved on a photo showing its Description")

    def operation_of(self, change):
        conn = S.db.connect(S.db.readonly_uri(self.library.path), uri=True)
        try:
            return conn.execute("SELECT operation FROM changes WHERE id = ?", (change,)).fetchone()[0]
        finally:
            conn.close()

    def undo_since(self, earlier):
        """Undo every change after `earlier`, the latest first, as History does."""
        for change in range(self.last_change(), earlier, -1):
            undone = self.client.post("/library/api/history/%d/undo" % change, json={"apply": True})
            self.assertEqual(200, undone.status_code, undone.data)

    def shown(self, photo_id):
        record = self.record(photo_id)
        return record["title"], record["caption"]

    def test_a_caption_saved_over_one_held_in_iptc_alone_is_one_change_and_undo_puts_it_back(self):
        """The owner types a caption on a titled photo whose Description is held in IPTC alone (8,368 photo_index photos,
        one with a CRLF, counted 2026-12-04): one change "save photo", XMP's copy written (the writer leaves IPTC's as it
        was while XMP holds a value, fields.XMP_ONLY), the record and the reply's base say the new caption, and undo puts
        the old one back. The page sends the caption it read as stored, its CRLF kept, and the save is not refused."""
        old = "Rowing out" + chr(13) + chr(10) + "Past the harbour wall"
        title = {"XMP:Title": "Pier at noon", "IPTC:ObjectName": "Pier at noon"}
        path, photo_id = self.made("a.jpg", 91, {**title, "IPTC:Caption-Abstract": old})
        record = self.record(photo_id)
        self.assertEqual(("Pier at noon", old), (record["title"], record["caption"]))
        earlier = self.last_change()
        new = "Gulls over the slipway" + chr(10) + "The crew waving"
        body, _after = self.saved(self.save(record, caption=new))
        self.assertEqual(("Pier at noon", new), (body["base"]["title"], body["base"]["caption"]))
        self.assertEqual((earlier + 1, "save photo"), (self.last_change(), self.operation_of(self.last_change())))
        self.assertEqual(new, self.held(path)["XMP:Description"])
        self.assertEqual(("Pier at noon", new), self.shown(photo_id))
        self.undo_since(earlier)
        self.assertEqual(("Pier at noon", old), self.shown(photo_id))
        self.assertEqual("", self.held(path)["XMP:Description"])

    def test_a_caption_cleared_clears_every_copy_and_undo_puts_it_back(self):
        """A cleared caption clears every copy the file holds (DECISIONS 2026-12-04): IPTC's, else the reader takes it and
        the caption comes back, and the EXIF copies, Windows' Comment among them. The next save from the reply is
        accepted, and undo of both shows the caption again."""
        caption = "Oars stacked by the boathouse door"
        title = {"XMP:Title": "Pier at noon", "IPTC:ObjectName": "Pier at noon"}
        held = {**title, "XMP:Description": caption, "IPTC:Caption-Abstract": caption, "EXIF:ImageDescription": caption,
                "EXIF:XPComment": "Taken from the end of the pier"}
        path, photo_id = self.made("b.jpg", 92, held)
        record = self.record(photo_id)
        earlier = self.last_change()
        body, after = self.saved(self.save(record, caption=""))
        self.assertEqual({**title, **{field: "" for field in CAPTION_FIELDS}}, self.held(path))
        self.assertEqual(("Pier at noon", ""), (body["base"]["title"], body["base"]["caption"]))
        self.assertEqual(("Pier at noon", ""), self.shown(photo_id))
        self.saved(self.save(record, path=body["new_path"], caption="", tags=["Trips/Coast", "Trips/Lakes"], **after))
        self.undo_since(earlier)
        self.assertEqual(("Pier at noon", caption), self.shown(photo_id))

    def test_a_caption_typed_on_a_photo_showing_its_description_as_its_title_promotes_it_in_one_change(self):
        """DECISIONS 2026-12-04: the Description the photo shows as its title becomes its Title (the page sends the title
        it shows) and the caption typed is written, in one change. Written before the promotion (_caption_moved), the
        caption was cleared with the text it moved. Undo shows the Description as the title again, with no caption."""
        path, photo_id = self.made("c.jpg", 93, {"XMP:Description": "Harbour at dawn",
                                                 "IPTC:Caption-Abstract": "Harbour at dawn"})
        record = self.record(photo_id)
        self.assertEqual(("Harbour at dawn", ""), (record["title"], record["caption"]))
        earlier = self.last_change()
        body, _after = self.saved(self.save(record, caption="Gulls over the slipway"))
        self.assertEqual(("Harbour at dawn", "Gulls over the slipway"), (body["base"]["title"], body["base"]["caption"]))
        self.assertEqual(("Harbour at dawn", "Gulls over the slipway"), self.shown(photo_id))
        found = self.held(path)
        self.assertEqual(("Harbour at dawn", "Gulls over the slipway"), (found["XMP:Title"], found["XMP:Description"]))
        self.assertEqual(earlier + 1, self.last_change(), "the promotion and the caption are one change")
        self.undo_since(earlier)
        self.assertEqual(("Harbour at dawn", ""), self.shown(photo_id))
        self.assertEqual("", self.held(path)["XMP:Title"])

    def test_a_caption_on_a_photo_left_with_no_title_is_refused_unless_the_same_save_gives_one(self):
        """A caption on a photo that would hold no title of its own after the save became its title as shown
        (fields.title_of takes the Description), and the next save moved it into the title (_caption_moved): it is
        refused, nothing written, with the sentence the page shows. The title the same save sends counts, and a caption
        cleared is never refused (702 / 2,130 / 695 / 1,775 / 1,309 untitled photos in the five libraries, 2026-12-04)."""
        path, photo_id = self.made("f.jpg", 95, {})
        record = self.record(photo_id)
        before, earlier = self.held(path), self.last_change()
        refused = self.save(record, caption="Gulls over the slipway")
        self.assertEqual((400, NEEDS_TITLE), (refused.status_code, page_writes.why(refused.get_json())),
                         refused.data)
        self.assertEqual((before, earlier), (self.held(path), self.last_change()), "nothing planned or written")
        body, after = self.saved(self.save(record, caption="", tags=["Trips/Coast", "Trips/Lakes"]))
        self.assertEqual(("", ""), (body["base"]["title"], body["base"]["caption"]), "a caption cleared is saved")
        self.saved(self.save(record, path=body["new_path"], title="Pier at noon", caption="Gulls over the slipway",
                             tags=["Trips/Coast", "Trips/Lakes"], **after))
        self.assertEqual(("Pier at noon", "Gulls over the slipway"), self.shown(photo_id), "a title and a caption at once")

    def test_a_caption_another_program_changed_is_not_written_over(self):
        """A caption save names the caption its page read and is refused (409) when the file holds another: the stamp
        alone can be kept (a copy keeps its times). A save of a caption naming none is a 400, never a write over the
        file's; a save that leaves the caption alone does not compare it."""
        held = {"XMP:Title": "Pier at noon", "IPTC:ObjectName": "Pier at noon", "XMP:Description": "Oars stacked"}
        path, photo_id = self.made("d.jpg", 94, held)
        record = self.record(photo_id)
        before = self.held(path)
        stale = {**page_writes.base_of(record), "caption": "An older caption"}
        refused = self.save(record, caption="Gulls over the slipway", base=stale)
        self.assertEqual((409, True), (refused.status_code, refused.get_json().get("changed_on_disk")), refused.data)
        unnamed = self.save(record, caption="Gulls over the slipway", base=page_writes.base_of(record))
        self.assertEqual(400, unnamed.status_code, unnamed.data)
        self.assertEqual(before, self.held(path), "nothing written")
        self.saved(self.save(record, tags=["Trips/Coast", "Trips/Lakes"], base=stale))
        self.assertEqual("Oars stacked", self.held(path)["XMP:Description"])

    def test_a_clips_caption_is_refused_before_anything_is_read_or_recorded(self):
        """A clip's caption is not written (fields.CLIP_WRITES): its save is refused with its sentence, nothing planned."""
        os.makedirs(self.folder, exist_ok=True)
        clip = os.path.join(self.folder, "e.mp4")
        with open(clip, "wb") as handle:
            handle.write(bytes(64))
        earlier = self.last_change()
        reply = self.post("/photos/write", {"op": "set", "changes": {clip: {
            "id": None, "title": "", "tags": [], "caption": "Gulls over the slipway",
            "base": {"tags": [], "title": "", "caption": ""}}}})
        self.assertEqual(400, reply.status_code, reply.data)
        self.assertIn(images.CLIP_NOT_EDITED, page_writes.why(reply.get_json()))
        self.assertEqual(earlier, self.last_change())

    def test_smart_rename_names_a_photo_by_its_title(self):
        path, _photo_id = self.made("Regatta - 07.jpg", 66, {"XMP:Title": "Pier at noon",
                                                             "XMP:Description": "A long day on the water"})
        reply = self.post("/photo/smart-rename", {"path": path, "grouping": "Harbour Day"})
        self.assertEqual(200, reply.status_code, reply.data)
        self.assertEqual("Harbour Day - 07 - Pier at noon.jpg", os.path.basename(reply.get_json()["new_path"]))


    def test_the_page_reads_a_titled_photos_description_as_its_caption_alike_from_its_row_and_from_its_file(self):
        """The caption a record carries (services.photos.page_record), from the row a library view and a folder scan of
        a held folder build it of, and from the file a scan of a folder the library does not hold reads. The live
        shapes: a Description held in IPTC alone (8,368 photo_index photos), one with a line break (5), one equal to the
        title (26 / 51 / 585 of three libraries: still the caption; the title and the caption are two values), a
        Description with no title (the title shown, so no caption), a title alone; counted 2026-12-04."""
        title = {"XMP:Title": "Pier at noon", "IPTC:ObjectName": "Pier at noon"}
        photos = {
            "iptc.jpg": ({**title, "IPTC:Caption-Abstract": "The whole crew rowing out\nPast the harbour wall"},
                         "The whole crew rowing out\nPast the harbour wall"),
            "equal.jpg": ({**title, "XMP:Description": "Pier at noon", "IPTC:Caption-Abstract": "Pier at noon"},
                          "Pier at noon"),
            "both.jpg": ({**title, "XMP:Description": "  Oars stacked by the boathouse door  ",
                          "IPTC:Caption-Abstract": "An older caption"}, "Oars stacked by the boathouse door"),
            "shown.jpg": ({"XMP:Description": "Gulls over the slipway"}, ""),
            "titled.jpg": (title, ""),
        }
        os.makedirs(self.elsewhere, exist_ok=True)
        ids = {}
        for seed, (name, (held, _caption)) in enumerate(sorted(photos.items()), start=71):
            _path, ids[name] = self.made(name, seed, held)
            S.damaged_photos.whole_jpeg(os.path.join(self.elsewhere, name), seed=seed)
            S.write_into(os.path.join(self.elsewhere, name), Subject=["Trips/Coast"], **held)

        def scanned(folder):
            reply = self.api("/folder/scan", query_string={"path": folder})
            self.assertEqual(200, reply.status_code, reply.data)
            return {record["filename"]: record for record in reply.get_json()}

        held_scan, read_scan = scanned(self.folder), scanned(self.elsewhere)
        self.assertEqual({name: (caption,) * 3 for name, (_held, caption) in photos.items()},
                         {name: (self.record(ids[name])["caption"], held_scan[name]["caption"], read_scan[name]["caption"])
                          for name in photos}, "(the library view's, the held folder's scan, a scan of the files)")
        self.assertEqual("Gulls over the slipway", read_scan["shown.jpg"]["title"], "its Description is the title shown")


if __name__ == "__main__":
    unittest.main()
