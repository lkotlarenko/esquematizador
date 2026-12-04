"""Keep the API keys unreadable to anyone but her Windows account (Windows' own "DPAPI").

On Windows the keys are encrypted with ``CryptProtectData`` before they are written to
``config.json``, and decrypted with ``CryptUnprotectData`` when they are read: only the same
Windows user on the same computer can read them back. Elsewhere (macOS, Linux) the configuration
file is already readable only by her user, and these functions say they are not available.
"""

from __future__ import annotations

import ctypes
import sys

ENTROPY = b'EsquematizadorReceitas/keys'  # ties the encrypted keys to this app


def available() -> bool:
    """True where the keys can be protected this way (Windows)."""
    return sys.platform == 'win32'


def protect(data: bytes) -> bytes | None:
    """``data`` encrypted for this Windows user, or None when that isn't possible here."""
    return _crypt(data, decrypt=False)


def unprotect(blob: bytes) -> bytes | None:
    """The original bytes, or None (not Windows, another user or computer, or damaged)."""
    return _crypt(blob, decrypt=True)


def _crypt(data: bytes, decrypt: bool) -> bytes | None:
    if sys.platform != 'win32':
        return None
    from ctypes import wintypes

    class Blob(ctypes.Structure):
        _fields_ = [('cbData', wintypes.DWORD), ('pbData', ctypes.POINTER(ctypes.c_char))]

    def blob(value: bytes) -> tuple[Blob, ctypes.Array[ctypes.c_char]]:
        buffer = ctypes.create_string_buffer(value, len(value))
        return Blob(len(value), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_char))), buffer

    source, _keep = blob(data)
    entropy, _keep_entropy = blob(ENTROPY)
    result = Blob()
    crypt32 = ctypes.windll.crypt32
    no_ui = 0x1  # CRYPTPROTECT_UI_FORBIDDEN
    if decrypt:
        ok = crypt32.CryptUnprotectData(
            ctypes.byref(source), None, ctypes.byref(entropy), None, None, no_ui, ctypes.byref(result)
        )
    else:
        ok = crypt32.CryptProtectData(
            ctypes.byref(source), None, ctypes.byref(entropy), None, None, no_ui, ctypes.byref(result)
        )
    if not ok:
        return None
    try:
        return ctypes.string_at(result.pbData, result.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(result.pbData)
