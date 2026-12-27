# Build a Windows 10/11 x64 folder. The OS provides its own UCRT and API sets.
from pathlib import Path

root = Path(SPECPATH)
analysis = Analysis(
    [str(root / "standalone_guard.py")],
    datas=[(str(root / "assets"), "assets")],
    hiddenimports=["pystray._win32"],
)
binaries = [
    entry for entry in analysis.binaries
    if not (Path(entry[0]).name.lower().startswith("api-ms-win-")
            or Path(entry[0]).name.lower() == "ucrtbase.dll")
]
exe = EXE(
    PYZ(analysis.pure), analysis.scripts, [],
    exclude_binaries=True, name="WindowGuard", console=False,
    upx=False, icon=str(root / "assets" / "window_guard.ico"),
)
COLLECT(exe, binaries, analysis.datas, upx=False, name="WindowGuard")
