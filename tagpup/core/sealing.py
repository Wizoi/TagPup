"""A secret kept at rest sealed, so that a copy of the home taken elsewhere opens none of it: a connected account's
tokens (tagpup.services.connected_accounts), an iCloud album link's token (tagpup.services.sources.icloud_link) and
the sign-in providers' client secrets (tagpup.services.oauth_clients). The one owner of how a value is sealed
(docs/plans/linux-install.md, L8; owner, Q4: "Agree with key file on both").

Not sealed: the phone alerts' ntfy server and topic (tagpup.services.alerts, phone-alerts.json). The topic is a
capability, so a copy of the home lets its holder send the owner's phone an alert and read those sent; but each alert
is a fixed sentence holding at most a number (never a name, an address, a path or a library), and sealed, no alert
at all (a sign-in locked, a request to join) would reach the phone while the key is missing or refused.

Two arms, by the platform (BY_KEY_FILE):

- **Off Windows, a key file** (KEY_FILE, a compose secret): AES-256-GCM (cryptography's AESGCM) under its 32 bytes.
  A sealed value is TAG (the version), a random 96-bit nonce, then the ciphertext and GCM's tag; TAG, the purpose
  (PURPOSES) and the row's identity are its associated data, so a value copied to another row, or kept for another
  purpose, does not open. The key is read at each seal and open, and refused, with a sentence naming the fix (NoKey),
  when it is not there, is not a regular file (a link, a folder, a device), is not 32 bytes, has group or other bits,
  is writable by TagPup (a write bit, or TagPup running as root), or lies on the device of the folder it is in (a
  file of a volume or of the image, not a secret mounted on its own). With no key nothing is sealed and nothing
  plain is stored in its place: a connection is refused before it begins (`refusal`).
- **On Windows, DPAPI** for this Windows user on this PC (CryptProtectData and CryptUnprotectData, crypt32, through
  ctypes), as connected accounts have kept their tokens since G1, until the key file reaches Windows (L8w, which
  deletes this arm; its tokens then sign in again once). ENTROPY ties a blob to TagPup; the purpose and identity are
  not mixed in, so the tokens sealed before this arm was named keep opening. Nothing is shown to the person
  (CRYPTPROTECT_UI_FORBIDDEN): the server has no window.

A value of one arm is never fed to the other: the key arm opens only what starts with TAG (a DPAPI blob starts with
its own version and provider), anything else being Unsealable.
"""
import ctypes
import errno
import os
import stat
import sys

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from tagpup.core.result import Unavailable

#: Is a value sealed by the key file here? Off Windows, always; on Windows not until L8w.
BY_KEY_FILE = sys.platform != "win32"
#: Where the key is: the compose secret `tagpup-key`, mounted on its own.
KEY_FILE = "/run/secrets/tagpup-key"
KEY_BYTES = 32
#: The version a key-sealed value starts with, and the first of its associated data.
TAG = b"tpk1"
NONCE_BYTES = 12

CONNECTED_ACCOUNT = "connected account"
ALBUM_LINK = "album link"
PROVIDER_SECRET = "sign-in provider secret"
#: Every purpose a value is sealed for: one value opens only as its own.
PURPOSES = (CONNECTED_ACCOUNT, ALBUM_LINK, PROVIDER_SECRET)

#: What every DPAPI seal and open adds to the key: a sealed token opens only as one of TagPup's.
ENTROPY = b"TagPup connected account"
_UI_FORBIDDEN = 0x01

_HOW = ("32 random bytes (head -c 32 /dev/urandom), owned by TagPup's user and readable by it alone (chmod 0400), "
        "given as the compose secret tagpup-key")
NO_KEY = "There is no key to seal accounts with at %s: give TagPup one, " + _HOW + "."
NOT_A_FILE = "The key at %s is not a file of its own (a link, a folder or a device): give it as " + _HOW + "."
NOT_32_BYTES = "The key at %s is not 32 bytes: make it again as " + _HOW + "."
READ_BY_OTHERS = "The key at %s can be read by others (group or other bits): chmod 0400 it."
WRITABLE = ("The key at %s can be changed by TagPup (it is writable, or TagPup runs as root): chmod 0400 it, and run "
            "TagPup as its own user.")
ON_ITS_FOLDER = ("The key at %s lies on the device of the folder it is in (a file of a volume or of the image): give it "
                 "as the compose secret tagpup-key, mounted on its own.")
UNREADABLE = "The key at %s cannot be read (%s): give it as " + _HOW + "."


class Unsealable(OSError):
    """A value that does not open here: sealed by another key, another Windows user or PC, for another row or purpose,
    by the other arm, or not sealed at all; or bytes DPAPI refuses to seal."""


class NoKey(Unavailable):
    """Nothing can be sealed or opened here: the key is not there or is refused. The sentence says why and the fix."""


def refusal():
    """Why nothing can be sealed here, a sentence naming the fix; None when it can."""
    if not BY_KEY_FILE:
        return None
    try:
        _key()
    except NoKey as e:
        return str(e)
    return None


def seal(data, purpose, identity):
    """`data` (bytes) sealed for `purpose` (one of PURPOSES) and the row `identity` (a str). NoKey when the key is not
    there or is refused; Unsealable when DPAPI refuses."""
    if not BY_KEY_FILE:
        return _dpapi(True, data)
    nonce = os.urandom(NONCE_BYTES)
    return TAG + nonce + AESGCM(_key()).encrypt(nonce, bytes(data), _associated(purpose, identity))


def unseal(sealed, purpose, identity):
    """What seal() sealed for `purpose` and `identity`. Unsealable when it does not open here; NoKey as seal's."""
    if not BY_KEY_FILE:
        return _dpapi(False, sealed)
    sealed = bytes(sealed)
    if not sealed.startswith(TAG) or len(sealed) < len(TAG) + NONCE_BYTES + 16:
        raise Unsealable("not sealed by a key file")
    nonce = sealed[len(TAG):len(TAG) + NONCE_BYTES]
    key = _key()
    try:
        return AESGCM(key).decrypt(nonce, sealed[len(TAG) + NONCE_BYTES:], _associated(purpose, identity))
    except InvalidTag:
        raise Unsealable("sealed by another key, or for another row or purpose") from None


def _associated(purpose, identity):
    if purpose not in PURPOSES or not isinstance(identity, str) or "\0" in identity:
        raise ValueError("a purpose of PURPOSES and a row's identity")
    return TAG + b"\0" + purpose.encode("ascii") + b"\0" + identity.encode("utf-8")


def _key():
    """The key's 32 bytes, read through one descriptor opened without following a link. NoKey, with its sentence."""
    try:
        handle = os.open(KEY_FILE, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
    except FileNotFoundError:
        raise NoKey(NO_KEY % KEY_FILE) from None
    except OSError as e:
        if e.errno == errno.ELOOP:   # a link, not followed
            raise NoKey(NOT_A_FILE % KEY_FILE) from None
        raise NoKey(UNREADABLE % (KEY_FILE, e.strerror or type(e).__name__)) from None
    try:
        found = os.fstat(handle)
        if not stat.S_ISREG(found.st_mode):
            raise NoKey(NOT_A_FILE % KEY_FILE)
        if found.st_size != KEY_BYTES:
            raise NoKey(NOT_32_BYTES % KEY_FILE)
        if found.st_mode & 0o077:
            raise NoKey(READ_BY_OTHERS % KEY_FILE)
        if found.st_mode & 0o200 or os.geteuid() == 0:
            raise NoKey(WRITABLE % KEY_FILE)
        if not _mounted_alone(found):
            raise NoKey(ON_ITS_FOLDER % KEY_FILE)
        key = os.read(handle, KEY_BYTES + 1)
    except OSError as e:
        raise NoKey(UNREADABLE % (KEY_FILE, e.strerror or type(e).__name__)) from None
    finally:
        os.close(handle)
    if len(key) != KEY_BYTES:
        raise NoKey(NOT_32_BYTES % KEY_FILE)
    return key


def _mounted_alone(found):
    """Is the key a mount of its own (a compose secret), on another device than the folder it is in? OSError."""
    return os.stat(os.path.dirname(KEY_FILE)).st_dev != found.st_dev   # unbounded: the key file's folder, not a photo


# --- DPAPI, Windows' arm until L8w ---

def _functions():
    from ctypes import wintypes
    crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

    class Blob(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]
    arguments = [ctypes.POINTER(Blob), ctypes.c_void_p, ctypes.POINTER(Blob), ctypes.c_void_p, ctypes.c_void_p,
                 wintypes.DWORD, ctypes.POINTER(Blob)]
    for function in (crypt32.CryptProtectData, crypt32.CryptUnprotectData):
        function.argtypes, function.restype = arguments, wintypes.BOOL
    kernel32.LocalFree.argtypes, kernel32.LocalFree.restype = [ctypes.c_void_p], ctypes.c_void_p
    return crypt32, kernel32, Blob


def _dpapi(protect, data):
    crypt32, kernel32, Blob = _functions()

    def blob(value):
        buffer = ctypes.create_string_buffer(bytes(value), len(value))
        return Blob(len(value), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_char))), buffer
    given, _given_buffer = blob(data)
    extra, _extra_buffer = blob(ENTROPY)
    answer = Blob()
    function = crypt32.CryptProtectData if protect else crypt32.CryptUnprotectData
    if not function(ctypes.byref(given), None, ctypes.byref(extra), None, None, _UI_FORBIDDEN, ctypes.byref(answer)):
        raise Unsealable("DPAPI refused (Windows error %d)" % ctypes.get_last_error())
    try:
        return ctypes.string_at(answer.pbData, answer.cbData)
    finally:
        kernel32.LocalFree(ctypes.cast(answer.pbData, ctypes.c_void_p))
