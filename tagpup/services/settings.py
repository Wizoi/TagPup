"""A library's settings: what it holds, with the defaults filled in, and changing them
(docs/ARCHITECTURE.md, phase 7.6).

They lived in config.ini, one file for the machine (no longer read, by anything), which nothing in the pages showed:
the CLIP model a library's vectors were made with, the face detector's thresholds,
Suggest's candidate words, the rename format and the ExifTool program (no longer a setting: a library
holding its row keeps it, unread, so an older installed copy still opens it). A library opened
on another machine, or with the file edited, was read with settings it was not made
with, and nothing said so. Now each library holds its own (tagpup.store.settings), and
this is their one owner:

- `of` gives a library's settings, every one declared in
  tagpup.core.validation.SETTINGS, a default for any the library does not hold. A
  library that holds none (or only some) is given the defaults for the rest; one
  that holds none is stamped with them first, once.
- `stamp` writes them all, as one journaled change named for where they came from; a
  new library is stamped with the defaults when it is made (tagpup.services.libraries).
- `change` writes the ones asked, as a journaled change, so each is in the library's
  history and can be undone (tagpup.services.journal) -- refused, with nothing written,
  when a value is not one the validator allows, or when it changes a locked setting
  (the photo model, the face model) whose group the caller does not name as
  acknowledged. The lock is here, not in the page: a script, the CLI or a tool that set
  model.name unasked left Suggest finding nothing among vectors made with the old model.
- A stamp is a library's first settings: undoing one is refused (STAMPS;
  tagpup.services.journal), as it would leave the library holding none.

Nothing reads config.ini (tests/test_config_single_owner.py). The owner's file may still
be on disk; it is ignored, not deleted.
"""
import os
from dataclasses import dataclass
from typing import Dict

from tagpup.core import paths, validation
from tagpup.core.result import Result
from tagpup.files import shares
from tagpup.ml import photo_models
from tagpup.services import sync as sync_service
from tagpup.store import db, journal, schema
from tagpup.store import embeddings as store_embeddings
from tagpup.store import folders as store_folders
from tagpup.store import library_view as view_store
from tagpup.store import photos as store_photos
from tagpup.store import settings as store_settings
from tagpup.store import taxonomy

#: The value each setting has when a library does not say: what a new library is stamped with.
DEFAULTS = validation.setting_defaults()

#: The journal's name for each kind of change to the settings.
WITH_DEFAULTS = "stamp settings with the defaults"
FROM_REPLACED = "stamp settings from the library it replaced"
CHANGE = "change settings"

#: The library's root folders and the folders it ignores (phase 8's sync).
ROOTS = "library.roots"
IGNORED = "library.ignored"
FACE_MODEL = "faces.model"
#: The tag a viewer at the remote door is not shown the photos of (tagpup.store.library_view.withhold).
HIDDEN_TAG = "access.hidden_tag"
#: The summary's key of the change that carries HIDDEN_TAG through a rename, move or merge of its tag in the tree
#: (tagpup.services.tags._carry_hidden_tag), which undo_check refuses: HIDDEN_TAG_FOLLOWS.
FOLLOWED_THE_TREE = "hidden tag"
#: Why that change is not undone: the tree's edit it followed is not in the journal, and the rename's files are never
#: undone (services.journal.tree_edit_check), so it alone undone named a tag the photos no longer carry, and a viewer was
#: shown them. The way back is the tree's own, which the setting follows again.
#: Why a hidden tag naming no node of the tree is refused while the one it replaces hides photos: it hides nothing, so every
#: photo would be shown to viewers with nothing said (a typo, a tag not made yet).
HIDDEN_NOWHERE = ("No tag in the tag tree is called '%s', so it would hide nothing, and the %d photo(s) '%s' hides now would "
                  "be shown to viewers: make the tag first, or name one the tree holds.")
HIDDEN_TAG_FOLLOWS = ("change %d: the hidden tag followed its tag's rename or move in the tag tree, which is not undone; "
                      "rename or move the tag back on the Tags page and the setting follows it")

#: What a stamp writes: every setting but the roots. A library has no roots until the
#: owner sets them (the Settings page's Roots, an ordinary change, which can be
#: undone); nothing sets them on its own (owner, 2026-09-26).
STAMPED = {key: value for key, value in DEFAULTS.items() if key != ROOTS}

#: A stamp no code makes any more: the live libraries' journals hold one each, so it is
#: still known as a stamp (and not undone).
RETIRED_STAMPS = frozenset({"stamp settings from config.ini"})

#: The stamps: a library's first settings, which cannot be undone -- undone, the library
#: held none, and the next read stamped it again.
STAMPS = frozenset({WITH_DEFAULTS, FROM_REPLACED}) | RETIRED_STAMPS
NOT_UNDONE = "A library's first settings cannot be undone; change them instead."

_TRUE = frozenset({"true", "yes", "on", "1"})

#: The share of a library's photos that may hold no vector under a photo model's key when the library is switched to it
#: (photo_switch_on refuses a switch above it; covers) or the other keys' vectors are retired. Those photos take no part
#: in Suggest or search until their vectors are made. Not zero: a pass of the photo vectors (photo_reembed) leaves a few photos it could not read or that were
#: added after it, and the owner switches with those and finishes them by a pass again. 5% is the default the owner may
#: change here.
UNPASSED_SHARE_ALLOWED = 0.05

#: The photo model's settings (LibrarySettings.embedder): together they name the key its vectors are kept under
#: (tagpup.store.embeddings.model_key), and a change of any of them is a switch of photo model (photo_switch_on).
PHOTO_MODEL = ("model.name", "model.pretrained", "model.preserve_full_frame", "model.max_aspect_ratio",
               "model.force_image_size")

#: Why a switch of photo model is refused while too many photos hold no vector under it, and what a switch says.
PHOTOS_HELD = "%d of the library's %d photos hold a vector under %s; %d hold none."
TOO_FEW_PHOTO_VECTORS = ("Nothing was written: %s A switch allows at most %d%% of them without one: make the new "
                         "model's vectors first.")
#: Why a photo model the table does not hold is refused (photo_models.holds).
UNKNOWN_PHOTO_MODEL = ("Nothing was written: %s (weights %s) is not a photo model TagPup holds the word cut of. It holds: "
                       "%s.")
#: Why a forced image size is refused for a model measured at its own size alone (photo_models.takes_a_size).
NATIVE_SIZE_ONLY = ("Nothing was written: %s (weights %s) is shown photos at its own size only: leave Image size "
                    "empty.")

#: Why an undo of a change of the face model (faces.model) is refused (owner, 2026-10-28; #1987): it would put back a
#: value the rule no longer allows (validation.FACE_MODELS: FaceNet, deleted), or delete the row a switch inserted -- the
#: three live libraries' switches (changes 3244, 342, 1221), whose row must stay (undo_check). A switch to FaceNet is
#: refused before, by the rule's own sentence (validation's one_of).
NOT_FACENET = ("Nothing was written: undone, this change would take the library off %s, the one face model (%s, MTCNN "
               "and FaceNet, is deleted)." % (validation.SCRFD_ADAFACE, validation.MTCNN_FACENET))


def _asked_of(library, ask, *args):
    """`ask(conn, *args)`, on a read-only connection of `library`'s own: how a switch's gate is asked before anything is
    written."""
    conn = db.connect(db.readonly_uri(library.path), uri=True)
    try:
        return ask(conn, *args)
    finally:
        conn.close()


def photo_model_refusal(name, pretrained, size=None):
    """Why the photo model `name` with weights `pretrained`, shown photos at `size` (None: its own), cannot be scored or
    used, or None: the pair is not in the table (tagpup.ml.photo_models, whose row carries its measured word cut) or the
    size is forced on a model measured at its own alone. What a program that scores a model (scripts/
    measure_pipeline_holdouts.py) asks before it starts; the gate of a switch (photo_switch_on) says it with the
    nothing-was-written sentence."""
    if not photo_models.holds(name, pretrained):
        return ("%s (weights %s) is not in the table of photo models: add its row to tagpup/ml/photo_models.py, with its "
                "measured word cut, first. The table holds: %s." % (name, pretrained, photo_models.listing()))
    if size is not None and not photo_models.takes_a_size(name, pretrained):
        return "%s (weights %s) is shown photos at its own size only: give its candidate no size." % (name, pretrained)
    return None


def photo_word_cut(name, pretrained):
    """The least cosine a zero-shot word must reach under the photo model `name` with weights `pretrained`, a pair the
    table holds (tagpup.ml.photo_models; photo_model_refusal says why another is not): the cut a program that scores
    models (scripts/measure_pipeline_holdouts.py, which may not import tagpup.ml) compares the candidates at."""
    return photo_models.word_cut(name, pretrained)


def photo_switch_on(conn, held, putting):
    """(refusal or None, what the photos hold or None): whether the library holding the settings `held` ({key: value})
    may be given `putting` ({key: value}) for its photo model's settings (PHOTO_MODEL). None, None when the key its
    vectors are kept under stays the same. A forced image size for a model that takes none is refused
    (NATIVE_SIZE_ONLY: the owner picking SigLIP 2 SO400M with the default 512 still set); then a switch more than
    UNPASSED_SHARE_ALLOWED of whose photos hold no vector under the new key, with the counts -- a pass leaves
    a few photos it could not read. An empty library passes (0 of 0). Read-only, by
    tagpup.store.photos.counts on the caller's connection."""
    before = LibrarySettings(_filled(held)).embedder
    after = LibrarySettings(_filled({**held, **putting})).embedder
    old, new = store_embeddings.model_key(**before), store_embeddings.model_key(**after)
    if old == new:
        return None, None
    if not photo_models.holds(after["model_name"], after["pretrained"]):
        return UNKNOWN_PHOTO_MODEL % (after["model_name"], after["pretrained"], photo_models.listing()), None
    if after["force_image_size"] is not None and not photo_models.takes_a_size(after["model_name"], after["pretrained"]):
        return NATIVE_SIZE_ONLY % (after["model_name"], after["pretrained"]), None
    photos, holds = store_photos.counts(conn, new)
    said = PHOTOS_HELD % (holds, photos, new, photos - holds)
    found = {"key": new, "holds": holds, "without": photos - holds, "said": said}
    if covers(photos, holds):
        return None, found
    return TOO_FEW_PHOTO_VECTORS % (said, round(UNPASSED_SHARE_ALLOWED * 100)), found


def covers(photos, holds):
    """Do `holds` of a library's `photos` holding a vector under a key cover it to a switch's rule: all but
    UNPASSED_SHARE_ALLOWED of them (an empty library is covered). The gate of a photo switch (photo_switch_on) and of
    retiring the other keys' vectors (tagpup.services.retire_photo_vectors)."""
    return photos - holds <= UNPASSED_SHARE_ALLOWED * photos


def photo_switch_to(library, held, putting):
    """photo_switch_on, on a read-only connection of `library`'s own: what settings.change asks."""
    return _asked_of(library, photo_switch_on, held, putting)


def on(conn):
    """The LibrarySettings the library holds, read on the caller's connection (unstamped keys filled with the defaults)."""
    return LibrarySettings(_filled(store_settings.held_on(conn)))


def photo_key_on(conn):
    """The key the library's photo vectors are kept under (tagpup.store.embeddings.model_key), from the settings it holds,
    on the caller's connection: what a retiring of the other keys' vectors reads again in each transaction."""
    return store_embeddings.model_key(**on(conn).embedder)


def undo_check(conn, change_id, _operation, summary):
    """Why change `change_id` of the settings (CHANGE) is not undone now, or None: NOT_FACENET when its undo would put
    back a face model (faces.model) the rule refuses (validation.FACE_MODELS, the switch's own rule), or delete the
    faces.model row it inserted (a library stamped before it was a setting: photo_index's switch, change 3244, ridge-track's
    342, harbour_parkrun's 1221; the row never goes missing, so no reader is taught a default for a library holding
    settings without it). Or ignores_refusal's sentence, when the ignored folders it puts back would hide a folder the
    library holds now (an Add's change undone puts its root back above the folder added; #3690's review). Asked by
    tagpup.services.journal.why_not (UNDO_CHECKS) on a read-only connection, before an
    undo writes; reads the journal's old value and inserted key by the change's rows' index, and counts no face. And
    HIDDEN_TAG_FOLLOWS, always, for the carry of the hidden tag through a tree edit (its summary's FOLLOWED_THE_TREE):
    undone alone it named a tag no photo carried, and a viewer was shown them."""
    if FOLLOWED_THE_TREE in (summary or {}):
        return HIDDEN_TAG_FOLLOWS % change_id
    # One read of the journal for the face model, the five of the photo model and the ignored folders.
    old = journal.old_values(conn, [change_id], store_settings.TABLE,
                             [(key,) for key in (FACE_MODEL, IGNORED) + PHOTO_MODEL], "value").get(change_id, {})
    if old.get((IGNORED,)):
        hides = ignores_refusal(conn, store_folders.ignored_in(conn, old[(IGNORED,)]))
        if hides:
            return hides
    model = old.get((FACE_MODEL,))
    if FACE_MODEL in journal.recorded_values(conn, [change_id], store_settings.TABLE, "insert", "key").get(change_id, ()):
        return NOT_FACENET
    if model is not None and validation.problem(validation.setting_kind(FACE_MODEL), model):
        return NOT_FACENET
    # The photo model's settings the undo puts back (photo_switch_on): a switch undone is a switch, held to the same
    # share. Every library holds the five (stamped with them), so an undo puts back an updated row, never deletes one.
    putting = {key: old[(key,)] for key in PHOTO_MODEL if old.get((key,)) is not None}
    if not putting:
        return None
    return photo_switch_on(conn, store_settings.held_on(conn), putting)[0]


def _trim(text):
    """Trimmed as the validator trims (tagpup.core.validation.BLANK): a value it allowed
    parses here."""
    return validation.trim(str(text))


def _float(text):
    return float(_trim(text))


@dataclass(frozen=True)
class LibrarySettings:
    """A library's settings: `values`, {key: text} for every declared setting, and
    whether the library holds them (`stamped`) or they are what stamping it would give."""
    values: Dict[str, str]
    stamped: bool = True

    def __getitem__(self, key):
        return self.values[key]

    @property
    def embedder(self):
        """The CLIP model's settings: tagpup.ml.clip.ClipModel's keyword arguments, and
        tagpup.store.embeddings.model_key's, which names the vectors they make."""
        size = _trim(self.values["model.force_image_size"])
        return {
            "model_name": _trim(self.values["model.name"]),
            "pretrained": _trim(self.values["model.pretrained"]),
            "preserve_full_frame": _trim(self.values["model.preserve_full_frame"]).lower() in _TRUE,
            "max_aspect_ratio": _float(self.values["model.max_aspect_ratio"]),
            "force_image_size": int(size) if size else None,
        }

    @property
    def faces(self):
        """The face model's settings, what one set of face models is told apart by (tagpup.runtime): `model`
        (faces.model) alone, the one face model (tagpup.ml.scrfd_adaface) taking no other."""
        return {"model": _trim(self.values["faces.model"])}

    @property
    def candidate_words(self):
        """The words CLIP is asked about a photo, before the tree's
        (tagpup.core.suggesting.zero_shot_words), in order."""
        return [_trim(word) for word in self.values["candidates.tags"].split(",") if _trim(word)]

    @property
    def rename_format(self):
        """The pattern Smart Rename names photos with."""
        return self.values["renaming.format"]

    @property
    def roots(self):
        """The library's root folders, as given, in order; [] for none."""
        return _folders(self.values[ROOTS])

    @property
    def ignored(self):
        """The folders sync never offers to include, as given, in order."""
        return _folders(self.values[IGNORED])

    @property
    def audit_cap_gb(self):
        """How many GB the library's write audit may hold (tagpup.store.write_audit)."""
        return int(_trim(self.values["audit.cap_gb"]))

    @property
    def deleted_keep_days(self):
        """How many days the TagPup bin keeps a deleted photo (tagpup.files.recycle_bin.expire)."""
        return int(_trim(self.values["deleted.keep_days"]))

    @property
    def deleted_cap_percent(self):
        """The most of a disk the TagPup bin's kept folders on it may take, in percent (tagpup.files.recycle_bin)."""
        return int(_trim(self.values["deleted.cap_percent"]))


def _folders(text):
    return validation.folder_list(text)


def excluded_under(library, new_roots, old_roots=(), ignored=(), adding=(), not_looked_at=None, left=None,
                   within=None):
    """The folders a change of roots excludes (owner, 2026-09-26: "any folders not added
    assume excluded"): each folder under one of `new_roots`, and under none of
    `old_roots`, that holds photos and no indexed photo now, and is not ignored already
    -- the folders sync would list to review (tagpup.services.sync.review). Only a folder
    that appears later is offered for review. One walk; reads no file. `adding` and `not_looked_at` are review's: the
    folders an Add is about to record, taken as added (Unignoring), a list told what the walk could not look at, and
    `within`, one folder the walk is bounded to (review's).
    A folder whose Ignore would hide one the library holds (photos of its own above a folder held: ignore_refusal) is
    not among them, so the change ignoring them is never refused for it: it is left to review, told to `left` (a list)."""
    if not new_roots:
        return []
    found = sync_service.review(library, list(new_roots), list(ignored), adding, not_looked_at, within)["folders"]

    def under(folder, roots):
        return any(paths.same(folder, root) or paths.is_under(folder, root) for root in roots)

    held = held_folders(library, ignored, adding)
    excluded = []
    for path in (entry["path"] for entry in found if under(entry["path"], new_roots)
                 and not under(entry["path"], old_roots)):
        (excluded if not held.hidden_by(path) else left if left is not None else []).append(path)
    return excluded


class Unignoring:
    """An Add's edit of the library's ignored folders (tagpup.services.libraries.add; owner, 2026-11-19 and 2026-12-04,
    #3690). Each entry that is one of `folders` is taken off; each above one is taken off and the folders under it a
    root set there would ignore are put on in its place (excluded_under, the one rule: each topmost folder holding
    photos and no indexed photo), `folders` taken as added -- so the 2026-09-26 rule ("any folders not added assume
    excluded") holds after the first Add. An entry below a folder, or beside it, stays.

    Made, it walks the entries above one of `folders` as the settings hold them now, each topmost one alone and only
    the rows under it read (excluded_under's `within`: an Add under an ignored folder walked the whole library, on
    photo_index its root and every folder outside it, and read its 60,390 rows, where the rows under any of its ignored
    folders are 19 at most; counted 2026-12-04), and only when there is one; `apply` edits the list its change reads (edit_ignored), so an Add that landed meanwhile is built on, never
    written over. A folder the walk finds at or above one of `folders`, or another folder held (photos of its own on
    the way down to one), cannot be ignored without hiding it (excluded_under): it is `left` to review. A folder under
    an entry kept on the list is not put on again. A folder under an entry that would not list (no access, System
    Volume Information) on a share that answers (shares.away_since) is neither put on nor taken as held: it is
    `unlisted`, left to review (it refused every Add under the entry, as a share that did not answer does). `taken`
    (the entries taken off, or those a refused change would have), `put`, `left` and `unlisted`, once applied."""

    def __init__(self, library, folders):
        self.library, self.folders = library, [paths.stored(folder) for folder in folders]
        self.taken, self.put, self.left = [], [], []
        held = read(library).ignored
        self._walked = [entry for entry in held if self._above(entry)]
        self._found, self._left, self._unseen = [], [], []
        kept = [entry for entry in held if not self._covers(entry)]
        for entry in self._walked:
            if any(paths.is_under(entry, other) for other in self._walked):
                continue    # walked with the entry above it
            self._found += excluded_under(library, [entry], (), kept, adding=self.folders, not_looked_at=self._unseen,
                                          left=self._left, within=entry)
        # An entry itself not looked at, or a folder on a share taken as away, refuses (apply); one under an entry that
        # its share answered but would not list is left to review.
        self.unlisted = [folder for folder in self._unseen
                         if any(paths.is_under(folder, entry) for entry in self._walked)
                         and shares.away_since(shares.share_of(folder)) is None]
        self._unseen = [folder for folder in self._unseen if folder not in self.unlisted]

    def _covers(self, entry):
        return any(store_folders.is_ignored(folder, [entry]) for folder in self.folders)

    def _above(self, entry):
        return any(paths.is_under(folder, entry) for folder in self.folders)

    def apply(self):
        """The change's Result; None when no entry was one of the folders or above one. Refused, nothing written, when
        the walk could not look at every folder under an entry (a share that did not answer: the folders it did not see
        would be left neither added nor ignored), or when an entry above one of the folders is on the list that was not
        walked (put on since)."""
        if self._unseen:
            self.taken[:] = self._walked
            return _refused("%s did not answer just now, so the folders beside the added one could not be kept ignored."
                            % self._unseen[0])
        stale = []

        def edit(held):
            self.taken[:] = [entry for entry in held if self._covers(entry)]
            above = [entry for entry in self.taken if self._above(entry)]
            stale[:] = [entry for entry in above if not any(paths.same(entry, walked) for walked in self._walked)]
            if not self.taken or stale:
                return None
            kept = [entry for entry in held if entry not in self.taken]
            def under_one(folder, entries):
                return any(paths.same(folder, entry) or paths.is_under(folder, entry) for entry in entries)
            self.left[:] = [folder for folder in self._left if under_one(folder, above)]
            self.put[:] = [folder for folder in self._found if under_one(folder, above) and not under_one(folder, kept)]
            return kept + self.put
        changed = edit_ignored(self.library, edit)
        if stale:
            return _refused("%s was put on the ignored list meanwhile: add the folder again." % stale[0])
        return changed if self.taken else None


def _refused(sentence):
    result = Result(attempted=1)
    result.refuse(sentence)
    return result


def _with_excluded(library, held, roots_text, ignored_text=None):
    """(the ignored folders' text once the roots are `roots_text`, how many were added):
    the held ignored folders (or `ignored_text`), and the folders the new roots exclude."""
    old = _folders(held.get(ROOTS, ""))
    new = [root for root in _folders(roots_text) if not any(paths.same(root, other) for other in old)]
    ignored = _folders(held.get(IGNORED, "") if ignored_text is None else ignored_text)
    added = excluded_under(library, new, old, ignored)
    return validation.FOLDER_SEPARATOR.join(ignored + added), len(added)


def _as_the_tree_spells(library, text):
    """The hidden tag `text` as the tree spells the levels it holds (taxonomy.spelling, the fold every maker of a node makes):
    "private" is stored Private when the tree holds Private, so the setting names the node itself and not whichever case a
    later twin is spelled in. Read on a connection of its own; the write's _hidden_refusal asks the value again under the
    lock."""
    conn = db.connect(db.readonly_uri(library.path), uri=True)
    try:
        return taxonomy.spelling(conn, text)[0]
    finally:
        conn.close()


def _hidden_refusal(conn, old, new, details):
    """HIDDEN_NOWHERE, or None, for the hidden tag changed from `old` to `new`, read on `conn`: refused when `new` names no
    node of the tree (store.library_view.hides, found as a viewer's connection finds it) while `old` hides photos.
    details["hidden_photos"] is how many photos `new` hides, for the reply to say."""
    hides = view_store.hides(conn, new)
    details["hidden_photos"] = hides or 0
    if hides is None:
        before = view_store.hides(conn, old) if old else None
        if before:
            return HIDDEN_NOWHERE % (new, before, old)
    return None


def _setting_edit(held, key, value):
    if key not in held:
        return journal.insert(store_settings.TABLE, {"key": key, "value": value})
    return journal.update(store_settings.TABLE, (key,), {"value": held[key]}, {"value": value})


def _as_text(value):
    """A value as the table holds it: text, a boolean as true or false, None as empty."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (list, tuple)):
        return ", ".join(validation.trim(str(item)) for item in value)
    return validation.trim(str(value))


def _filled(held):
    """Every setting: those `held` holds, a default for the rest. For a library holding none, what its stamp will give."""
    return {key: held.get(key, default) for key, default in DEFAULTS.items()}


def _stamping(found):
    """What stamping gives: the defaults, with those of `found` ({key: value}, or None) that
    are settings of a library's and that the validator allows."""
    values = dict(STAMPED)
    for key, value in (found or {}).items():
        if key not in values:
            continue   # the roots are never stamped; a key that is no setting is nothing
        text = _as_text(value)
        if not validation.problem(validation.setting_kind(key), text):
            values[key] = text
    return values


def read(library):
    """The library's settings without writing anything: those it holds (a default for any
    it does not), or, for one never stamped -- or not made yet -- the defaults
    (`stamped` False)."""
    held = store_settings.read_only(library.path) if os.path.exists(library.path) else {}
    return LibrarySettings(_filled(held), stamped=bool(held))


def of(library):
    """The library's settings, a default for any it does not hold. A library holding none
    is stamped with the defaults first (`stamp`)."""
    held = store_settings.read(library.path)
    if not held:
        stamp(library)
        held = store_settings.read(library.path)
    return LibrarySettings(_filled(held), stamped=bool(held))


def family_withheld(library):
    """The tag whose photos family are not shown, or None for none: the library's hidden tag (HIDDEN_TAG), read through
    `of`. The one reader of what family see: a viewer's request (tagpup.web.state.withheld), an album's Picked for you
    (tagpup.services.albums) and a link's stranger (tagpup.services.share_links)."""
    return of(library)[HIDDEN_TAG] or None


def stamp(library, found=None, operation=WITH_DEFAULTS):
    """Write every setting to a library that holds none, as one journaled change: the
    defaults, but for those `found` ({key: value}: the settings of the library this one
    replaces) gives an allowed value for. Named `operation` (WITH_DEFAULTS, or
    FROM_REPLACED for a library made again in place of one deleted). A library already
    stamped, by another process meanwhile say, is left as it is (changed 0)."""
    values = _stamping(found)
    if operation not in STAMPS - RETIRED_STAMPS:
        raise ValueError("%r is not a stamp" % operation)
    result = Result(attempted=len(values), details={"operation": operation})
    if store_settings.read(library.path):
        return result
    edits = [journal.insert(store_settings.TABLE, {"key": key, "value": value}) for key, value in values.items()]
    try:
        applied = journal.apply(library.path, operation, edits, summary={"settings": len(values)})
    except journal.Refusal:
        # Another process stamped it between the read and the write: its stamp stands.
        return result
    result.changed = applied.changed
    result.details["change"] = applied.change_id
    return result


def _acknowledged(named):
    """The group names `named` gives (a list of them, or one), and the first that is no
    group of settings (validation.SETTING_GROUPS), or None."""
    if named is None:
        return set(), None
    names = [named] if isinstance(named, str) else named
    if not isinstance(names, (list, tuple, set, frozenset)):
        return set(), repr(named)
    for name in names:
        if name not in validation.SETTING_GROUPS:
            return set(), str(name)
    return set(names), None


def unacknowledged(keys, acknowledged=()):
    """The locked groups `keys` touch that `acknowledged` does not name, in the
    declaration's order: [{"group", "title", "consequences"}]."""
    touched = {validation.SETTINGS[key]["group"] for key in keys if validation.SETTINGS[key]["locked"]}
    return [{"group": name, "title": group["title"], "consequences": list(group["consequences"])}
            for name, group in validation.SETTING_GROUPS.items()
            if name in touched and name not in acknowledged]


def _lock_refusal(missing):
    """What a change refused for its locked groups says: each group, and what changing it means."""
    parts = ["Nothing was written: %s locked, and changing %s means --" % (
        "this setting is" if len(missing) == 1 else "these settings are", "it" if len(missing) == 1 else "them")]
    for group in missing:
        parts.append(" %s: %s" % (group["title"], " ".join(group["consequences"])))
    parts.append(" Name %s as acknowledged to change %s: %s." % (
        "it" if len(missing) == 1 else "each", "it" if len(missing) == 1 else "them",
        ", ".join(group["group"] for group in missing)))
    return "".join(parts)


def _wanted(wanted, key, value):
    """Put `value` in `wanted` as the table holds it; the validator's sentence when it refuses it."""
    text = _as_text(value)
    problem = validation.problem(validation.setting_kind(key), text)
    if not problem:
        wanted[key] = text
    return problem


def change(library, values, acknowledged=(), apply=True):
    """Change the settings in `values` ({key: value}) as one journaled change, so it is in
    the library's history and can be undone. Refused, with nothing written, for a key
    that is no setting, a value the validator refuses (its message), a library never
    stamped, or a setting changed by someone else since it was read -- and for a change
    to a locked setting whose group (validation.SETTING_GROUPS: "clip", "face-model")
    `acknowledged` does not name: the refusal lists each such group and what
    changing it means, and details["unacknowledged"] holds them. A face model other than the one
    (validation.FACE_MODELS: FaceNet among them) is refused by its rule's sentence; so is a switch of photo model
    (PHOTO_MODEL) more than UNPASSED_SHARE_ALLOWED of whose photos hold no vector under its new key, or one forcing an
    image size on a model that takes none (photo_switch_on; details["photo_vectors"]: the new key, how many photos hold a
    vector under it and how many none, and its sentence). Every caller -- the
    dialog, the CLI, a tool -- names what it acknowledges, as the dialog asks the owner
    to tick each consequence. `changed` is the settings whose value changed;
    details["locked"] says whether any was a locked one, after which what the models
    made is from the old values.

    A value may be an edit: a callable handed the setting's text as this change reads it, which gives the new value, or
    None for no change of it (edit_ignored). An edit is of what is written over, so a change made by another since is
    refused with the rest, never written over: a value computed from an earlier read was (#3234).

    A change of the ignored folders that puts on one hiding a folder the library holds is refused at its write
    (ignores_refusal), nothing written.

    A change of the roots (library.roots) adds, in the same change, every folder under a
    new root that holds photos and no indexed photo to the ignored folders
    (excluded_under; owner, 2026-09-26): details["ignored_added"]. Without `apply`, a dry
    run: the same checks and details, nothing written (details["dry_run"]) -- nor a library
    behind this version migrated: details["behind"] counts the migrations it lacks.

    A change of the hidden tag (HIDDEN_TAG) naming no node of the tree is refused while the one it replaces hides photos
    (_hidden_refusal, at the write); details["hidden_photos"] is how many photos the new one hides. It is stored as the tree
    spells the levels it holds (_as_the_tree_spells), private as Private."""
    result = Result(attempted=len(values or {}))
    if not isinstance(values, dict) or not values:
        result.refuse("Say which settings to change.")
        return result
    acknowledged, unknown = _acknowledged(acknowledged)
    if unknown is not None:
        result.refuse("There is no group of settings called %s to acknowledge." % unknown)
        return result
    wanted, edits_of = {}, {}
    for key, value in values.items():
        if key not in validation.SETTINGS:
            result.refuse("There is no setting called %s." % key)
            return result
        if callable(value):
            edits_of[key] = value
            continue
        problem = _wanted(wanted, key, value)
        if problem:
            result.refuse(problem)
            return result
    if apply:
        held = store_settings.read(library.path)
    else:
        # A dry run reads without migrating a library behind this version, and says so.
        held = store_settings.read_only(library.path)
        result.details["behind"] = len(schema.pending(library.path))
    if not held:
        result.refuse("The library's settings have not been stamped yet: open it first.")
        return result
    for key, edit in edits_of.items():
        value = edit(held.get(key, DEFAULTS[key]))
        problem = _wanted(wanted, key, value) if value is not None else None
        if problem:
            result.refuse(problem)
            return result
    if HIDDEN_TAG in wanted:
        wanted[HIDDEN_TAG] = _as_the_tree_spells(library, wanted[HIDDEN_TAG])
    if ROOTS in wanted and wanted[ROOTS] != held.get(ROOTS):
        ignored, added = _with_excluded(library, held, wanted[ROOTS], wanted.get(IGNORED))
        result.details["ignored_added"] = added
        if added:
            wanted[IGNORED] = ignored
    edits, changed = [], []
    for key, text in wanted.items():
        if key not in held:
            edits.append(journal.insert(store_settings.TABLE, {"key": key, "value": text}))
        elif held[key] != text:
            edits.append(journal.update(store_settings.TABLE, (key,), {"value": held[key]}, {"value": text}))
        else:
            continue
        changed.append(key)
    result.details.update({"changed": changed, "locked": any(validation.SETTINGS[k]["locked"] for k in changed)})
    if any(key in PHOTO_MODEL for key in changed):
        # Before the consequences, as the face model's: ticking them cannot make a library without the new model's
        # vectors switchable.
        refusal, photo_vectors = photo_switch_to(library, held, {key: wanted[key] for key in changed})
        if photo_vectors is not None:
            result.details["photo_vectors"] = photo_vectors
        if refusal:
            result.refuse(refusal)
            return result
    missing = unacknowledged(changed, acknowledged)
    if missing:
        result.details["unacknowledged"] = missing
        result.refuse(_lock_refusal(missing))
        return result
    hidden = ((lambda conn: _hidden_refusal(conn, held.get(HIDDEN_TAG, DEFAULTS[HIDDEN_TAG]), wanted[HIDDEN_TAG],
                                            result.details))
              if HIDDEN_TAG in changed else lambda conn: None)
    if not apply:
        conn = db.connect(db.readonly_uri(library.path), uri=True)
        try:
            why = hidden(conn)
        finally:
            conn.close()
        if why:
            result.refuse(why)
            return result
    result.details["dry_run"] = not apply
    if not edits or not apply:
        return result

    # Asked at the write, under its lock: an Add recording a folder under a new entry lands before it or after it; a node
    # made or deleted in the tree before or after the hidden tag's check.
    def hiding(conn):
        why = ignores_refusal(conn, store_folders.ignored_in(conn, wanted[IGNORED])) if IGNORED in changed else None
        return why or hidden(conn)
    try:
        applied = journal.apply(library.path, CHANGE, edits, summary={"settings": sorted(changed)}, refused=hiding)
    except journal.Refusal as e:
        result.refuse("Nothing was written: %s" % e)
        return result
    result.changed = applied.changed
    result.details["change"] = applied.change_id
    return result


def change_on(conn, edits, summary=None):
    """Change the settings `edits` names ({key: edit}, each handed the setting's text as the caller's transaction reads it,
    giving the new text or None for no change) on the caller's connection, in its transaction, as one journaled change
    (CHANGE, a History line that undoes as change()'s): for a setting that must move with another write of that
    transaction, so a crash leaves both or neither -- Today's hidden people through a merge of two people
    (tagpup.services.today.follow_merge). Not for a setting holding folders (journaled as their rows: edit_ignored). A
    value its rule refuses raises ValueError, and the caller's write rolls back with it. `summary` (counts, never names)
    is kept with the change beside the settings it changed, so History can tell it from the owner's own change. Returns
    the change's id, or None when no value changed. The caller commits."""
    held = store_settings.held_on(conn)
    wanted = {}
    for key, edit in edits.items():
        value = edit(held.get(key, DEFAULTS[key]))
        if value is None:
            continue
        problem = _wanted(wanted, key, value)
        if problem:
            raise ValueError(problem)
    changed = sorted(key for key, text in wanted.items() if held.get(key) != text)
    if not changed:
        return None
    return journal.apply_on(conn, CHANGE, [_setting_edit(held, key, wanted[key]) for key in changed],
                            summary=dict(summary or {}, settings=changed)).change_id


def ignore_folder(library, folder):
    """Add `folder` to the library's ignored folders, as a change of its settings, so it is
    in the library's history and can be undone: Ignore, on a folder sync lists to review.
    Refused for a folder the rules do not take as one, and, by the change (ignores_refusal), for one whose Ignore
    would hide a folder the library holds, nothing written; `changed` 0 for one ignored already."""
    problem = validation.problem("folder", folder)
    if problem:
        return _refused(problem)
    return edit_ignored(library, lambda ignored: None if any(paths.same(folder, other) for other in ignored)
                        else ignored + [paths.stored(folder)])


def held_folders(library, ignored=None, adding=()):
    """Every folder of the library as it stands (tagpup.store.folders.of), read once: what ignore_refusal asks of.
    `ignored` and `adding` are store.folders.of's: the list as it is to stand, and folders an Add is about to record."""
    conn = db.connect(db.readonly_uri(library.path), uri=True)
    try:
        return store_folders.of(conn, ignored, adding=adding)
    finally:
        conn.close()


def ignores_refusal(conn, entries):
    """ignore_refusal's sentence for the first of `entries` not on the list now that would hide a folder the library
    holds, asked on `conn` (store.folders.of), or None: what a change of library.ignored is refused by at its write
    (change), and an undo putting entries back before it writes (undo_check). Every writer of the list goes through one
    of the two: the Ignore, the Settings dialog, a new root, an Add, History."""
    held = store_folders.of(conn)
    for entry in entries:
        if not any(paths.same(entry, other) for other in held.ignored):
            why = ignore_refusal(entry, held)
            if why:
                return why
    return None


def ignore_refusal(folder, held):
    """Why `folder` may not be ignored -- the sentence -- or None: an ignored folder is never the library's
    (store.folders.holds), so ignoring one that is, or is above, a folder the library holds (`held`, held_folders:
    one with rows or one added, and not ignored already) would hide it, its next photos left out of the index silently
    (#3690's review: Folders to review offers a folder holding photos of its own above an added one). The one answer
    for a change of the list (ignores_refusal) and for Folders to review's offer of an Ignore
    (tagpup.services.sync.waiting_for_review)."""
    hidden = held.hidden_by(folder)
    if not hidden:
        return None
    return ("ignoring %s would hide %s%s, which the library holds: remove it from the library first."
            % (paths.stored(folder), hidden[0], " and %d more folder(s)" % (len(hidden) - 1) if len(hidden) > 1 else ""))


def edit_ignored(library, edit):
    """Change the library's ignored folders to `edit(the folders, in order)` -- None for no change -- as one journaled
    change (`change`), the folders those the change itself reads: a folder another app put on or took off the list
    since is never written over, the change refused instead. What the Ignore, the Add (tagpup.services.libraries.add)
    and a removal of a folder (tagpup.services.faces.remove_folder) each edit the list by."""
    def edited(text):
        folders = edit(_folders(text))
        return None if folders is None else validation.FOLDER_SEPARATOR.join(folders)
    return change(library, {IGNORED: edited})


def described(settings):
    """The settings as the Settings page is made from them: each group, in order, with its title, whether it is locked
    and what changing it does, and each of its settings' declaration (label, type, default, info, locked,
    consequences) with the library's value, and `at_default`: that value is the default's text, whether the library
    holds a row of it or not (a stamp writes the defaults too, so a row says nothing of who set it). Every group of the
    library, the same whichever app asks, but one changed elsewhere (`settings_page` False: Hidden from Today, which Today's own sheet changes)."""
    groups = []
    for name, group in validation.SETTING_GROUPS.items():
        if group.get("settings_page") is False:
            continue
        members = [(key, declared) for key, declared in validation.SETTINGS.items() if declared["group"] == name]
        if not members:
            continue
        groups.append({
            "name": name,
            "title": group["title"],
            "locked": any(declared["locked"] for _key, declared in members),
            "consequences": list(group["consequences"]),
            "settings": [{"key": key, "kind": validation.setting_kind(key), "label": declared["label"],
                          "type": declared["type"], "default": declared["default"], "info": declared["info"],
                          "locked": declared["locked"], "consequences": list(declared["consequences"]),
                          "value": settings.values[key], "at_default": settings.values[key] == declared["default"]}
                         for key, declared in members],
        })
    return {"stamped": settings.stamped, "groups": groups}
