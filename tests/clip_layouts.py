"""The clip layouts captured from the live libraries (tests/fixtures/clip_layouts.json: one real clip of each class of
the libraries' clips, 12, captured read-only 2026-12-06; docs/plans/own-metadata-library.md, 'C1 census (2026-12-06)'),
built back into files: the corpus the library's own clip reader (tagpup.files.clip_fields) is held to against ExifTool
(test_a_clips_fields_read_from_its_boxes, test_an_index_reads_a_clips_fields_from_its_boxes). What the file may hold:
test_the_clip_layouts_hold_no_value_of_a_clip.
"""
import json
import os
import struct

FIXTURE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "clip_layouts.json")


def classes():
    """{a class's name: its capture (live, sizes, layout, file_size, boxes)}."""
    with open(FIXTURE, encoding="utf-8") as handle:
        return json.load(handle)["classes"]


def clips():
    """[(a file name, its bytes, its class's name)] of each class built back, in the order of the classes' names: a
    QuickTime class a .mov, the others an .mp4."""
    return [("class %02d%s" % (number, ".mov" if name.startswith("qt") else ".mp4"), built(held["boxes"])[0], name)
            for number, (name, held) in enumerate(sorted(classes().items()))]


def captured(box):
    """A captured box's bytes from its spans: every byte they leave out is zero."""
    out = bytearray(box["size"])
    for span in box["spans"]:
        part = bytes.fromhex(span[1]) * (span[2] if len(span) > 2 else 1)
        out[span[0]:span[0] + len(part)] = part
    return bytes(out)


def built(boxes, at=0, depth=0):
    """(the bytes of the boxes at `depth` from `at`, where the next one starts): a captured box as captured, a container
    its children (and the zeros after them its size held), a box of frame data empty."""
    made = b""
    while at < len(boxes) and boxes[at]["depth"] == depth:
        box, start = boxes[at], at
        children, at = built(boxes, at + 1, depth + 1)
        if box["spans"] is not None:
            made += captured(box)
        elif at > start + 1:
            held = sum(child["size"] for child in boxes[start + 1:at] if child["depth"] == depth + 1)
            content = children + bytes(box["size"] - 8 - held)
            made += struct.pack(">I", 8 + len(content)) + box["type"].encode("latin-1") + content
        else:
            usertype = bytes.fromhex(box.get("uuid", ""))
            made += struct.pack(">I", 8 + len(usertype)) + box["type"].encode("latin-1") + usertype
    return made, at
