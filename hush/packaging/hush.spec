# PyInstaller spec for hush.exe (one-folder build). Run via packaging/build.ps1.
import os
import re

from PyInstaller.utils.win32.versioninfo import (FixedFileInfo, StringFileInfo, StringStruct, StringTable,
                                                 VarFileInfo, VarStruct, VSVersionInfo)

ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))

# name and version shown by Task Manager and the file's Properties
with open(os.path.join(ROOT, "core", "version.py"), encoding="utf-8") as f:
    VER = re.search(r'VERSION = "([^"]+)"', f.read()).group(1)
nums = tuple(([int(x) for x in VER.split(".")] + [0, 0, 0, 0])[:4])
version_info = VSVersionInfo(
    ffi=FixedFileInfo(filevers=nums, prodvers=nums),
    kids=[StringFileInfo([StringTable("040904B0", [
        StringStruct("CompanyName", "hush."), StringStruct("FileDescription", "hush."),
        StringStruct("FileVersion", VER), StringStruct("InternalName", "hush"),
        StringStruct("OriginalFilename", "hush.exe"), StringStruct("ProductName", "hush."),
        StringStruct("ProductVersion", VER)])]),
        VarFileInfo([VarStruct("Translation", [0x409, 1200])])])

datas = [
    (os.path.join(ROOT, "ui"), "ui"),
    (os.path.join(ROOT, "assets"), "assets"),
    (os.path.join(ROOT, "extension"), "extension"),
]
apk = os.path.join(ROOT, "phone", "hush.apk")
if os.path.exists(apk):
    datas.append((apk, "phone"))

a = Analysis(
    [os.path.join(ROOT, "app.py")],
    pathex=[ROOT],
    datas=datas,
    hiddenimports=["pystray._win32", "webview.platforms.winforms", "webview.platforms.edgechromium", "clr"],
    excludes=["tkinter", "matplotlib", "numpy", "pandas", "PyQt5", "PySide6"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name="hush",
    icon=os.path.join(ROOT, "assets", "icon.ico"),
    console=False,
    version=version_info,
)
coll = COLLECT(exe, a.binaries, a.datas, name="hush")
