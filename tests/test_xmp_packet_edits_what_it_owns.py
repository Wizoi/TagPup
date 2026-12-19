"""An XMP packet as ExifTool lays it out, edited in the nine properties TagPup owns and in nothing else (F1).

The owner's photos carry ExifTool's packets: one rdf:Description a namespace, a line break and 24 lines of 100 spaces
of padding before `<?xpacket end='w'?>`. TagPup's own writer (docs/PLAN_OWN_METADATA.md, M2) changes a caption or a
keyword by splicing text into that packet: every byte it does not own stays the file's, the change is paid for out of
the padding so the container keeps its length, and a packet it does not wholly understand is refused, never repaired.
The values here are fictional; the layout is ExifTool's (docs/domains/files.md, "The XMP packet editor"), and the
two shapes of the live clips' packets, their text properties written as attributes of rdf:Description (Adobe's).

How a laid-out packet reads, and that a write changes its targets only, gives the bytes back when undone and changes
nothing the second time, is F12's (tests/test_a_photos_fields_read_and_written.py, on the corpus's `tagged` and
`premiere_mp4`); this file keeps the decisions inside a packet: its padding and reserve, the namespaces declared, the
wrapper, escaping, the attributes' bytes and the refusals; and the check of what an edit built before a byte of it is
written (APacketAWriteBuiltIsChecked, xmp_packet.checked: Q10 of docs/plans/own-metadata-library.md), whose refusal
the writer turns into no write (tests/test_a_photo_written_by_its_own_editors.py, tests/test_a_clip_patched_in_place.py).
"""
import os
import re
import sys
import unittest
from xml.parsers import expat

WORKSPACE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, WORKSPACE_DIR)

from tagpup.files import containers  # noqa: E402
from tagpup.files import xmp_packet as xp  # noqa: E402

sys.path.insert(0, os.path.join(WORKSPACE_DIR, "tests"))
from corpus import PREMIERE, premiere  # noqa: E402

BOM = chr(0xFEFF).encode("utf-8")
CR = chr(13)
BEGIN = b"<?xpacket begin='" + BOM + b"' id='W5M0MpCehiHzreSzNTczkc9d'?>"
END = b"<?xpacket end='w'?>"
URI = {name.split(":")[0]: uri for name, (uri, _, _) in xp.PROPERTIES.items()}
URI["photoshop"] = "http://ns.adobe.com/photoshop/1.0/"
URI["Iptc4xmpCore"] = "http://iptc.org/std/Iptc4xmpCore/1.0/xmlns/"
OWNED = sorted({name.encode() for name in xp.PROPERTIES})
#: A keyword outside cp1252 (Polish, Cyrillic and Japanese letters), spelled by its code points.
FAR = "".join(map(chr, (0x141, 0xF3, 0x64, 0x17A, 0x20, 0x414, 0x430, 0x447, 0x430, 0x20, 0x6771, 0x4EAC)))


def description(prefix, *lines):
    return (b" <rdf:Description rdf:about=''\n  xmlns:%s='%s'>\n" % (prefix.encode(), URI[prefix].encode())
            + b"".join(b"  " + line + b"\n" for line in lines) + b" </rdf:Description>\n")


def bag(name, *items):
    return b"\n  ".join([b"<%s>" % name, b" <rdf:Bag>"] + [b"  <rdf:li>%s</rdf:li>" % i for i in items]
                        + [b" </rdf:Bag>", b"</%s>" % name])


def alt(name, text):
    li = b"<rdf:li xml:lang='x-default'/>" if text is None else b"<rdf:li xml:lang='x-default'>%s</rdf:li>" % text
    return b"\n  ".join([b"<%s>" % name, b" <rdf:Alt>", b"  " + li, b" </rdf:Alt>", b"</%s>" % name])


def packet(*descriptions, wrapper=True, pad=xp.RESERVE):
    meta = (b"<x:xmpmeta xmlns:x='adobe:ns:meta/' x:xmptk='Image::ExifTool 12.76'>\n"
            b"<rdf:RDF xmlns:rdf='http://www.w3.org/1999/02/22-rdf-syntax-ns#'>\n"
            + b"".join(b"\n" + d for d in descriptions) + b"</rdf:RDF>\n</x:xmpmeta>")
    return BEGIN + b"\n" + meta + xp.padding(pad) + END if wrapper else meta + b"\n"


def caption_only(text=b"A day at the lake", **kw):
    return packet(description("dc", alt(b"dc:description", text)), **kw)


FULL = packet(
    description("dc", alt(b"dc:description", b"Picnic &amp; kites"), bag(b"dc:subject", b"Beach", b"Kites"),
                alt(b"dc:title", b"Shore"), b"<dc:creator>", b" <rdf:Seq>", b"  <rdf:li>Jo Brannock</rdf:li>",
                b" </rdf:Seq>", b"</dc:creator>"),
    description("exif", b"<exif:DateTimeOriginal>2019-07-14T10:22:31</exif:DateTimeOriginal>",
                b"<exif:ExifVersion>0232</exif:ExifVersion>"),
    description("lr", bag(b"lr:hierarchicalSubject", b"Places/Beach", b"People/Ida Corwell")),
    description("photoshop", b"<photoshop:DateCreated>2019-07-14T10:22:31</photoshop:DateCreated>"),
    description("tiff", b"<tiff:Orientation>1</tiff:Orientation>"),
    description("xmp", b"<xmp:CreateDate>2019-07-14T10:22:31</xmp:CreateDate>", b"<xmp:Rating>3</xmp:Rating>"),
    description("xmpMM", b"<xmpMM:DocumentID>xmp.did:0a1b2c</xmpMM:DocumentID>",
                b"<xmpMM:PreservedFileName>IMG_0001.JPG</xmpMM:PreservedFileName>"),
)
OWNED_ELEMENT = re.compile(rb"\s*<(%s)(?:\s[^>]*)?>.*?</\1>" % b"|".join(re.escape(n) for n in OWNED), re.S)
PADDING = re.compile(rb"(</x:xmpmeta>)\s*(<\?xpacket end)")


def unowned(data):
    """`data` with each owned element (and the whitespace before it) and the padding's width taken out."""
    return PADDING.sub(rb"\1\2", OWNED_ELEMENT.sub(b"", data))


def well_formed(data):
    expat.ParserCreate("UTF-8", " ").Parse(data, True)
    return True


class AnExifToolPacketReadAndWritten(unittest.TestCase):
    def edited(self, data, changes, **kw):
        result = xp.edit(data, changes, **kw)
        self.assertIsInstance(result, containers.Edited, result)
        return result

    def test_a_change_is_paid_for_out_of_the_padding(self):
        data = caption_only()
        longer = self.edited(data, {"dc:description": "A day at the lake, and then the rain"}).body
        self.assertEqual(len(data), len(longer))
        self.assertEqual(data.index(END), longer.index(END))
        grown_by = len(b", and then the rain")
        self.assertEqual(len(PADDING.search(data).group(0)) - grown_by, len(PADDING.search(longer).group(0)))
        self.assertTrue(longer.endswith(b"\n" + END))
        self.assertEqual(data, self.edited(longer, {"dc:description": "A day at the lake"}).body)

    def test_no_padding_refuses_unless_grow_and_grow_lays_the_reserve(self):
        data = caption_only(pad=0)
        self.assertIsInstance(xp.edit(data, {"dc:description": "A longer day at the lake"}), containers.Refusal)
        # the padding must keep its closing line break: a change that would eat it is refused too
        tight = caption_only(pad=5)
        self.assertIsInstance(xp.edit(tight, {"dc:description": "A day at the lake!!!!!"}), containers.Refusal)
        self.assertFalse(self.edited(tight, {"dc:description": "A day at the lake!!!!"}).length_changed)
        grown = self.edited(data, {"dc:description": "A longer day at the lake"}, grow=True)
        self.assertTrue(grown.length_changed)
        self.assertTrue(grown.body.endswith(b"</x:xmpmeta>" + xp.padding(xp.RESERVE) + END))
        small = self.edited(data, {"dc:description": "A longer day at the lake"}, grow=True, reserve=101).body
        self.assertTrue(small.endswith(b"</x:xmpmeta>" + xp.padding(101) + END))
        # a shorter value needs no padding: the bytes it frees become padding, and the length is kept
        shorter = self.edited(data, {"dc:description": "A day"})
        self.assertFalse(shorter.length_changed)
        self.assertTrue(shorter.body.endswith(b"</x:xmpmeta>" + xp.padding(len(b" at the lake")) + END))

    def test_padding_is_exiftools_lines(self):
        self.assertEqual(b"\n" + (b" " * 100 + b"\n") * 24, xp.padding(xp.RESERVE))
        self.assertEqual(b"", xp.padding(0))
        self.assertEqual(b"\n", xp.padding(1))
        for size in (1, 2, 100, 101, 102, 202, 2425, 5000):
            self.assertEqual(size, len(xp.padding(size)))
            self.assertTrue(xp.padding(size).endswith(b"\n") and not xp.padding(size).strip())

    def test_a_property_of_an_undeclared_namespace_is_declared_on_the_first_description(self):
        data = caption_only()
        result = self.edited(data, {"tiff:Orientation": "6", "dc:subject": ["Beach"]}).body
        self.assertIn(b"<rdf:Description rdf:about=''\n  xmlns:dc='%s'\n  xmlns:tiff='%s'>"
                      % (URI["dc"].encode(), URI["tiff"].encode()), result)
        self.assertEqual({"dc:description": "A day at the lake", "dc:subject": ["Beach"], "tiff:Orientation": "6"},
                         xp.read(result))
        self.assertEqual(1, result.count(b"<rdf:Description"))
        self.assertEqual(len(data), len(result))
        # an Iptc4xmpCore description first: its URI holds 'xmlns/', and the declaration still lands after it
        iptc = packet(description("Iptc4xmpCore", b"<Iptc4xmpCore:Location>Pier</Iptc4xmpCore:Location>"))
        result = self.edited(iptc, {"dc:title": "The pier"}).body
        self.assertIn(b"xmlns:Iptc4xmpCore='%s'\n  xmlns:dc='%s'>" % (URI["Iptc4xmpCore"].encode(), URI["dc"].encode()),
                      result)
        self.assertEqual({"dc:title": "The pier"}, xp.read(result))
        # cleared again, the property goes and its namespace's declaration stays (as ExifTool leaves an empty one)
        cleared = self.edited(result, {"dc:title": None}).body
        self.assertEqual({}, xp.read(cleared))
        self.assertIn(b"xmlns:dc=", cleared)

    def test_a_packet_with_no_wrapper_grows_only_when_asked_and_gets_no_padding(self):
        data = caption_only(wrapper=False)
        self.assertIsInstance(xp.edit(data, {"dc:description": "A day at the lake!"}), containers.Refusal)
        same_length = self.edited(data, {"dc:description": "A day at the loch"})
        self.assertFalse(same_length.length_changed)
        grown = self.edited(data, {"dc:description": "A day at the lake!"}, grow=True)
        self.assertTrue(grown.length_changed)
        self.assertEqual(len(data) + 1, len(grown.body))
        self.assertNotIn(b"xpacket", grown.body)

    def test_an_empty_caption(self):
        data = caption_only(None)
        self.assertEqual({"dc:description": ""}, xp.read(data))
        for nothing in ("", None):
            result = self.edited(data, {"dc:description": nothing})
            self.assertEqual(data, result.body)
        written = self.edited(data, {"dc:description": "Rain"}).body
        self.assertIn(b"<rdf:li xml:lang='x-default'>Rain</rdf:li>", written)
        self.assertEqual({"dc:description": "Rain"}, xp.read(written))
        self.assertEqual(len(data), len(written))

    def test_text_is_escaped_and_what_xml_cannot_carry_is_refused(self):
        text = "Fish & chips <hot> " + CR + "\nby the pier"
        result = self.edited(caption_only(), {"dc:description": text}).body
        self.assertIn(b"Fish &amp; chips &lt;hot&gt; &#xD;\nby the pier", result)
        self.assertEqual({"dc:description": text}, xp.read(result))
        for bad in (chr(0), chr(1), chr(8), chr(27), chr(0xFFFE)):
            self.assertIsInstance(xp.edit(caption_only(), {"dc:description": "a" + bad}), containers.Refusal)
            self.assertIsInstance(xp.edit(caption_only(), {"dc:subject": ["a" + bad]}), containers.Refusal)
        self.assertIsInstance(xp.edit(caption_only(), {"xmp:Rating": "3"}), containers.Refusal)
        # a Bag takes a list; an empty keyword is no keyword: refused, not written as <rdf:li></rdf:li> (ExifTool
        # drops one)
        self.assertIsInstance(xp.edit(caption_only(), {"dc:subject": "Beach"}), containers.Refusal)
        for name in ("dc:subject", "lr:hierarchicalSubject"):
            self.assertIsInstance(xp.edit(caption_only(), {name: ["Beach", ""]}), containers.Refusal)

    def test_what_it_does_not_wholly_understand_is_refused(self):
        dc = URI["dc"].encode()
        lake = caption_only()

        def before_caption(line):
            return lake.replace(b"\n  <dc:description>", b"\n  " + line + b"\n  <dc:description>")

        refused = {
            "an Alt as an attribute": lake.replace(b"rdf:about=''", b"rdf:about='' dc:title='Shore'"),
            "twice": packet(description("dc", alt(b"dc:description", b"One"), alt(b"dc:description", b"Two"))),
            "twice, two descriptions": packet(description("dc", alt(b"dc:description", b"One")),
                                              description("dc", alt(b"dc:description", b"Two"))),
            "two rdf:about": packet(description("dc", alt(b"dc:title", b"One")),
                                    description("tiff", b"<tiff:Orientation>1</tiff:Orientation>").replace(
                                        b"rdf:about=''", b"rdf:about='uuid:faf5bdd5'")),
            "a DTD": b"<!DOCTYPE x:xmpmeta [<!ENTITY e 'Shore'>]>" + caption_only(wrapper=False),
            "CDATA": lake.replace(b">A day at the lake<", b"><![CDATA[A day]]><"),
            "a comment": lake.replace(b">A day at the lake<", b">A day<!-- at --> the lake<"),
            # clearing the caption splices from the Description's start tag: the comment would go with it
            "a comment before a property": before_caption(b"<!-- Lakeside -->"),
            "text beside an element": before_caption(b"Lakeside"),
            "a processing instruction": before_caption(b"<?note Lakeside?>"),
            "a BOM": BOM + caption_only(wrapper=False),
            "UTF-16": caption_only(wrapper=False).decode().encode("utf-16-le"),
            "another language": lake.replace(b"x-default", b"en-GB"),
            "two languages": lake.replace(b"</rdf:Alt>", b" <rdf:li xml:lang='de'>Ein Tag</rdf:li>\n   </rdf:Alt>"),
            "a Seq for a Bag": packet(description("dc", bag(b"dc:subject", b"Beach").replace(b"Bag", b"Seq"))),
            "a Bag for text": packet(description("tiff", bag(b"tiff:Orientation", b"1"))),
            "bytes after the end": lake + b"\n<x/>",
            "a cut wrapper": lake[:-len(END)],
            "not XML": lake.replace(b"</rdf:RDF>", b"</rdf:RDX>"),
        }
        for why, data in refused.items():
            with self.subTest(why):
                self.assertIsInstance(xp.read(data), containers.Refusal)
                self.assertIsInstance(xp.edit(data, {"dc:description": "Rain"}), containers.Refusal)
                self.assertIsInstance(xp.edit(data, {"dc:description": None}), containers.Refusal)
        self.assertIn(b"xmlns:dc='%s'" % dc, lake)
        self.assertIsInstance(xp.edit(lake, {"dc:shiny": "x"}), containers.Refusal)
        # end='r' (26 of the 26 PNGs, laid by ExifTool's own PNG write): read and edited as any other, its end kept. A
        # PNG's rewrite grows it by what the change needs, its padding one line break (reserve XMP_PADDING_LEAST), and
        # a change that frees room leaves it as padding.
        marked = lake.replace(b"end='w'", b"end='r'")
        self.assertEqual("A day at the lake", xp.read(marked, also=True)["dc:description"])
        self.assertEqual("A day at the lake", xp.read(marked)["dc:description"])
        tight = marked[:marked.rindex(b"</x:xmpmeta>") + len(b"</x:xmpmeta>")] + b"\n<?xpacket end='r'?>"
        longer = xp.edit(tight, {"dc:description": "A long day at the lake"}, grow=True,
                         reserve=containers.XMP_PADDING_LEAST)
        self.assertEqual(len(tight) + len("long "), len(longer.body))
        self.assertTrue(longer.body.endswith(b"</x:xmpmeta>\n<?xpacket end='r'?>"))
        shorter = xp.edit(longer.body, {"dc:description": "A day"}, grow=True, reserve=containers.XMP_PADDING_LEAST)
        self.assertEqual(len(longer.body), len(shorter.body))
        self.assertTrue(shorter.body.endswith(b"\n<?xpacket end='r'?>"))
        self.assertEqual("A day", xp.read(shorter.body)["dc:description"])


#: A clip's packet as Adobe XMP Core 5.1.0-jc003 writes it (39 live): no wrapper, a self-closing Description.
BARE = b"""<x:xmpmeta xmlns:x="adobe:ns:meta/" x:xmptk="Adobe XMP Core 5.1.0-jc003">
  <rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">
    <rdf:Description rdf:about=""
        xmlns:exif="http://ns.adobe.com/exif/1.0/"
      exif:DateTimeOriginal="2017-08-19T09:41:27+01:00"
      exif:DateTimeDigitized="2017-08-19T09:41:27+01:00"/>
  </rdf:RDF>
</x:xmpmeta>
"""
class AClipsPacketWithItsPropertiesAsAttributes(unittest.TestCase):
    """The live clips' packets (docs/domains/files.md, "The XMP packet editor"): a text property written as an
    attribute reads as its element would, is changed where it stands (both F12's, on `premiere_mp4`), and a
    self-closing Description is opened to take a property; nothing else moves."""

    def edited(self, data, changes, **kw):
        result = xp.edit(data, changes, **kw)
        self.assertIsInstance(result, containers.Edited, result)
        self.assertTrue(well_formed(result.body))
        again = xp.edit(result.body, changes, **kw)
        self.assertEqual((result.body, False), (again.body, again.length_changed), "edited twice is edited once")
        return result

    def test_a_wrapped_rdf_root_with_no_xmpmeta_is_read_and_edited_its_root_kept(self):
        # 225 / 0 / 0 / 0 live packets (a phone's, then TagPup's writes): ExifTool reads them, and its write lays no
        # x:xmpmeta round the root it found (XMP_NO_XMPMETA); nor does the editor's.
        lake = caption_only()
        bare = re.sub(rb"<x:xmpmeta[^>]*>\n|\n</x:xmpmeta>", b"", lake)
        self.assertNotIn(b"xmpmeta", bare)
        for also in (True, False):
            self.assertEqual({"dc:description": "A day at the lake"}, xp.read(bare, also=also))
        edited = self.edited(bare, {"dc:description": "Rain"}).body
        self.assertEqual((len(bare), False, {"dc:description": "Rain"}),
                         (len(edited), b"xmpmeta" in edited, xp.read(edited)))
        self.assertIsNone(xp.checked(edited, bare, {"dc:description": "Rain"}))
        with self.subTest("unwrapped, read as well: the extended packet of a Pixel's motion photo through Google Photos"):
            unwrapped = re.sub(rb"<\?xpacket[^>]*\?>\n?", b"", bare).rstrip(b" \n") + b"\n"
            self.assertEqual({"dc:description": "A day at the lake"}, xp.read(unwrapped, also=True))
            edited = self.edited(unwrapped, {"dc:description": "Rain"}, grow=True).body
            self.assertEqual((False, {"dc:description": "Rain"}), (b"xmpmeta" in edited, xp.read(edited)))

    def test_blanks_after_the_wrappers_end_are_read_and_kept_by_an_edit(self):
        # 27 / 0 / 0 / 0 packets an EXIF's IFD0 holds: ExifTool reads them, and the library's write of such a packet
        # (segment_edits._ifd0_packet) keeps the blanks after its end as they were; anything else there is refused
        padded = caption_only() + b" " * 40 + b"\n"
        for also in (True, False):
            self.assertEqual({"dc:description": "A day at the lake"}, xp.read(padded, also=also))
        edited = self.edited(padded, {"dc:description": "Rain"}).body
        self.assertEqual((len(padded), True, {"dc:description": "Rain"}),
                         (len(edited), edited.endswith(END + b" " * 40 + b"\n"), xp.read(edited)))
        self.assertIsNone(xp.checked(edited, padded, {"dc:description": "Rain"}))
        self.assertIsInstance(xp.read(caption_only() + b" x", also=True), containers.Refusal)

    def test_a_value_xml_reads_otherwise_in_an_attribute_is_written_as_a_reference(self):
        text = "Fish & chips <by> the 'pier' \"at\"\tnoon" + CR + "\ncaf\u00e9"
        for data, quote in ((PREMIERE, b'"'), (PREMIERE.replace(b'"xmp.did:7c2d0e4a"', b"'xmp.did:7c2d0e4a'"), b"'")):
            with self.subTest(quote=quote):
                result = self.edited(data, {"xmpMM:DocumentID": text}).body
                self.assertEqual(text, xp.read(result)["xmpMM:DocumentID"])
                self.assertIn(b"DocumentID=" + quote + b"Fish &amp; chips &lt;by&gt;", result)
                self.assertIn(b"&#x9;noon&#xD;&#xA;caf\xc3\xa9" + quote, result)

    def test_an_attribute_cleared_goes_with_the_space_before_it(self):
        result = self.edited(PREMIERE, {"xmp:CreateDate": None})
        self.assertFalse(result.length_changed)
        self.assertEqual(PADDING.sub(rb"\1\2", PREMIERE.replace(b'\n   xmp:CreateDate="2018-06-02T14:03:11Z"', b"")),
                         PADDING.sub(rb"\1\2", result.body))
        self.assertNotIn("xmp:CreateDate", xp.read(result.body))
        last = self.edited(BARE, {"exif:DateTimeOriginal": None}, grow=True).body
        self.assertEqual(BARE.replace(b'\n      exif:DateTimeOriginal="2017-08-19T09:41:27+01:00"', b""), last)

    def test_a_keyword_goes_inside_the_description_after_its_children(self):
        result = self.edited(PREMIERE, {"dc:subject": ["Beach", "Wren Ashcombe"]})
        self.assertFalse(result.length_changed)
        self.assertIn(b"   </xmpMM:History>\n   <dc:subject>\n    <rdf:Bag>\n     <rdf:li>Beach</rdf:li>\n"
                      b"     <rdf:li>Wren Ashcombe</rdf:li>\n    </rdf:Bag>\n   </dc:subject>\n  </rdf:Description>",
                      result.body)
        self.assertEqual(1, result.body.count(b"xmlns:dc="))
        self.assertEqual(unowned(PREMIERE), unowned(result.body))

    def test_a_self_closing_description_is_opened_its_namespace_declared_in_its_start_tag(self):
        self.assertIsInstance(xp.edit(BARE, {"dc:subject": ["Beach"]}), containers.Refusal)
        result = self.edited(BARE, {"dc:subject": ["Beach"], "dc:description": "Kites"}, grow=True).body
        self.assertEqual(BARE.replace(b'+01:00"/>', b"""+01:00"
        xmlns:dc='http://purl.org/dc/elements/1.1/'>
     <dc:subject>
      <rdf:Bag>
       <rdf:li>Beach</rdf:li>
      </rdf:Bag>
     </dc:subject>
     <dc:description>
      <rdf:Alt>
       <rdf:li xml:lang='x-default'>Kites</rdf:li>
      </rdf:Alt>
     </dc:description>
    </rdf:Description>"""), result)
        self.assertEqual({"exif:DateTimeOriginal": "2017-08-19T09:41:27+01:00", "dc:subject": ["Beach"],
                          "dc:description": "Kites"}, xp.read(result))
        # declared already, and written <rdf:Description .../> with a space before the />: opened, no second declaration
        dc = URI["dc"].encode()
        declared = packet(b" <rdf:Description rdf:about=''\n  xmlns:dc='%s' />\n" % dc)
        self.assertEqual({}, xp.read(declared))
        opened = self.edited(declared, {"dc:title": "Shore"}).body
        self.assertIn(b"xmlns:dc='%s' >\n  <dc:title>" % dc, opened)
        self.assertIn(b"</dc:title>\n </rdf:Description>\n</rdf:RDF>", opened)
        self.assertEqual(1, opened.count(b"xmlns:dc="))

    def test_a_premiere_packet_of_200_kb_is_read_and_a_keyword_paid_for_out_of_its_padding(self):
        """No size is refused (owner, 2026-11-12): the 1 live packet over 64 KB, mostly XML, reads as PREMIERE does, and a
        keyword added keeps its length and taken off gives its bytes back."""
        big = premiere()
        self.assertEqual((16, 530), (big.count(b"<rdf:Description"), big.count(b"<rdf:li")))
        self.assertGreater(len(big), 200000)
        self.assertEqual(xp.read(PREMIERE), xp.read(big))
        added = self.edited(big, {"dc:subject": ["Wren Ashcombe"], "lr:hierarchicalSubject": ["People/Wren Ashcombe"]})
        self.assertEqual(len(big), len(added.body))
        self.assertEqual(big, self.edited(added.body, {"dc:subject": None, "lr:hierarchicalSubject": None}).body)

    def test_what_it_still_refuses(self):
        refused = {
            "an attribute and an element": BARE.replace(
                b"/>", b">\n<exif:DateTimeOriginal>2017</exif:DateTimeOriginal></rdf:Description>"),
            "an attribute twice, two descriptions": PREMIERE.replace(
                b"  </rdf:Description>", b'  </rdf:Description>\n  <rdf:Description rdf:about="" '
                                         b'xmlns:xmp="http://ns.adobe.com/xap/1.0/" xmp:CreateDate="2019"/>'),
            "a Bag as an attribute": BARE.replace(b"exif:DateTimeDigitized", b"xmlns:dc='%s' dc:subject"
                                                  % URI["dc"].encode()),
        }
        for why, data in refused.items():
            with self.subTest(why):
                self.assertIsInstance(xp.read(data), containers.Refusal)
                self.assertIsInstance(xp.edit(data, {"exif:DateTimeOriginal": "2020"}, grow=True), containers.Refusal)
        # dc bound to another namespace on the Description: a keyword cannot be declared there
        other = BARE.replace(b'xmlns:exif=', b'xmlns:dc="urn:another" xmlns:exif=')
        self.assertIsInstance(xp.edit(other, {"dc:subject": ["Beach"]}, grow=True), containers.Refusal)
        # the bare packet has no padding: a date longer than the one it holds is written only when it may grow
        longer = {"exif:DateTimeOriginal": "2017-08-19T10:00:00.5+01:00"}
        self.assertIsInstance(xp.edit(BARE, longer), containers.Refusal)
        self.assertTrue(self.edited(BARE, longer, grow=True).length_changed)

    def test_one_byte_changed_anywhere_in_the_bare_packet(self):
        edited = 0
        for at in range(len(BARE)):
            flip = (0x01, 0x20, 0x80)[at % 3]
            data = BARE[:at] + bytes([BARE[at] ^ flip]) + BARE[at + 1:]
            result = xp.edit(data, {"exif:DateTimeOriginal": "2017-08-19T10:00:00+01:00", "dc:subject": ["Pier"]},
                             grow=True)
            if isinstance(result, containers.Refusal):
                continue
            with self.subTest(at=at):
                self.assertIsNone(xp.checked(result.body, data, {"exif:DateTimeOriginal": "2017-08-19T10:00:00+01:00",
                                                                 "dc:subject": ["Pier"]}))
                self.assertTrue(well_formed(result.body))
                held = xp.read(result.body)
                self.assertEqual(("2017-08-19T10:00:00+01:00", ["Pier"]),
                                 (held["exif:DateTimeOriginal"], held["dc:subject"]))
                edited += 1
        self.assertGreater(edited, 0)


class APacketAWriteBuiltIsChecked(unittest.TestCase):
    """What xmp_packet.edit built passes xmp_packet.checked, strict and its own, before a byte of it is written; a
    packet a fault of the writer would make -- each stood in here by the edit's bytes damaged -- fails it with one
    sentence."""

    CHANGES = {"dc:subject": ["Fish & Chips", FAR, "a > b"], "lr:hierarchicalSubject": ["Places/Pier"],
               "dc:description": "Rain & <wind>"}

    def built(self):
        old = packet(description("dc", alt(b"dc:description", b"A day at the lake"), alt(b"dc:title", b"Shore")))
        result = xp.edit(old, self.CHANGES)
        self.assertIsInstance(result, containers.Edited, result)
        return old, result.body

    def test_an_ampersand_a_keyword_outside_cp1252_and_escapes_pass(self):
        old, body = self.built()
        self.assertIsNone(xp.checked(body, old, self.CHANGES))
        self.assertIn(b"<rdf:li>Fish &amp; Chips</rdf:li>", body)
        self.assertIn(b"<rdf:li>%s</rdf:li>" % FAR.encode("utf-8"), body)
        self.assertIn(b"Rain &amp; &lt;wind&gt;", body)
        # a packet as it stands passes too: the check refuses what a write built, never what a photo holds
        self.assertIsNone(xp.checked(FULL, FULL, {}))

    def test_a_packet_a_faulty_write_would_build_fails_with_one_sentence(self):
        old, body = self.built()
        lr = re.search(rb"\s+xmlns:lr='[^']*'", body).group(0)
        faults = {
            "a bare ampersand": (body.replace(b"Fish &amp; Chips", b"Fish &    Chips"), "not well-formed"),
            "a bare >": (body.replace(b"a &gt; b", b"a > b"), "> not escaped"),
            "a C0 character": (body.replace(b"Fish", b"Fi" + bytes([1]) + b"h"), "control character"),
            "a C0 character as a reference": (body.replace(b"Fish", b"F&#x1;h"), "not well-formed"),
            "not UTF-8": (body.replace(FAR.encode("utf-8"), FAR.encode("utf-16-le")[:6]), "not UTF-8"),
            "a namespace not declared": (body.replace(lr, b" " * len(lr)), "not well-formed"),
            "a keyword not as given": (body.replace(b"Fish &amp; Chips", b"Fish &amp; Chipz"),
                                       "dc:subject does not read back"),
            "another owned property changed": (body.replace(b">Shore<", b">Shove<"), "dc:title does not read back"),
        }
        for why, (damaged, said) in faults.items():
            with self.subTest(why):
                self.assertNotEqual(body, damaged)
                failed = xp.checked(damaged, old, self.CHANGES)
                self.assertIsInstance(failed, containers.Refusal)
                self.assertIn(said, failed.reason)
                self.assertTrue(failed.reason.startswith("The XMP this change built failed") and
                                failed.reason.endswith("nothing was written."), failed.reason)


class APacketDamagedAnywhere(unittest.TestCase):
    """A packet cut short or with one byte changed is refused or edited whole, what the edit built passing its check;
    nothing else ever comes back."""

    CHANGES = {"dc:description": "Rain at the pier", "dc:subject": ["Beach", "Pier"], "tiff:Orientation": None}

    def check(self, data):
        self.assertIsInstance(xp.read(data), (dict, containers.Refusal))
        result = xp.edit(data, self.CHANGES)
        if isinstance(result, containers.Refusal):
            return 0
        self.assertIsNone(xp.checked(result.body, data, self.CHANGES))
        self.assertTrue(well_formed(result.body))
        self.assertEqual(len(data), len(result.body))
        held = xp.read(result.body)
        self.assertEqual(("Rain at the pier", ["Beach", "Pier"]), (held["dc:description"], held["dc:subject"]))
        self.assertNotIn("tiff:Orientation", held)
        self.assertEqual(unowned(data), unowned(result.body))
        return 1

    def test_cut_short_at_every_seventh_byte(self):
        edited = sum(self.check(FULL[:end]) for end in range(0, len(FULL), 7))
        self.assertEqual(0, edited)

    def test_a_bake_nested_past_pythons_recursion_limit_is_refused_with_a_sentence(self):
        # A hostile structure, 700 levels deep: a photo's read refuses it (no RecursionError out of a read); ExifTool's
        # bake of MWG's regions nests 6 deep (0 live deeper: user action none through the real writers)
        level = b"<mwg-rs:RegionList rdf:parseType='Resource'>"
        regions = (b"<mwg-rs:Regions rdf:parseType='Resource'>" + level * 700 + b"</mwg-rs:RegionList>" * 700
                   + b"</mwg-rs:Regions>")
        data = packet(b" <rdf:Description rdf:about=''\n  xmlns:mwg-rs='%s'>\n  %s\n </rdf:Description>\n"
                      % (xp._MWG_RS.encode(), regions))
        found = xp.read(data, also=True)
        self.assertIsInstance(found, containers.Refusal)
        self.assertIn("deeper", found.reason)

    def test_one_byte_changed_anywhere(self):
        edited = 0
        for at in range(len(FULL)):
            flip = (0x01, 0x20, 0x80)[at % 3]
            with self.subTest(at=at, flip=flip):
                edited += self.check(FULL[:at] + bytes([FULL[at] ^ flip]) + FULL[at + 1:])
        self.assertGreater(edited, 0)


if __name__ == "__main__":
    unittest.main()
