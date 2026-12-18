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
    excludes=["tkinter", "pytest", "objc", "AppKit", "Foundation", "Quartz",
              "ApplicationServices", "quickmachotkey", "prompt_decorators.macos"],
)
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
