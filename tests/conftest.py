"""Collect each platform's tests only where they can run."""

import importlib.util
import sys

collect_ignore_glob = []
if sys.platform != "darwin":
    collect_ignore_glob.append("macos/*")
if sys.platform != "win32":
    collect_ignore_glob.append("windows/*")
if importlib.util.find_spec("PySide6") is None:
    collect_ignore_glob.append("qt/*")
