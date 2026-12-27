"""Small local application icons. No shell extensions, processes or desktop capture."""
from __future__ import annotations

from contextlib import ExitStack
import ctypes as ct
from ctypes import wintypes as wt
from functools import lru_cache
import os
import re

from PIL import Image


def _api(dll, name, result, *args):
    fn = getattr(dll, name)
    fn.restype, fn.argtypes = result, args
    return fn


_H, _I, _D = wt.HANDLE, ct.c_int, wt.DWORD
_INVALID = _H(-1).value
_UNAVAILABLE = 0x400 | 0x1000 | 0x40000 | 0x400000  # reparse, offline or recall
_RESERVED = re.compile(r'(?i)^(?:con|prn|aux|nul|com[0-9¹²³]|lpt[0-9¹²³])(?:\.|$)')

if os.name == 'nt':
    _k, _u, _g = ct.WinDLL('kernel32'), ct.WinDLL('user32'), ct.WinDLL('gdi32')
    _drive_name = _api(_k, 'QueryDosDeviceW', _D, wt.LPCWSTR, wt.LPWSTR, _D)
    _type = _api(_k, 'GetDriveTypeW', _D, wt.LPCWSTR)
    _attributes = _api(_k, 'GetFileAttributesW', _D, wt.LPCWSTR)
    _open = _api(_k, 'CreateFileW', _H, wt.LPCWSTR, _D, _D, _H, _D, _D, _H)
    _close = _api(_k, 'CloseHandle', wt.BOOL, _H)
    _info = _api(_k, 'GetFileInformationByHandleEx', wt.BOOL, _H, _I, _H, _D)
    _get_icon = _api(_u, 'PrivateExtractIconsW', _D, wt.LPCWSTR, _I, _I, _I,
                     ct.POINTER(_H), ct.POINTER(_D), _D, _D) if hasattr(_u, 'PrivateExtractIconsW') else None
    _free_icon = _api(_u, 'DestroyIcon', wt.BOOL, _H)
    _draw = _api(_u, 'DrawIconEx', wt.BOOL, _H, _I, _I, _H, _I, _I, _D, _H, _D)
    _dc = _api(_g, 'CreateCompatibleDC', _H, _H)
    _delete_dc = _api(_g, 'DeleteDC', wt.BOOL, _H)
    _dib = _api(_g, 'CreateDIBSection', _H, _H, _H, _D, ct.POINTER(_H), _H, _D)
    _select = _api(_g, 'SelectObject', _H, _H, _H)
    _delete = _api(_g, 'DeleteObject', wt.BOOL, _H)
    _flush = _api(_g, 'GdiFlush', wt.BOOL)


def _extract(path, size):
    with ExitStack() as release:
        icon, icon_id = _H(), _D()
        count = _get_icon(path, 0, size, size, ct.byref(icon), ct.byref(icon_id), 1, 0)
        if not icon.value:
            return None
        release.callback(_free_icon, icon)
        if count != 1:
            return None
        dc = _dc(None)
        if not dc:
            return None
        release.callback(_delete_dc, dc)
        # BITMAPINFOHEADER, top-down 32-bit BI_RGB, one plane.
        header = (_I * 10)(40, size, -size, (32 << 16) | 1)
        bits = _H()
        bmp = _dib(dc, header, 0, ct.byref(bits), None, 0)
        if not bmp:
            return None
        release.callback(_delete, bmp)
        old = _select(dc, bmp)
        if not bits.value or not old or old == _INVALID:
            return None
        release.callback(_select, dc, old)

        # Black and white passes preserve both legacy mask and modern alpha icons.
        pixels = []
        length = size * size * 4
        for background in (0, 255):
            ct.memset(bits, background, length)
            if not _draw(dc, 0, 0, icon, size, size, 0, None, 3) or not _flush():
                return None
            pixels.append(ct.string_at(bits, length))
        black, white = pixels
        result = bytearray(black)
        for i in range(0, length, 4):
            result[i+3] = min(255, 255 + black[i] - white[i])
        image = Image.frombytes('RGBa', (size, size), bytes(result), 'raw', 'BGRa').convert('RGBA')
        return image if image.getbbox() else None


@lru_cache(maxsize=96)
def _cached(path, size):
    device = ct.create_unicode_buffer(1024)
    if not _drive_name(path[:2], device, len(device)):
        return None
    if not re.fullmatch(r'\\Device\\HarddiskVolume\d+', device.value, re.I) or _type(path[:3]) != 3:
        return None
    with ExitStack() as release:
        prefix = path[:2]
        for part in path[3:].split('\\'):
            prefix += '\\' + part
            if _attributes(prefix) & _UNAVAILABLE:
                return None
            # Do not follow reparses. Keep ancestors pinned until resource extraction ends.
            handle = _open(prefix, 0x80, 3, None, 3, 0x02200000, None)
            if not handle or handle == _INVALID:
                return None
            release.callback(_close, handle)
            attrs = (_D * 2)()
            if not _info(handle, 9, attrs, ct.sizeof(attrs)) or attrs[0] & _UNAVAILABLE:
                return None
        if attrs[0] & 0x10:
            return None
        return _extract(path, size)


def load_app_icon(path: str, size: int) -> Image.Image | None:
    """Return an independent RGBA image, or None for nonlocal/missing icons."""
    if os.name != 'nt' or not _get_icon or type(size) is not int or not 16 <= size <= 96:
        return None
    if not isinstance(path, str) or len(path) > 259:
        return None
    path = path.replace('/', '\\')
    if not re.match(r'^[a-zA-Z]:\\', path) or not path.casefold().endswith('.exe'):
        return None
    if re.search(r'[<>:"|?*%\x00-\x1f]', path[3:]):
        return None
    if any(not part or part.endswith((' ', '.')) or _RESERVED.match(part)
           for part in path[3:].split('\\')):
        return None
    try:
        result = _cached(path, size)
        return result.copy() if result else None
    except (OSError, ValueError, OverflowError):
        return None
