"""The three block editors are called from one place, and a JPEG's layout is walked inside tagpup/files (guards).

`tagpup.files.segment_edits` decides which fields go to which segment of a JPEG and in what spelling (the XMP-only rule,
the dates' spelling, Orientation following into XMP); a second caller of xmp_packet, exif_block or iptc_block would be a
second copy of those rules. `in_place` was the one exception, laying the XMP padding of ExifTool's header copy with
`xmp_packet.padding`, until the own writer replaced that copy (docs/PLAN_OWN_METADATA.md, 4d). Each editor's own test
imports it; the tests are not looked at.

A photo's fields are read where its layout is walked (containers.read): in tagpup/files, the readers and writers
(field_values, in_place; segment_edits.held, docs/plans/own-metadata-library.md, J1). A service walking a layout of its
own would be a second reader of the fields, so `containers.read(` outside tagpup/files is refused but for the callers
OUTSIDE names, each reading no field: what it takes from the layout is where the segments and the picture lie.
"""
import ast
import os
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EDITORS = {"xmp_packet", "exif_block", "iptc_block"}
CALLER = os.path.join("tagpup", "files", "segment_edits.py")
#: Where a JPEG's layout is walked: the package that reads and writes its fields.
LAYOUTS = os.path.join("tagpup", "files") + os.sep
#: {file outside LAYOUTS: why it calls containers.read}: none reads a field.
OUTSIDE = {
    os.path.join("tagpup", "services", "metadata_check.py"):
        "the write check's `outside`: every segment but the metadata ones, and the picture, which no write may change",
    os.path.join("tagpup", "services", "picture_scrub.py"):
        "the review of a written file: where a JPEG's picture starts (its CRC) and what lies after a clip's last box",
    os.path.join("tagpup", "services", "segment_census.py"):
        "the census of the libraries' layouts: segments, their kinds and sizes, counted and bucketed, no value kept",
}


def _sources():
    for top in ("tagpup", "scripts", "tools"):
        for folder, _dirs, files in os.walk(os.path.join(ROOT, top)):
            for name in files:
                if name.endswith(".py"):
                    path = os.path.join(folder, name)
                    yield os.path.relpath(path, ROOT), path


def _editors_imported(tree):
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found |= {alias.name.rsplit(".", 1)[-1] for alias in node.names} & EDITORS
        elif isinstance(node, ast.ImportFrom):
            found |= {(node.module or "").rsplit(".", 1)[-1]} & EDITORS
            found |= {alias.name for alias in node.names} & EDITORS
    return found


def _layouts_walked(tree):
    """The lines of `tree` that walk a container's layout: a call of containers.read, or `read` imported from it."""
    found = []
    for node in ast.walk(tree):
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "read"
                and isinstance(node.func.value, ast.Name) and node.func.value.id == "containers"):
            found.append(node.lineno)
        elif (isinstance(node, ast.ImportFrom) and (node.module or "").rsplit(".", 1)[-1] == "containers"
              and any(alias.name == "read" for alias in node.names)):
            found.append(node.lineno)
    return found


class TheBlockEditorsHaveOneCaller(unittest.TestCase):

    def test_only_segment_edits_imports_an_editor(self):
        wrong = []
        for relative, path in _sources():
            own = os.path.splitext(os.path.basename(relative))[0]
            if relative == CALLER:
                continue
            with open(path, encoding="utf-8") as handle:
                tree = ast.parse(handle.read(), path)
            used = _editors_imported(tree) - {own}
            if used:
                wrong.append("%s imports %s" % (relative, ", ".join(sorted(used))))
        self.assertEqual([], wrong, "only tagpup/files/segment_edits.py calls the block editors")

    def test_a_layout_is_walked_in_tagpup_files_and_by_the_callers_named(self):
        wrong, seen = [], set()
        for relative, path in _sources():
            with open(path, encoding="utf-8") as handle:
                lines = _layouts_walked(ast.parse(handle.read(), path))
            if lines and relative in OUTSIDE:
                seen.add(relative)
            elif lines and not relative.startswith(LAYOUTS):
                wrong.append("%s:%s walks a layout" % (relative, ",".join(map(str, lines))))
        self.assertEqual([], wrong, "containers.read is tagpup/files', or a caller OUTSIDE names with its reason")
        self.assertEqual(set(OUTSIDE), seen, "a caller named that no longer walks a layout leaves OUTSIDE")

    def test_the_guard_sees_an_import(self):
        self.assertEqual({"exif_block"}, _editors_imported(ast.parse("from tagpup.files import containers, exif_block")))
        self.assertEqual({"iptc_block"}, _editors_imported(ast.parse("import tagpup.files.iptc_block as ib")))
        self.assertEqual({"xmp_packet"}, _editors_imported(ast.parse("from tagpup.files.xmp_packet import edit")))
        self.assertEqual([1], _layouts_walked(ast.parse("layout = containers.read(handle)")))
        self.assertEqual([1], _layouts_walked(ast.parse("from tagpup.files.containers import read")))
        self.assertEqual([], _layouts_walked(ast.parse("containers.read_at(handle, 0)")))


if __name__ == "__main__":
    unittest.main()
