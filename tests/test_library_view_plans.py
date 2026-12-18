"""The plans of what the library views ask of the database (tagpup.store.library_view; docs/ARCHITECTURE.md, phase 9a-2).

A page of a source must SEARCH an index, never SCAN photos: on the owner's library of 68,466 photos a scan of the
table is what made "everything under Trips/" and a folder's count slow once, and a 20,000-photo source must page
without one. The plans do not depend on how many rows a library has (it has no ANALYZE statistics, as photo_index has
none), so a library of some hundreds, made by the code that makes the real thing, shows the plan the real one gets; the
real scale is measured by hand on a synthetic library of photo_index's size (docs/ARCHITECTURE.md, phase 9a-2).

Each statement the store runs is captured as SQLite expands it and explained. Fictional names only.
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import photo_rows  # noqa: E402
from view_library import ViewLibrary  # noqa: E402

from tagpup.store import db, derived, photos, taxonomy  # noqa: E402
from tagpup.store import library_view as store  # noqa: E402


class Plans(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        class Case(unittest.TestCase):
            def runTest(self):
                pass
        cls.case = Case()
        cls.vl = ViewLibrary(cls.case)
        cls.addClassCleanup(cls.case.doCleanups)
        vl = cls.vl
        for name in ("Wren Halloway", "Rowan Thackeray", "Cora Ingersoll"):
            taxonomy.add_path(vl.conn, "People/" + name, root_has_face=1)
        for tag in ("Trips/Coast/Harbour", "Trips/Coast/Cliffs", "Trips/Lakes", "Activity/Sailing"):
            taxonomy.add_path(vl.conn, tag)
        batch = derived.Batch(vl.conn)
        known = taxonomy.read_people_vocabulary(vl.conn)
        tags = ["Trips/Coast/Harbour", "Trips/Coast/Cliffs", "Trips/Lakes", "Activity/Sailing", "People/Wren Halloway",
                "People/Rowan Thackeray", "People/Cora Ingersoll"]
        for number in range(900):
            path = os.path.join(vl.pictures, "%d" % (2015 + number % 8), "Event %02d" % (number % 40), "IMG_%04d.jpg" % number)
            fields = {"XMP:Subject": [tags[number % 7], tags[(number * 3) % 7]]}
            if number % 50:
                fields["EXIF:DateTimeOriginal"] = "%d:%02d:%02d 10:%02d:00" % (2015 + number % 8, number % 12 + 1, number % 28 + 1,
                                                                              number % 60)
            photo_rows.added(vl.conn, path)
            photos.record_indexed(vl.conn, path, photo_rows.as_read(path, fields), known=known, batch=batch)
        vl.conn.commit()
        cls.folder = os.path.join(vl.pictures, "2015", "Event 00")
        cls.top = os.path.join(vl.pictures, "2015")

    def plan_of(self, run):
        """[(statement, [plan lines])] of every statement `run(conn)` runs."""
        conn = db.connect(db.readonly_uri(self.vl.path), uri=True)
        statements = []
        conn.set_trace_callback(statements.append)
        try:
            run(conn)
        finally:
            conn.set_trace_callback(None)
        found = []
        for statement in statements:
            if statement.lstrip().upper().startswith(("SELECT", "WITH")):
                lines = [row[3] for row in conn.execute("EXPLAIN QUERY PLAN " + statement)]
                found.append((statement, lines))
        conn.close()
        return found

    def assert_searches(self, run, index):
        """Every page statement seeks `index` or another and scans no table; a count scans at most an index."""
        found = self.plan_of(run)
        text = "\n".join("\n".join(lines) for _statement, lines in found)
        self.assertIn(index, text)
        for statement, lines in found:
            if "sqlite_master" in statement or "FROM roots" in statement:
                continue
            for line in lines:
                if line.startswith("SCAN"):
                    self.assertTrue(statement.lstrip().upper().startswith("SELECT COUNT") and "COVERING INDEX" in line,
                                    "a scan: %s\n%s" % (statement, "\n".join(lines)))
        return text

    # ---- A source's whole id list (phase 9b-2) --------------------------------------------------

    def ids(self, source):
        return lambda conn: store.all_ids(conn, source, 200000)

    def test_the_whole_id_list_of_all_year_and_month_is_one_read_of_the_date_index_in_order(self):
        for source, index in ((store.Source(store.ALL), "idx_photos_taken"), (store.Source(store.YEAR, 2016), "idx_photos_year"),
                              (store.Source(store.MONTH, "2016-02"), "idx_photos_taken (taken>? AND taken<?)")):
            with self.subTest(kind=source.kind):
                text = self.assert_searches(self.ids(source), index)
                self.assertNotIn("TEMP B-TREE", text)

    def test_the_months_of_the_list_are_read_beside_its_ids_from_the_covering_date_index(self):
        """The date strip's months (docs/plans/timeline-scrubber.md, V58): the dated statement reads `substr(p.taken, 1, 7)`
        beside each id, which idx_photos_taken holds -- a covering index, no row of photos read, no sort; on photo_index
        36-60 ms against 24-51 for the ids alone, warm (2026-12-18) --, never a second statement grouping by month (22-59
        ms, a temp B-tree, and counts that agree with the list by convention only)."""
        for source in (store.Source(store.ALL), store.Source(store.ALL, only=store.VIDEO), store.Source(store.KEYWORD, "Trips")):
            for order in (store.TAKEN, store.TAKEN_DESC):
                with self.subTest(kind=source.kind, only=source.only, order=order):
                    found = self.plan_of(lambda conn: store.view_ids(conn, source, 200000, order))
                    self.assertFalse([statement for statement, _lines in found if "GROUP BY" in statement])
                    dated = [lines for statement, lines in found if "substr(p.taken, 1, 7)" in statement]
                    self.assertEqual(1, len(dated), "one statement reads the months, the dated one")
                    if source.kind == store.ALL and source.only is None:
                        self.assertIn("COVERING INDEX idx_photos_taken", "\n".join(dated[0]))
                        self.assertNotIn("TEMP B-TREE", "\n".join(dated[0]))

    def test_the_other_callers_of_the_id_list_do_not_read_the_months(self):
        """Select all over All photos and a collection's cover read the ids alone: no `substr(p.taken, 1, 7)` beside them."""
        for order in (store.TAKEN, store.TAKEN_DESC):
            found = self.plan_of(lambda conn: store.all_ids(conn, store.Source(store.ALL), 200000, order))
            self.assertFalse([statement for statement, _lines in found if "substr(" in statement])

    def test_a_window_across_the_years_seeks_each_years_range_of_the_date_index(self):
        """On This Day's window (store.DAY, docs/plans/on-this-day.md): its years read from idx_photos_year, then one range of
        idx_photos_taken a year, each sought (MULTI-INDEX OR), never the date index walked from the first year's range to
        the end of the library to spare the sort -- the bare OR of the ranges under ORDER BY taken did that: 73 ms for one
        day of photo_index, against 0.1 --; a pile dated to a 1st told by one seek of the date index. Every statement the
        grid's read runs (the list, the clips), for a day, a week holding a 1st, a week over the year end, and a day hiding a
        photo, a person (sought in idx_photo_people_tag) and a month-day."""
        hiding = store.Hidden(frozenset({1}), frozenset({2}), frozenset({"02-15"}))
        for name, window in (("a day", ("02-14", "02-14", 2015, 2022, store.NOTHING_HIDDEN)),
                             ("a week holding a 1st", ("02-27", "03-04", 2015, 2022, store.NOTHING_HIDDEN)),
                             ("a week over the year end", ("12-27", "01-02", 2015, 2022, store.NOTHING_HIDDEN)),
                             ("a day hiding", ("02-14", "02-16", 2015, 2022, hiding))):
            with self.subTest(window=name):
                found = self.plan_of(lambda conn: store.view_ids(conn, store.Source(store.DAY, window), 200000))
                text = "\n".join("\n".join(lines) for _statement, lines in found)
                self.assertIn("idx_photos_year (year>? AND year<?)", text)
                self.assertIn("MULTI-INDEX OR", text)
                self.assertIn("idx_photos_taken (taken>? AND taken<?)", text)
                if name == "a week holding a 1st":
                    self.assertIn("idx_photos_taken (taken=?)", text)
                if name == "a day hiding":
                    self.assertIn("idx_photo_people_tag (tag_id=?)", text)
                for statement, lines in found:
                    for line in lines:
                        self.assertFalse(line.startswith("SCAN") or line.endswith("(taken>?)"),
                                         "not a search of each range: %s\n%s" % (statement, "\n".join(lines)))

    def test_a_union_of_months_seeks_each_months_range_of_the_date_index(self):
        """Several month rows selected together (#3892): the bare OR of their ranges under ORDER BY taken walked the date index
        from the first month's start to the end of the library (22.7 ms for four Junes of photo_index, against 0.1)."""
        union = store.Source(store.ANY_OF, (store.Source(store.MONTH, "2016-06"), store.Source(store.MONTH, "2018-06"),
                                            store.Source(store.MONTH, "2020-06")))
        found = self.plan_of(lambda conn: store.view_ids(conn, union, 200000))
        text = "\n".join("\n".join(lines) for _statement, lines in found)
        self.assertIn("MULTI-INDEX OR", text)
        for statement, lines in found:
            for line in lines:
                self.assertFalse(line.endswith("(taken>?)"), "a walk of the date index: %s\n%s" % (statement, "\n".join(lines)))

    def test_the_whole_id_list_of_a_folder_a_keyword_and_a_person_scans_no_table(self):
        self.assert_searches(self.ids(store.Source(store.FOLDER, self.top, True)), "idx_photos_path_nocase (path>? AND path<?)")
        self.assert_searches(self.ids(store.Source(store.FOLDER, self.folder, False)), "idx_photo_folder_folder (folder_id=?)")
        self.assert_searches(self.ids(store.Source(store.KEYWORD, "Trips")), "idx_photo_tags_tag (tag_id=?)")
        found = self.plan_of(self.ids(store.Source(store.PERSON, "People/Wren Halloway")))
        self.assertIn("idx_photo_people_tag (tag_id=?)", "\n".join("\n".join(lines) for _statement, lines in found))

    def test_the_photos_with_no_tag_seek_photo_tags_by_photo_and_are_counted_by_a_covering_index(self):
        """#2837: the list walks the date index and seeks photo_tags's primary key for each photo; the navigator's count
        scans a covering index of photos, never the table and its BLOBs."""
        source = store.Source(store.UNTAGGED)
        text = self.assert_searches(self.ids(source), "idx_photos_taken")
        self.assertIn("PRIMARY KEY (photo_id=?)", text)
        text = self.assert_searches(lambda conn: store.count(conn, source), "PRIMARY KEY (photo_id=?)")
        self.assertIn("COVERING INDEX", text)

    def test_the_clip_statement_of_every_source_scans_no_photos(self):
        """view_ids reads a source's clips with `SELECT p.id FROM <from_> WHERE (<where>) AND p.kind = ? ORDER BY p.id`; the
        whole library's reads the clips' own index (migration 39, #2644), not every photo: on a copy of photo_index (2,179
        clips of 61,797) the statement took 47 ms as a scan and 1 ms by the index, warm."""
        def clips(source):
            found = self.plan_of(lambda conn: store.view_ids(conn, source, 200000))
            return [(statement, lines) for statement, lines in found if "p.kind" in statement]

        for name, source, index in (("whole library", store.Source(store.ALL), "idx_photos_clips"),
                                    ("folder", store.Source(store.FOLDER, self.folder, False), "idx_photo_folder_folder"),
                                    ("folder tree", store.Source(store.FOLDER, self.top, True), "idx_photos_path_nocase"),
                                    ("keyword", store.Source(store.KEYWORD, "Trips"), "idx_photo_tags_tag"),
                                    ("person", store.Source(store.PERSON, "People/Wren Halloway"), "idx_photo_people_tag"),
                                    ("year", store.Source(store.YEAR, 2016), "idx_photos_year"),
                                    ("month", store.Source(store.MONTH, "2016-02"), "idx_photos_taken"),
                                    ("no tag", store.Source(store.UNTAGGED), "idx_photos_clips")):
            with self.subTest(source=name):
                found = clips(source)
                self.assertEqual(1, len(found), "one clip statement")
                for statement, lines in found:
                    self.assertIn(index, "\n".join(lines))
                    self.assertFalse([line for line in lines if line in ("SCAN p", "SCAN photos")],
                                     "a scan of photos: %s\n%s" % (statement, "\n".join(lines)))

    def test_id_plans_gives_each_statement_with_its_plan_for_the_measurement_script(self):
        conn = db.connect(db.readonly_uri(self.vl.path), uri=True)
        try:
            statements, elapsed = store.id_plans(conn, store.Source(store.ALL), 1000)
        finally:
            conn.close()
        self.assertEqual(2, len(statements), "the dated photos, then the undated")
        self.assertTrue(all(lines and lines[0].startswith("SEARCH") for _sql, lines in statements))
        self.assertGreaterEqual(elapsed, 0)

    def test_the_whole_id_list_reads_the_ids_and_nothing_else(self):
        for source in (store.Source(store.ALL), store.Source(store.KEYWORD, "Trips"), store.Source(store.FOLDER, self.top, True)):
            for statement, _lines in self.plan_of(self.ids(source)):
                for column in ("raw_metadata", "tags", "captions", "embedding", "vector"):
                    self.assertNotRegex(statement, r"\b%s\b" % column)

    def test_recent_walks_down_the_date_index_and_reads_its_folders_photos_by_key(self):
        """Recent (services.recent): the walk is a SEARCH down idx_photos_taken that stops, never a sort of the library;
        each folder's photos and faces are read by photo_folder's folder index and the photos' key."""
        from tagpup.store import today as today_store

        def run(conn):
            found, _more = store.recent_folders(conn, 4, 2)
            today_store.in_folders(conn, [folder.id for folder in found])
        text = self.assert_searches(run, "idx_photos_taken")
        walk = next(lines for statement, lines in self.plan_of(lambda conn: store.recent_folders(conn, 4))
                    if "ORDER BY p.taken DESC" in statement)
        self.assertNotIn("TEMP B-TREE", "\n".join(walk))
        self.assertIn("idx_photo_folder_folder", text)
        self.assertIn("idx_faces_photo_id", text)

    # ---- The cards and the navigator ----------------------------------------------------------

    def test_the_cards_are_a_lookup_by_primary_key(self):
        text = self.assert_searches(lambda conn: store.card_rows(conn, range(1, 501)), "INTEGER PRIMARY KEY")
        self.assertNotIn("SCAN photos", text)

    def test_the_navigators_reads_scan_covering_indexes_only(self):
        for name, run in (("folders", store.folders), ("keywords", store.keyword_counts), ("people", store.people_counts),
                          ("dates", store.date_counts)):
            with self.subTest(section=name):
                for statement, lines in self.plan_of(run):
                    if "FROM roots" in statement or "FROM sqlite_master" in statement:
                        continue   # the library's roots: a row or two; whether the tree is there
                    for line in lines:
                        if line.startswith("SCAN (subquery"):
                            continue   # the per-set count of the keywords' one pass: its inner scan is checked below
                        if line.startswith("SCAN"):
                            # photo_tags is WITHOUT ROWID: its primary key is the table, read in photo order
                            self.assertTrue("COVERING INDEX" in line or line == "SCAN photo_tags" or "tag_taxonomy" in line
                                            or "folders" in line, "%s\n%s" % (statement, line))


if __name__ == "__main__":
    unittest.main()
