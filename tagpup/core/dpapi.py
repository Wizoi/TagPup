"""Windows DPAPI, the current user's: bytes sealed so that only this Windows account, on this PC, opens them again
(CryptProtectData and CryptUnprotectData, crypt32, through ctypes; no dependency).

What a connected account's token is kept as at rest (tagpup.services.connected_accounts): a copy of the gather file
taken to another PC or user opens nothing, and the connection there says "sign in again". `ENTROPY` ties a sealed
token to this use, so a blob of another program sealed for the same user is not opened as one. Nothing is shown to the
person (CRYPTPROTECT_UI_FORBIDDEN): the server has no window.
"""
import ctypes
import sys
from ctypes import wintypes

#: What every seal and open adds to the key: a sealed token opens only as one of TagPup's.
ENTROPY = b"TagPup connected account"
_UI_FORBIDDEN = 0x01


class Unsealable(OSError):
    """Bytes that cannot be sealed or opened here: not sealed by this Windows user on this PC, or not Windows."""


class _Blob(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]


def _functions():
    if sys.platform != "win32":
        raise Unsealable("DPAPI is Windows' alone")
    crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    arguments = [ctypes.POINTER(_Blob), ctypes.c_void_p, ctypes.POINTER(_Blob), ctypes.c_void_p, ctypes.c_void_p,
                 wintypes.DWORD, ctypes.POINTER(_Blob)]
    for function in (crypt32.CryptProtectData, crypt32.CryptUnprotectData):
        function.argtypes, function.restype = arguments, wintypes.BOOL
    kernel32.LocalFree.argtypes, kernel32.LocalFree.restype = [ctypes.c_void_p], ctypes.c_void_p
    return crypt32, kernel32


def _blob(data):
    buffer = ctypes.create_string_buffer(bytes(data), len(data))
    return _Blob(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_char))), buffer


def _call(protect, data):
    crypt32, kernel32 = _functions()
    given, _given_buffer = _blob(data)
    extra, _extra_buffer = _blob(ENTROPY)
    answer = _Blob()
    function = crypt32.CryptProtectData if protect else crypt32.CryptUnprotectData
    if not function(ctypes.byref(given), None, ctypes.byref(extra), None, None, _UI_FORBIDDEN, ctypes.byref(answer)):
        raise Unsealable("DPAPI refused (Windows error %d)" % ctypes.get_last_error())
    try:
        return ctypes.string_at(answer.pbData, answer.cbData)
    finally:
        kernel32.LocalFree(ctypes.cast(answer.pbData, ctypes.c_void_p))


def seal(data):
    """`data` (bytes) sealed for this Windows user on this PC. Unsealable when Windows refuses."""
    return _call(True, data)


def unseal(sealed):
    """What seal() sealed. Unsealable for bytes sealed by another user or PC, or not sealed at all."""
    return _call(False, sealed)
