"""The prompt vectors file of the home: a fixed prompt's vector under each photo model, kept beside the collections file
(tagpup.store.collections's folder), never inside a library, so a model makes it once: Picked for you's
(tagpup.services.albums). JSON, {model key: {"prompt": the words, "vector": base64 of float32}}.

Every read and write of the file is here. A read of a file that is not there, cannot be read, or holds anything but that
shape (half a file another writer left, words of an older prompt) answers none kept: the caller makes the vector again and
keeps it, which writes the file whole. A write is made whole under a temporary name of its own (process, thread and a
counter, as tagpup.files.thumbs.write) and then named, so two processes writing at once each name a whole file, the last
one standing; a model key the other kept meanwhile is made again by its next ask. A rename Windows refuses (another
holds the file open at that moment) keeps nothing and says so (False).
"""
import base64
import binascii
import itertools
import json
import os
import threading

FILE = "album-prompt.json"
_counter = itertools.count()


def file_beside(collections_file):
    """The prompt vectors file of the home whose collections file is `collections_file`."""
    return os.path.join(os.path.dirname(collections_file), FILE)


def _held(path):
    """{model key: {prompt, vector}} the file holds; {} for none, or one that cannot be read as that."""
    try:
        with open(path, encoding="utf-8") as handle:   # unbounded: the home's own file, not a photo
            held = json.load(handle)
    except (OSError, ValueError):
        return {}
    return held if isinstance(held, dict) else {}


def kept(path, model, words):
    """The float32 bytes of the vector of `words` the file keeps for photo model `model`, or None: none kept, kept for
    other words, or not a vector."""
    entry = _held(path).get(model)
    if not isinstance(entry, dict) or entry.get("prompt") != words or not isinstance(entry.get("vector"), str):
        return None
    try:
        data = base64.b64decode(entry["vector"], validate=True)
    except (binascii.Error, ValueError):
        return None
    return data if data and len(data) % 4 == 0 else None


def keep(path, model, words, data):
    """Keep `data`, the float32 bytes of `words`' vector under `model`, beside the others the file holds: True when the
    file now holds it, False when nothing was written (the folder unwritable, the rename refused)."""
    held = _held(path)
    held[model] = {"prompt": words, "vector": base64.b64encode(data).decode("ascii")}
    temporary = "%s.%d-%d-%d.part" % (path, os.getpid(), threading.get_ident(), next(_counter))
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(temporary, "w", encoding="utf-8") as handle:   # unbounded: the home's own file, not a photo
            json.dump(held, handle)
        os.replace(temporary, path)
        return True
    except OSError:
        return False
    finally:
        try:
            os.remove(temporary)
        except OSError:
            pass
