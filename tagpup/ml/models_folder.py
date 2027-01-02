"""A models folder, filled and held to the pins (docs/plans/model-files-read-only.md, "The design"; #6858).

In TagPup's container the server reads its models from a folder it cannot write (a read-only mount), laid out as the
caches Hugging Face and torch keep under HOMES. A one-shot step of the compose file fills it at each
`docker compose up`, as a uid of its own, by running this module on the folder and the admin's drop folder:

    python -m tagpup.ml.models_folder <folder> <drop>

What a file must be is photo_models' (MODELS' "revision" and "files", RECOGNISER_PIN); this module only holds a folder
to it, in seven steps (fill), on a folder that is empty or that a fill has held (it holds LOCK): any other is
refused, said, untouched, and the fill ends 1, so a wrong first argument never empties a folder;
1. an exclusive lock on LOCK in the folder for the whole run, the file the fill's uid's alone (LOCK_MODE) so no other uid
   can open it to hold the lock: a second fill waits for the first;
2. every entry that is not a pinned file, a kept folder, a `refs/main`, the lock or one of photo_models.face_weights()'
   names in the checkpoints folder (a PART of an interrupted fill, a `.bin` beside the safetensors, a link, an extra
   folder) is removed, said;
3. each pinned file present is hashed: one that is not its pin is removed, said, and the fill ends 1;
4. each pinned photo-model file missing is downloaded at the pinned commit (never `main`) to its PART name, stopped
   past its pinned size, hashed, and only then renamed to its pinned name; a complete answer that is not the pin (or
   one past its size) is removed and ends the fill 1; no route to the Hub, an HTTP error, an answer cut part-way or a
   file that could not be written (a full volume) leaves it and the model's files after it missing, said with which,
   and the fill ends 0;
5. `refs/main` of each repository is written, through its PART name, whenever it is not the pinned commit's 40
   characters exactly;
6. from the drop, only face_weights()' names: AdaFace's file held to its pin (not copied, and the fill ends 1, when it
   is not), each detector copied through its PART name when it differs from the folder's, its SHA-256 said; nothing
   from a drop folder or a drop file that is a link or group- or other-writable (said); a drop that cannot be listed is
   said and its faces are missing; a detector the drop no longer holds is kept; a file removed in step 3 is neither
   downloaded nor copied again in that fill;
7. the files FILE_MODE, the folders FOLDER_MODE; a sentence for each model: held, filled or missing (and how to put it).
A rename is the only step that gives a file its pinned name, so a fill cut part-way leaves a PART, which the next
removes. A file only missing ends the fill 0 (TagPup starts, and Suggest or an index says the model is missing); a file
that fails its pin ends it 1, so `up` does not start TagPup.

Stdlib, photo_models and the one file lock (tagpup.core.byte_lock) alone: no torch, no huggingface_hub. The words a
missing model is said with in a container (DROP, STEP, LOG; how_to_fill, faces_missing, photo_model_missing) are
here, and tagpup.ml.scrfd_adaface and tagpup.ml.clip say them.
"""
import argparse
import hashlib
import http.client
import os
import stat
import sys
import urllib.error
import urllib.request

from tagpup.core import byte_lock
from tagpup.ml import photo_models

#: The variables a server reading the folder is given, each a folder under it (tagpup.deploy.host spells them so).
HOMES = {"HF_HOME": "huggingface", "TORCH_HOME": "torch"}
#: The file of the folder a fill holds its lock on, and the suffix of a file being written.
LOCK = ".fill.lock"
PART = ".part"
#: Where a pinned file is downloaded from: HUB/<repository>/resolve/<revision>/<name>.
HUB = "https://huggingface.co"
CHUNK = 1 << 20
#: The seconds a fill waits for another's lock (a first fill downloads 4.6 GB), and for a silent Hub.
LOCK_WAIT = 4 * 3600
TIMEOUT = 60
FILE_MODE, FOLDER_MODE, LOCK_MODE = 0o444, 0o755, 0o600
#: How a container's admin puts the face models, and the two commands: the one that fills the folder, the one that
#: reads what it said.
DROP = "the face-models folder beside the compose file (or the folder TAGPUP_FACE_MODELS names)"
STEP = "docker compose up -d"
LOG = "docker compose logs models"


class Unreached(Exception):
    """A pinned file did not arrive, in words: no route, a name that does not resolve, a connection refused, an HTTP
    error (a busy Hub's 503 or 429 included), an answer cut part-way (a reset, a read that timed out, a short chunked
    answer), or the folder not taking it (a full volume). The file is only missing: the next fill asks again."""


def homes(folder):
    """{variable: folder}: the HOMES of the models folder `folder`."""
    return {name: os.path.join(folder, below) for name, below in HOMES.items()}


def how_to_fill():
    """The sentence that ends every container's 'missing': the two commands."""
    return "Run `%s` to fill the models folder, and `%s` to read what it said." % (STEP, LOG)


def faces_missing(names):
    """What a container's admin does for the face weights `names` (photo_models.face_weights()' names) that are not in
    the models folder: drop them in DROP, then how_to_fill."""
    detectors = [name for name in names if name != photo_models.RECOGNISER_FILE]
    parts = []
    if detectors:
        parts.append("make %s from insightface's buffalo_l det_10g.onnx with %s" % (
            " and ".join(detectors), photo_models.CONVERTER))
    if photo_models.RECOGNISER_FILE in names:
        parts.append("download %s and save it as %s" % (photo_models.RECOGNISER_SOURCE, photo_models.RECOGNISER_FILE))
    return "Missing %s: %s, and drop %s into %s. %s" % (
        ", ".join(names), "; ".join(parts), "it" if len(names) == 1 else "them", DROP, how_to_fill())


def photo_model_missing(names):
    """What a container's server says of a photo model whose pinned files `names` are not in the models folder."""
    return "Its files are not all in the models folder: missing %s. %s" % (", ".join(names), how_to_fill())


def _fetch(url):
    """The Hub's answer to a GET of `url`: a stream to read the file from."""
    return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "TagPup"}), timeout=TIMEOUT)


def _mode_of(path):
    return os.stat(path).st_mode


def _open_to_others(mode):
    return bool(mode & (stat.S_IWGRP | stat.S_IWOTH))


def _said(sentence):
    print(sentence, flush=True)


class _Answer:
    """The Hub's answer as _write reads it: a failed read is the Hub's (Unreached), so that an OSError from _write is
    the folder's."""

    def __init__(self, stream):
        self.stream = stream

    def read(self, size):
        try:
            return self.stream.read(size)
        except (OSError, http.client.HTTPException) as e:
            raise Unreached("the Hub's answer was cut part-way (%s)" % (str(e) or type(e).__name__)) from e


def _as_said(got, size):
    """What a file was found to be, in words: `got` is (SHA-256, size), None (past `size` bytes) or a sentence."""
    if isinstance(got, str):
        return got
    return "SHA-256 %s, %d bytes" % got if got else "more than its %d bytes" % size


def _digest(path, most=None):
    """(SHA-256, size) of the file at `path`; None once it holds more than `most` bytes."""
    digest, size = hashlib.sha256(), 0
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(CHUNK), b""):
            size += len(block)
            if most is not None and size > most:
                return None
            digest.update(block)
    return digest.hexdigest(), size


def _remove(path):
    """Remove what is at `path`, a folder with what it holds; a link itself, never what it points at."""
    if stat.S_ISDIR(os.lstat(path).st_mode):
        os.chmod(path, 0o700)
        with os.scandir(path) as entries:
            inside = [entry.path for entry in entries]
        for each in inside:
            _remove(each)
        os.rmdir(path)
        return
    if stat.S_ISREG(os.lstat(path).st_mode):
        os.chmod(path, 0o600)
    os.unlink(path)


def _landed(part, path):
    """Give the written `part` its name `path`: the one step that does."""
    os.chmod(part, FILE_MODE)
    if os.path.isfile(path):
        os.chmod(path, 0o600)
    os.replace(part, path)


def _write(stream, part, most):
    """Copy `stream` into `part`, hashing: (SHA-256, size), or None once it sent more than `most` bytes."""
    digest, size = hashlib.sha256(), 0
    with open(part, "wb") as out:
        for block in iter(lambda: stream.read(CHUNK), b""):
            size += len(block)
            if most is not None and size > most:
                return None
            digest.update(block)
            out.write(block)
        out.flush()
        os.fsync(out.fileno())
    return digest.hexdigest(), size


class _Fill:
    def __init__(self, folder, drop, fetch, say, mode_of):
        self.folder, self.drop, self.say, self.mode_of = os.path.normpath(folder), drop, say, mode_of
        self.fetch = fetch
        self.failed = False
        environ = homes(self.folder)
        self.hub = photo_models.hub_cache(environ)
        self.checkpoints = photo_models.face_weights_folder(environ)
        #: {a pinned file's path: (SHA-256, size)}; the folders kept; the files kept that are not pinned.
        self.pinned = {os.path.join(self.checkpoints, photo_models.RECOGNISER_FILE): photo_models.RECOGNISER_PIN}
        self.folders = {self.folder, os.path.dirname(self.hub), self.hub, os.path.dirname(self.checkpoints),
                        self.checkpoints}
        self.others = {os.path.join(self.folder, LOCK)} | {
            os.path.join(self.checkpoints, name) for name in photo_models.face_weights()}
        for model in photo_models.MODELS.values():
            repository, snapshot = photo_models.repository_folder(model, environ), photo_models.snapshot_folder(model, environ)
            self.folders |= {repository, os.path.join(repository, "refs"), os.path.dirname(snapshot), snapshot}
            self.others.add(os.path.join(repository, "refs", "main"))
            self.pinned.update({os.path.join(snapshot, name): pin for name, pin in model["files"].items()})

    def name(self, path):
        return os.path.relpath(path, self.folder).replace(os.sep, "/")

    def fail(self, sentence):
        self.failed = True
        self.say(sentence)

    def run(self):
        self.sweep()
        for folder in sorted(self.folders, key=len):
            os.makedirs(folder, exist_ok=True)
        removed = self.check()
        for key, model in photo_models.MODELS.items():
            self.photo_model(key, model, removed)
        self.drop_faces(removed)
        self.settle()
        self.say("The models folder is held to its pins." if not self.failed else
                 "A file was not its pin (said above): TagPup is not started. One in the models folder was removed; "
                 "one in the drop folder is left there: replace or remove it first. %s" % how_to_fill())
        return 1 if self.failed else 0

    def sweep(self):
        """Step 2: what no pin names, removed."""
        for folder in sorted(self.folders, key=len):
            if not os.path.isdir(folder) or os.path.islink(folder):
                continue
            with os.scandir(folder) as entries:
                listed = sorted(entries, key=lambda entry: entry.name)
            for entry in listed:
                if entry.is_dir(follow_symlinks=False) and entry.path in self.folders:
                    continue
                if entry.is_file(follow_symlinks=False) and (entry.path in self.pinned or entry.path in self.others):
                    continue
                _remove(entry.path)
                self.say("Removed %s: no pin names it." % self.name(entry.path))

    def check(self):
        """Step 3: each pinned file present held to its pin; the paths of those removed."""
        removed = set()
        for path, (sha256, size) in sorted(self.pinned.items()):
            if not os.path.isfile(path):
                continue
            try:
                got = _digest(path, most=size)
            except OSError as e:
                got = "could not be read (%s)" % e
            if got == (sha256, size):
                continue
            _remove(path)
            removed.add(path)
            self.fail("%s is not its pinned file (%s): removed." % (self.name(path), _as_said(got, size)))
        return removed

    def photo_model(self, key, model, removed):
        """Steps 4 and 5 for one MODELS row, and its sentence."""
        snapshot = photo_models.snapshot_folder(model, homes(self.folder))
        what = "The photo model %s (%s)" % key
        missing = [name for name in model["files"] if not os.path.isfile(os.path.join(snapshot, name))]
        fetched, unreached = [], None
        for name in missing:
            path = os.path.join(snapshot, name)
            if path in removed or unreached is not None:
                continue
            try:
                if self.download(model, name, path):
                    fetched.append(name)
            except Unreached as e:
                unreached = e
        self.refs(model)
        left = [name for name in model["files"] if not os.path.isfile(os.path.join(snapshot, name))]
        at = "%s at %s" % (model["repository"], model["revision"])
        if not left:
            self.say("%s: %s, its %d files the pinned ones of %s." % (
                what, "filled, downloaded %s" % ", ".join(fetched) if fetched else "held", len(model["files"]), at))
        elif unreached is not None:
            self.say("%s: missing %s; %s. Suggest and the index say so until it is filled. %s" % (
                what, ", ".join(left), unreached, how_to_fill()))
        else:
            self.say("%s: missing %s of %s. %s" % (what, ", ".join(left), at, how_to_fill()))

    def download(self, model, name, path):
        """Step 4 for one file: True once it has its pinned name; False, said, when a complete answer is not its pin;
        Unreached when it did not arrive."""
        sha256, size = model["files"][name]
        url = "%s/%s/resolve/%s/%s" % (HUB, model["repository"], model["revision"], name)
        part = path + PART
        try:
            try:
                answer = self.fetch(url)
            except urllib.error.HTTPError as e:
                raise Unreached("the Hub answered %s" % e.code) from e
            except (urllib.error.URLError, OSError, http.client.HTTPException) as e:
                raise Unreached("the Hub could not be reached (%s)" % getattr(e, "reason", e)) from e
            try:
                with answer:
                    got = _write(_Answer(answer), part, size)
            except OSError as e:
                raise Unreached("it could not be written to the models folder (%s)" % e) from e
            if got == (sha256, size):
                _landed(part, path)
                return True
            self.fail("%s was downloaded but is not its pinned file (%s): removed." % (
                self.name(path), _as_said(got, size)))
            return False
        finally:
            if os.path.lexists(part):
                _remove(part)

    def refs(self, model):
        """Step 5: `refs/main`, the pinned commit's 40 characters exactly."""
        path = os.path.join(photo_models.repository_folder(model, homes(self.folder)), "refs", "main")
        wanted = model["revision"].encode("ascii")
        if os.path.isfile(path):
            with open(path, "rb") as handle:
                if handle.read(len(wanted) + 1) == wanted:
                    return
        with open(path + PART, "wb") as out:
            out.write(wanted)
        _landed(path + PART, path)

    def drop_faces(self, removed):
        """Step 6, and a sentence for each face weight; AdaFace's file removed in step 3 is not copied again until the
        next fill, as a photo model's file removed is not downloaded again."""
        listing = {}
        try:
            with os.scandir(self.drop) as listed:
                entries = {entry.name: entry for entry in listed}
        except OSError as e:
            self.say("The drop folder %s could not be listed (%s): no face model is copied from it." % (self.drop, e))
        else:
            if _open_to_others(self.mode_of(self.drop)):
                self.say("The drop folder %s is writable by its group or others: refused, no face model is copied "
                         "from it (chmod go-w it)." % self.drop)
            else:
                listing = entries
        missing = []
        for name in photo_models.face_weights():
            target = os.path.join(self.checkpoints, name)
            entry = listing.get(name)
            pin = photo_models.RECOGNISER_PIN if name == photo_models.RECOGNISER_FILE else None
            what = "The face %s %s" % ("recogniser" if pin else "detector", name)
            told = False
            if target in removed:
                entry = None
            if entry is not None:
                if not entry.is_file(follow_symlinks=False) or _open_to_others(self.mode_of(entry.path)):
                    self.say("%s in the drop folder is a link, or writable by its group or others: refused (chmod "
                             "go-w it)." % what)
                else:
                    told = self.copy(what, entry.path, target, pin)
            if not os.path.isfile(target):
                missing.append(name)
            elif not told:
                self.say("%s: held%s." % (what, " (its pinned file)" if pin else ", SHA-256 %s" % _digest(target)[0]))
        if missing:
            self.say("The face models: %s Faces are not found until then." % faces_missing(missing))

    def copy(self, what, source, target, pin):
        """Step 6 for one file of the drop: copied when it differs from the folder's (held to `pin` when given). True
        when it said what the folder now holds of it (held or copied)."""
        try:
            got = _digest(source, most=pin[1] if pin else None)
        except OSError as e:
            got = "could not be read (%s)" % e
        if pin and got != pin:
            self.fail("%s in the drop folder is not its pinned file (%s): not copied." % (what, _as_said(got, pin[1])))
            return False
        if isinstance(got, str):
            self.say("%s in the drop folder %s: not copied." % (what, got))
            return False
        said = " (its pinned file)" if pin else ", SHA-256 %s" % got[0]
        if os.path.isfile(target) and _digest(target) == got:
            self.say("%s: held%s." % (what, said))
            return True
        part = target + PART
        try:
            with open(source, "rb") as stream:
                copied = _write(stream, part, got[1])
            if copied != got:
                (self.fail if pin else self.say)("%s changed in the drop folder while it was copied: not copied." % what)
                return False
            _landed(part, target)
            self.say("%s: copied from the drop folder%s." % (what, said))
            return True
        finally:
            if os.path.lexists(part):
                _remove(part)

    def settle(self):
        """Step 7: the modes."""
        for folder in self.folders:
            os.chmod(folder, FOLDER_MODE)
        for path in set(self.pinned) | self.others - {os.path.join(self.folder, LOCK)}:
            if os.path.isfile(path):
                os.chmod(path, FILE_MODE)


def fill(folder, drop, fetch=None, say=_said, mode_of=None, wait=LOCK_WAIT):
    """Fill the models folder `folder` from the drop folder `drop` and the Hub, in the module's seven steps: 0 when every
    file there is its pin (some may be missing, said), 1 when one was not, or when `folder` holds entries and no fill
    has held it (refused, untouched). `fetch(url)`: the Hub's answer, a stream (_fetch when not given); `say`: a
    sentence's reader; `mode_of(path)`: its permission bits (os.stat's when not given)."""
    if os.path.isdir(folder) and not os.path.lexists(os.path.join(folder, LOCK)):
        with os.scandir(folder) as entries:
            held = sum(1 for _entry in entries)
        if held:
            say("The folder %s holds %d entries and no fill has held it (it has no %s): it is not a models folder, "
                "and nothing in it was removed. Give the models folder, or an empty one." % (folder, held, LOCK))
            return 1
    os.makedirs(folder, exist_ok=True)
    lock = byte_lock.Lock(os.path.join(folder, LOCK))
    if not lock.acquire():
        say("Another fill of the models folder is under way: waiting for it.")
        if not lock.acquire(wait=wait):
            say("The other fill still holds the models folder after %d minutes: stopped." % (wait // 60))
            return 1
    try:
        os.chmod(lock.path, LOCK_MODE)
        return _Fill(folder, drop, fetch or _fetch, say, mode_of or _mode_of).run()
    finally:
        lock.release()


def main(argv=None):
    parser = argparse.ArgumentParser(description="Fill a models folder from a drop folder and the Hub, held to the "
                                                 "pins of tagpup.ml.photo_models.")
    parser.add_argument("folder", help="the models folder the server reads, read-only to it")
    parser.add_argument("drop", help="the admin's drop folder of the face models' files")
    arguments = parser.parse_args(argv)
    try:
        return fill(arguments.folder, arguments.drop)
    except OSError as e:
        _said("The models folder %s could not be filled: %s." % (arguments.folder, e))
        return 1


if __name__ == "__main__":
    sys.exit(main())
