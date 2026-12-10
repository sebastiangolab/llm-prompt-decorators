# PyInstaller spec for PromptDecorators.app — build with: scripts/build_app.sh
import re
from pathlib import Path

ROOT = Path(SPECPATH).parent
SRC = ROOT / "src"
VERSION = re.search(r'__version__ = "([^"]+)"',
                    (SRC / "prompt_decorators" / "__init__.py").read_text()).group(1)

a = Analysis(
    [str(ROOT / "packaging" / "launcher.py")],
    pathex=[str(SRC)],
    # config.py finds the defaults next to itself: keep the package layout.
    datas=[(str(SRC / "prompt_decorators" / "assets"), "prompt_decorators/assets")],
    hiddenimports=["quickmachotkey._MinimalHIToolbox"],
    excludes=["tkinter", "pytest"],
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
