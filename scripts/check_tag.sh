#!/usr/bin/env bash
# A release tag must match the package version: v1.2.3 for version 1.2.3.
version=$(uv run --no-sync python -c "import tomllib; print(tomllib.load(open('pyproject.toml', 'rb'))['project']['version'])")
test "v$version" = "$GITHUB_REF_NAME" || { echo "Tag $GITHUB_REF_NAME != package version v$version"; exit 1; }
