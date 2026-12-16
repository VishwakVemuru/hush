"""Builds hush.exe for running hush from source on Windows.

From source, hush used to run inside pythonw.exe, so Task Manager, docks and "close unused apps" tools saw
"Python" with Python's icon. This makes a private copy of pythonw.exe called hush.exe in
%LOCALAPPDATA%/hush/runtime, stamped with hush's icon, name and version. It still runs app.py from this folder
and uses the packages of the Python it was made from (through pyvenv.cfg). The real Python is never changed.

Run directly it prints the program to start:  python core/launcher.py  ->  ...\\hush\\runtime\\hush.exe
"""
import ctypes
import glob
import hashlib
import os
import re
import shutil
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ICO = os.path.join(os.path.dirname(HERE), "assets", "icon.ico")
RT_ICON, RT_GROUP_ICON, RT_VERSION = 3, 14, 16
REV = "1"  # bump when the way hush.exe is built changes


def runtime_dir():
    return os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "hush", "runtime")


def exe_path():
    return os.path.join(runtime_dir(), "hush.exe")


def existing():
    """hush.exe if it has already been built, else None."""
    p = exe_path()
    return p if sys.platform == "win32" and os.path.isfile(p) else None


def _version():
    try:
        with open(os.path.join(HERE, "version.py"), encoding="utf-8") as f:
            return re.search(r'VERSION = "([^"]+)"', f.read()).group(1)
    except (OSError, AttributeError):
        return "0.0.0"


# ---------- resources ----------
def _strip_signature(path):
    """Changing resources breaks Python's code signature; remove it so the file isn't 'signed but damaged'."""
    with open(path, "r+b") as f:
        data = bytearray(f.read())
        opt = struct.unpack_from("<I", data, 0x3C)[0] + 24
        dirs = opt + (112 if struct.unpack_from("<H", data, opt)[0] == 0x20B else 96)
        off, size = struct.unpack_from("<II", data, dirs + 4 * 8)
        if not off:
            return
        struct.pack_into("<II", data, dirs + 4 * 8, 0, 0)
        if off + size >= len(data):
            del data[off:]
        f.seek(0)
        f.write(data)
        f.truncate()


def _vblock(key, value=b"", text=False, children=()):
    """One node of a VS_VERSIONINFO tree."""
    def pad(b):
        return b + b"\0" * (-len(b) % 4)
    head = pad(b"\0" * 6 + key.encode("utf-16-le") + b"\0\0")
    body = head + value
    for c in children:
        body = pad(body) + c
    n = len(value) // 2 if text else len(value)
    return struct.pack("<HHH", len(body), n, 1 if text else 0) + body[6:]


def _version_info(ver):
    parts = ([int(x) for x in re.findall(r"\d+", ver)] + [0, 0, 0, 0])[:4]
    ms, ls = parts[0] << 16 | parts[1], parts[2] << 16 | parts[3]
    fixed = struct.pack("<13I", 0xFEEF04BD, 0x10000, ms, ls, ms, ls, 0x3F, 0, 0x40004, 1, 0, 0, 0)
    strings = {"CompanyName": "hush.", "FileDescription": "hush.", "FileVersion": ver, "InternalName": "hush",
               "OriginalFilename": "hush.exe", "ProductName": "hush.", "ProductVersion": ver}
    table = _vblock("040904B0", text=True, children=[
        _vblock(k, (v + "\0").encode("utf-16-le"), text=True) for k, v in strings.items()])
    return _vblock("VS_VERSION_INFO", fixed, children=[
        _vblock("StringFileInfo", text=True, children=[table]),
        _vblock("VarFileInfo", text=True, children=[_vblock("Translation", struct.pack("<HH", 0x409, 1200))])])


def _icons(ico):
    """(group resource, [(id, image bytes)]) from an .ico file."""
    with open(ico, "rb") as f:
        raw = f.read()
    n = struct.unpack_from("<H", raw, 4)[0]
    group, images = struct.pack("<HHH", 0, 1, n), []
    for i in range(n):
        w, h, colors, res, planes, bpp, size, off = struct.unpack_from("<BBBBHHII", raw, 6 + 16 * i)
        group += struct.pack("<BBBBHHIH", w, h, colors, res, planes, bpp, size, i + 1)
        images.append((i + 1, raw[off:off + size]))
    return group, images


def _stamp_resources(path, ver):
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    P, H, W = ctypes.c_void_p, ctypes.c_void_p, ctypes.c_ushort
    k.LoadLibraryExW.argtypes, k.LoadLibraryExW.restype = [ctypes.c_wchar_p, H, ctypes.c_ulong], H
    k.FreeLibrary.argtypes = [H]
    NAMECB = ctypes.WINFUNCTYPE(ctypes.c_int, H, P, P, P)
    LANGCB = ctypes.WINFUNCTYPE(ctypes.c_int, H, P, P, W, P)
    k.EnumResourceNamesW.argtypes = [H, P, NAMECB, P]
    k.EnumResourceLanguagesW.argtypes = [H, P, P, LANGCB, P]
    k.BeginUpdateResourceW.argtypes, k.BeginUpdateResourceW.restype = [ctypes.c_wchar_p, ctypes.c_int], H
    k.UpdateResourceW.argtypes = [H, P, P, W, ctypes.c_char_p, ctypes.c_ulong]
    k.EndUpdateResourceW.argtypes = [H, ctypes.c_int]

    # Python's own icons and version text, so they can be removed
    old = []
    mod = k.LoadLibraryExW(path, None, 0x22)  # as data file + image resource: nothing is executed
    if not mod:
        raise ctypes.WinError(ctypes.get_last_error())
    for rtype in (RT_ICON, RT_GROUP_ICON, RT_VERSION):
        names = []
        k.EnumResourceNamesW(mod, rtype, NAMECB(lambda m, t, n, p: names.append(n or 0) or 1), None)
        for name in names:
            if name >> 16:
                continue  # string-named resource; Python's are all numbered
            k.EnumResourceLanguagesW(mod, rtype, name,
                                     LANGCB(lambda m, t, n, lang, p, rt=rtype, nm=name: old.append((rt, nm, lang)) or 1), None)
    k.FreeLibrary(mod)

    group, images = _icons(ICO)
    up = k.BeginUpdateResourceW(path, 0)
    if not up:
        raise ctypes.WinError(ctypes.get_last_error())
    ok = all(k.UpdateResourceW(up, t, n, lang, None, 0) for t, n, lang in old)
    new = [(RT_ICON, i, img) for i, img in images] + [(RT_GROUP_ICON, 1, group), (RT_VERSION, 1, _version_info(ver))]
    ok = ok and all(k.UpdateResourceW(up, t, n, 0x409, d, len(d)) for t, n, d in new)
    err = ctypes.get_last_error()
    if not k.EndUpdateResourceW(up, 0 if ok else 1) or not ok:
        raise ctypes.WinError(err or ctypes.get_last_error())


# ---------- build ----------
def ensure():
    """Build hush.exe if it's missing or out of date. Returns its path, or None if it can't be made."""
    if sys.platform != "win32" or getattr(sys, "frozen", False):
        return None
    base = sys.base_prefix
    src = os.path.join(base, "pythonw.exe")
    target, folder = exe_path(), runtime_dir()
    stamp_file = os.path.join(folder, "build.txt")
    try:
        with open(ICO, "rb") as f:
            ico = hashlib.sha1(f.read()).hexdigest()[:12]
        stamp = "|".join([REV, _version(), sys.version.split()[0], base, ico])
        if os.path.isfile(target) and os.path.isfile(stamp_file):
            with open(stamp_file, encoding="utf-8") as f:
                if f.read() == stamp:
                    return target
        os.makedirs(folder, exist_ok=True)
        tmp = target + ".new"
        shutil.copyfile(src, tmp)
        _strip_signature(tmp)
        _stamp_resources(tmp, _version())
        os.replace(tmp, target)  # fails while hush.exe is running; the old one is then kept
        for pat in ("python3*.dll", "vcruntime140*.dll"):
            for dll in glob.glob(os.path.join(base, pat)):
                shutil.copyfile(dll, os.path.join(folder, os.path.basename(dll)))
        with open(os.path.join(folder, "pyvenv.cfg"), "w", encoding="utf-8") as f:
            f.write(f"home = {base}\ninclude-system-site-packages = true\nversion = {sys.version.split()[0]}\n")
        with open(stamp_file, "w", encoding="utf-8") as f:
            f.write(stamp)
        return target
    except Exception as e:
        print(f"hush.exe not built: {e}", file=sys.stderr)
        return existing()


if __name__ == "__main__":
    print(ensure() or os.path.join(sys.base_prefix, "pythonw.exe"))
