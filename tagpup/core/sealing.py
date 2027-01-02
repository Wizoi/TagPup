"""A secret kept at rest sealed, so that a copy of the home taken elsewhere opens none of it: a connected account's
tokens (tagpup.services.connected_accounts), an iCloud album link's token (tagpup.services.sources.icloud_link) and
the sign-in providers' client secrets (tagpup.services.oauth_clients). The one owner of how a value is sealed
(docs/plans/linux-install.md, L8 and L8w; owner, Q4: "Agree with key file on both").

Not sealed: the phone alerts' ntfy server and topic (tagpup.services.alerts, phone-alerts.json). The topic is a
capability, so a copy of the home lets its holder send the owner's phone an alert and read those sent; but each alert
is a fixed sentence holding at most a number (never a name, an address, a path or a library), and sealed, no alert
at all (a sign-in locked, a request to join) would reach the phone while the key is missing or refused.

Every value is sealed by a key file, on every platform: AES-256-GCM (cryptography's AESGCM) under its 32 bytes. A
sealed value is TAG (the version), a random 96-bit nonce, then the ciphertext and GCM's tag; TAG, the purpose
(PURPOSES) and the row's identity are its associated data, so a value copied to another row, or kept for another
purpose, does not open. A value that does not start with TAG is never fed to AES: it is Unsealable, as a token an
older TagPup sealed on Windows by DPAPI is (its blob starts with DPAPI's own version): that account signs in again,
once, and nothing is converted. The key is read at each seal and open; with no key nothing is sealed and nothing
plain is stored in its place: a connection is refused before it begins (`refusal`), with a sentence naming the fix.

- **Off Windows** the key is KEY_FILE, a compose secret, refused (NoKey) when it is not there, is not a regular file
  (a link, a folder, a device), is not 32 bytes, has group or other bits, is writable by TagPup (a write bit, or
  TagPup running as root), or lies on the device of the folder it is in (a file of a volume or of the image, not a
  secret mounted on its own).
- **On Windows** the key is the file KEY_VARIABLE names (a server's host names `<Tools>\\key\\tagpup-key`, in the
  folder Install-TagPup.ps1 makes with rights of its own, the key made in it by `install_app.py --service`
  (`put_installers_key`); a home of its own names its own), else the desktop's, DESKTOP_KEY under %LOCALAPPDATA%,
  outside the home and its backups. A key not there is made by TagPup
  (`_make`) where TagPup may write its folder, the desktop's, at a name no file may hold, so two processes making it
  at once keep one (the other reads it once written, a short one as it is being written, for MAKING_SECONDS since its
  last write); one stopped part way is refused (not 32 bytes), never used. Where TagPup may not write the folder (the
  server's, which grants the service read alone) the installer makes it, and a key not there is NoKey. A server the
  host started (UNDER_HOST "1") with no KEY_VARIABLE is NoKey, never the desktop's: its host is older than the key,
  and a key made in the service's profile would be a second one once the installer ran again. A key is refused (NoKey)
  when it is a reparse point (a link or a junction) or a folder, is not 32 bytes, has an owner or an entry for an
  account other than SYSTEM, Administrators and TagPup's own (WINDOWS_TRUSTED; Users, say), or, a server's (the
  installer's: UNDER_HOST "1") not owned by TagPup's account, grants that account a right to change it. TagPup's own
  key (the desktop's, a home of its own's) may be owned by Administrators, as one made by an elevated TagPup is.

cryptography is imported at a seal or an open alone: tagpup.config names the key of a home of its own (KEY_VARIABLE),
and `install_app.py --service` makes a server's key, each on the base Python, which holds the standard library alone.
"""
import errno
import os
import stat
import sys
import time

from tagpup.core.result import Unavailable

WINDOWS = sys.platform == "win32"
#: Off Windows, where the key is: the compose secret `tagpup-key`, mounted on its own.
KEY_FILE = "/run/secrets/tagpup-key"
#: On Windows, the variable naming the key's file: set by the host (`<Tools>\\key\\tagpup-key`) and by a home of its own
#: (tagpup.config.own_home_environment). tagpup.deploy spells it and the two names below again (its package imports the
#: standard library alone): tests/test_the_key_file_on_windows.py holds them equal, and to Install-TagPup.ps1's.
KEY_VARIABLE = "TAGPUP_KEY"
#: The host's variable, "1" in a server it started (tagpup.deploy.UNDER_HOST and tagpup.config.UNDER_HOST, spelt
#: again here as KEY_VARIABLE is; the test holds them equal).
UNDER_HOST = "TAGPUP_UNDER_HOST"
#: The key's folder and file: in a server's tools folder, in %LOCALAPPDATA%\\TagPup on the desktop, in a home of its own.
KEY_FOLDER, KEY_NAME = "key", "tagpup-key"
#: On Windows, with no KEY_VARIABLE, the desktop's key: under %LOCALAPPDATA%, made by TagPup on first need.
DESKTOP_KEY = os.path.join("TagPup", KEY_FOLDER, KEY_NAME)
#: How long a process that found the desktop's key made by another as it made its own, or short since its last write
#: that long ago at most (another process writing it), reads it before it is refused.
MAKING_SECONDS = 5
KEY_BYTES = 32
#: The version a key-sealed value starts with, and the first of its associated data.
TAG = b"tpk1"
NONCE_BYTES = 12

CONNECTED_ACCOUNT = "connected account"
ALBUM_LINK = "album link"
PROVIDER_SECRET = "sign-in provider secret"
#: Every purpose a value is sealed for: one value opens only as its own.
PURPOSES = (CONNECTED_ACCOUNT, ALBUM_LINK, PROVIDER_SECRET)

#: On Windows, the accounts a key may have as its owner or an entry besides TagPup's own: SYSTEM and Administrators.
WINDOWS_TRUSTED = ("S-1-5-18", "S-1-5-32-544")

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

#: On Windows: what a server's administrator does, and what the desktop's owner does.
_AGAIN = ("on a server, run Install-TagPup.ps1 again, which makes the key; on this PC, remove it and TagPup makes "
          "another (each connected account then signs in again)")
WINDOWS_NO_KEY = ("There is no key to seal accounts with at %s, and TagPup may not make one there (%s): run "
                  "Install-TagPup.ps1 again, which makes it.")
WINDOWS_NOT_A_FILE = "The key at %s is a link, a junction or a folder, not a file of its own: " + _AGAIN + "."
WINDOWS_NOT_32_BYTES = "The key at %s is not 32 bytes: " + _AGAIN + "."
WINDOWS_OTHERS = ("The key at %s can be read by another account (%s): only SYSTEM, Administrators and the account "
                  "TagPup runs as may be given it; " + _AGAIN + ".")
WINDOWS_WRITABLE = ("The key at %s can be changed by the account TagPup runs as: run Install-TagPup.ps1 again, which "
                    "gives that account read alone.")
WINDOWS_UNREADABLE = "The key at %s cannot be read (%s): " + _AGAIN + "."
WINDOWS_HOST_NAMES_NONE = ("The host that started TagPup names no key to seal accounts with (%s; a host older than this "
                           "release): run Install-TagPup.ps1 again, which makes the key and the host that names it."
                           % KEY_VARIABLE)


class Unsealable(OSError):
    """A value that does not open here: sealed by another key, for another row or purpose, by DPAPI (an older TagPup on
    Windows), or not sealed at all."""


class NoKey(Unavailable):
    """Nothing can be sealed or opened here: the key is not there or is refused. The sentence says why and the fix."""


class _Short(NoKey):
    """On Windows, a key not 32 bytes: one another process is writing (`written`, its last write, a moment ago), or
    one a make stopped part way left."""

    def __init__(self, path, written):
        super().__init__(WINDOWS_NOT_32_BYTES % path)
        self.written = written


def refusal():
    """Why nothing can be sealed here, a sentence naming the fix; None when it can (on the desktop, the key made now
    when it was not there)."""
    try:
        _key()
    except NoKey as e:
        return str(e)
    return None


def seal(data, purpose, identity):
    """`data` (bytes) sealed for `purpose` (one of PURPOSES) and the row `identity` (a str). NoKey when the key is not
    there or is refused."""
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    nonce = os.urandom(NONCE_BYTES)
    return TAG + nonce + AESGCM(_key()).encrypt(nonce, bytes(data), _associated(purpose, identity))


def unseal(sealed, purpose, identity):
    """What seal() sealed for `purpose` and `identity`. Unsealable when it does not open here (a DPAPI blob among them,
    never given to AES); NoKey as seal's."""
    from cryptography.exceptions import InvalidTag
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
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
    """The key's 32 bytes, this platform's way. NoKey, with its sentence."""
    if not WINDOWS:
        return _posix_key()
    if os.environ.get(UNDER_HOST) == "1" and not os.environ.get(KEY_VARIABLE):
        raise NoKey(WINDOWS_HOST_NAMES_NONE)
    path = key_file()
    # Made here, it is read as any key is; made first by another process, which may be writing it still, or found
    # short a moment after its last write, it is read until it holds its 32 bytes, bounded.
    try:
        return _windows_key(path)
    except FileNotFoundError:
        deadline = time.monotonic() + (0 if _make(path) else MAKING_SECONDS)
    except _Short as e:
        # Never longer than a make takes: a file stamped ahead of the clock is not one being written for an hour.
        left = min(MAKING_SECONDS - (time.time() - e.written), MAKING_SECONDS)
        if left <= 0:
            raise
        deadline = time.monotonic() + left
    while True:
        try:
            return _windows_key(path)
        except FileNotFoundError:
            if time.monotonic() >= deadline:
                raise NoKey(WINDOWS_NO_KEY % (path, "it was removed as it was made")) from None
        except NoKey:
            if time.monotonic() >= deadline:
                raise
        time.sleep(0.05)   # the other process's make is four calls: it ends within one look or two

def _posix_key():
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


# --- Windows: the key's file, read and made through Windows' own calls (ctypes) ---

def key_file():
    """On Windows, the key's file: KEY_VARIABLE's, else the desktop's (DESKTOP_KEY under %LOCALAPPDATA%)."""
    given = os.environ.get(KEY_VARIABLE)
    if given:
        return os.path.abspath(given)
    return os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), DESKTOP_KEY)


_OWNER, _DACL, _PROTECTED_DACL = 0x1, 0x4, 0x80000000
_ALLOWED, _DENIED = 0, 1
_REPARSE_POINT, _DIRECTORY = 0x400, 0x10
#: The rights that change a file, its rights or its owner, or remove it: any one refuses a key TagPup did not make.
_CHANGES = 0x2 | 0x4 | 0x10 | 0x100 | 0x10000 | 0x40000 | 0x80000 | 0x40000000 | 0x10000000


def _windows():
    import ctypes
    from ctypes import wintypes
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
    kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
    kernel32.LocalFree.argtypes = (ctypes.c_void_p,)
    kernel32.GetCurrentProcess.restype = wintypes.HANDLE
    advapi32.GetSecurityInfo.argtypes = (wintypes.HANDLE, ctypes.c_int, wintypes.DWORD, ctypes.c_void_p,
                                         ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)
    advapi32.GetSecurityInfo.restype = wintypes.DWORD
    advapi32.GetAce.argtypes = (ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(ctypes.c_void_p))
    advapi32.ConvertSidToStringSidW.argtypes = (ctypes.c_void_p, ctypes.POINTER(wintypes.LPWSTR))
    advapi32.ConvertStringSecurityDescriptorToSecurityDescriptorW.argtypes = (
        wintypes.LPCWSTR, wintypes.DWORD, ctypes.POINTER(ctypes.c_void_p), ctypes.c_void_p)
    advapi32.SetFileSecurityW.argtypes = (wintypes.LPCWSTR, wintypes.DWORD, ctypes.c_void_p)
    advapi32.OpenProcessToken.argtypes = (wintypes.HANDLE, wintypes.DWORD, ctypes.POINTER(wintypes.HANDLE))
    advapi32.GetTokenInformation.argtypes = (wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD,
                                             ctypes.POINTER(wintypes.DWORD))
    return ctypes, wintypes, kernel32, advapi32


def _sid_text(ctypes, wintypes, kernel32, advapi32, address):
    text = wintypes.LPWSTR()
    if not advapi32.ConvertSidToStringSidW(address, ctypes.byref(text)):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        return text.value
    finally:
        kernel32.LocalFree(text)


def _me(ctypes, wintypes, kernel32, advapi32):
    """The SID of the account this process runs as (its token's user). OSError when Windows does not answer."""
    token = wintypes.HANDLE()
    if not advapi32.OpenProcessToken(kernel32.GetCurrentProcess(), 0x8, ctypes.byref(token)):   # TOKEN_QUERY
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        size = wintypes.DWORD()
        advapi32.GetTokenInformation(token, 1, None, 0, ctypes.byref(size))   # TokenUser
        found = ctypes.create_string_buffer(size.value)
        if not advapi32.GetTokenInformation(token, 1, found, size, ctypes.byref(size)):
            raise ctypes.WinError(ctypes.get_last_error())
        return _sid_text(ctypes, wintypes, kernel32, advapi32, ctypes.c_void_p.from_buffer(found).value)
    finally:
        kernel32.CloseHandle(token)


def _windows_key(path):
    """The key's 32 bytes, read through one descriptor whose file is the one its name held when looked at without
    following a reparse point (one swapped in between is refused), its size, owner and entries asked of that
    descriptor. FileNotFoundError when it is not there; else NoKey, with its sentence."""
    import msvcrt
    try:
        named = os.lstat(path)   # unbounded: the key's own file, not a photo
        if named.st_file_attributes & (_REPARSE_POINT | _DIRECTORY):
            raise NoKey(WINDOWS_NOT_A_FILE % path)
        handle = os.open(path, os.O_RDONLY | os.O_BINARY | os.O_NOINHERIT)
    except (FileNotFoundError, NoKey):
        raise
    except OSError as e:
        raise NoKey(WINDOWS_UNREADABLE % (path, e.strerror or type(e).__name__)) from None
    try:
        found = os.fstat(handle)
        if (found.st_dev, found.st_ino) != (named.st_dev, named.st_ino):
            raise NoKey(WINDOWS_NOT_A_FILE % path)
        if found.st_size != KEY_BYTES:
            raise _Short(path, found.st_mtime)
        _judge(path, msvcrt.get_osfhandle(handle))
        key = os.read(handle, KEY_BYTES + 1)
    except OSError as e:
        raise NoKey(WINDOWS_UNREADABLE % (path, e.strerror or type(e).__name__)) from None
    finally:
        os.close(handle)
    if len(key) != KEY_BYTES:
        raise _Short(path, found.st_mtime)
    return key


def _judge(path, handle):
    """NoKey when the key's owner or an entry is another account's than WINDOWS_TRUSTED and this process's, or when a
    server's key (UNDER_HOST "1": the installer's) owned by another grants this process's account a right to change
    it. TagPup's own key may be Administrators', as an elevated TagPup makes it (`_make` sets no owner)."""
    ctypes, wintypes, kernel32, advapi32 = _windows()
    owner, dacl, descriptor = ctypes.c_void_p(), ctypes.c_void_p(), ctypes.c_void_p()
    failed = advapi32.GetSecurityInfo(handle, 1, _OWNER | _DACL, ctypes.byref(owner), None, ctypes.byref(dacl), None,
                                      ctypes.byref(descriptor))   # SE_FILE_OBJECT
    if failed:
        raise NoKey(WINDOWS_UNREADABLE % (path, ctypes.WinError(failed).strerror))
    installers = os.environ.get(UNDER_HOST) == "1"
    try:
        me = _me(ctypes, wintypes, kernel32, advapi32)
        trusted = set(WINDOWS_TRUSTED) | {me}
        owned_by = _sid_text(ctypes, wintypes, kernel32, advapi32, owner.value)
        if owned_by not in trusted:
            raise NoKey(WINDOWS_OTHERS % (path, owned_by))
        if not dacl.value:   # no list at all: every account may do anything with it
            raise NoKey(WINDOWS_OTHERS % (path, "everyone"))
        count = ctypes.c_uint16.from_address(dacl.value + 4).value   # the ACL's AceCount
        for index in range(count):
            ace = ctypes.c_void_p()
            if not advapi32.GetAce(dacl, index, ctypes.byref(ace)):
                raise ctypes.WinError(ctypes.get_last_error())
            kind = ctypes.c_uint8.from_address(ace.value).value
            if kind == _DENIED:
                continue
            if kind != _ALLOWED:   # a kind of entry a file's list does not hold (an object's, a callback's)
                raise NoKey(WINDOWS_OTHERS % (path, "an entry of kind %d" % kind))
            mask = ctypes.c_uint32.from_address(ace.value + 4).value
            sid = _sid_text(ctypes, wintypes, kernel32, advapi32, ace.value + 8)
            if sid not in trusted:
                raise NoKey(WINDOWS_OTHERS % (path, sid))
            if installers and sid == me and owned_by != me and mask & _CHANGES:
                raise NoKey(WINDOWS_WRITABLE % path)
    finally:
        kernel32.LocalFree(descriptor)


def _make(path):
    """The desktop's key made at `path`, a name no file may hold (O_EXCL): given to SYSTEM, Administrators and this
    account alone (a protected list, nothing inherited), then its 32 random bytes written. True when this process made
    it; False when another had (the caller reads that one). NoKey when TagPup may not write the folder (a server's:
    the installer makes its key)."""
    ctypes, wintypes, kernel32, advapi32 = _windows()
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        return _create(path, "D:P(A;;FA;;;SY)(A;;FA;;;BA)(A;;FA;;;%s)" % _me(ctypes, wintypes, kernel32, advapi32))
    except OSError as e:
        raise NoKey(WINDOWS_NO_KEY % (path, e.strerror or type(e).__name__)) from None


def put_installers_key(path):
    """`install_app.py --service`: a server's key at `path`, in the folder Install-TagPup.ps1 made with rights of its
    own (SYSTEM and Administrators full control, the service's account read, no one else), which the key inherits.
    "kept" when a key of 32 bytes is there: never made again, which would leave every value sealed by it unopened;
    "made" when none is, or one a make stopped part way left short (nothing opens by it, so nothing is lost) is
    removed first. NoKey, with its sentence, when the folder is not there (an Install-TagPup.ps1 older than this
    release ran it) or the key's name holds a link, a junction or a folder. Two installs at once take turns on the tools
    folder (Install-TagPup.ps1's lock); one that finds a key made meanwhile keeps it."""
    try:
        named = os.lstat(path)   # unbounded: the key's own file, not a photo
    except FileNotFoundError:
        named = None
    except OSError as e:
        raise NoKey(WINDOWS_UNREADABLE % (path, e.strerror or type(e).__name__)) from None
    if named is not None:
        if named.st_file_attributes & (_REPARSE_POINT | _DIRECTORY):
            raise NoKey(WINDOWS_NOT_A_FILE % path)
        if named.st_size == KEY_BYTES:
            return "kept"
    try:
        if named is not None:
            os.remove(path)
        return "made" if _create(path, None) else "kept"
    except FileNotFoundError:
        raise NoKey(WINDOWS_NO_KEY % (path, "its folder, which Install-TagPup.ps1 makes, is not there")) from None
    except OSError as e:
        raise NoKey(WINDOWS_NO_KEY % (path, e.strerror or type(e).__name__)) from None


def _create(path, sddl):
    """A key's 32 random bytes written at `path`, a name no file may hold (O_EXCL), given the rights `sddl` first (None:
    its folder's, inherited). False when a file was there (another process's make). One that fails part way is
    removed; one stopped part way (the process killed) is left short of 32 bytes, refused, never used. OSError."""
    try:
        handle = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_BINARY | os.O_NOINHERIT)
    except FileExistsError:
        return False
    made = False
    try:
        if sddl:
            ctypes, wintypes, kernel32, advapi32 = _windows()
            descriptor = ctypes.c_void_p()
            if not advapi32.ConvertStringSecurityDescriptorToSecurityDescriptorW(sddl, 1, ctypes.byref(descriptor),
                                                                                  None):
                raise ctypes.WinError(ctypes.get_last_error())
            try:
                if not advapi32.SetFileSecurityW(path, _DACL | _PROTECTED_DACL, descriptor):
                    raise ctypes.WinError(ctypes.get_last_error())
            finally:
                kernel32.LocalFree(descriptor)
        os.write(handle, os.urandom(KEY_BYTES))
        os.fsync(handle)
        made = True
    finally:
        os.close(handle)
        if not made:
            try:
                os.remove(path)
            except OSError:
                pass   # left as it is: not 32 bytes, refused, with the sentence to remove it
    return True
