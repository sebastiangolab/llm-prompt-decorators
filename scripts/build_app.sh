#!/bin/sh
# Build dist/PromptDecorators.app and zip it as dist/PromptDecorators-macOS-<arch>.zip
set -eu
cd "$(dirname "$0")/.."
uv sync --locked --group dev
uv run pyinstaller --noconfirm --clean --distpath dist --workpath build packaging/PromptDecorators.spec
ARCH=$(uname -m)
ZIP="dist/PromptDecorators-macOS-${ARCH}.zip"
rm -f "$ZIP"
# No extended attributes / AppleDouble files: plain `unzip` would otherwise break the signature.
ditto -c -k --norsrc --noextattr --noacl --keepParent dist/PromptDecorators.app "$ZIP"
echo "Built $ZIP"
