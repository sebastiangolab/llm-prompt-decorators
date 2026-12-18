# Windows Support — Design

Date: 2026-12-18 · Branch: `feat/windows-support` · Status: draft for review

## 1. Intent

Prompt Decorators runs only on macOS today. This project makes the same tool work on
Windows 10 and 11: type `!tags` in any text field, press a global shortcut, and the
field's text is replaced with the expanded prompt. It also brings over the cheatsheet,
the settings window, the single-instance guard, a downloadable build from GitHub
Releases, and the same safety rules (the clipboard is restored, nothing happens in
terminals). The macOS app must keep working exactly as it does now.

Decisions taken with the user (2026-12-18):

- **Windows UI is built with Qt (PySide6). The Mac keeps its native AppKit UI.**
- **Manual testing happens on the user's Windows PC**, in a round like the Mac rounds.

## 2. Goals, non-goals, anti-goals

**Goals**

1. Feature parity on Windows 10 (1809+) and 11, x64:
   - expand shortcut;
   - cheatsheet: list, copy, add, edit and delete decorators;
   - settings: record both shortcuts, reset them, restore the default decorators;
   - "Open decorators.json";
   - single instance;
   - beep on failure;
   - terminal block-list;
   - clipboard restore.
2. One repository and one `main()`. Platform code is isolated behind small interfaces,
   and everything that can be plain Python is shared and tested on both systems.
3. CI tests both platforms and builds `PromptDecorators-Windows-x64.zip` next to the two
   Mac zips. A `v*` tag publishes all three in one GitHub Release.
4. The README documents install, update, permissions and limitations for both systems.

**Non-goals (this project)**

- Windows on ARM builds. The x64 build runs under Windows 11's x64 emulation.
- An installer (MSI or Inno Setup), Start-menu entry or start-at-login option. The Mac
  has none of these either. Possible follow-ups for both platforms.
- Code signing. Without a paid certificate, SmartScreen warns on first launch, and the
  README documents the steps, as it does for Gatekeeper.
- Detecting an empty field on Windows (the Mac uses Accessibility for this). On Windows,
  an empty field waits for the copy timeout (about 2 s) and then beeps. A follow-up could
  use UI Automation.
- Linux. The `--expand` command works anywhere. Starting the app on Linux prints a
  message and exits.
- Moving the Mac UI to Qt.

**Anti-goals: a failure even if the feature "works"**

- **Any change in Mac behavior or packaging.** The Mac `.app` must not grow by bundling
  Qt.
- **A default shortcut that blocks typing.** On Windows, Ctrl+Alt is the same as AltGr,
  so a Ctrl+Alt hotkey stops Polish users from typing ę/ż/ś and German users from
  typing €.
- **Losing or corrupting the user's clipboard**, or filling Windows clipboard history
  (Win+V) with every expansion.
- **Watching every keystroke.** That means low-level keyboard hooks (`WH_KEYBOARD_LL`)
  or keyloggers, which antivirus tools flag and which betray the Mac version's "no Input
  Monitoring" promise. Global shortcuts use `RegisterHotKey` only.
- **Requiring administrator rights** to install or run.

## 3. How the code is organised today

| Module | Portable? | What blocks Windows |
|---|---|---|
| `parser.py` | yes | — |
| `config.py` | almost | `USER_DATA_DIR` is `~/Library/Application Support` |
| `settings.py` | no | Carbon modifier masks, macOS key codes, ⌃⌥⇧⌘ display, `validate()` imports quickmachotkey |
| `clipboard_hotkey.py` | half | `Expander` and `handle_hotkey` are pure, but the module imports AppKit/Quartz at the top |
| `cheatsheet_window.py` | half | `CheatsheetModel` is pure, but the module imports AppKit at the top |
| `settings_window.py` | half | `SettingsModel` is pure, but the module imports AppKit at the top |
| `menu_bar.py` | half | `on_expand_hotkey` gating (cooldown, own window, terminals) is pure logic inside an AppKit class |
| `single_instance.py` | no | `fcntl` (POSIX only) |
| `permissions.py`, `icons.py` | no | Mac only. Windows needs no permission and gets its own icon |
| `main.py` | almost | `_check` imports AppKit and quickmachotkey |
| `packaging/`, `scripts/build_app.sh`, CI | no | `.app` bundle, `ditto`, macOS runners only |
| 164 tests | mostly not | most test files import an AppKit module, even when testing pure logic |

Found along the way: `settings.validate()` calls `VirtualKey(code)` expecting a
`ValueError` for unknown keys. `quickmachotkey.constants.VirtualKey` is a `typing.NewType`,
so the call never raises, and the "this key cannot be used in a shortcut" error is dead
code on the Mac.

## 4. Windows facts that shape the design

| Area | macOS today | Windows | Consequence |
|---|---|---|---|
| Global shortcut | Carbon via quickmachotkey | `RegisterHotKey`, `WM_HOTKEY` to the registering thread | Registered on the Qt main thread against our own hidden window. `MOD_NOREPEAT` stops auto-repeat. Fails with an error when another app already holds the combination, so the app can **tell the user**. |
| Permission | Accessibility required | none | No grant menu item and no startup alert. Exception: input cannot reach apps running **as administrator** (UIPI), so it fails silently and beeps after the timeout. Documented. |
| Synthetic keys | `CGEventPost`, flags set explicitly | `SendInput` | Physically held modifiers **combine** with injected keys: Ctrl+A could arrive as Ctrl+Shift+A. Wait until all modifiers are released, and give up with a beep if they are still held after 1 s. |
| Keyboard layouts | key codes are positions, so AZERTY and Dvorak fail | virtual keys are meanings | Ctrl+A/C/V work on every layout. Fill `wScan` too, for apps that read scan codes. |
| Alt/Win release | — | Releasing Alt "alone" opens the menu bar, and releasing Win opens Start | If the user's shortcut includes Alt or Win, send an unassigned mask key (vk `0xE8`) right away. That is the AutoHotkey technique. |
| AltGr | — | AltGr = Ctrl+Alt | Default shortcuts never use Ctrl+Alt. Settings warns when the user picks one. |
| Clipboard | `NSPasteboard`, `changeCount` | `OpenClipboard`, `GetClipboardSequenceNumber`, formats by ID | `OpenClipboard` can fail while another app holds it, so retry briefly. `SetClipboardData` needs an owner window (`EmptyClipboard` after `OpenClipboard(NULL)` makes `SetClipboardData` fail). GDI-handle formats (bitmap, metafile) cannot be copied as bytes. |
| Clipboard history | `org.nspasteboard.TransientType` | `ExcludeClipboardContentFromMonitorProcessing`, `CanIncludeInClipboardHistory`, `CanUploadToCloudClipboard` | Expanded text is marked excluded. The restore is marked "not in history", so Win+V does not gain a duplicate. |
| Line endings | `\n` | clipboard text uses `\r\n` | The Windows clipboard backend converts `\r\n` to `\n` on read and `\n` to `\r\n` on write, so the parser stays pure. |
| Foreground app | `NSWorkspace` bundle ID | `GetForegroundWindow`, then the process image name | Terminal block-list by `.exe` name. "Our own window is active" means the foreground window's PID is ours. |
| Focus stealing | `activateIgnoringOtherApps_` | `SetForegroundWindow` only with permission | A process that receives `WM_HOTKEY`, or a click on its tray icon, gets foreground permission (Raymond Chen, *The Old New Thing*, 2009). So showing the cheatsheet from the hotkey or the tray works. Verify by hand. |
| Data folder | `~/Library/Application Support/PromptDecorators` | `%APPDATA%\PromptDecorators` | `config.user_data_dir()` picks the folder per platform. |
| Atomic save | `os.replace` | `os.replace` fails with `PermissionError` while an antivirus or indexer briefly holds the file | Retry for a short time on Windows. |
| Single instance | `fcntl.flock` | `msvcrt.locking` on the same lock file | The same semantics, and the same tests. Open without truncating. |
| Windowed `.exe` | stdout exists | `sys.stdout` and `sys.stderr` are `None` (PyInstaller `console=False`) | At startup, send stdout to devnull and stderr to `app.log` in the data folder (overwritten at each start). The CI smoke test checks the exit code. |
| Git checkout | LF | Windows runners check out CRLF (`autocrlf`) | Add `.gitattributes` (`* text=auto eol=lf`). JSON is written with `newline="\n"`. |

## 5. Approaches considered (for the Windows UI)

1. **Qt (PySide6) on Windows only; the Mac keeps AppKit. Chosen.** Qt provides an
   editable table with Esc-to-cancel, a tray icon, message boxes and key capture.
   Windows 11 style and dark mode come built in, and tests can run headless
   (`QT_QPA_PLATFORM=offscreen`). Cost: a Windows zip of about 30–45 MB and two UI
   codebases over one shared core.
2. **Qt on both platforms.** One UI codebase, but the Mac UI would be rewritten, the
   manual testing done so far would have to be redone, and the Mac app would grow.
   Rejected for now. The layout below keeps the Qt UI free of Windows APIs, so this
   remains a cheap move later.
3. **Plain Win32 through ctypes.** No new dependency and the smallest download, but
   about 3× the UI code: list-view cell editing, layout and DPI all by hand, hard to
   test, and no dark mode. Rejected.

Also dropped early:
- **tkinter.** It has no tray icon (that needs pystray on a second thread), no in-place
  table editing, and the user already rejected it for the Mac.
- **wxPython.** Weaker headless testing, and no dark mode on Windows in the 4.2 line.

## 6. Design

### 6.1 Package layout

```
src/prompt_decorators/
  main.py               CLI; picks the platform app by sys.platform
  parser.py             unchanged
  config.py             + user_data_dir(), retrying replace, LF writes
  settings.py           Shortcut/Settings/load/save, driven by a Keymap
  keymaps.py            NEW pure: MAC and WINDOWS keymaps
  expander.py           NEW: Expander, handle_hotkey, Clipboard/Keyboard protocols (from clipboard_hotkey.py)
  hotkey_gate.py        NEW: ExpandGate (cooldown, own-window and terminal checks, from menu_bar.py), HotkeyUnavailable
  cheatsheet_model.py   NEW: Row, CheatsheetModel (moved out of cheatsheet_window.py)
  settings_model.py     NEW: SettingsModel (moved out of settings_window.py)
  single_instance.py    fcntl on POSIX, msvcrt on Windows
  assets/               decorators.default.json, app.ico (Windows icon, used at run time and for the exe)
  macos/                the existing AppKit code, moved with git mv, behavior unchanged
    menu_bar.py  cheatsheet_window.py  settings_window.py  clipboard.py  keyboard.py
    hotkeys.py  permissions.py  icons.py
  qt/                   NEW: Qt windows, free of Windows APIs (testable on the Mac too)
    cheatsheet_window.py  settings_window.py
  windows/              NEW: Windows integration
    win32.py            ctypes bindings with argtypes/restype
    message_window.py   hidden message-only window: hotkey target and clipboard owner
    hotkeys.py          RegisterHotKey registrations
    clipboard.py        WinClipboard
    keyboard.py         WinKeyboard (SendInput, modifier wait, Alt/Win mask)
    foreground.py       foreground process name, own-window check
    tray.py             TrayApp: QSystemTrayIcon, menu, wiring; run_app, check, show_already_running
```

`main.py` does `from prompt_decorators.macos import menu_bar as ui` on darwin and
`from prompt_decorators.windows import tray as ui` on win32. Each `ui` module exposes
`run_app(user_dir) -> int`, `show_already_running() -> None` and
`check(user_dir, path) -> str` (it builds the menu and windows without showing them,
which is today's `main._check` body on the Mac). Mac file names are kept as they were,
to keep the move easy to review.

### 6.2 Shared core changes

- **`expander.py`**:
  - `Keyboard.wait_for_modifiers_released(timeout) -> bool` now returns whether the
    modifiers were released. The Mac always returns True, because its flags override
    held keys.
  - A new `ExpandResult.KEYS_HELD` aborts the expansion before anything is copied, and
    `handle_hotkey` beeps for it.
  - Nothing else changes.
- **`hotkey_gate.py`**: `ExpandGate(own_app_is_active, frontmost_app, terminals,
  is_trusted, request_trust, clock, cooldown=0.3)`.
  - `on_hotkey(expander, beep)` runs exactly today's `MenuBarApp.on_expand_hotkey` logic.
  - On the Mac, `frontmost_app` is the bundle ID and `terminals` is
    `TERMINAL_BUNDLE_IDS`.
  - On Windows, `frontmost_app` is the lower-case `.exe` name and `terminals` is
    `TERMINAL_EXE_NAMES`, with `is_trusted=lambda: True`.
  - The same module defines `HotkeyUnavailable(Exception)`. Windows raises it, and the
    shared `SettingsModel` catches it, so neither imports platform code.
  - `resume_hotkeys` in each app registers every shortcut it can. It then raises one
    `HotkeyUnavailable` naming the ones that failed, so at startup a working shortcut
    stays active, and in Settings the model can revert.
- **`keymaps.py` and `settings.py`**:
  - A `Keymap` holds:
    - the modifiers: JSON name, platform mask, display label, in display order;
    - the label separator;
    - the "needs one of" mask and its hint;
    - the key-name table;
    - `is_valid_key(code)`;
    - `warning(shortcut) -> str | None`;
    - the default `Settings`.
  - `settings.py` keeps `Shortcut`, `Settings`, `load_settings`, `save_settings` and
    `validate`, and uses `CURRENT` (chosen by `sys.platform`). Every function takes an
    optional `keymap=` so both tables can be tested on either OS.
  - JSON keeps its shape. Modifier names are `control/option/shift/cmd` on the Mac and
    `ctrl/alt/shift/win` on Windows.
  - The Mac table needs no quickmachotkey import: `is_valid_key` accepts Carbon key
    codes 0–127, which is what the dead check effectively allowed.
  - `shortcut_from_event` becomes `keymap`-specific:
    - Mac: from NSEvent flags;
    - Windows: from a virtual key plus a `MOD_*` mask.
- **Windows keymap**:
  - Display: `Ctrl+Shift+E`, in the order Win, Ctrl, Alt, Shift.
  - Needs Ctrl, Alt or Win.
  - Rejects F12, which Windows reserves for debuggers, and lone modifier keys.
  - Warns for Ctrl+Alt (AltGr).
  - Defaults: **expand Ctrl+Shift+E, cheatsheet Ctrl+Shift+D.**
- **`settings_model.py`**:
  - `_use()` validates, then applies, then saves.
  - If `apply` raises `HotkeyUnavailable` (Windows only), the old settings are applied
    again and its message is returned. If saving fails, the old settings are applied
    again too.
  - A successful save returns the keymap warning, if any, so the window can show it.
- **`config.py`**:
  - `user_data_dir(platform=sys.platform, env=os.environ)` returns:
    - darwin: `~/Library/Application Support/PromptDecorators`;
    - win32: `%APPDATA%\PromptDecorators`, falling back to
      `~\AppData\Roaming\PromptDecorators`;
    - otherwise: `~/.config/prompt-decorators`.
  - `replace_file(src, dst)` retries `PermissionError` 5 × 50 ms on Windows.
  - All writes use `newline="\n"`.
- **`single_instance.py`**: on win32, `open(path, "a")`, `seek(0)`,
  `msvcrt.locking(fd, LK_NBLCK, 1)`. An `OSError` means "already running".

### 6.3 Windows integration (`windows/`)

- **`win32.py`**:
  - Only the functions needed, through `ctypes.WinDLL(..., use_last_error=True)`.
  - Explicit `argtypes`/`restype` for each, because handles are 64-bit.
  - `INPUT`/`KEYBDINPUT` structures.
  - Imported only on Windows.
- **`message_window.py`**:
  - A message-only window (`HWND_MESSAGE` parent) with our own `WNDPROC`, created once
    on the main thread.
  - Qt's event loop dispatches thread messages to it, so `WM_HOTKEY` reaches our
    `WNDPROC` with plain integer arguments. This avoids decoding PySide6's native-event
    pointer.
  - The same `HWND` owns the clipboard.
  - Keep a reference to the `WNDPROC` object so it is never garbage-collected.
  - Catch and log exceptions inside it.
  - *Fallback if Qt does not dispatch to it:* a `QAbstractNativeEventFilter`. The
    Qt docs say `"windows_dispatcher_MSG"`, but forum reports say hotkeys arrive as
    `"windows_generic_MSG"`, so check both.
- **`hotkeys.py`**:
  - `register(callback, *, virtual_key, modifiers) -> Registration` with `.unregister()`.
    That is the same interface as the Mac's `register_hotkey`, so `pause_hotkeys`,
    `resume_hotkeys` and `apply_settings` work unchanged.
  - Raises `HotkeyUnavailable("Ctrl+Shift+E is already used by another app.")` on
    `ERROR_HOTKEY_ALREADY_REGISTERED`.
- **`keyboard.py`**:
  - `press(Key)` sends one `SendInput` batch, for example Ctrl down, A down, A up,
    Ctrl up.
  - Right arrow carries `KEYEVENTF_EXTENDEDKEY`, and `wScan` comes from
    `MapVirtualKeyW`.
  - `wait_for_modifiers_released` polls `GetAsyncKeyState` for Shift, Ctrl, Alt, LWin
    and RWin.
  - `mask_modifier_release()` sends vk `0xE8` down and up.
  - The pure part (building the event list) is tested on every OS.
- **`clipboard.py`**, `WinClipboard` implementing `Clipboard`:
  - `change_count`: `GetClipboardSequenceNumber`.
  - `snapshot`:
    - one dict, so `Snapshot = [ {name: bytes} ]`;
    - names are the registered format name, or `#<id>` for standard formats;
    - copies every HGLOBAL format with `GlobalSize`/`GlobalLock`;
    - skips GDI-handle formats (`CF_BITMAP`, `CF_METAFILEPICT`, `CF_PALETTE`,
      `CF_ENHMETAFILE`, `CF_DSP*`, `CF_OWNERDISPLAY`);
    - skips formats Windows synthesizes (`CF_TEXT`, `CF_OEMTEXT` when `CF_UNICODETEXT`
      is present).
  - `restore`: `OpenClipboard(owner)`, `EmptyClipboard`, then for each format
    `GlobalAlloc`, copy and `SetClipboardData`, plus the two "not in history" formats.
  - `get_text`: reads `CF_UNICODETEXT` with `\r\n` turned into `\n`. It returns None
    while the clipboard is locked, and the expander simply polls again.
  - `set_text`: writes with `\n` turned into `\r\n`, plus all three exclusion formats.
  - Opening the clipboard retries 10 × 15 ms.
  - Format filtering, naming and newline conversion are pure functions with tests on
    every OS.
  - Real-clipboard tests run only on Windows. They save and restore the clipboard
    around each test, and are skipped unless `PD_REAL_CLIPBOARD=1`, which CI sets, so a
    developer's clipboard is never overwritten.
- **`foreground.py`**:
  - `foreground_exe() -> str | None`: `GetForegroundWindow`, then
    `GetWindowThreadProcessId`, then `OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION)`
    and `QueryFullProcessImageNameW`, giving the lower-case base name.
  - `own_window_is_active()` compares PIDs.
  - `TERMINAL_EXE_NAMES` = windowsterminal, openconsole, conhost, cmd, powershell, pwsh,
    wsl, bash, mintty, wezterm-gui, alacritty, hyper, tabby, warp, conemu, conemu64,
    rio, kitty (all `.exe`).
- **`tray.py`**, `TrayApp`:
  - `QApplication` with `setQuitOnLastWindowClosed(False)`.
  - A `QSystemTrayIcon` using `assets/app.ico`, with the tooltip "Prompt Decorators".
  - A context menu: **Show Cheatsheet** (shortcut shown as text), **Open
    decorators.json**, **Settings…**, separator, **Quit Prompt Decorators**.
  - A left click opens the cheatsheet, as is usual on Windows.
  - Beep: `winsound.MessageBeep()`.
  - "Open decorators.json" runs `notepad.exe <path>`, matching the Mac's
    "default text editor".
  - The expand callback:
    1. if the shortcut has Alt or Win, mask the modifier release;
    2. `gate.on_hotkey(expander, beep)`.
  - The expander gets `WinClipboard(owner=message_window.hwnd)`, `WinKeyboard()` and
    `field_is_empty=lambda: False`.
  - At startup, a hotkey that cannot be registered shows a tray balloon ("Ctrl+Shift+E
    is used by another app. Choose another shortcut in Settings."). The app keeps
    running.
  - On first run (when `decorators.json` was just created), a balloon says where the
    icon is and names both shortcuts. Windows 11 hides new tray icons in the overflow
    area.
  - `show_already_running()` uses `MessageBoxW` (no Qt needed).

### 6.4 Qt windows (`qt/`)

These modules depend only on PySide6 and the shared models, so they run and are tested
on the Mac too. They mirror the Mac windows' behavior and status texts.

- **Cheatsheet**:
  - A `QTableView` over a `QAbstractTableModel` adapter of `CheatsheetModel`, with three
    columns, the full instruction as tooltip, and editing by double-click or F2.
  - Esc cancels the edit (the delegate's `closeEditor` with `RevertModelCache`), and an
    untouched new row disappears.
  - Buttons: **+ Add Tag**, **Delete…**, **Copy Tag**, plus a status line.
  - Ctrl+C copies the selected tag, and Delete removes it after a `QMessageBox`
    confirmation.
  - Right-click menu: Copy Tag / Delete….
  - The window is created once and reused.
  - Copying a tag is a normal copy through `QGuiApplication.clipboard()`.
  - Hint: "Double-click a cell or press F2 to edit it. Ctrl+C copies the selected tag,
    Delete removes it."
- **Settings**: the same layout as the Mac.
  - Clicking a shortcut button pauses the hotkeys and captures the next key press
    (`keyPressEvent`, `nativeVirtualKey()`, Qt modifiers converted to `MOD_*`). Lone
    modifier presses are ignored, and Esc cancels.
  - The status line shows the saved shortcut plus any warning, or the error (invalid,
    or already used by another app).
  - Restore Default Decorators asks for confirmation first.
- The windows take an injectable `confirm` and `clipboard`, as the Mac windows do, so
  tests never open a modal or touch the real clipboard.

### 6.5 Packaging and CI

- **Icon**:
  - `scripts/make_icon.py`, which runs on the Mac, gains a `margin` parameter, because
    Windows icons are nearly full-bleed.
  - It also writes `src/prompt_decorators/assets/app.ico`: PNG-compressed entries at 16,
    20, 24, 32, 40, 48, 64 and 256 px, written with `struct`, no new dependency.
  - The `.ico` is committed, like `AppIcon.icns`.
- **`packaging/PromptDecorators-windows.spec`**:
  - onedir, `console=False`, `upx=False` (UPX raises antivirus false positives).
  - The exe icon is `app.ico`, and a `VSVersionInfo` is built from the `pyproject.toml`
    version.
  - Excludes `prompt_decorators.macos`, `objc`, `AppKit`, `Foundation`, `Quartz`,
    `quickmachotkey`, `tkinter` and `pytest`.
  - **The Mac spec gains** `excludes=[..., "PySide6", "shiboken6",
    "prompt_decorators.qt", "prompt_decorators.windows"]`. PyInstaller follows imports
    inside `if sys.platform` branches, and would otherwise bundle Qt into the `.app`.
  - The Mac CI smoke test asserts that PySide6 is absent from the bundle.
- **`scripts/build_app.ps1`**: `uv sync --locked --group dev`, then
  `uv run pyinstaller …`, then `Compress-Archive` to
  `dist/PromptDecorators-Windows-x64.zip`.
- **Dependencies**:
  - The PyObjC packages and quickmachotkey get `; sys_platform == 'darwin'`.
  - `PySide6-Essentials>=6.10; sys_platform == 'win32'` is a runtime dependency.
  - The dev group also gets `PySide6-Essentials` without a marker, so the `qt/` tests
    run on the Mac.
  - `uv.lock` stays universal.
- **CI** (`build-mac.yml` becomes `build.yml`, named "Build", and the README badge
  changes):
  - `build-macos`: the existing matrix.
  - `build-windows` on `windows-2025`:
    1. tag/version check;
    2. `uv sync --locked --group dev`;
    3. `uv run pytest -q` with `QT_QPA_PLATFORM=offscreen` and `PD_REAL_CLIPBOARD=1`;
    4. `pwsh scripts/build_app.ps1`;
    5. smoke test: `Start-Process …\PromptDecorators.exe --check -Wait -PassThru` with
       `APPDATA` pointed at a temp folder, which must exit with code 0;
    6. upload the artifact.
  - `release` needs both build jobs and publishes all zips.

### 6.6 Tests

- `tests/` holds the portable tests (parser, config, settings with both keymaps,
  keymaps, expander, gate, models, single instance, `main --expand`).
- `tests/macos/` holds the moved AppKit tests, renamed `test_mac_*.py`.
- `tests/qt/` holds `test_qt_*.py`.
- `tests/windows/` holds `test_win_*.py`.
- `tests/conftest.py` skips:
  - `macos/` unless darwin;
  - `windows/` unless win32;
  - `qt/` unless PySide6 imports.
- The unique file prefixes avoid pytest module-name clashes without `__init__.py`
  files.
- Hotkey dispatch is tested on Windows CI without a keyboard:
  `PostMessageW(hwnd, WM_HOTKEY, id, 0)`, then process events, then assert the callback
  ran.
- Real `SendInput` into real apps is covered by the manual round.

### 6.7 Docs

- README: "Prompt Decorators (macOS & Windows)", with sections per OS:
  - download (SmartScreen: *More info → Run anyway*, or *Unblock* in the zip's
    Properties);
  - update, data folder, shortcuts (Cmd vs Ctrl), permissions (none on Windows, except
    for administrator apps);
  - limitations (administrator apps, terminals, the 2 s wait in an empty field, the
    tray overflow, Ctrl+Alt/AltGr);
  - development on Windows.
- `docs/spec.md`: the "macOS only" decision row becomes "macOS and Windows".
- `CHANGELOG.md`, under Unreleased / Added: Windows support.
- The description in `pyproject.toml`.

## 7. Risks to retire early

| # | Risk | How it is retired |
|---|---|---|
| R1 | Qt's event loop may not dispatch `WM_HOTKEY` to the ctypes window | CI test with `PostMessageW` in the first Windows task. If it fails, use the native event filter |
| R2 | The cheatsheet may not come to the front from the hotkey or tray | Manual test. Fallback: `AllowSetForegroundWindow(ASFW_ANY)` or the documented `AttachThreadInput` trick |
| R3 | Clipboard restore may lose rich content from Office or browsers | Manual test with Word, Excel and Chrome selections (HTML, RTF, PNG). Lost GDI formats are documented |
| R4 | Chromium/Electron fields may ignore VK-only `SendInput` | `wScan` filled in. Manual test in Chrome, Edge, Claude desktop, VS Code and Slack |
| R5 | Qt bundle size or plugin collection in a windowed exe | CI smoke test plus size check. Trim with `excludes` if it is over about 60 MB unzipped |
| R6 | Microsoft Defender may flag the unsigned PyInstaller exe | Manual: download the CI artifact on the PC. onedir and no UPX lower the odds. Documented |

## 8. Left to the builder

- Exact ctypes signatures, the list of skipped formats beyond those named above, and
  retry counts within the stated bounds.
- Qt layout details (layouts instead of fixed frames are fine), as long as the controls,
  texts and behavior match §6.4.
- Whether the hotkey callback runs directly from the `WNDPROC` or is deferred with
  `QTimer.singleShot(0, …)`. Direct is preferred, unless re-entrancy problems appear.
- Log wording, and the first-run balloon text.

## 9. Calls made by Claude, to check

1. The Mac code moves into `macos/` with its file names kept. The pure parts move to
   shared modules. Mac UI internals are not rewritten, and no shared "presenter" is
   introduced, so the twice-tested Mac UI stays as it is.
2. The Windows cheatsheet default is **Ctrl+Shift+D** ("D for decorators"). Ctrl+Alt+E
   would break ę and €. Ctrl+Shift+D collides only with rarely used app shortcuts
   (bookmark all tabs, VS Code's Run view).
3. The Qt windows live in `qt/`, free of Windows APIs, so they can be tested on the Mac,
   and moving the Mac to Qt later stays cheap.
4. The hidden ctypes window, not PySide6's native event filter, receives `WM_HOTKEY`
   and owns the clipboard.
5. No empty-field detection on Windows in this project.
6. x64 only, and no installer or signing.
7. `app.log` for windowed-exe errors, overwritten at each start.
8. The restore is marked "not in clipboard history", to avoid duplicates in Win+V.
