# PyInstaller spec for the Windows app (dist\PromptDecorators\PromptDecorators.exe)
# Build with: pwsh scripts/build_app.ps1
import tomllib
from pathlib import Path

from PyInstaller.utils.win32.versioninfo import (
    FixedFileInfo,
    StringFileInfo,
    StringStruct,
    StringTable,
    VarFileInfo,
    VarStruct,
    VSVersionInfo,
)

ROOT = Path(SPECPATH).parent
SRC = ROOT / "src"
ASSETS = SRC / "prompt_decorators" / "assets"
VERSION = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]  # single source
NUMBERS = tuple(int(part) for part in VERSION.split(".")) + (0,)   # "0.3.0" -> (0, 3, 0, 0)

version_info = VSVersionInfo(
    ffi=FixedFileInfo(filevers=NUMBERS, prodvers=NUMBERS),
    kids=[
        StringFileInfo([StringTable("040904B0", [
            StringStruct("FileDescription", "Prompt Decorators"),
            StringStruct("FileVersion", VERSION),
            StringStruct("InternalName", "PromptDecorators"),
            StringStruct("OriginalFilename", "PromptDecorators.exe"),
            StringStruct("ProductName", "Prompt Decorators"),
            StringStruct("ProductVersion", VERSION),
        ])]),
        VarFileInfo([VarStruct("Translation", [0x0409, 1200])]),
    ],
)

a = Analysis(
    [str(ROOT / "packaging" / "launcher.py")],
    pathex=[str(SRC)],
    # config.py finds the defaults next to itself: keep the package layout.
    datas=[(str(ASSETS), "prompt_decorators/assets")],
    # main() imports the macOS app inside an `if`; keep it and PyObjC out.
    # No network use: drop Python's OpenSSL (hashlib falls back to its built-in hashes).
    excludes=["tkinter", "pytest", "objc", "AppKit", "Foundation", "Quartz",
              "ApplicationServices", "quickmachotkey", "prompt_decorators.macos",
              "ssl", "_ssl", "_hashlib"],
)


def _unused_qt(dest: str) -> bool:
    """Qt files a Widgets tray app never loads (risk R5: keep the download small)."""
    name = dest.replace("\\", "/").lower()
    if "/imageformats/" in name:
        return "qico" not in name          # app.ico is the only image the app reads
    return (name.endswith(("opengl32sw.dll", "libcrypto-3-x64.dll", "libssl-3-x64.dll"))
            or "/translations/" in name    # Qt's own UI strings; the app's text is English
            or "/tls/" in name)            # TLS backends: the app makes no network requests


a.binaries = [entry for entry in a.binaries if not _unused_qt(entry[0])]
a.datas = [entry for entry in a.datas if not _unused_qt(entry[0])]
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="PromptDecorators",
    console=False,          # windowed: no console window; errors go to app.log
    upx=False,              # UPX-packed exes are flagged by antivirus scanners more often
    icon=str(ASSETS / "app.ico"),
    version=version_info,
)
coll = COLLECT(exe, a.binaries, a.datas, upx=False, name="PromptDecorators")
