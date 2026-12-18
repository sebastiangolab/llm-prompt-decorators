# PyInstaller spec for PromptDecorators.app — build with: scripts/build_app.sh
import tomllib
from pathlib import Path

ROOT = Path(SPECPATH).parent
SRC = ROOT / "src"
VERSION = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]  # single source

a = Analysis(
    [str(ROOT / "packaging" / "launcher.py")],
    pathex=[str(SRC)],
    # config.py finds the defaults next to itself: keep the package layout.
    datas=[(str(SRC / "prompt_decorators" / "assets"), "prompt_decorators/assets")],
    hiddenimports=["quickmachotkey._MinimalHIToolbox"],
    # main() imports the Windows app inside an `if`; PyInstaller would still bundle Qt.
    excludes=["tkinter", "pytest", "PySide6", "shiboken6",
              "prompt_decorators.qt", "prompt_decorators.windows"],
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="PromptDecorators",
    console=False,          # --windowed
    argv_emulation=False,
)
coll = COLLECT(exe, a.binaries, a.datas, name="PromptDecorators")
app = BUNDLE(
    coll,
    name="PromptDecorators.app",
    icon=str(ROOT / "packaging" / "AppIcon.icns"),   # drawn by scripts/make_icon.py
    bundle_identifier="io.github.promptdecorators",
    version=VERSION,
    info_plist={
        "LSUIElement": True,                 # menu bar only, no Dock icon
        "CFBundleDisplayName": "Prompt Decorators",
        "CFBundleShortVersionString": VERSION,
        "CFBundleVersion": VERSION,
        "LSMinimumSystemVersion": "12.0",
        "NSHighResolutionCapable": True,
    },
)
