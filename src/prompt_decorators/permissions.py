"""macOS Accessibility permission: needed to post synthetic Cmd+A/C/V key events."""

from __future__ import annotations

import subprocess

from ApplicationServices import (
    AXIsProcessTrusted,
    AXIsProcessTrustedWithOptions,
    kAXTrustedCheckOptionPrompt,
)

ACCESSIBILITY_SETTINGS_URL = (
    "x-apple.systempreferences:com.apple.preference.security?Privacy_Accessibility"
)


def is_trusted() -> bool:
    return bool(AXIsProcessTrusted())


def request_trust() -> bool:
    """Ask macOS to show its permission prompt (shown once per app); return current status."""
    return bool(AXIsProcessTrustedWithOptions({kAXTrustedCheckOptionPrompt: True}))


def open_accessibility_settings() -> None:
    subprocess.run(["open", ACCESSIBILITY_SETTINGS_URL], check=False)
