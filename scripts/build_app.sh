#!/bin/sh
# Build dist/PromptDecorators.app and zip it as dist/PromptDecorators-macOS-<arch>.zip
set -eu
cd "$(dirname "$0")/.."
uv sync --group dev
uv run pyinstaller --noconfirm --clean --distpath dist --workpath build packaging/PromptDecorators.spec
ARCH=$(uname -m)
ZIP="dist/PromptDecorators-macOS-${ARCH}.zip"
rm -f "$ZIP"
ditto -c -k --keepParent dist/PromptDecorators.app "$ZIP"   # ditto keeps symlinks and signatures
echo "Built $ZIP"
