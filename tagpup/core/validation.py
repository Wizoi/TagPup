"""What may be set: every kind of input TagPup is handed, and the rules each is held to.

A tag, a person's name, a caption, a library's name, a Smart Rename grouping, a folder,
a time shift, why a face is excluded, which way a photo turns and each setting a library
holds are each a kind here, with its rules.
The checks were written twice -- once in Python where a value is written, once in the
page that asks first -- and the library-name rule was a pattern the page repeated
without the reserved names. Now the rules are data: patterns, forbidden text, lengths,
ranges, choices and the message each gives. Every service checks what it is given
against them before it writes and refuses with the rule's message (tagpup.core.result),
so the pages, the CLI and the MCP tools are held to the same rules. The pages check
early from the same data, which /api/rules publishes (tagpup.web.rules_routes) and
web/common/validate.js applies (ruleProblem); tests/validation_cases.json runs through
both, so the two cannot disagree.

Asked where a value is set -- typed, created, merged into -- never where one is read:
a photo holding a bad tag from another program must still open, and lose it.

A rule is a dict naming its check ("rule") and the check's parameters. The checks are
the few below, each written in Python here and in JavaScript in validate.js; a new
kind is new data, a new check is code in both. Rules run in order and the first that
fails gives the message; "{value}" in a message is the value, trimmed. A "pattern" is
matched against the whole value, a "forbid_pattern" anywhere in it: Python's "$" also
matches before a final line break and JavaScript's does not, so no pattern that
must agree relies on it.
"""
import hashlib
import json
import re

from tagpup.core import library, paths, renaming, vocabulary
from tagpup.core.orientation import ROTATED_ORIENTATION

#: A backslash. Spelled by its code so that no escape in this file can be mangled in
#: transit (CLAUDE.md); every pattern below is a regular expression's source text,
#: which Python's re and JavaScript's RegExp read alike.
BS = chr(92)


def _char(code):
    """A character in a pattern, by its code: \\x1f, \\u2028."""
    return BS + ("x%02x" % code if code < 0x100 else "u%04x" % code)


#: A tab, a line break, any other control character, and the invisible byte-order mark:
#: none can be seen in a tag, or typed back to find it.
CONTROL = "[%s-%s%s-%s%s%s%s]" % (_char(0x00), _char(0x1f), _char(0x7f), _char(0x9f),
                                  _char(0x2028), _char(0x2029), _char(0xfeff))

#: The characters that show nothing but change what is shown -- zero-width spaces and joiners, direction marks,
#: embeddings and isolates: two names that differ only by them look alike, and a direction mark reorders what follows.
INVISIBLE = "[%s-%s%s-%s%s-%s%s-%s]" % (_char(0x200b), _char(0x200f), _char(0x202a), _char(0x202e),
                                        _char(0x2060), _char(0x2064), _char(0x2066), _char(0x2069))

#: What XML cannot hold, and so neither can the XMP a caption is written to: a control
#: character other than a tab or a line break. Captions written by other programs hold
#: tabs and line breaks, and keep them.
NOT_IN_XML = "[%s-%s%s%s%s-%s%s%s]" % (_char(0x00), _char(0x08), _char(0x0b), _char(0x0c),
                                       _char(0x0e), _char(0x1f), _char(0xfffe), _char(0xffff))

#: Nothing between two separators of a tag, or before the first, or after the last.
EMPTY_LEVEL = "(?:^|/)%ss*(?:/|$)" % BS

#: Other programs' separators between the levels of a tag (tagpup.core.vocabulary).
OTHER_SEPARATORS = ("|", BS)

#: A full path on this machine: a drive and a separator (D:/Photos, D:\\Photos), a share
#: (\\\\server\\photos), or a POSIX root; then anything.
FULL_PATH = "(?:[A-Za-z]:[/%s]|[/%s]{2}[^/%s]|/)[%ss%sS]*" % (BS * 2, BS * 2, BS * 2, BS, BS)

#: What a library's name may hold: it is a file name and the first part of its URL.
LIBRARY_NAME = "[A-Za-z0-9_-]+"

#: A whole drive, or a filesystem's root: "D:", "D:/", "D:\\", "/", with blanks around.
DRIVE_ROOT = "^%ss*(?:[A-Za-z]:[/%s]?|[/%s]{1,2})%ss*$" % (BS, BS * 2, BS * 2, BS)
#: A folder's path with the TagPup bin's kept folder (paths.DELETED_FOLDER) as one of its parts, in any case: what a
#: delete keeps there is never a library's folder. Each letter its own class, so both languages read it alike.
IN_THE_BIN = "(?:^|[/%s])%s(?:[/%s]|$)" % (BS * 2, "".join(
    "[%s%s]" % (c.lower(), c.upper()) if c.isalpha() else "[.]" if c == "." else c for c in paths.DELETED_FOLDER),
    BS * 2)

#: What separates the folders of a list of folders: one a line. A folder's name may hold
#: a comma or a semicolon; none holds a line break.
FOLDER_SEPARATOR = chr(10)

#: Why a face is excluded when no reason is given (tagpup.services.faces.exclude).
DEFAULT_EXCLUSION_REASON = "not a person"

#: Why the faces of a cluster the Faces page was told to ignore are excluded.
IGNORED_CLUSTER = "ignored cluster"

#: Why a face may be excluded: the four the Faces page offers (EXCLUDE_REASONS in
#: web/faces/main.js, the first its default), and the one it sets itself when a cluster is
#: ignored. The page keeps a copy, which tests/test_rules_have_one_owner.py holds to
#: this. The reason used to be free text, and collected "fuzzy" beside "bad crop"
#: (docs/findings.md, #53, #74). A kind since #224, as the turn of a photo is.
EXCLUSION_REASONS = (DEFAULT_EXCLUSION_REASON, "stranger", "bad crop", "duplicate", IGNORED_CLUSTER)

#: The face model a library is on (faces.model): SCRFD and AdaFace (tagpup.ml.scrfd_adaface; docs/AI_PIPELINE.md, phase 3),
#: every library's since phase 3 and a new library's, the one the rule allows (FACE_MODELS). MTCNN and FaceNet
#: (MTCNN_FACENET), which made the libraries' first face vectors, are deleted (owner, 2026-10-28; docs/OLD_MODEL_VESTIGES.md,
#: Cut B): the name stays only as what the three live journals' switches (photo_index's change 3244, ridge-track's 342,
#: harbour_parkrun's 1221) took the libraries off, whose undo is refused (tagpup.services.settings.undo_check).
MTCNN_FACENET = "mtcnn-facenet"
SCRFD_ADAFACE = "scrfd-adaface"
FACE_MODELS = (SCRFD_ADAFACE,)

def face_detector(model):
    """The settings the detections of the face model `model` (its key, faces.model) are recorded under
    (tagpup.store.faces_detected): its key alone. The one rule of it: the model's `detector` asks it, and so does the
    index with no model made (tagpup.services.faces.detector_named: a run with nothing to do imports no model's
    library, #1089)."""
    return {"model": model}

#: An id Today hides (a photo, a person's node): a whole number from 1, as SQLite's AUTOINCREMENT gives them.
HIDDEN_ID = "[1-9][0-9]*"

#: A day of the year, "MM-DD", that some year has: 02-29 among them, 02-30 not.
MONTH_DAY = "(?:(?:0[13578]|1[02])-(?:0[1-9]|[12][0-9]|3[01])|(?:0[469]|11)-(?:0[1-9]|[12][0-9]|30)|02-(?:0[1-9]|[12][0-9]))"

#: The ways Rotate turns a photo, a quarter each or a mirror (tagpup.services.photos.rotate): the directions the
#: Orientation table knows, so a direction is accepted exactly when it has a row there.
ROTATE_DIRECTIONS = tuple(ROTATED_ORIENTATION)

#: The longest caption IPTC keeps: Caption-Abstract holds 2,000 bytes.
CAPTION_BYTES = 2000

#: The longest title and the longest tag that may be set, far above any a library holds (the longest title 135 bytes,
#: the longest tag 42, 2026-12-30). A tag's size is of its whole path, and so a name's, one level of it, is no longer. IPTC's ObjectName keeps 64 bytes of a title and a write cuts it there
#: (fields.as_written); XMP's keeps it whole (89 photo_index titles are longer than 64, 2026-12-04).
TITLE_BYTES = 2000
TAG_BYTES = 500

#: What is blank: trimmed from around a value, and all a blank value holds. Python's
#: str.strip() and JavaScript's String.trim() strip different characters -- Python the
#: separators U+001C to U+001F and U+0085, JavaScript the byte-order mark U+FEFF -- so a
#: grouping of a lone U+FEFF was refused by the page and accepted by the server, and one
#: of U+0085 the reverse (docs/findings.md). Both languages trim exactly these, which
#: /api/rules publishes: every character either one calls whitespace.
BLANK = "".join(chr(code) for code in (
    [0x09, 0x0a, 0x0b, 0x0c, 0x0d, 0x1c, 0x1d, 0x1e, 0x1f, 0x20, 0x85, 0xa0, 0x1680]
    + list(range(0x2000, 0x200b)) + [0x2028, 0x2029, 0x202f, 0x205f, 0x3000, 0xfeff]))


def trim(text):
    """`text` without the BLANK characters around it: as the rules trim a value, in both
    languages (validate.js's trimBlank)."""
    return text.strip(BLANK)


def folder_list(text):
    """The folders a `folders` setting holds (library.roots, library.ignored): one a line,
    each trimmed as the rules trim it, blank lines left out."""
    return [trim(line) for line in str(text).split(FOLDER_SEPARATOR) if trim(line)]


def _text_rules(what, levels):
    """A tag's rules (`levels`), or a name's: one level of a tag."""
    rules = [{"rule": "forbid_pattern", "pattern": CONTROL,
              "message": "%s cannot contain a tab, a line break or another control character." % what}]
    for mark in OTHER_SEPARATORS:
        rules.append({"rule": "forbid_text", "text": mark,
                      "message": '%s cannot contain "%s": other programs read it as a break between levels.%s'
                                 % (what, mark, ' Use "/" instead.' if levels else "")})
    rules.append({"rule": "required", "message": "%s cannot be empty." % what})
    if levels:
        rules.append({"rule": "forbid_pattern", "pattern": EMPTY_LEVEL,
                      "message": '%s cannot have an empty level, as in "A//B" or "A/".' % what})
    else:
        rules.append({"rule": "forbid_text", "text": vocabulary.SEPARATOR,
                      "message": 'A name cannot contain "/": it separates the levels of a tag.'})
    rules.append(_max_bytes(what, TAG_BYTES))
    return rules


def _required(what):
    return {"rule": "required", "message": "%s cannot be empty." % what}


def _no_controls(what):
    return {"rule": "forbid_pattern", "pattern": CONTROL,
            "message": "%s cannot contain a tab, a line break or another control character." % what}


def _in_xml(what):
    return {"rule": "forbid_pattern", "pattern": NOT_IN_XML,
            "message": "%s cannot contain a control character other than a tab or a line break." % what}


def _no_invisible(what):
    return {"rule": "forbid_pattern", "pattern": INVISIBLE,
            "message": "%s cannot contain an invisible character, such as a zero-width space or a direction mark." % what}


def _at_most(what, low, high):
    """At most `high` characters (and at least `low`), as the text a page shows."""
    return {"rule": "pattern", "pattern": "[%ss%sS]{%d,%d}" % (BS, BS, low, high),
            "message": "%s is at most {:,} characters.".format(high) % what}


def _max_bytes(what, high):
    return {"rule": "max_bytes", "max": high, "message": "%s cannot be longer than {:,} bytes.".format(high) % what}


def _between(what, low, high):
    return {"rule": "range", "min": low, "max": high,
            "message": "%s must be between %s and %s." % (what, low, high)}


#: Each kind of input, by the name the services and the pages ask for it by.
KINDS = {
    # Set on a photo, created in the tree, merged into, moved to.
    "tag": {"rules": _text_rules("A tag", levels=True)},
    # A person's name, and one level of a tag: a tree node's own name.
    "name": {"rules": [
        # Before the rest, as the server always asked: a person called one of the Faces page's
        # lists opened that list instead of themselves (docs/findings.md, #68).
        {"rule": "reserved", "names": sorted(vocabulary.NOT_A_PERSON),
         "message": "'{value}' is the name of one of the Faces page's lists, not a person's."},
    ] + _text_rules("A name", levels=False)},
    # A photo's caption, its Description (fields.caption_fields): written to XMP, IPTC and the EXIF copies it holds.
    "caption": {"rules": [
        _in_xml("A caption"),
        {"rule": "max_bytes", "max": CAPTION_BYTES,
         "message": "A caption cannot be longer than 2,000 bytes, the most IPTC keeps."},
    ]},
    # A photo's title (fields.title_fields): written to XMP and IPTC, which cuts it at 64 bytes (fields.as_written).
    "title": {"rules": [_in_xml("A title"), _max_bytes("A title", TITLE_BYTES)]},
    # A collection's name (tagpup.services.collections), trimmed: text to show, at most 80 characters.
    "collection name": {"rules": [
        _required("A collection's name"), _no_controls("A collection's name"), _no_invisible("A collection's name"),
        _at_most("A collection's name", 1, 80),
    ]},
    # An album's title, its description (line breaks kept) and a shelf's name (tagpup.services.albums), trimmed: text
    # family are shown on the Albums page, checked as the editor types (docs/plans/albums.md).
    "album title": {"rules": [
        _required("An album's title"), _no_controls("An album's title"), _no_invisible("An album's title"),
        _at_most("An album's title", 1, 120),
    ]},
    "album description": {"rules": [
        _in_xml("An album's description"), _no_invisible("An album's description"),
        _at_most("An album's description", 0, 2000),
    ]},
    "shelf name": {"rules": [
        _required("A shelf's name"), _no_controls("A shelf's name"), _no_invisible("A shelf's name"),
        _at_most("A shelf's name", 1, 60),
    ]},
    # A new library's name, without ".db": its file name and its URL's first part.
    "library name": {"rules": [
        {"rule": "required", "message": "A library needs a name."},
        {"rule": "pattern", "pattern": LIBRARY_NAME,
         "message": "A library's name can hold only letters, numbers, underscores and hyphens."},
        # A library is reached at /<its name>/, so one called any of these could be
        # created and never opened (docs/findings.md, #73). Whatever the case.
        {"rule": "reserved", "names": sorted(library.ROUTES),
         "message": "'{value}' is the name of one of the app's own pages; choose another"},
    ]},
    # What Smart Rename names photos by, before their number.
    "grouping": {"rules": [
        {"rule": "required", "message": "Enter a grouping name to rename by"},
        # A grouping holding " - " put a separator before the photo's number, and
        # editing a caption later took its second half for the number (#29). A dash
        # without spaces, as in "2019-06", separates nothing.
        {"rule": "forbid_text", "text": renaming.SEPARATOR,
         "message": ('A grouping cannot contain " - ": it separates the parts of a photo\'s name. '
                     'A dash without spaces, as in 2019-06, is fine.')},
    ]},
    # A folder of photos: indexed, scanned, renamed in.
    "folder": {"rules": [
        {"rule": "required", "message": "Choose a folder."},
        _no_controls("A folder's path"),
        {"rule": "pattern", "pattern": FULL_PATH,
         "message": "A folder is named by its full path, as in D:/Photos."},
    ]},
    # A library's root folders, or those it ignores: one full path a line, none a whole
    # drive (docs/ARCHITECTURE.md, phase 8). Empty is none.
    "folders": {"rules": [
        {"rule": "optional"},
        {"rule": "list", "separator": FOLDER_SEPARATOR, "skip_empty": True, "each": [
            _no_controls("A folder's path"),
            {"rule": "pattern", "pattern": FULL_PATH,
             "message": "Each folder is named by its full path, one a line, as in D:/Photos."},
            {"rule": "forbid_pattern", "pattern": '["<>|?*]',
             "message": 'A folder\'s path cannot contain " < > | ? or *: Windows allows none of them in a name.'},
            {"rule": "forbid_pattern", "pattern": DRIVE_ROOT,
             "message": "A whole drive cannot be one of the library's folders: name a folder on it, as in D:/Photos."},
            {"rule": "forbid_pattern", "pattern": IN_THE_BIN,
             "message": "A folder in %s cannot be one of the library's folders: it holds the photos TagPup deleted."
                        % paths.DELETED_FOLDER},
        ]},
    ]},
    # Shift Date Taken: minutes, later or earlier.
    "time shift": {"rules": [
        {"rule": "integer", "message": "A time shift is a whole number of minutes."},
        # A hundred years: more is a typo, and a date the shift moves out of the years a date can be is an error of its photo.
        _between("A time shift", -52560000, 52560000),
    ]},
    # Why a face is taken out of identity work, as the service is given it: trimmed and
    # lower case, none being the default (tagpup.services.faces.exclude).
    "exclusion reason": {"rules": [
        {"rule": "one_of", "choices": list(EXCLUSION_REASONS),
         "message": "'{value}' is not a reason to exclude a face: use one of %s." % ", ".join(EXCLUSION_REASONS)},
    ]},
    # Rotate Left, Rotate Right, Mirror. Anything else was once taken for a right turn.
    "rotate direction": {"rules": [
        {"rule": "one_of", "choices": list(ROTATE_DIRECTIONS),
         "message": "Direction must be 'left', 'right' or 'mirror'"},
    ]},
}

#: The groups the Settings page shows them in (web/workbench/settings.js), in order, and what changing one does: every
#: group of the library, whichever app's port the page is on (DECISIONS 2026-12-08, SETTINGS ARE ONE PAGE OF THE
#: LIBRARY), but a group `settings_page` False, which is changed elsewhere. A group whose change has consequences is
#: locked: shown, not editable, opened only through Change..., which lists each consequence to be acknowledged before
#: it saves (docs/ARCHITECTURE.md, phase 7.6). Every setting of a group carries the group's lock and consequences in its
#: own declaration below, so the validator and the page read one declaration.
SETTING_GROUPS = {
    "clip": {
        "title": "The photo model",
        "consequences": [
            "Each photo's vector is kept under the settings that made it, and Suggest and search compare by the "
            "vectors of the settings the library has: a change is refused, with the counts, while too many of the "
            "library's photos hold no vector under the new settings. Make the new model's vectors first; the "
            "old ones stay.",
            "Indexing a folder again makes a vector for each of its photos with the new model; "
            "on a large library that takes hours.",
        ],
    },
    "face-model": {
        "title": "The face model",
        "consequences": [
            "Set to %s, Identify, cluster-faces, New Person and Suggest compare faces by the new model's vectors, "
            "with its own cuts for naming and offering a person; photos indexed after it find faces with the new "
            "model." % SCRFD_ADAFACE,
            "It is the one face model: %s (MTCNN and FaceNet) is deleted, and a switch to the new model is not "
            "undone." % MTCNN_FACENET,
        ],
    },
    # Where the library's photos live, which sync watches and walks (owner, 2026-09-26).
    "library": {"title": "Library folders", "consequences": []},
    # What TagPup's own features use (owner, 2026-09-25).
    "suggest": {"title": "Suggest", "consequences": []},
    "renaming": {"title": "Smart Rename", "consequences": []},
    # The record each file write leaves (tagpup.store.write_audit; owner, 2026-11-29).
    "audit": {"title": "Write audit", "consequences": []},
    # What the TagPup bin keeps of a delete, and for how long (tagpup.files.recycle_bin; owner, 2026-12-30, Q5).
    "deleted": {"title": "Deleted photos", "consequences": []},
    # What On This Day leaves out (docs/plans/on-this-day.md, cut 4): changed from Today's own Hidden sheet, never the
    # Settings page, each change a History line that undoes.
    "today": {"title": "Hidden from Today", "consequences": [], "settings_page": False},
    # What a viewer signed in away from this PC is not shown (docs/plans/logins-roles-and-public-access.md, cut 5).
    "access": {"title": "Away from this PC", "consequences": []},
}


def _setting(group, label, value_type, default, info, rules):
    """A setting's declaration: its group, its label, its type, the value a new library
    is stamped with, what it changes and when (the info button's text), whether it is
    locked and what changing it does (its group's), and the rules its value is held to."""
    consequences = list(SETTING_GROUPS[group]["consequences"])
    return {"group": group, "label": label, "type": value_type, "default": default, "info": info,
            "locked": bool(consequences), "consequences": consequences, "rules": rules}


#: Every setting a library holds (tagpup.services.settings), each as a kind of its own --
#: "setting renaming.format" -- declared once: what the settings dialog is made from,
#: what a new library is stamped with, and what a value is held to. The ranges are what
#: the program can run with, not what is sensible. The keys are config.ini's section and
#: key, from which a library in use is stamped once.
SETTINGS = {
    "model.name": _setting(
        "clip", "Model", "text", "ViT-SO400M-14-SigLIP2",
        "The photo model Suggest and search compare photos and words with (an open_clip model name; SigLIP 2 SO400M, "
        "every library's since phase 5). "
        "Every photo's vector is made with it when its folder is indexed.",
        [_required("The photo model"), _no_controls("The photo model")]),
    "model.pretrained": _setting(
        "clip", "Weights", "text", "webli",
        "The trained weights the model is loaded with (an open_clip pretrained tag for the model above).",
        [_required("The photo model's weights"), _no_controls("The photo model's weights")]),
    "model.preserve_full_frame": _setting(
        "clip", "Keep the full frame", "boolean", "true",
        "Show the model the whole photo, padded to the widest aspect ratio below, rather than "
        "the square crop from its middle.",
        [{"rule": "boolean", "message": "Keep the full frame is true or false."}]),
    "model.max_aspect_ratio": _setting(
        "clip", "Widest aspect ratio", "number", "1.4",
        "With the full frame kept, how far a photo is padded towards square: 1 is square.",
        [{"rule": "number", "message": "The widest aspect ratio is a number."},
         # 1 is square; below it is the same ratio turned.
         _between("The widest aspect ratio", 1, 4)]),
    "model.force_image_size": _setting(
        "clip", "Image size", "integer", "",
        "The size in pixels a photo is scaled to before the model sees it. Empty is the model's own size.",
        [{"rule": "optional"},
         {"rule": "integer", "message": "The image size is a whole number of pixels."},
         _between("The image size", 32, 2048)]),
    "faces.model": _setting(
        "face-model", "Face model", "text", SCRFD_ADAFACE,
        "The models indexing and Suggest find faces and make their vectors with: %s (SCRFD and AdaFace, every "
        "library's since phase 3), the one face model; %s (MTCNN and FaceNet, which made the libraries' first face "
        "vectors) is deleted. Every reader compares a face by its vector under this model (docs/AI_PIPELINE.md, "
        "phase 3)." % (SCRFD_ADAFACE, MTCNN_FACENET),
        [{"rule": "one_of", "choices": list(FACE_MODELS),
          "message": "The face model is %s; %s (MTCNN and FaceNet) is deleted." % (
              " or ".join(FACE_MODELS), MTCNN_FACENET)}]),
    "library.roots": _setting(
        "library", "Root folders", "folders", "",
        "The folders the library's photos live under, one a line. Sync walks them: new photos in a "
        "folder already indexed are indexed; a new folder under a root is listed for you to include "
        "or ignore. Empty (until you set them) keeps the folders the library holds in step, "
        "new subfolders included, and offers nothing to review.",
        KINDS["folders"]["rules"]),
    "library.ignored": _setting(
        "library", "Ignored folders", "folders", "",
        "Folders under a root that sync never offers to include, nor any folder under them, one a "
        "line. Photos already indexed in one stay in the library, and in step.",
        KINDS["folders"]["rules"]),
    "candidates.tags": _setting(
        "suggest", "Candidate words", "list",
        "Landscape, Portrait, Nature, Urban, Sunset, Sunrise, Night, Ocean, Mountain, Forest, Animal, "
        "Cat, Dog, Food, Indoor, Outdoor, Vehicle, Flower, Architecture, Party, Wedding, Beach, Sports, Concert",
        "Words Suggest asks CLIP about each photo, beside every tag in the tree that is not a person, "
        "separated by commas. Accepted, a word is written as a tag. From the next Suggest.",
        [{"rule": "list", "separator": ",", "skip_empty": True, "each": KINDS["tag"]["rules"]}]),
    "renaming.format": _setting(
        "renaming", "Rename format", "text", "{grouping} - {index} - {caption}",
        "The name Smart Rename gives each photo: {grouping} is the name you type, {index} the photo's "
        "number, {caption} its caption. From the next rename.",
        [_required("The rename format"), _no_controls("The rename format"),
         # Without the number every photo is given the same name.
         {"rule": "must_contain", "text": "{index}",
          "message": "The rename format must hold {index}, or every photo is given the same name."}]),
    "audit.cap_gb": _setting(
        "audit", "Write audit's size", "integer", "50",
        "How many GB the record of the library's file writes may take, in data/audit: each photo written keeps its "
        "header's bytes before and after and a checksum of its picture. Past it, the oldest file of the record (1 GB) "
        "is removed when the next is started.",
        [_required("The write audit's size"),
         {"rule": "integer", "message": "The write audit's size is a whole number of GB."},
         # A GB holds some ten thousand writes; ten thousand GB is a typo.
         _between("The write audit's size", 1, 10000)]),
    # The TagPup bin (docs/plans/linux-install.md, "The TagPup bin"): a deleted photo is kept in a folder beside its root
    # for so many days, up to a share of its disk, and past either it is removed for good.
    "deleted.keep_days": _setting(
        "deleted", "Days a deleted photo is kept", "integer", "30",
        "How many days a photo or video you delete is kept, in the folder %s at the top of its root folder, before "
        "TagPup removes it for good (checked at each delete and once a day)." % paths.DELETED_FOLDER,
        [_required("The days a deleted photo is kept"),
         {"rule": "integer", "message": "The days a deleted photo is kept are a whole number."},
         _between("The days a deleted photo is kept", 1, 3650)]),
    "deleted.cap_percent": _setting(
        "deleted", "Most of a disk kept for deleted photos", "integer", "5",
        "The most a root folder's kept deleted photos may take, as a percent of its disk, judged for each disk on "
        "its own. A delete that would pass it asks you whether to delete the photo for good instead; nothing "
        "kept is removed to make room.",
        [_required("The share of a disk kept for deleted photos"),
         {"rule": "integer", "message": "The share of a disk kept for deleted photos is a whole percent."},
         _between("The share of a disk kept for deleted photos", 1, 50)]),
    # What Today leaves out, each a list on one line, the oldest hidden first (tagpup.services.today.hide). An id or a
    # month-day once: the hide's edit adds none it holds.
    "today.hidden_photos": _setting(
        "today", "Hidden photos", "list", "",
        "The photos Today never shows, by id. They stay in the Library.",
        [{"rule": "list", "separator": ",", "skip_empty": True, "each": [
            {"rule": "pattern", "pattern": HIDDEN_ID, "message": "A hidden photo is named by its id, a whole number."}]}]),
    "today.hidden_people": _setting(
        "today", "Hidden people", "list", "",
        "The people Today never shows, by the id of their node in the tag tree: every photo tagged with one, group "
        "photos too. A face of theirs no tag names can still show.",
        [{"rule": "list", "separator": ",", "skip_empty": True, "each": [
            {"rule": "pattern", "pattern": HIDDEN_ID, "message": "A hidden person is named by their id, a whole number."}]}]),
    "access.hidden_tag": _setting(
        "access", "Hidden from viewers", "text", "Private",
        "The tag whose photos a person signed in as a viewer away from this PC is never shown: a photo carrying it, or a "
        "tag under it, is left out of every list, count, search and On This Day, and its file, thumbnail and faces are "
        "not there for them. Contributors, the admin and this PC see every photo. A full path, as Family/Private. Pick a "
        "name no other tag uses as a level (no Places/Private beside Private): a photo carrying both reads as the longer "
        "tag alone, and is shown.",
        KINDS["tag"]["rules"]),
    "today.hidden_days": _setting(
        "today", "Hidden days", "list", "",
        "The days of the year Today never shows, in any year, as MM-DD.",
        [{"rule": "list", "separator": ",", "skip_empty": True, "each": [
            {"rule": "pattern", "pattern": MONTH_DAY,
             "message": "A hidden day is a day of the year as MM-DD, as 06-14."}]}]),
}

SETTING = "setting "

for _key, _setting_declared in SETTINGS.items():
    KINDS[SETTING + _key] = _setting_declared


def setting_kind(key):
    """The kind a setting's value is checked as: "renaming.format" -> its kind."""
    return SETTING + key


def setting_defaults():
    """{key: the value a new library is stamped with}, for every setting."""
    return {key: declared["default"] for key, declared in SETTINGS.items()}


# ---- The checks ------------------------------------------------------------------------
# Each takes the rule and the value, and says whether the value fails it. validate.js
# has each again, under the same name.

def _text(value):
    """A value as text: None is empty; true and false as JavaScript spells them."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


def _is_blank(value):
    return not isinstance(value, (list, tuple)) and not trim(_text(value))


_INTEGER = re.compile(r"[+-]?[0-9]+")
_NUMBER = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)")
_BOOLEANS = frozenset({"true", "false", "yes", "no", "on", "off", "1", "0"})


def _number(value):
    """The value as a number, or None when it is not one."""
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return value if value == value and abs(value) != float("inf") else None
    text = trim(_text(value))
    return float(text) if _NUMBER.fullmatch(text) else None


def _fails_integer(rule, value):
    if isinstance(value, bool):
        return True
    if isinstance(value, (int, float)):
        return _number(value) is None or float(value) != int(value)
    return not _INTEGER.fullmatch(trim(_text(value)))


def _fails_range(rule, value):
    number = _number(value)
    return number is None or not rule["min"] <= number <= rule["max"]


def _items(rule, value):
    if isinstance(value, (list, tuple)):
        items = [trim(_text(item)) for item in value]
    else:
        items = [trim(item) for item in _text(value).split(rule["separator"])]
    return [item for item in items if item] if rule.get("skip_empty") else items


CHECKS = {
    "required": lambda rule, value: _is_blank(value),
    "forbid_pattern": lambda rule, value: re.search(rule["pattern"], _text(value)) is not None,
    "forbid_text": lambda rule, value: rule["text"] in _text(value),
    "pattern": lambda rule, value: re.fullmatch(rule["pattern"], _text(value)) is None,
    "must_contain": lambda rule, value: rule["text"] not in _text(value),
    "reserved": lambda rule, value: trim(_text(value)).lower() in rule["names"],
    "max_bytes": lambda rule, value: len(_text(value).encode("utf-8", "surrogatepass")) > rule["max"],
    "integer": _fails_integer,
    "number": lambda rule, value: _number(value) is None,
    "boolean": lambda rule, value: not isinstance(value, bool) and trim(_text(value)).lower() not in _BOOLEANS,
    "range": _fails_range,
    "one_of": lambda rule, value: _text(value) not in rule["choices"],
}


def _check(rules, value):
    for rule in rules:
        name = rule["rule"]
        if name == "optional":
            if _is_blank(value):
                return None
            continue
        if name == "list":
            items = _items(rule, value)
            if "count" in rule and len(items) != rule["count"]:
                return rule["message"]
            for item in items:
                found = _check(rule["each"], item)
                if found:
                    return found
            continue
        if CHECKS[name](rule, value):
            return rule["message"].replace("{value}", trim(_text(value)))
    return None


def problem(kind, value):
    """Why `value` cannot be set as a `kind`, or None if it can. An unknown kind is a
    KeyError: a misspelt kind would otherwise allow everything."""
    return _check(KINDS[kind]["rules"], value)


def path_size_problem(path):
    """Why the tag `path`, joined from levels each checked alone (a name under a parent, a branch at its new place), is too
    long to be made, or None. The size alone: a level another program wrote keeps what else it holds."""
    return _check([_max_bytes("A tag", TAG_BYTES)], path)


def first_problem(kind, values):
    """The first reason any of `values` cannot be set as a `kind`, or None."""
    for value in values:
        found = problem(kind, value)
        if found:
            return found
    return None


def published():
    """The rules as data, for /api/rules: {"version", "blank", "kinds": {kind: {"rules",
    ...}}}; `blank` is what the checks trim (BLANK). The version is the rules' own
    digest, so it changes whenever a rule does and a page holding an older copy can tell."""
    kinds = {kind: dict(declared) for kind, declared in KINDS.items()}
    text = json.dumps({"blank": BLANK, "kinds": kinds}, sort_keys=True, ensure_ascii=True)
    return {"version": hashlib.sha256(text.encode("ascii")).hexdigest()[:12], "blank": BLANK, "kinds": kinds}
