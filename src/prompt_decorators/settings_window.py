"""Settings window: record the two global shortcuts and restore the default decorators."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import objc
from AppKit import (
    NSAlert,
    NSAlertFirstButtonReturn,
    NSApp,
    NSBackingStoreBuffered,
    NSBox,
    NSButton,
    NSColor,
    NSEvent,
    NSEventMaskKeyDown,
    NSFont,
    NSMakeRect,
    NSObject,
    NSTextField,
    NSWindow,
    NSWindowStyleMaskClosable,
    NSWindowStyleMaskTitled,
)

from prompt_decorators.config import restore_defaults
from prompt_decorators.settings import (
    DEFAULT_SETTINGS,
    Settings,
    Shortcut,
    load_settings,
    save_settings,
    shortcut_from_event,
    validate,
)

_ESCAPE = 53
ACTIONS = (("expand", "Expand tags:"), ("cheatsheet", "Show cheatsheet:"))


class SettingsModel:
    """GUI-free state: the saved shortcuts and the decorators reset."""

    def __init__(self, settings_path: Path, decorators_path: Path, *,
                 apply: Callable[[Settings], None], on_restored: Callable[[], None]) -> None:
        self._settings_path = settings_path
        self._decorators_path = decorators_path
        self._apply = apply
        self._on_restored = on_restored
        self.settings, self.error = load_settings(settings_path)

    def set_shortcut(self, action: str, shortcut: Shortcut) -> str | None:
        """Save and apply a new shortcut for "expand" or "cheatsheet"; return an error or None."""
        return self._use(replace(self.settings, **{action: shortcut}))

    def reset_shortcuts(self) -> str | None:
        return self._use(DEFAULT_SETTINGS)

    def restore_decorators(self) -> str:
        backup = restore_defaults(self._decorators_path)
        self._on_restored()
        return f"Default decorators restored. Your previous file was saved as {backup.name}."

    def _use(self, settings: Settings) -> str | None:
        problem = validate(settings)
        if problem:
            return problem
        try:
            save_settings(settings, self._settings_path)
        except OSError as exc:
            return f"Cannot save settings: {exc}"
        self.settings, self.error = settings, None
        self._apply(settings)
        return None


def _confirm_restore() -> bool:
    alert = NSAlert.alloc().init()
    alert.setMessageText_("Restore the default decorators?")
    alert.setInformativeText_(
        "All your decorators will be replaced with the built-in set, including any you "
        "added or edited. A backup of the current file is saved next to it first.")
    button = alert.addButtonWithTitle_("Restore Defaults")
    button.setHasDestructiveAction_(True)
    alert.addButtonWithTitle_("Cancel")
    return alert.runModal() == NSAlertFirstButtonReturn


class _SettingsBridge(NSObject):
    def initWithOwner_(self, owner):
        self = objc.super(_SettingsBridge, self).init()
        if self is None:
            return None
        self.owner = owner
        return self

    def recordClicked_(self, sender):
        self.owner.start_recording(ACTIONS[sender.tag()][0])

    def resetShortcutsClicked_(self, sender):
        self.owner.reset_shortcuts()

    def restoreClicked_(self, sender):
        self.owner.restore_decorators()

    def windowWillClose_(self, notification):
        self.owner.cancel_recording()


class SettingsWindow:
    """One reusable native window for `SettingsModel`.

    While a shortcut is being recorded the global hotkeys are paused (`pause`/`resume`),
    so pressing the current combination records it instead of triggering it.
    """

    def __init__(self, model: SettingsModel, *, pause: Callable[[], None] = lambda: None,
                 resume: Callable[[], None] = lambda: None,
                 confirm_restore: Callable[[], bool] = _confirm_restore) -> None:
        self.model = model
        self.window = None
        self.recording: str | None = None
        self._pause, self._resume = pause, resume
        self._confirm_restore = confirm_restore
        self._monitor = None
        self._bridge = _SettingsBridge.alloc().initWithOwner_(self)

    # --- public -------------------------------------------------------------

    def show(self) -> None:
        if self.window is None:
            self._build()
            self.window.center()
        self._refresh()
        self._set_status(self.model.error or "", is_error=self.model.error is not None)
        self.window.makeKeyAndOrderFront_(None)
        if NSApp() is not None:
            NSApp().activateIgnoringOtherApps_(True)

    def start_recording(self, action: str) -> None:
        self.cancel_recording()
        self.recording = action
        self._pause()
        self.buttons[action].setTitle_("Type a shortcut…")
        self._set_status("Press the new shortcut, or Esc to cancel.")
        self._monitor = NSEvent.addLocalMonitorForEventsMatchingMask_handler_(
            NSEventMaskKeyDown, self._key_down)

    def finish_recording(self, shortcut: Shortcut | None) -> None:
        """End recording with a new shortcut, or None to cancel."""
        action = self.recording
        if action is None:
            return
        self._stop_monitor()
        self.recording = None
        error = self.model.set_shortcut(action, shortcut) if shortcut is not None else None
        self._resume()
        self._refresh()
        if error:
            self._set_status(error, is_error=True)
        elif shortcut is None:
            self._set_status("")
        else:
            self._set_status(f"Saved: {shortcut.display()}")

    def cancel_recording(self) -> None:
        self.finish_recording(None)

    def reset_shortcuts(self) -> None:
        self.cancel_recording()
        error = self.model.reset_shortcuts()
        self._refresh()
        self._set_status(error or "Shortcuts reset to the defaults.", is_error=error is not None)

    def restore_decorators(self) -> None:
        self.cancel_recording()
        if not self._confirm_restore():
            return
        try:
            self._set_status(self.model.restore_decorators())
        except OSError as exc:
            self._set_status(f"Cannot restore the defaults: {exc}", is_error=True)

    # --- building -----------------------------------------------------------

    def _build(self) -> None:
        win = NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(
            NSMakeRect(0, 0, 460, 300), NSWindowStyleMaskTitled | NSWindowStyleMaskClosable,
            NSBackingStoreBuffered, False)
        win.setTitle_("Prompt Decorators Settings")
        win.setReleasedWhenClosed_(False)
        win.setDelegate_(self._bridge)
        content = win.contentView()

        content.addSubview_(self._label("Keyboard Shortcuts", NSMakeRect(20, 262, 420, 20), bold=True))
        self.buttons = {}
        for tag, (action, caption) in enumerate(ACTIONS):
            y = 222 - tag * 36
            content.addSubview_(self._label(caption, NSMakeRect(20, y + 4, 140, 20)))
            button = self._button("", NSMakeRect(170, y, 170, 28), "recordClicked:")
            button.setTag_(tag)
            content.addSubview_(button)
            self.buttons[action] = button
        content.addSubview_(self._button("Reset Shortcuts", NSMakeRect(170, 114, 170, 28),
                                         "resetShortcutsClicked:"))

        line = NSBox.alloc().initWithFrame_(NSMakeRect(20, 100, 420, 1))
        line.setBoxType_(2)   # NSBoxSeparator
        content.addSubview_(line)

        content.addSubview_(self._label("Decorators", NSMakeRect(20, 70, 420, 20), bold=True))
        self.restore_button = self._button("Restore Default Decorators…", NSMakeRect(16, 36, 240, 28),
                                           "restoreClicked:")
        content.addSubview_(self.restore_button)

        self.status_label = self._label("", NSMakeRect(20, 8, 420, 20))
        self.status_label.setFont_(NSFont.systemFontOfSize_(11))
        content.addSubview_(self.status_label)
        self.window = win

    def _button(self, title, frame, action):
        button = NSButton.alloc().initWithFrame_(frame)
        button.setTitle_(title)
        button.setBezelStyle_(1)
        button.setTarget_(self._bridge)
        button.setAction_(action)
        return button

    def _label(self, text, frame, *, bold=False):
        label = NSTextField.alloc().initWithFrame_(frame)
        label.setStringValue_(text)
        label.setBezeled_(False)
        label.setDrawsBackground_(False)
        label.setEditable_(False)
        label.setSelectable_(False)
        if bold:
            label.setFont_(NSFont.boldSystemFontOfSize_(13))
        return label

    # --- recording ----------------------------------------------------------

    def _key_down(self, event):
        if event.keyCode() == _ESCAPE and not event.modifierFlags() & 0x1E0000:  # no ⇧⌃⌥⌘
            self.cancel_recording()
        else:
            self.finish_recording(shortcut_from_event(
                int(event.keyCode()), int(event.modifierFlags()),
                str(event.charactersIgnoringModifiers() or "")))
        return None   # swallow the key press

    def _stop_monitor(self) -> None:
        if self._monitor is not None:
            NSEvent.removeMonitor_(self._monitor)
            self._monitor = None

    # --- state --------------------------------------------------------------

    def _refresh(self) -> None:
        for action, _ in ACTIONS:
            self.buttons[action].setTitle_(getattr(self.model.settings, action).display())

    def _set_status(self, text: str, *, is_error: bool = False) -> None:
        self.status_label.setStringValue_(text)
        self.status_label.setTextColor_(
            NSColor.systemRedColor() if is_error else NSColor.secondaryLabelColor())
