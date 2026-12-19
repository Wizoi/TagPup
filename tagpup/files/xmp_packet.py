"""The properties TagPup owns in an XMP packet, read and edited as text (docs/PLAN_OWN_METADATA.md, M2).

Pure: bytes in, bytes out, no file and no container; a JPEG's segment and a clip's box both hand it the packet alone.

`read(packet)` is {name: value} of the owned properties the packet holds (a Bag a list of str, the rest a str);
`read(packet, also=True)` the properties READ as well, which nothing edits -- the bake's among them, a structure or a
list as ExifTool's `-struct` read answers it (_structured), in the forms ExifTool writes it. A packet whose root is
rdf:RDF with no x:xmpmeta, in a whole wrapper, is read and edited, its root kept as found (_Packet). A text
property is read alike written as an element or as an attribute of rdf:Description (`xmp:CreateDate="..."`, as Adobe's
tools write a clip's packet); an edit changes such an attribute's value where it stands, or removes the attribute, and
a property added to a self-closing `<rdf:Description .../>` opens it.
`edit(packet, changes)` sets each named property to its value (None, '' or [] clears it) and answers `containers.Edited`: every byte
outside the owned properties' own elements is the packet's as it was -- other namespaces, comments, attribute order,
quotes, whitespace -- and the change is paid for out of the padding before `<?xpacket end`, so the packet keeps its
length; only `grow=True` lets it grow, laying `reserve` bytes of fresh padding. A value equal to what the packet holds
changes no byte; a Bag keeps the order it is given, a repeat dropped.

`blank()` is a wrapped packet holding nothing, with RESERVE bytes of padding: a clip with no XMP is given it,
edited, as its first packet (tagpup.files.segment_edits.new_packet; tagpup.files.clip_patch appends it).

`split(packet)` lays a packet an edit grew past what a JPEG's segment holds (MAIN_MOST) as ExifTool's write lays it: its
padding dropped where that is enough, else whole rdf:Descriptions moved into an extended packet, which `parts` cuts into
the extension segments' bodies and `joined` reads back (the library's rewrite, segment_edits.new_file). `rejoined(main,
extended)` is the other way: a photo's main packet holding its extension's descriptions again, for a rewrite to edit and
split anew, as ExifTool's write reads both and writes them again.

The bake (tagpup.files.bake; docs/plans/own-metadata-library.md, J3c) is owned as the rest is: TagPup's namespace's
texts and FaceVectors (an rdf:Seq), and MWG's regions, a structure (mwg-rs:Regions, which ExifTool names RegionInfo),
each laid as ExifTool lays it -- a namespace no rdf:Description declares in an rdf:Description of its own after the
others (the split moves whole descriptions, so a bake laid in another's could not leave the main packet), a structure's
fields sorted by name, MWG's in its namespace and an Area's and a Dimensions' in theirs (stArea, stDim) -- and a list or
a structure written whole, in place of the one held.

No size is refused here (owner, 2026-11-12): a JPEG's packet is bounded by its segment (containers.MOST_BODY), a
patch never grows it and the rewrite splits one grown past it (`split`); a clip's is bounded by the journal's cap on a
patch (tagpup.store.file_journal.PATCH_CAP).

Either answers `containers.Refusal`, a sentence, for a packet it does not wholly understand: it never repairs one. What it
refuses, with the counts of the three libraries behind each rule: docs/domains/files.md, "The XMP packet editor".

`checked(packet, old, changes)` is the strict check of what `edit(old, changes)` built, before a byte of it is written
(Q10 of docs/plans/own-metadata-library.md): segment_edits calls it on every packet it gives in_place, and a packet that
fails it is no write, refused with its sentence (NOT_CHECKED). The read back after the write is the library's own reader.
"""
import hashlib
import re
import struct
from xml.parsers import expat

from tagpup.files import bake, containers

RDF = "http://www.w3.org/1999/02/22-rdf-syntax-ns#"
_META = "adobe:ns:meta/"
#: The x:xmpmeta start tag of a packet the library lays whole: a blank one, and an extended packet split from a packet
#: whose root is rdf:RDF (ExifTool's extended packet is always in one: WriteXMP.pl, LimitXMPSize).
_XMPMETA_OPEN = b"<x:xmpmeta xmlns:x='adobe:ns:meta/'>\n"
_DC = "http://purl.org/dc/elements/1.1/"
_MWG_RS = "http://www.metadataworkinggroup.com/schemas/regions/"
#: The namespaces of the structures MWG's regions name, and the prefix ExifTool declares each by: a region's Area's
#: fields, AppliedToDimensions' fields. Every other field of the regions is MWG's, named as the read names it.
_AREA, _DIMENSIONS = "http://ns.adobe.com/xmp/sType/Area#", "http://ns.adobe.com/xap/1.0/sType/Dimensions#"
_PREFIXES = {_MWG_RS: "mwg-rs", _AREA: "stArea", _DIMENSIONS: "stDim"}
_FIELDS_IN = {"Area": _AREA, "AppliedToDimensions": _DIMENSIONS}
#: The bake's properties (tagpup.files.bake): TagPup's own, by the names of bake.OWN, and MWG's regions, whose
#: property ExifTool names RegionInfo. "Structured": read as ExifTool's `-struct` read answers it, whatever its shape
#: (_structured), and written as a structure; "Seq": FaceVectors, read so too, written an rdf:Seq. 62,158 of 62,161
#: JPEGs hold a bake. Each laid in an rdf:Description of its own namespace where the packet has none (_described).
BAKE = {**{"tagpup:" + key.split(":")[1]: (bake.URI, key.split(":")[1], "Seq" if key == bake.FACE_VECTORS else "Text")
           for key in sorted(bake.OWN, key=str.lower)},
        "mwg-rs:Regions": (_MWG_RS, "Regions", "Structured")}
_XML_LANG = ("http://www.w3.org/XML/1998/namespace", "lang")
#: name: (namespace URI, local name, form). A property is found by its URI; the name's prefix is the one declared for a
#: packet that has no declaration of the URI.
PROPERTIES = {
    "dc:subject": (_DC, "subject", "Bag"),
    "dc:description": (_DC, "description", "Alt"),
    "dc:title": (_DC, "title", "Alt"),
    "lr:hierarchicalSubject": ("http://ns.adobe.com/lightroom/1.0/", "hierarchicalSubject", "Bag"),
    "exif:DateTimeOriginal": ("http://ns.adobe.com/exif/1.0/", "DateTimeOriginal", "Text"),
    "xmp:CreateDate": ("http://ns.adobe.com/xap/1.0/", "CreateDate", "Text"),
    "tiff:Orientation": ("http://ns.adobe.com/tiff/1.0/", "Orientation", "Text"),
    "xmpMM:DocumentID": ("http://ns.adobe.com/xap/1.0/mm/", "DocumentID", "Text"),
    "xmpMM:PreservedFileName": ("http://ns.adobe.com/xap/1.0/mm/", "PreservedFileName", "Text"),
    **BAKE,
}
#: Properties read, never edited (read's `also`): the camera, the lens (photo_meta's XMP:LensModel and XMP:LensMake are
#: CIPA's exifEX namespace; aux:Lens is no name ExifTool answers either by) and the Rating.
READ = {
    "tiff:Make": ("http://ns.adobe.com/tiff/1.0/", "Make", "Text"),
    "tiff:Model": ("http://ns.adobe.com/tiff/1.0/", "Model", "Text"),
    "exifEX:LensMake": ("http://cipa.jp/exif/1.0/", "LensMake", "Text"),
    "exifEX:LensModel": ("http://cipa.jp/exif/1.0/", "LensModel", "Text"),
    "xmp:Rating": ("http://ns.adobe.com/xap/1.0/", "Rating", "Text"),
}
#: The main packet's property naming the GUID of the extension it goes on in (joined).
EXTENDED = "xmpNote:HasExtendedXMP"
_NOTE = "http://ns.adobe.com/xmp/note/"
READ[EXTENDED] = (_NOTE, "HasExtendedXMP", "Text")
#: The longest packet a JPEG's main XMP segment holds, its head taken off a segment's body: 65,504, ExifTool's limit too
#: (Writer.pl's $maxXMPLen less the APP1 header).
MAIN_MOST = containers.MOST_BODY - len(containers.XMP_HEAD)
#: The most bytes of an extended packet one extension segment holds, after its head, GUID, length and offset: 65,458,
#: as ExifTool cuts one (WriteMultiXMP).
PART_MOST = containers.MOST_BODY - len(containers.XMP_EXTENSION_HEAD) - 40
#: Why a packet `split` built is no write: it does not read back as the packet it was split from (a fault of the
#: writer's, refused as `checked` refuses one).
NOT_SPLIT = "The XMP split over its segments does not read back as the packet it was split from"
#: Why a photo's extended XMP is not read (joined): 0 of the 2,585 JPEGs with an extension (2,488 / 85 / 5 / 7).
EXTENSION_NOT_WHOLE = ("Its XMP goes on in extension segments that are not whole (a part missing, repeated or cut, or "
                       "a GUID or digest its main packet does not name); nothing was read from it.")
#: The namespaces of the fields of a structure a read takes: MWG's regions' own, and its Area's and Dimensions' types.
#: A field in another (a program's extension of a region) is refused: ExifTool names one by its group, not as here.
_STRUCT_NAMESPACES = frozenset(_PREFIXES)
#: A structure's field name a write lays as an element's local name.
_FIELD_NAME = re.compile(r"[A-Za-z][A-Za-z0-9]*\Z")
_PARSE_TYPE = (RDF, "parseType")
#: How deep a bake's structure is read: MWG's regions as ExifTool writes them nest 5 levels (RegionList, its rdf:li, an
#: Area, its X); one deeper than this is refused, long before Python's recursion limit.
_DEEPEST = 32
_NAMES = {(uri, local): name for name, (uri, local, _) in PROPERTIES.items()}
_READ_NAMES = {**_NAMES, **{(uri, local): name for name, (uri, local, _) in READ.items()}}
_FORMS = {name: form for name, (_uri, _local, form) in {**PROPERTIES, **READ}.items()}
#: The whitespace a grown packet is given after its XML: ExifTool's, a line break and 24 lines of 100 spaces (3,549 of
#: the 3,558 wrapped packets read).
RESERVE = 1 + 24 * 101
_TAG_END = re.compile(rb"(?:[^>'\"]|'[^']*'|\"[^\"]*\")*>")
_BEGIN = re.compile(rb"<\?xpacket begin=[^>]*\?>\s*\Z")
#: A packet's end, `w` or `r`: ExifTool lays `r` in every PNG it writes (measured 2026-12-06; 26 of the 26 PNGs hold
#: one), and reads and edits such a packet as any other; so does an edit here, the end kept as it is.
_END = re.compile(rb"(\s*)<\?xpacket end=(['\"])[rw]\2\?>\Z")
#: What XML 1.0 cannot carry, even as a character reference (its Char production).
_NOT_XML = re.compile("[^\t\n\r -%s%s-%s%s-%s]" % (chr(0xD7FF), chr(0xE000), chr(0xFFFD), chr(0x10000), chr(0x10FFFF)))
#: The C0 control characters but tab, line feed and carriage return, as bytes: what `checked` refuses anywhere in a packet.
_C0 = bytes(sorted(set(range(32)) - {9, 10, 13}))
#: Why a write's packet is no write (checked): what failed inside.
NOT_CHECKED = "The XMP this change built failed TagPup's check before a byte was written (%s); nothing was written."


#: A packet whose rdf:Description carries an attribute with no namespace: RDF's form before 2004 (`about=''`).
NO_NAMESPACE = ("The packet's rdf:Description holds the attribute %s with no namespace, RDF's old form, which TagPup "
                "does not read.")


class _Refused(Exception):
    pass


class _Node:
    """An element: its namespace URI, local name and prefix, attributes by (URI, local), the {URI: prefix} in scope, and
    its byte offsets: start, after its start tag, its end tag's start, its end (the last two the first's for <a/>)."""
    __slots__ = ("uri", "local", "prefix", "attrs", "attr_prefixes", "scope", "start", "open_end", "close_start", "end",
                 "children", "text")

    def __init__(self, name, attrs, scope, start, open_end):
        parts = name.split(" ")
        self.uri, self.local = (parts[0], parts[1]) if len(parts) > 1 else ("", parts[0])
        self.prefix = parts[2] if len(parts) > 2 else ""
        self.attrs = {tuple(key.split(" ")[:2]): value for key, value in attrs.items()}
        self.attr_prefixes = {tuple(key.split(" ")[:2]): (key.split(" ") + ["", ""])[2] for key in attrs}
        self.scope, self.start, self.open_end = scope, start, open_end
        self.close_start = self.end = open_end
        self.children, self.text = [], []

    def name(self):
        return (self.uri, self.local)

    def qname(self):
        return ((self.prefix + ":" if self.prefix else "") + self.local).encode()

    @property
    def closed(self):
        """True for an element written <a/>."""
        return self.end == self.open_end


class _Attribute:
    """A property written as an attribute: the byte offsets of the attribute (the whitespace before it included) and
    of its value, and the quote around the value."""
    __slots__ = ("start", "value_start", "value_end", "end", "quote")

    def __init__(self, start, value_start, value_end, end, quote):
        self.start, self.value_start, self.value_end, self.end, self.quote = start, value_start, value_end, end, quote


_ELEMENT_NAME = re.compile(rb"<[^\s/>]+")
_ATTRIBUTE = re.compile(rb"\s+([^\s=/>]+)\s*=\s*(?:'([^']*)'|\"([^\"]*)\")")


def _attribute(data, node, key):
    """The _Attribute of `node`'s attribute `key` (URI, local), found by its name in the start tag, attribute by
    attribute (a value may hold another attribute's name); expat has read the tag, so each one matches."""
    prefix = node.attr_prefixes[key]
    wanted = ((prefix + ":" if prefix else "") + key[1]).encode("utf-8")
    at = _ELEMENT_NAME.match(data, node.start).end()
    while True:
        found = _ATTRIBUTE.match(data, at)
        if found is None:
            raise _Refused("An attribute of rdf:Description could not be found in its start tag.")
        if found.group(1) == wanted:
            group = 2 if found.group(2) is not None else 3
            return _Attribute(found.start(), found.start(group), found.end(group), found.end(),
                              data[found.start(group) - 1:found.start(group)].decode())
        at = found.end()


def _tree(data):
    """The root _Node of `data`; raises _Refused for what is not well-formed XML with namespaces, or holds a DTD, a
    comment, a CDATA section, a processing instruction inside it, or text beside an element: an edit that removes a
    property splices from the element before it, so nothing but whitespace may lie between two. An element's text keeps
    each carriage return its bytes hold, as ExifTool reads it (_returns_kept)."""
    parser = expat.ParserCreate("UTF-8", " ")
    parser.namespace_prefixes = True
    stack, pending, roots = [], {}, []

    def doctype(*_):
        raise _Refused("The packet holds a DTD or an entity declaration.")

    def start(name, attrs):
        at = parser.CurrentByteIndex
        scope = dict(stack[-1].scope if stack else {})
        scope.update(pending)
        pending.clear()
        node = _Node(name, attrs, scope, at, _TAG_END.match(data, at).end())
        (stack[-1].children if stack else roots).append(node)
        stack.append(node)

    def end(_name):
        node = stack.pop()
        if node.children and "".join(node.text).strip():
            raise _Refused("The packet holds text beside an element.")
        if data[node.open_end - 2:node.open_end] != b"/>":
            node.close_start = parser.CurrentByteIndex
            node.end = data.index(b">", node.close_start) + 1
            if not node.children and b"\r" in data[node.open_end:node.close_start]:
                node.text = [_returns_kept(data[node.open_end:node.close_start])]

    def text(chunk):
        if stack:
            stack[-1].text.append(chunk)

    def other(*_):
        if stack:
            raise _Refused("The packet holds a comment, a CDATA section or a processing instruction.")

    parser.StartDoctypeDeclHandler = parser.EntityDeclHandler = doctype
    parser.CommentHandler = parser.StartCdataSectionHandler = parser.ProcessingInstructionHandler = other
    parser.StartElementHandler, parser.EndElementHandler, parser.CharacterDataHandler = start, end, text
    parser.StartNamespaceDeclHandler = lambda prefix, uri: pending.__setitem__(uri, prefix or "")
    try:
        parser.Parse(data, True)
    except expat.ExpatError as problem:
        raise _Refused("The packet is not well-formed XML (%s)." % expat.ErrorString(problem.code)) from None
    return roots[0]


def _returns_kept(raw):
    """The text of an element whose bytes `raw` hold a carriage return, each one kept: XML's end-of-line rule, which
    expat applies, reads CR LF and a lone CR as LF, where ExifTool keeps them (its rewrite of a caption holding CR LF
    writes the bytes); a CR written &#13; is kept by both."""
    return "".join(_tree(b"<t>" + raw.replace(b"\r", b"&#13;") + b"</t>").text)


def _text(node):
    """`node`'s text, refusing one with children or written as <a/>."""
    if node.children or node.end == node.open_end:
        raise _Refused("not text")
    return "".join(node.text)


def _structured(node, depth=0):
    """What `node` holds as ExifTool's `-struct` read answers it, in the forms ExifTool writes a bake in (every live
    bake is its write): a structure {Field: value} of an rdf:parseType="Resource" element's fields, each named by its
    local name with a capital first letter; a list of an rdf:Bag's or rdf:Seq's items ("" for none); or its text. A
    structure written another way (an rdf:Description, attributes, an rdf:Alt), or nested deeper than _DEEPEST, is
    refused: no live bake holds one."""
    if depth > _DEEPEST:
        raise _Refused("A value of the bake nests deeper than %d levels, which TagPup does not read." % _DEEPEST)
    if node.attrs.get(_PARSE_TYPE) == "Resource" and len(node.attrs) == 1:
        return _fields(node.children, depth + 1)
    if node.attrs:
        raise _Refused("A value of the bake is written with attributes, which TagPup does not read.")
    if not node.children:
        return "".join(node.text)
    container = node.children[0]
    items = container.children
    if (len(node.children) != 1 or container.name() not in ((RDF, "Bag"), (RDF, "Seq")) or container.attrs
            or any(item.name() != (RDF, "li") for item in items)):
        raise _Refused("A value of the bake is no rdf:Bag or rdf:Seq of rdf:li TagPup reads.")
    return [_structured(item, depth + 1) for item in items] if items else ""


def _fields(children, depth):
    """{Field: value} of a structure's `children` (_Node), each named by its local name with a capital first letter, as
    ExifTool names a field of MWG's regions (_STRUCT_NAMESPACES alone)."""
    found = {}
    for child in children:
        uri, local = child.name()
        if uri not in _STRUCT_NAMESPACES:
            raise _Refused("The regions hold a field outside MWG's namespaces (%s), which TagPup does not read." % local)
        field = local[:1].upper() + local[1:]
        if field in found:
            raise _Refused("A structure names its field %s twice." % field)
        found[field] = _structured(child, depth)
    return found


def _value(name, node):
    """The value of property `name` held in `node`, refusing a form TagPup does not write."""
    form = _FORMS[name]
    if form in ("Structured", "Seq"):
        return _structured(node)
    try:
        if node.attrs:
            raise _Refused("attributes")
        if form == "Text":
            return _text(node)
        container = node.children[0] if len(node.children) == 1 else None
        items = container.children if container else []
        if (container is None or container.name() != (RDF, form) or container.attrs or not items
                or "".join(node.text + container.text).strip() or any(item.name() != (RDF, "li") for item in items)):
            raise _Refused("container")
        if form == "Alt":
            if len(items) != 1 or items[0].attrs != {_XML_LANG: "x-default"}:
                raise _Refused("languages")
            # An empty caption is written <rdf:li xml:lang='x-default'/> (308 of the 3,565 packets read).
            return "" if items[0].end == items[0].open_end else _text(items[0])
        if any(item.attrs for item in items):
            raise _Refused("item attributes")
        return [_text(item) for item in items]
    except _Refused:
        raise _Refused("%s is not in the form TagPup writes (%s)." % (
            name, "text" if form == "Text" else "one rdf:%s of rdf:li" % form)) from None


class _Packet:
    """A packet read: its descriptions, the owned properties' (description, node) and values, and its padding's span
    (None for a packet with no wrapper). A packet whose root starts at its first byte, with no <?xpacket begin?>, and
    ends in padding and <?xpacket end?> (1 kr_band row, 2026-12-19), is read and edited as a wrapped one, its half
    wrapper kept, as ExifTool reads it. Whitespace after the wrapper's end (27 / 0 / 0 / 0 packets in IFD0, 1,446 to
    2,054 blanks, counted 2026-11-30) is taken, as ExifTool reads it, and an edit keeps it byte for byte after the end.
    A root of rdf:RDF with no x:xmpmeta, inside a whole wrapper (225 / 0 / 0 / 0, every one wrapped, counted 2026-11-29)
    or with none (the extended packet of a Pixel's motion photo that came through Google Photos: 31 photo_index rows,
    2026-12-19), is taken as an x:xmpmeta's rdf:RDF, for a read and an edit: the edit lays no x:xmpmeta round it, as
    ExifTool's write lays none round a root it found so (WriteXMP.pl, XMP_NO_XMPMETA). `reading`: a read alone (read's `also`), which
    finds a property's local name in any case."""

    def __init__(self, data, names=_NAMES, reading=False):
        if data[:3] == b"\xef\xbb\xbf" or data[:2] in (b"\xfe\xff", b"\xff\xfe") or b"\0" in data[:4]:
            raise _Refused("The packet starts with a byte order mark or is UTF-16: only plain UTF-8 is read.")
        self.data = data
        root = _tree(data)
        closing = _END.match(data, root.end, len(data.rstrip(b" \t\r\n")))
        if (root.start == 0 or _BEGIN.match(data[:root.start])) and closing:
            self.padding = (root.end, root.end + len(closing.group(1)))
        elif root.start == 0 and not data[root.end:].strip():
            self.padding = None
        else:
            raise _Refused("The packet's <?xpacket?> wrapper is not whole, or bytes lie outside it.")
        rdf = [node for node in root.children if node.name() == (RDF, "RDF")]
        if root.name() == (RDF, "RDF"):
            rdf = [root]
        elif root.name() != (_META, "xmpmeta") or len(rdf) != 1:
            raise _Refused("The packet holds no rdf:RDF inside an x:xmpmeta, nor one alone.")
        self.root, self.rdf, self.descriptions = root, rdf[0], rdf[0].children
        if not self.descriptions or any(node.name() != (RDF, "Description") for node in self.descriptions):
            raise _Refused("The packet's rdf:RDF holds something other than rdf:Description, or nothing.")
        if len({node.attrs[(RDF, "about")] for node in self.descriptions if (RDF, "about") in node.attrs}) > 1:
            raise _Refused("The packet names two rdf:about values.")
        if reading:
            # ExifTool finds a tag by its name in any case (`tiff:make`): a read alone folds the local name.
            folded = {(uri, local.lower()): name for (uri, local), name in names.items()}

            def lookup(key):
                return folded.get((key[0], key[1].lower()))
        else:
            lookup = names.get
        self.nodes, self.values = {}, {}
        for description in self.descriptions:
            for key, value in description.attrs.items():
                if len(key) != 2:
                    raise _Refused(NO_NAMESPACE % key[0])
                name = lookup(key)
                if name and _FORMS[name] != "Text":
                    raise _Refused("%s is written as an attribute of rdf:Description, which holds only text." % name)
                if name in self.nodes:
                    raise _Refused("%s is written twice." % name)
                if name:
                    self.nodes[name] = (description, _attribute(data, description, key))
                    self.values[name] = value
            for node in description.children:
                name = lookup(node.name())
                if name in self.nodes:
                    raise _Refused("%s is written twice." % name)
                if name:
                    self.nodes[name] = (description, node)
                    self.values[name] = _value(name, node)


def read(packet, also=False):
    """{name: value} of the owned properties `packet` (bytes) holds, and of READ's `also` (a photo's read, _Packet's
    `reading`), or a Refusal."""
    try:
        return dict(_Packet(packet, _READ_NAMES if also else _NAMES, reading=also).values)
    except _Refused as why:
        return containers.Refusal(str(why))


def joined(named, parts):
    """The extended packet the extension segments' `parts` join into -- each part the body after its head
    (containers.XMP_EXTENSION_HEAD): its GUID, 32 hex digits; the whole packet's length and this part's offset, 4 bytes
    each, big-endian; its bytes -- laid by offset, whatever their order in the file, as ExifTool joins them; `named` (the
    main packet's EXTENDED) every part's GUID, byte for byte, and the joined bytes' MD5, each hex digit in either case, as
    ExifTool compares them: ExifTool's write names the GUID in uppercase (parts), a Pixel's motion photo that came through
    Google Photos in lowercase, in its segments and its main packet alike (31 photo_index rows, 2026-12-19). A Refusal
    (EXTENSION_NOT_WHOLE) otherwise: a part missing, twice or cut, another GUID (one in another case among them), a
    digest that differs, a GUID naming no part, a part no GUID names."""
    pieces, total = {}, None
    for part in parts:
        length, offset = struct.unpack(">II", part[32:40]) if len(part) >= 40 else (None, None)
        if part[:32].decode("latin-1") != named or length is None or total not in (None, length) or offset in pieces:
            return containers.Refusal(EXTENSION_NOT_WHOLE)
        total, pieces[offset] = length, part[40:]
    data = b""
    for offset in sorted(pieces):
        if offset != len(data):
            return containers.Refusal(EXTENSION_NOT_WHOLE)
        data += pieces[offset]
    if len(data) != total or hashlib.md5(data).hexdigest().upper() != named.upper():
        return containers.Refusal(EXTENSION_NOT_WHOLE)
    return data


def parts(extended):
    """The bodies, after containers.XMP_EXTENSION_HEAD, of the extension segments holding the extended packet
    `extended`, as ExifTool lays them (WriteMultiXMP): each its GUID -- the uppercase hex MD5 of `extended` --, the whole
    length and its offset, 4 bytes each, big-endian, then at most PART_MOST of its bytes; `joined` reads them back."""
    guid = hashlib.md5(extended).hexdigest().upper().encode("ascii")
    return [guid + struct.pack(">II", len(extended), at) + extended[at:at + PART_MOST]
            for at in range(0, len(extended), PART_MOST)]


def _escaped(text):
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace("\r", "&#xD;").encode("utf-8")


def _escaped_attribute(text, quote):
    """`text` as an attribute's value between `quote`s: a tab or line break written as a reference, since a parser
    reads one written plainly as a space."""
    text = _escaped(text).decode("utf-8").replace("\t", "&#x9;").replace("\n", "&#xA;")
    return text.replace(quote, "&apos;" if quote == "'" else "&quot;").encode("utf-8")


def _wanted(name, value):
    """The value `name` is to hold, normalised (None: cleared); raises _Refused for one it cannot hold."""
    form = PROPERTIES[name][2]
    if form in ("Bag", "Seq"):
        if value is not None and not (isinstance(value, (list, tuple)) and all(isinstance(v, str) for v in value)):
            raise _Refused("%s takes a list of text." % name)
        if "" in (value or ()):
            raise _Refused("%s is given an empty item; a keyword is never empty." % name)
        # A Bag's repeat is dropped; a Seq is a list in order, each item its own (a face's vector).
        value = list(dict.fromkeys(value or ())) if form == "Bag" else list(value or ())
    elif form == "Structured":
        if value is not None and not isinstance(value, dict):
            raise _Refused("%s takes a structure." % name)
    elif isinstance(value, int) and not isinstance(value, bool):
        value = str(value)
    elif value is not None and not isinstance(value, str):
        raise _Refused("%s takes text." % name)
    value = value or None
    if any(_NOT_XML.search(text) for text in _texts(name, value)):
        raise _Refused("A value of %s holds a character XML cannot carry (a control character or NUL)." % name)
    return value


def _texts(name, value):
    """Every text of `value` (a text, a list, a structure of them; None, none); raises _Refused for a structure TagPup
    does not lay: an empty list (read back as an empty text), a field that is no element's name, a value of no kind."""
    if value is None or isinstance(value, str):
        return [value or ""]
    if isinstance(value, list) and value:
        return [text for item in value for text in _texts(name, item)]
    if isinstance(value, dict) and all(isinstance(field, str) and _FIELD_NAME.match(field) for field in value):
        return [text for item in value.values() for text in _texts(name, item)]
    raise _Refused("%s is given a structure TagPup does not lay (an empty list, a field no element is named by, or a "
                   "value of no kind)." % name)


def _element(qname, rdf, form, value, indent, prefixes=None):
    """A new property element as ExifTool lays one out, its lines indented from `indent` (a line break and spaces);
    `prefixes`, {URI: prefix} a structure's fields are named by (_struct)."""
    if form == "Structured":
        return _struct(qname, rdf, value, indent, prefixes, _MWG_RS)
    if form == "Text":
        return b"<%s>%s</%s>" % (qname, _escaped(value), qname)
    inner, item, kind = indent + b" ", indent + b"  ", form.encode()
    if form == "Alt":
        items = item + b"<%s:li xml:lang='x-default'>%s</%s:li>" % (rdf, _escaped(value), rdf)
    else:
        items = b"".join(item + b"<%s:li>%s</%s:li>" % (rdf, _escaped(text), rdf) for text in value)
    return b"<%s>%s<%s:%s>%s%s</%s:%s>%s</%s>" % (qname, inner, rdf, kind, items, inner, rdf, kind, indent, qname)


def _struct(qname, rdf, value, indent, prefixes, uri):
    """The element `qname` holding `value` as ExifTool lays a structure: a structure's fields, of namespace `uri`, sorted
    by name in an rdf:parseType='Resource' element, each named by its local name (MWG's as the read names it, an Area's
    and a Dimensions' with a small first letter: xmp_packet._fields reads them back capitalised); a list an rdf:Bag of
    rdf:li (MWG's RegionList); a text its text."""
    if isinstance(value, str):
        return b"<%s>%s</%s>" % (qname, _escaped(value), qname)
    inner = indent + b" "
    if isinstance(value, list):
        item = inner + b" "
        items = b"".join(item + _struct(rdf + b":li", rdf, each, item, prefixes, uri) for each in value)
        return b"<%s>%s<%s:Bag>%s%s</%s:Bag>%s</%s>" % (qname, inner, rdf, items, inner, rdf, indent, qname)
    fields = []
    for field in sorted(value):
        local = field if uri == _MWG_RS else field[:1].lower() + field[1:]
        named = ("%s:%s" % (prefixes[uri], local)).encode()
        fields.append(inner + _struct(named, rdf, value[field], inner, prefixes, _FIELDS_IN.get(field, _MWG_RS)))
    return b"<%s %s:parseType='Resource'>%s%s</%s>" % (qname, rdf, b"".join(fields), indent, qname)


def _declared(data, description, prefix, uri):
    """The splice declaring `prefix` for `uri` in `description`'s start tag, after its last declaration, as ExifTool
    lays one."""
    tag = data[description.start:description.open_end - (2 if description.closed else 1)].rstrip()
    at = tag.rfind(b"xmlns:")
    gap = tag[len(tag[:at].rstrip()):at] if at > 0 else b" "
    end = description.start + len(tag)
    return end, end, gap + b"xmlns:%s='%s'" % (prefix.encode(), uri.encode())


def _struct_prefixes(data, description, out, added):
    """{URI: prefix} a structure laid in `description` names its fields by: those its scope binds, and ExifTool's
    prefix of each it does not, declared in its start tag (a splice put in `out`, once: `added`); raises _Refused where
    that prefix names another namespace there."""
    prefixes = {}
    for uri, prefix in _PREFIXES.items():
        if uri in description.scope:
            prefixes[uri] = description.scope[uri]
            continue
        if (id(description), uri) not in added:
            if prefix in description.scope.values():
                raise _Refused("The prefix %s names another namespace in the packet." % prefix)
            added[(id(description), uri)] = prefix
            out.append(_declared(data, description, prefix, uri))
        prefixes[uri] = prefix
    return prefixes


def _described(packet, fresh):
    """The splice laying `fresh` ({URI: [(name, value)]}, the bake's properties of namespaces no rdf:Description of
    `packet` declares) as ExifTool lays them: an rdf:Description of each namespace after the last, its about the
    packet's, its declarations on lines of their own (MWG's regions' with stArea and stDim), its properties in
    PROPERTIES' order."""
    data, last = packet.data, packet.descriptions[-1]
    before = packet.descriptions[-2].end if len(packet.descriptions) > 1 else packet.rdf.open_end
    gap = data[before:last.start]
    indent = gap[gap.rfind(b"\n"):] if b"\n" in gap else b"\n "
    rdf, inner = last.prefix.encode(), indent + b" "
    about = _escaped_attribute(packet.descriptions[0].attrs.get((RDF, "about"), ""), "'")
    laid = b""
    for uri, named in fresh.items():
        prefix = named[0][0].split(":")[0]
        if prefix in packet.rdf.scope.values():
            raise _Refused("The prefix %s names another namespace in the packet." % prefix)
        prefixes = {**_PREFIXES, uri: prefix}
        declared = [(prefix, uri)] + ([(_PREFIXES[each], each) for each in (_AREA, _DIMENSIONS)]
                                      if any(PROPERTIES[name][2] == "Structured" for name, _value in named) else [])
        laid += gap + b"<%s:Description %s:about='%s'" % (rdf, rdf, about) + b"".join(
            inner + b"xmlns:%s='%s'" % (each.encode(), where.encode()) for each, where in declared) + b">"
        laid += b"".join(inner + _element(name.encode(), rdf, PROPERTIES[name][2], value, inner, prefixes)
                         for name, value in named)
        laid += indent + b"</%s:Description>" % rdf
    return last.end, last.end, laid


def _changed(packet, name, value, prefixes=None):
    """The splice (start, end, bytes) that makes property `name`, which `packet` holds, hold `value` (`prefixes`, a
    structure's: _struct_prefixes)."""
    data, (description, node) = packet.data, packet.nodes[name]
    form = PROPERTIES[name][2]
    if isinstance(node, _Attribute):
        if value is None:
            return node.start, node.end, b""
        return node.value_start, node.value_end, _escaped_attribute(value, node.quote)
    if value is None:
        index = description.children.index(node)
        return description.children[index - 1].end if index else description.open_end, node.end, b""
    if form in ("Seq", "Structured"):
        indent = data[data.rfind(b"\n", 0, node.start):node.start]
        return node.start, node.end, _element(node.qname(), description.prefix.encode(), form, value, indent, prefixes)
    if form != "Bag":
        held = node.children[0].children[0] if form == "Alt" else node
        if held.end == held.open_end:
            return held.start, held.end, data[held.start:held.end - 2] + b">%s</%s:li>" % (
                _escaped(value), held.prefix.encode())
        return held.open_end, held.close_start, _escaped(value)
    bag = node.children[0]
    items, kept = bag.children, {}
    for item in items:
        kept.setdefault("".join(item.text), data[item.start:item.end])
    gap, rdf = data[bag.open_end:items[0].start], items[0].prefix.encode()
    lis = b"".join(gap + kept.get(text, b"<%s:li>%s</%s:li>" % (rdf, _escaped(text), rdf)) for text in value)
    return bag.open_end, bag.close_start, lis + data[items[-1].end:bag.close_start]


def _splices(packet, changes):
    """[(start, end, bytes)] that make `changes` ({name: normalised value}, in PROPERTIES' order) of `packet`."""
    data, out, declared, opened, fresh, added = packet.data, [], {}, {}, {}, {}
    for name, value in changes.items():
        uri, local, form = PROPERTIES[name]
        if name in packet.nodes:
            structured = form == "Structured" and value is not None
            out.append(_changed(packet, name, value, _struct_prefixes(data, packet.nodes[name][0], out, added)
                                if structured else None))
            continue
        if value is None:
            continue
        description = declared.get(uri) or next((d for d in packet.descriptions if uri in d.scope), None)
        if description is None and name in BAKE:
            fresh.setdefault(uri, []).append((name, value))
            continue
        prefixes = None
        if description is None:
            description = declared[uri] = packet.descriptions[0]
            prefix = name.split(":")[0]
            if prefix in description.scope.values():
                raise _Refused("The prefix %s names another namespace in the packet." % prefix)
            out.append(_declared(data, description, prefix, uri))
        else:
            prefix = description.scope.get(uri, name.split(":")[0])
        if description.closed:
            # <rdf:Description .../> is opened: its /> becomes >, and its end tag follows what is put in it
            line = data[data.rfind(b"\n", 0, description.start) + 1:description.start]
            if id(description) not in opened:
                opened[id(description)] = description, b"\n" + (b"" if line.strip() else line)
                out.append((description.open_end - 2, description.open_end, b">"))
            last, indent = description.open_end, opened[id(description)][1] + b" "
        else:
            last = description.children[-1].end if description.children else description.open_end
            indent = data[last:description.close_start] + b" "
        qname = (prefix + ":" + local if prefix else local).encode()
        if form == "Structured":
            prefixes = _struct_prefixes(data, description, out, added)
        out.append((last, last, indent + _element(qname, description.prefix.encode(), form, value, indent, prefixes)))
    for description, line in opened.values():
        out.append((description.open_end, description.open_end, line + b"</%s>" % description.qname()))
    if fresh:
        out.append(_described(packet, fresh))
    return out


def padding(size):
    """`size` bytes of whitespace laid as ExifTool lays its padding: lines of 100 spaces, each ended by a line break,
    the first line short. Padding of one size is always the same bytes, so an edit undone gives the packet back."""
    lines = (b"\n" + b" " * 100) * (size // 101 + 1)
    return lines[len(lines) - size + 1:] + b"\n" if size else b""


#: A packet holding one empty rdf:Description, laid out as ExifTool lays one (its padding follows: blank).
_BLANK = (b"<?xpacket begin='\xef\xbb\xbf' id='W5M0MpCehiHzreSzNTczkc9d'?>\n"
          + _XMPMETA_OPEN +
          b"<rdf:RDF xmlns:rdf='http://www.w3.org/1999/02/22-rdf-syntax-ns#'>\n\n"
          b" <rdf:Description rdf:about=''/>\n"
          b"</rdf:RDF>\n"
          b"</x:xmpmeta>\n")


def blank():
    """A wrapped packet holding no property, with RESERVE bytes of padding, which a first save fills: the packet of a
    clip that has none (2,104 live, counted 2026-11-05), always the same bytes."""
    return _BLANK + padding(RESERVE) + b"<?xpacket end='w'?>"


def _padded(pad, need, grow, reserve):
    """The whitespace `pad` less `need` bytes (more, for a negative need), always ending in a line break; `reserve`
    bytes of it when it holds too few and `grow`."""
    if len(pad) - need >= containers.XMP_PADDING_LEAST:
        return padding(len(pad) - need)
    if grow:
        return padding(reserve)
    raise _Refused("The change needs %d more bytes than the packet's padding holds." % (need - len(pad) + containers.XMP_PADDING_LEAST))


def _moved(before, changes):
    """{name: normalised value} of the properties of `changes` whose value is not what `before` (a _Packet) holds, in
    PROPERTIES' order; raises _Refused for a property TagPup does not own or a value it cannot hold (_wanted)."""
    unknown = sorted(set(changes) - set(PROPERTIES))
    if unknown:
        raise _Refused("%s is not a property TagPup owns." % unknown[0])
    wanted = {name: _wanted(name, changes[name]) for name in PROPERTIES if name in changes}
    return {name: value for name, value in wanted.items() if (before.values.get(name) or None) != value}


def edit(packet, changes, grow=False, reserve=RESERVE):
    """`packet` (bytes) with `changes` ({name: value}) made: Edited, or a Refusal saying why it was not edited. What it
    builds is not trusted here: the write checks it (checked) before a byte of it is written."""
    try:
        before = _Packet(packet)
        moved = _moved(before, changes)
        if not moved:
            return containers.Edited(packet, False)
        pieces, at = [], 0
        for start, end, text in sorted(_splices(before, moved), key=lambda splice: splice[:2]):
            pieces += [packet[at:start], text]
            at = end
        if before.padding:
            begin, end = before.padding
            body = b"".join(pieces) + packet[at:begin]
            result = body + _padded(packet[begin:end], len(body) - begin, grow, reserve) + packet[end:]
        else:
            result = b"".join(pieces) + packet[at:]
            if len(result) != len(packet) and not grow:
                raise _Refused("The packet has no wrapper and so no padding: the change needs it to grow.")
        return containers.Edited(result, len(result) != len(packet))
    except _Refused as why:
        return containers.Refusal(str(why))


def split(packet):
    """(the main packet, the extended packet or None) of `packet`, a wrapped packet an edit built for a JPEG's segment,
    laid as ExifTool's write lays one there (WriteXMP.pl, LimitXMPSize, 13.59; probed 2026-11-30): one that fits
    (MAIN_MOST) as it is; else its padding but its last line break dropped, where that fits, as ExifTool lays none where
    its reserve would not fit; else split by whole rdf:Description, each with the whitespace before it: the smallest kept
    in the main packet while they fit, the rest moved, in the packet's order, into an extended packet that opens and
    closes x:xmpmeta and rdf:RDF as the packet does (no wrapper; an x:xmpmeta laid round a root of rdf:RDF, as ExifTool
    lays every extended packet), and an rdf:Description holding xmpNote:HasExtendedXMP, the extended packet's GUID
    (parts), laid first in the main packet, its padding RESERVE where that fits, else none. A main packet with no wrapper
    (46 / 7 / 0 / 0 beside an extension, a phone's motion photo, counted 2026-12-01) is laid with none and no padding, as
    ExifTool's write lays a packet it read with none (XMP_NO_XPACKET). A Refusal for a packet holding HasExtendedXMP
    already (an extension of its own, kept byte for byte: segment_edits), or whose main packet would not fit; one with
    `fault` for a split that does not read back as `packet` (NOT_SPLIT)."""
    if len(packet) <= MAIN_MOST:
        return packet, None
    try:
        held, before = _Packet(packet), read(packet, also=True)
        if isinstance(before, containers.Refusal):
            raise _Refused(before.reason)
        if EXTENDED in before:
            raise _Refused("Its XMP, over its segment, names an extension already.")
        wrapped = held.padding is not None
        begin, end = held.padding if wrapped else (len(packet), len(packet))
        least = packet[:begin] + padding(containers.XMP_PADDING_LEAST) + packet[end:]
        if wrapped and len(least) <= MAIN_MOST:
            return least, None
        first, rdf = held.descriptions[0], held.rdf
        ends = [rdf.open_end] + [description.end for description in held.descriptions]
        blocks = [packet[start:stop] for start, stop in zip(ends, ends[1:])]
        about = first.attrs.get((RDF, "about"), "")
        tag = first.qname()
        note = packet[rdf.open_end:first.start] + b"<%s %s:about='%s'\n  xmlns:xmpNote='%s'>\n  <xmpNote:HasExtendedXMP>%s" \
            b"</xmpNote:HasExtendedXMP>\n </%s>" % (tag, first.prefix.encode(), _escaped_attribute(about, "'"),
                                                    _NOTE.encode(), b"0" * 32, tag)
        tail = packet[ends[-1]:held.root.end]
        size = (begin - (ends[-1] - rdf.open_end) + len(note) + len(packet) - end
                + (containers.XMP_PADDING_LEAST if wrapped else 0))
        kept = set()
        for index in sorted(range(len(blocks)), key=lambda each: len(blocks[each])):
            if size + len(blocks[index]) <= MAIN_MOST:
                kept.add(index)
                size += len(blocks[index])
        if size > MAIN_MOST:
            raise _Refused("Its XMP does not fit its segment even split.")
        opened, closed = (_XMPMETA_OPEN, b"\n</x:xmpmeta>") if held.root is rdf else (b"", b"")
        extended = (opened + packet[held.root.start:rdf.open_end] + b"".join(
            blocks[each] for each in range(len(blocks)) if each not in kept) + tail + closed + b"\n")
        guid = parts(extended)[0][:32]
        main = packet[:rdf.open_end] + note.replace(b"0" * 32, guid) + b"".join(
            blocks[each] for each in sorted(kept)) + tail
        if wrapped:
            pad = RESERVE if size - containers.XMP_PADDING_LEAST + RESERVE <= MAIN_MOST else containers.XMP_PADDING_LEAST
            main += padding(pad) + packet[end:]
        else:
            main += packet[held.root.end:]
    except _Refused as why:
        return containers.Refusal(str(why))
    found, moved = read(main, also=True), read(extended, also=True)
    if isinstance(found, containers.Refusal) or isinstance(moved, containers.Refusal) or set(found) & set(moved) - {
            EXTENDED} or {**found, **moved} != {**before, EXTENDED: guid.decode("ascii")}:
        return containers.Refusal(NOT_SPLIT, fault=True)
    return main, extended


def rejoined(main, extended):
    """The main packet `main` holding the extended packet `extended` (joined) again: its rdf:Descriptions laid after
    the main packet's, and the main packet's xmpNote:HasExtendedXMP taken out (its rdf:Description with it, where it
    holds nothing else, as `split` and ExifTool lay it) -- the photo's XMP as one packet, for a rewrite to edit and lay
    again (`split`), as ExifTool's write reads both and writes them anew. A Refusal for a pair the edit could not take
    as one: a main packet not naming its extension, an extended packet whose rdf:RDF binds other prefixes than the main
    packet's (x:xmpmeta's own aside: a root of rdf:RDF has none). A main packet with no wrapper (46 / 7 / 0 / 0 beside an
    extension) is joined as one with: the edit grows it, and `split` lays it with none again."""
    try:
        held = _Packet(main, {**_NAMES, (_NOTE, "HasExtendedXMP"): EXTENDED})
        more = _Packet(extended)
        if EXTENDED not in held.nodes:
            raise _Refused("Its main XMP packet does not name its extension.")
        if _bound(more.rdf) != _bound(held.rdf):
            raise _Refused("Its extended XMP binds other prefixes than its main packet.")
        description, node = held.nodes[EXTENDED]
        if isinstance(node, _Attribute):
            cut = node.start, node.end
        elif description.children == [node] and not set(description.attrs) - {(RDF, "about")}:
            index = held.descriptions.index(description)
            cut = held.descriptions[index - 1].end if index else held.rdf.open_end, description.end
        else:
            index = description.children.index(node)
            cut = description.children[index - 1].end if index else description.open_end, node.end
        last = held.descriptions[-1].end
        moved = extended[more.rdf.open_end:more.descriptions[-1].end]
        return main[:cut[0]] + main[cut[1]:last] + moved + main[last:]
    except _Refused as why:
        return containers.Refusal(str(why))


def _bound(node):
    """{URI: prefix} in scope at `node` but x:xmpmeta's own namespace."""
    return {uri: prefix for uri, prefix in node.scope.items() if uri != _META}


def _value_spans(node):
    """The byte spans of the text a property's node holds: an attribute's value, or each leaf's of its element (a text
    element's own, each rdf:li's of its Alt, Bag or Seq, every field's of a structure)."""
    if isinstance(node, _Attribute):
        return [(node.value_start, node.value_end)]
    if not node.children:
        return [(node.open_end, node.close_start)]
    return [span for child in node.children for span in _value_spans(child)]


def checked(packet, old, changes):
    """None when `packet`, the bytes edit(old, changes) built for a write, passes the check a write's packet passes
    before a byte of it is written (Q10 of docs/plans/own-metadata-library.md; segment_edits, its one caller, on every
    packet it gives in_place); else a containers.Refusal, NOT_CHECKED with what failed. Strict, sharing with the edit
    only the parse and the values' normalising (_moved): UTF-8 throughout; no C0 control character but tab, line feed
    and carriage return (no XML 1.0 carries one); a strict parse by expat, no tolerance (_Packet as an edit parses: every
    prefix bound to a namespace, no DTD, comment or text where an edit splices); each owned property `changes` moves
    reads back as given, every other as `old` held it; and in each value the edit wrote, `&`, `<` and `>` escaped (a
    bare `&` or `<` expat refuses, a bare `>` it reads as text)."""
    try:
        try:
            packet.decode("utf-8")
        except UnicodeDecodeError as problem:
            raise _Refused("it is not UTF-8 at byte %d" % problem.start) from None
        if len(packet.translate(None, _C0)) != len(packet):
            raise _Refused("it holds a control character XML cannot carry")
        before = _Packet(old)
        moved = _moved(before, changes)
        after = _Packet(packet)
        expected = {name: value for name, value in {**before.values, **moved}.items() if value is not None}
        differs = sorted(name for name in set(expected) | set(after.values) if expected.get(name) != after.values.get(name))
        if differs:
            raise _Refused("%s does not read back as given" % differs[0])
        for name in moved:
            if name in after.nodes and any(b">" in packet[start:end] for start, end in _value_spans(after.nodes[name][1])):
                raise _Refused("%s holds a > not escaped" % name)
    except _Refused as why:
        return containers.Refusal(NOT_CHECKED % str(why).rstrip("."))
    return None
