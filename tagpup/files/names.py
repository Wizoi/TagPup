"""Renaming photo files: what Smart Rename reads from each photo, and renaming a set of
them all together or not at all; and the one move of a file to a name no file may hold (move)."""
import errno
import hashlib
import logging
import os

from tagpup.core import fields as core_fields, paths
from tagpup.files import lock_owners

logger = logging.getLogger(__name__)

def _field(meta, *names):
    """(field name without its group, value) of each field in `meta` that is one of `names`."""
    for key, value in meta.items():
        base = key.split(":")[-1] if ":" in key else key
        if base in names:
            yield base, value


def numbered(name, n):
    """`name` (a file's name or path) as the `n`-th file of that name in one place: itself for 1, else
    `stem (n).ext` -- `IMG_0001 (2).jpg`. The one spelling of a name made free by a number: TagPup's bin's day folder,
    an album's ZIP and an event gathering's import each count up through it to the first name not taken."""
    if n == 1:
        return name
    stem, extension = os.path.splitext(name)
    return "%s (%d)%s" % (stem, n, extension)


def preserved_name(meta):
    """The name a photo had before Smart Rename first renamed it, as an ExifTool record of it
    (`meta`) holds it under any group; "" for none. The one reader of the field."""
    for _base, value in _field(meta, "PreservedFileName"):
        if isinstance(value, list):
            value = value[0] if value else None
        if value is not None and str(value).strip():
            return str(value).strip()
    return ""


def caption_for_name(meta):
    """The text a photo's new name carries: its title as the page shows it (fields.title_of: XMP's Title, else a
    clip's QuickTime Title, else IPTC's ObjectName, else the description); "" for none."""
    return core_fields.title_of(meta)


def read_for_renaming(fields, photo_paths):
    """{path: caption} for each photo, read through the operation's `fields` (field_values.opened; a start that fails is
    raised): every field its title is read from (fields.CAPTION_FIELDS: the title, else the description). Reads only: the name a
    photo had before its first rename is written into fields.PRESERVED_NAME by the caller, as
    a change of photo files (tagpup.services.photos.preserve_names); it was written here,
    and recorded nowhere (docs/findings.md, #266)."""
    photo_paths = list(photo_paths)
    held = fields.read(photo_paths, core_fields.CAPTION_FIELDS)
    captions = {}
    for path in photo_paths:
        answer = held.get(paths.key(path), {})
        if isinstance(answer, Exception):
            raise answer
        captions[path] = caption_for_name(answer)
    return captions


#: Off Windows a move is a link then an unlink: POSIX's rename puts the file over one already at the name, where
#: Windows' refuses it (FileExistsError), and every move here is to a name that must not be taken.
BY_LINK = os.name != "nt"
#: How TagPup moves a file off Windows, said before why a volume would not let it.
HOW = "TagPup moves a file by giving it its new name and then taking away its old one, so that it never lands on another"
#: How TagPup moves a file on Windows, said before why a volume would not let it (a rename across volumes, WinError 17,
#: which Python gives errno EXDEV: a folder under the root that is a junction to, or the mount of, another volume).
HOW_ON_WINDOWS = "TagPup moves a file by renaming it"
#: Why a link was refused, by its errno: each says the fix. Never a rename or a copy instead (a rename lands on a file
#: at the name, a copy is a second file and the 2 GB clip rule's read of it).
REFUSED = {
    errno.EXDEV: "the file and its new name are on two filesystems; keep the folder on one filesystem",
    errno.EPERM: "this filesystem will not give a file a second name (a FAT, SMB or FUSE volume will not, nor will a "
                 "file TagPup's user does not own while the kernel's protected_hardlinks is on); keep the photos on a "
                 "Linux filesystem (ext4, XFS, Btrfs, ZFS) owned by TagPup's user",
}


class MoveRefused(OSError):
    """A move the volume would not make as move makes it (REFUSED): its sentence, the file where it was."""

    def __str__(self):
        return self.strerror


def move(source, target):
    """Move the file at `source` to `target`, a name no file may hold: every move of a file to a new name (a rename, a
    move aside, a part claimed, a clip's copy put in place) is this one. Raises FileExistsError when a file holds
    `target` -- of two moves to one name the first wins and the second is refused, its file where it was --
    MoveRefused when the volume will not link (REFUSED) or, on Windows, rename across volumes (EXDEV), and the OSError
    of any other failure; the file is then where it was. On Windows a rename, which refuses a name taken; elsewhere a link to `target`, the symlink itself for a
    symlink, then an unlink of `source`, never a rename and never a copy. A process killed between the two leaves one
    file under both names, which the next start's settle finishes (finish_move)."""
    if not BY_LINK:
        try:
            os.rename(source, target)
        except OSError as error:
            if error.errno != errno.EXDEV:
                raise
            raise MoveRefused(errno.EXDEV, "%s, and %s." % (HOW_ON_WINDOWS, REFUSED[errno.EXDEV]), source) from error
        return
    _link(source, target)
    try:
        os.unlink(source)
    except OSError:
        try:
            os.unlink(target)    # the move undone: the file keeps the one name it had
        except OSError as undo:
            logger.error("A move left one file under two names: %s", undo.strerror or type(undo).__name__)
        raise


def _link(source, target):
    """Give the file at `source` the second name `target`: MoveRefused when the volume will not (REFUSED)."""
    try:
        os.link(source, target, follow_symlinks=False)
    except OSError as error:
        said = REFUSED.get(error.errno)
        if said is None:
            raise
        raise MoveRefused(error.errno, "%s, and %s." % (HOW, said), source) from error


#: The end of the name refused() gives a file for a moment (link_asked).
LINK_ASKED = ".tagpup-link"


def link_asked(path):
    """The second name refused() gives the file at `path` for a moment; a kill can leave it, finish_move(link_asked(path),
    path) takes it away."""
    return path + LINK_ASKED


def refused(path):
    """Why the volume of the file at `path` would refuse to move it (MoveRefused's sentence), or None: asked before a step
    that cannot be taken back counts on the move (a same-name conversion deletes its original, whose name its copy
    takes). None on Windows (a rename); elsewhere the file is given the name link_asked(path) and it is taken away
    again at once. The OSError of any other failure is raised."""
    if not BY_LINK:
        return None
    asked = link_asked(path)
    try:
        _link(path, asked)
    except MoveRefused as refusal:
        return refusal.strerror
    os.unlink(asked)
    return None


def finish_move(source, target):
    """Finish a move killed between its link and its unlink: when `source` and `target` are one file under two names,
    unlink `source` and say True; False when they are not (either is gone, or they are two files)."""
    try:
        at_source, at_target = os.lstat(source), os.lstat(target)
    except FileNotFoundError:
        return False
    if (at_source.st_dev, at_source.st_ino) != (at_target.st_dev, at_target.st_ino) or at_source.st_nlink < 2:
        return False
    os.unlink(source)
    return True


#: How a temporary_name begins.
TEMPORARY = "tmp_rename_"


def temporary_name(path):
    """Where a photo waits between rename_all's two passes: beside `path`, named for it alone, so a settle after a kill
    finds the second name it may have left (finish_move) and two runs renaming one photo cannot both take it."""
    digest = hashlib.sha1(paths.key(path).encode("utf-8")).hexdigest()[:16]
    return os.path.join(os.path.dirname(path), "%s%s%s" % (TEMPORARY, digest, os.path.splitext(path)[1]))


def is_temporary(path):
    """Is `path` named as a temporary_name is."""
    return os.path.basename(path).startswith(TEMPORARY)


class RenameFailed(Exception):
    """A set of renames that failed part way. Every photo that could be was put back under
    its old name; `stranded` are the paths that could not be."""

    def __init__(self, cause, stranded):
        super().__init__(str(cause))
        self.cause = cause
        self.stranded = stranded

    def message(self):
        if self.stranded:
            return ("Could not rename: %s. These could not be put back: %s"
                    % (str(self.cause).rstrip("."), ", ".join(self.stranded)))
        return "Could not rename: %s. Every photo was put back under its old name." % str(self.cause).rstrip(".")


def aside_for(renames):
    """{a file outside `renames` that holds one of the new names: where it is to be
    moved aside}, "<name>_conflict_<n>" beside it. Worked out before anything is renamed,
    so the file journal can record the moves aside with the renames
    (tagpup.services.file_changes)."""
    selected_keys = {paths.key(p) for p in renames}
    target_keys = {paths.key(p) for p in renames.values()}
    aside, taken = {}, set()
    for target_path in renames.values():
        if os.path.exists(target_path) and paths.key(target_path) not in selected_keys:
            dir_name = os.path.dirname(target_path)
            base, ext = os.path.splitext(os.path.basename(target_path))
            counter = 1
            safe_path = os.path.join(dir_name, f"{base}_conflict_{counter}{ext}")
            while (os.path.exists(safe_path) or paths.key(safe_path) in target_keys
                   or paths.key(safe_path) in taken):
                counter += 1
                safe_path = os.path.join(dir_name, f"{base}_conflict_{counter}{ext}")
            aside[target_path] = safe_path
            taken.add(paths.key(safe_path))
    return aside


def rename_all(renames, aside=None):
    """Rename every photo in `renames` (old path -> new path), or none of them.

    Returns (done, moved_aside): old path -> new path for every photo, those whose name
    did not change included; and the files outside `renames` that already held one of
    the new names, each moved aside to "<name>_conflict_<n>" first -- its index row has
    to follow it, or the photo renamed into its place finds the name taken in the index.
    `aside` is those moves when the caller worked them out already (aside_for); {} moves
    nothing aside.

    The renames go in two passes through temporary names, so a run shuffling numbered
    names among themselves never lands on a name not yet vacated. If one fails, every
    photo is put back, through temporary names again (a photo already renamed may hold
    the old name of one still waiting), and RenameFailed says whether any could not be.
    """
    moved_aside = {}
    for target_path, safe_path in (aside_for(renames) if aside is None else aside).items():
        move(target_path, safe_path)
        moved_aside[target_path] = safe_path

    temp_of = {}   # old path -> where it waits
    done = {}      # old path -> new path, once it is there
    try:
        for old_path, target_path in renames.items():
            if old_path != target_path:
                temp_path = temporary_name(old_path)
                move(old_path, temp_path)
                temp_of[old_path] = temp_path
            else:
                done[old_path] = target_path
        for old_path, temp_path in list(temp_of.items()):
            move(temp_path, renames[old_path])
            del temp_of[old_path]
            done[old_path] = renames[old_path]
    except OSError as rename_err:
        stranded = []
        for old_path, new_path in list(done.items()):
            if old_path == new_path:
                continue
            try:
                temp_path = temporary_name(old_path)
                move(new_path, temp_path)
                temp_of[old_path] = temp_path
            except OSError as back_err:
                stranded.append(new_path)
                logger.error("Smart Rename could not undo %s: %s", new_path, back_err)
        for old_path, temp_path in temp_of.items():
            try:
                move(temp_path, old_path)
            except OSError as back_err:
                stranded.append(temp_path)
                logger.error("Smart Rename could not put %s back as %s: %s",
                             temp_path, old_path, back_err)
        for original, aside in moved_aside.items():
            try:
                move(aside, original)
            except OSError as back_err:
                stranded.append(aside)
                logger.error("Smart Rename could not put %s back as %s: %s",
                             aside, original, back_err)
        # Only now, with everything put back: who holds the file, when the error is the kind a held file makes.
        why = lock_owners.explain(rename_err, getattr(rename_err, "filename", None))
        logger.error("Smart Rename failed and was undone: %s (%s)", rename_err.strerror or type(rename_err).__name__,
                     getattr(rename_err, "winerror", None) or rename_err.errno)    # not the paths: they can name a person
        raise RenameFailed(why, stranded) from rename_err
    return done, moved_aside
