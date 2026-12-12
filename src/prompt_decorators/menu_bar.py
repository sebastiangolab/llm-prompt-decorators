"""Menu bar app: status item, menu, global hotkeys and the startup permission alert."""

from __future__ import annotations

import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path

import objc
from AppKit import (
    NSAlert,
    NSAlertFirstButtonReturn,
    NSApp,
    NSApplication,
    NSApplicationActivationPolicyAccessory,
    NSBeep,
    NSEventModifierFlagCommand,
    NSEventModifierFlagOption,
    NSMenu,
    NSMenuItem,
    NSObject,
    NSPasteboard,
    NSPasteboardTypeString,
    NSStatusBar,
    NSVariableStatusItemLength,
    NSWorkspace,
)
from PyObjCTools import AppHelper

from prompt_decorators import permissions
from prompt_decorators.cheatsheet_window import CheatsheetModel, CheatsheetWindow
from prompt_decorators.clipboard_hotkey import (
    Expander,
    MacClipboard,
    MacKeyboard,
    focused_field_is_empty,
    handle_hotkey,
    register_hotkey,
)
from prompt_decorators.icons import menu_bar_image
from prompt_decorators.config import USER_FILE_NAME, ensure_user_file, load_config
from prompt_decorators.settings import (
    CMD,
    CONTROL,
    OPTION,
    SETTINGS_FILE_NAME,
    SHIFT,
    Settings,
    load_settings,
)
from prompt_decorators.settings_window import SettingsModel, SettingsWindow

GRANT_TITLE = "Grant Accessibility Permission…"


class _PlainClipboard:
    """Copying a tag from the cheatsheet is a normal user copy (kept by clipboard managers)."""

    def set_text(self, text: str) -> None:
        pb = NSPasteboard.generalPasteboard()
        pb.clearContents()
        pb.setString_forType_(text, NSPasteboardTypeString)


class _MenuTarget(NSObject):
    """Objective-C target for menu actions and the menu delegate."""

    def initWithOwner_(self, owner):
        self = objc.super(_MenuTarget, self).init()
        if self is None:
            return None
        self.owner = owner
        return self

    def showCheatsheet_(self, sender):
        self.owner.show_cheatsheet()

    def showSettings_(self, sender):
        self.owner.show_settings()

    def openUserFile_(self, sender):
        self.owner.open_user_file()

    def grantPermission_(self, sender):
        permissions.open_accessibility_settings()

    def menuNeedsUpdate_(self, menu):
        self.owner.update_menu()


def install_edit_menu(app) -> None:
    """Give the app a (never shown) main menu with an Edit menu.

    Without one, Cmd+X/C/V/A/Z do nothing in our text fields: those shortcuts are
    key equivalents of Edit menu items, sent to the first responder (nil target).
    """
    edit = NSMenu.alloc().initWithTitle_("Edit")
    for title, action, key in (("Undo", "undo:", "z"), ("Redo", "redo:", "Z"),
                               ("Cut", "cut:", "x"), ("Copy", "copy:", "c"),
                               ("Paste", "paste:", "v"), ("Select All", "selectAll:", "a")):
        edit.addItem_(NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(title, action, key))
    holder = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_("Edit", None, "")
    holder.setSubmenu_(edit)
    main = NSMenu.alloc().init()
    main.addItem_(holder)
    app.setMainMenu_(main)


def _app_is_active() -> bool:
    return bool(NSApp() is not None and NSApp().isActive())


def _frontmost_bundle_id() -> str | None:
    front = NSWorkspace.sharedWorkspace().frontmostApplication()
    bundle_id = front.bundleIdentifier() if front is not None else None
    return None if bundle_id is None else str(bundle_id)


# In a terminal Cmd+A selects the whole window (scrollback included), not the input line,
# so expanding would paste the terminal's history back in.
TERMINAL_BUNDLE_IDS = frozenset({
    "com.apple.Terminal",
    "com.googlecode.iterm2",
    "com.mitchellh.ghostty",
    "dev.warp.Warp-Stable",
    "dev.warp.Warp",
    "net.kovidgoyal.kitty",
    "org.alacritty",
    "io.alacritty",
    "com.github.wez.wezterm",
    "co.zeit.hyper",
    "com.raphaelamorim.rio",
    "dev.commandline.waveterm",
})


# Hotkey presses made while an expansion blocks the main thread are delivered right after
# it ends; presses this soon after the last one finished are dropped instead of replayed.
HOTKEY_COOLDOWN = 0.3


class MenuBarApp:
    def __init__(self, user_dir: Path, *, is_trusted: Callable[[], bool] = permissions.is_trusted,
                 app_is_active: Callable[[], bool] = _app_is_active,
                 clock: Callable[[], float] = time.monotonic,
                 frontmost_bundle_id: Callable[[], str | None] = _frontmost_bundle_id,
                 register: Callable[..., object] = register_hotkey) -> None:
        self.user_dir = user_dir
        self._is_trusted = is_trusted
        self._app_is_active = app_is_active
        self._clock = clock
        self._frontmost_bundle_id = frontmost_bundle_id
        self._ignore_hotkey_until = float("-inf")
        self.status_item = None
        self._register = register
        self._cheatsheet: CheatsheetWindow | None = None
        self._settings_window: SettingsWindow | None = None
        self._hotkeys: list[object] = []   # keep registrations alive
        self._settings: Settings | None = None
        self._expander = None
        self._target = _MenuTarget.alloc().initWithOwner_(self)
        self.menu = self._build_menu()

    # --- menu ---------------------------------------------------------------

    def _build_menu(self):
        menu = NSMenu.alloc().init()
        menu.setAutoenablesItems_(False)
        menu.setDelegate_(self._target)

        self._show_item = self._item("Show Cheatsheet", "showCheatsheet:", "e")
        self._show_item.setKeyEquivalentModifierMask_(NSEventModifierFlagCommand | NSEventModifierFlagOption)
        menu.addItem_(self._show_item)
        menu.addItem_(self._item(f"Open {USER_FILE_NAME}", "openUserFile:"))
        menu.addItem_(self._item("Settings…", "showSettings:"))
        self._grant_separator = NSMenuItem.separatorItem()
        menu.addItem_(self._grant_separator)
        self._grant_item = self._item(GRANT_TITLE, "grantPermission:")
        menu.addItem_(self._grant_item)
        menu.addItem_(NSMenuItem.separatorItem())
        quit_item = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(
            "Quit Prompt Decorators", "terminate:", "q")
        menu.addItem_(quit_item)     # target nil: goes to NSApp
        self.update_menu()
        return menu

    def _item(self, title: str, action: str, key: str = ""):
        item = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(title, action, key)
        item.setTarget_(self._target)
        return item

    def update_menu(self) -> None:
        trusted = self._is_trusted()
        self._grant_item.setHidden_(trusted)
        self._grant_separator.setHidden_(trusted)

    def menu_titles(self) -> list[str]:
        self.update_menu()
        return [str(i.title()) for i in self.menu.itemArray()
                if not i.isSeparatorItem() and not i.isHidden()]

    def create_status_item(self) -> None:
        item = NSStatusBar.systemStatusBar().statusItemWithLength_(NSVariableStatusItemLength)
        item.button().setImage_(menu_bar_image())   # template: follows light/dark menu bar
        item.setMenu_(self.menu)
        self.status_item = item

    # --- actions ------------------------------------------------------------

    def user_file(self) -> Path:
        return ensure_user_file(self.user_dir)

    def show_cheatsheet(self) -> None:
        if self._cheatsheet is None:
            self._cheatsheet = CheatsheetWindow(CheatsheetModel(self.user_file(), _PlainClipboard()))
        self._cheatsheet.show()

    def show_settings(self) -> None:
        if self._settings_window is None:
            model = SettingsModel(self.user_dir / SETTINGS_FILE_NAME, self.user_file(),
                                  apply=self.apply_settings, on_restored=self._decorators_restored)
            self._settings_window = SettingsWindow(model, pause=self.pause_hotkeys,
                                                   resume=self.resume_hotkeys)
        self._settings_window.show()

    def _decorators_restored(self) -> None:
        if self._cheatsheet is not None and self._cheatsheet.window is not None \
                and self._cheatsheet.window.isVisible():
            self._cheatsheet.show()

    def open_user_file(self) -> None:
        subprocess.run(["open", "-t", str(self.user_file())], check=False)  # default text editor

    def start(self) -> None:
        self.create_status_item()
        self._expander = Expander(MacClipboard(), MacKeyboard(), lambda: load_config(self.user_file()),
                                  field_is_empty=focused_field_is_empty)
        settings, error = load_settings(self.user_dir / SETTINGS_FILE_NAME)
        if error:
            print(error, file=sys.stderr)
        self.apply_settings(settings)
        if not self._is_trusted():
            self._ask_for_permission()

    # --- hotkeys ------------------------------------------------------------

    def apply_settings(self, settings: Settings) -> None:
        """(Re-)register both global hotkeys and show the cheatsheet one in the menu."""
        self._settings = settings
        self.pause_hotkeys()
        self.resume_hotkeys()
        key = settings.cheatsheet.key
        self._show_item.setKeyEquivalent_(key.lower() if len(key) == 1 else "")
        self._show_item.setKeyEquivalentModifierMask_(_ns_modifier_flags(settings.cheatsheet.modifiers))

    def pause_hotkeys(self) -> None:
        for registration in self._hotkeys:
            registration.unregister()
        self._hotkeys.clear()

    def resume_hotkeys(self) -> None:
        if self._settings is None or self._hotkeys:
            return
        expand, cheatsheet = self._settings.expand, self._settings.cheatsheet
        self._hotkeys.append(self._register(
            lambda: self.on_expand_hotkey(self._expander, NSBeep),
            virtual_key=expand.key_code, modifiers=expand.modifiers))
        self._hotkeys.append(self._register(
            self.show_cheatsheet, virtual_key=cheatsheet.key_code, modifiers=cheatsheet.modifiers))

    def on_expand_hotkey(self, expander, beep: Callable[[], None]) -> None:
        if self._clock() < self._ignore_hotkey_until:
            return   # queued up while the previous expansion ran (rage-clicking)
        if self._app_is_active():
            # Our own window is in front: the expander would block the run loop that
            # has to process its synthetic copy, freezing the UI until the timeout.
            beep()
            return
        if self._frontmost_bundle_id() in TERMINAL_BUNDLE_IDS:
            beep()
            return
        try:
            handle_hotkey(expander, is_trusted=self._is_trusted,
                          request_trust=permissions.request_trust, beep=beep)
        finally:
            self._ignore_hotkey_until = self._clock() + HOTKEY_COOLDOWN

    def _expand_display(self) -> str:
        return self._settings.expand.display() if self._settings else "the expand shortcut"

    def _ask_for_permission(self) -> None:
        alert = NSAlert.alloc().init()
        alert.setMessageText_("Accessibility permission needed")
        alert.setInformativeText_(
            "Prompt Decorators needs Accessibility access to select, copy and paste text "
            f"in other apps when you press {self._expand_display()}.\n\nTurn it on in System Settings > "
            "Privacy & Security > Accessibility. When running from a terminal, allow the "
            "terminal app instead.")
        alert.addButtonWithTitle_("Open Settings")
        alert.addButtonWithTitle_("Later")
        NSApp().activateIgnoringOtherApps_(True)
        if alert.runModal() == NSAlertFirstButtonReturn:
            permissions.open_accessibility_settings()


def _ns_modifier_flags(carbon: int) -> int:
    flags = 0
    for mask, ns in ((CMD, 1 << 20), (SHIFT, 1 << 17), (OPTION, 1 << 19), (CONTROL, 1 << 18)):
        if carbon & mask:
            flags |= ns
    return flags


def show_already_running() -> None:
    """Tell the user a second copy will not start (the first one keeps running)."""
    app = NSApplication.sharedApplication()
    app.setActivationPolicy_(NSApplicationActivationPolicyAccessory)
    alert = NSAlert.alloc().init()
    alert.setMessageText_("Prompt Decorators is already running")
    alert.setInformativeText_(
        "Look for its speech bubble icon in the menu bar. To start this copy instead, "
        "quit the running one first (menu bar icon → Quit Prompt Decorators).")
    alert.addButtonWithTitle_("OK")
    app.activateIgnoringOtherApps_(True)
    alert.runModal()
    print("Prompt Decorators is already running; not starting a second copy.", file=sys.stderr)


def run_app(user_dir: Path) -> int:
    app = NSApplication.sharedApplication()
    app.setActivationPolicy_(NSApplicationActivationPolicyAccessory)  # no Dock icon
    install_edit_menu(app)
    menu_bar = MenuBarApp(user_dir)
    menu_bar.start()
    print("Prompt Decorators is running in the menu bar. "
          "Cmd+Shift+E expands, Cmd+Option+E shows the cheatsheet.", file=sys.stderr)
    AppHelper.runEventLoop()
    del menu_bar
    return 0
