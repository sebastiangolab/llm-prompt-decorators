# Windows Support Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Prompt Decorators runs on Windows 10/11 (x64) with the same features as on macOS. CI publishes `PromptDecorators-Windows-x64.zip` next to the two Mac zips, and the Mac app is unchanged.

**Architecture:**
- **Shared core:** the pure logic moves out of the AppKit modules into a portable core (expander, gate, models, keymaps), which runs and is tested on both systems.
- **Mac:** the existing AppKit code moves unchanged into `prompt_decorators/macos/`.
- **Windows:** new code in `prompt_decorators/windows/`: ctypes bindings for hotkeys, keys, clipboard and the foreground app, plus a Qt tray app.
- **Qt windows:** the cheatsheet and settings windows live in `prompt_decorators/qt/`, free of Windows APIs, so they are also tested on the Mac.

**Tech Stack:** Python 3.13, uv, PySide6-Essentials ≥ 6.10 (Windows UI), ctypes (Win32), PyObjC 13.1 + quickmachotkey (Mac), pytest, PyInstaller 6.22, GitHub Actions (`macos-15`, `macos-15-intel`, `windows-2025`).

**Spec:** `docs/superpowers/specs/2026-12-18-windows-support-design.md` (read it first; section numbers below refer to it).

## Global Constraints

- **Python:** `requires-python = ">=3.13,<3.14"` stays. Windows target: Windows 10 1809+ and 11, x64 only.
- **Dependencies:**
  - Every PyObjC package and quickmachotkey gets `; sys_platform == 'darwin'`.
  - `PySide6-Essentials>=6.10; sys_platform == 'win32'` is a runtime dependency, and `PySide6-Essentials>=6.10` (no marker) goes in the `dev` group.
- **macOS must not change:**
  - Its behavior, menu, texts and shortcuts stay as they are.
  - `PromptDecorators.app` must not contain PySide6 or shiboken6.
- **Global shortcuts:** `RegisterHotKey` only. Never `WH_KEYBOARD_LL` or other keyboard hooks. Nothing may need administrator rights.
- **Windows default shortcuts:**
  - expand **Ctrl+Shift+E**: `Shortcut(0x45, MOD_CONTROL | MOD_SHIFT, "E")`;
  - cheatsheet **Ctrl+Shift+D**: `Shortcut(0x44, MOD_CONTROL | MOD_SHIFT, "D")`;
  - `MOD_ALT=1`, `MOD_CONTROL=2`, `MOD_SHIFT=4`, `MOD_WIN=8`, `MOD_NOREPEAT=0x4000`.
- **Windows data folder:** `%APPDATA%\PromptDecorators`, falling back to `~\AppData\Roaming\PromptDecorators`.
- **Expander timings stay:** `copy_timeout=2.0`, `paste_delay=0.8`, `retry_after=0.5`. The modifier wait is 1.0 s.
- **Exact copy:**
  - AltGr warning: `Ctrl+Alt shortcuts block typing AltGr characters (such as ę or €) on many keyboard layouts.`
  - Hotkey taken: `{display} is already used by another app.`
  - Startup balloon when a hotkey is taken: `{display} is already used by another app. Choose another shortcut in Settings.`
  - Windows cheatsheet hint: `Double-click a cell or press F2 to edit it. Ctrl+C copies the selected tag, Delete removes it.`
- **Clipboard formats:**
  - Expanded text is written with `ExcludeClipboardContentFromMonitorProcessing` (empty data), `CanIncludeInClipboardHistory` = DWORD 0 and `CanUploadToCloudClipboard` = DWORD 0.
  - The restore adds only the last two.
- **Real clipboard in tests:** never on macOS (only private pasteboards). On Windows, only when `PD_REAL_CLIPBOARD=1`, which only CI sets.
- **Windows-only code is verified on the Windows CI job**, because development happens on a Mac.
  - The first push of this branch and opening the draft PR are GitHub actions that need the user's OK (Task 6).
  - After that, "verify on CI" means: push, then wait for the `Build` workflow on the draft PR to pass.
- **Commits:** format `<type>: <text>`, blank line, short description. No `Co-Authored-By` or `Claude-Session` trailers. Use the `create-commit` skill.
- **Language:** everything in English.

## Review Focus

1. **Clipboard held open by another app (a clipboard manager) during snapshot or restore.**
   - Expected: after the retries, the expansion ends with a beep and a line in the log, and the app keeps running.
   - Pinned by `test_open_retries_then_raises_clipboard_busy` (Task 8) and `test_expand_os_error_beeps_and_app_survives` (Task 12).
2. **`settings.json` copied from a Mac to Windows** (modifier names `cmd`/`option`).
   - Expected: the default shortcuts plus a readable "Invalid settings file" message.
   - Pinned by `test_mac_modifier_names_are_rejected_on_windows` (Task 3).
3. **`decorators.json` briefly locked by antivirus or an indexer while saving.**
   - Expected: the save is retried. If the file stays locked, the cheatsheet status shows the error and nothing is half-written.
   - Pinned by `test_replace_file_retries_permission_error_on_windows` and `test_replace_file_gives_up_after_five_attempts` (Task 1).
4. **The user still holds Ctrl/Shift more than 1 s after pressing the hotkey.**
   - Expected: a beep, and no key is sent, so nothing like Ctrl+Shift+A reaches the app.
   - Pinned by `test_modifiers_still_held_aborts_before_any_key` (Task 2) and `test_wait_gives_up_while_shift_is_held` (Task 9).
5. **An exception inside a hotkey callback.**
   - Expected: it is logged, and the next hotkey press still works.
   - Pinned by `test_exception_in_callback_is_logged_and_next_hotkey_still_works` (Task 7).

---

## File Structure

| File | Responsibility | Task |
|---|---|---|
| `.gitattributes` | LF in every checkout; binaries marked | 1 |
| `src/prompt_decorators/config.py` | + `user_data_dir()`, `replace_file()`, LF writes | 1 |
| `src/prompt_decorators/single_instance.py` | + msvcrt branch | 1 |
| `src/prompt_decorators/expander.py` | `Expander`, `handle_hotkey`, protocols, `Key`, `ExpandResult` (from `clipboard_hotkey.py`) | 2 |
| `src/prompt_decorators/hotkey_gate.py` | `ExpandGate`, `HotkeyUnavailable` | 2 |
| `src/prompt_decorators/keymaps.py` | `Modifier`, `Keymap`, `MAC`, `WINDOWS`, `CURRENT`, `MOD_*` | 3 |
| `src/prompt_decorators/settings.py` | `Shortcut`, `Settings`, load/save/validate/warning, keymap-driven | 3 |
| `src/prompt_decorators/cheatsheet_model.py` | `Row`, `CheatsheetModel`, `TextSink` (moved) | 4 |
| `src/prompt_decorators/settings_model.py` | `SettingsModel` (moved, apply-then-save) | 4 |
| `src/prompt_decorators/macos/*.py` | the existing AppKit code, moved | 5 |
| `src/prompt_decorators/main.py` | platform dispatch, stream guard, `--check` via `ui.check` | 5 |
| `tests/conftest.py`, `tests/macos/`, `tests/qt/`, `tests/windows/` | per-platform test collection | 5 |
| `pyproject.toml`, `uv.lock`, `packaging/PromptDecorators.spec`, `.github/workflows/build.yml` | markers, Qt dependency, Mac excludes, two-platform CI | 6 |
| `src/prompt_decorators/windows/win32.py` | ctypes bindings | 7 |
| `src/prompt_decorators/windows/message_window.py` | hidden window: hotkey target and clipboard owner | 7 |
| `src/prompt_decorators/windows/hotkeys.py` | `Hotkeys.register` | 7 |
| `src/prompt_decorators/windows/clipboard.py` | `WinClipboard` plus pure format/newline helpers | 8 |
| `src/prompt_decorators/windows/keyboard.py` | `WinKeyboard`, `key_events` | 9 |
| `src/prompt_decorators/windows/foreground.py` | `foreground_exe`, `own_window_is_active`, `TERMINAL_EXE_NAMES` | 9 |
| `src/prompt_decorators/qt/cheatsheet_window.py` | Qt cheatsheet | 10 |
| `src/prompt_decorators/qt/settings_window.py` | Qt settings | 11 |
| `src/prompt_decorators/windows/tray.py` | `TrayApp`, `run_app`, `check`, `show_already_running` | 12 |
| `scripts/ico.py`, `scripts/make_icon.py`, `src/prompt_decorators/assets/app.ico` | Windows icon | 13 |
| `packaging/PromptDecorators-windows.spec`, `scripts/build_app.ps1` | Windows build | 13 |
| `README.md`, `docs/spec.md`, `CHANGELOG.md` | docs | 14 |
| `docs/manual-tests/tests.js` (local, untracked) | Windows manual test round | 15 |

Every `windows/` module except the pure helpers imports `ctypes.WinDLL` through `win32.py`. They must never be imported at module level by shared code or by `qt/`. Wherever a class has a default that needs Win32, import it lazily inside the constructor.

---

## Stage 1: Portable core (verifiable on the Mac)

### Task 1: OS basics (line endings, data folder, atomic replace, single-instance lock)

**Files:**
- Create: `.gitattributes`
- Modify: `src/prompt_decorators/config.py`, `src/prompt_decorators/settings.py` (`save_settings` only), `src/prompt_decorators/single_instance.py`
- Test: `tests/test_config.py`, `tests/test_settings.py`

**Interfaces:**
- Produces:
  - `config.user_data_dir(platform: str = sys.platform, env: Mapping[str, str] = os.environ, home: Path | None = None) -> Path`
  - `config.USER_DATA_DIR = user_data_dir()`
  - `config.replace_file(src: str | Path, dst: Path, *, platform: str = sys.platform, attempts: int = 5, delay: float = 0.05, sleep: Callable[[float], None] = time.sleep) -> None`
  - `save_config`, `restore_defaults` and `save_settings` write with `newline="\n"` and replace through `replace_file`.

- [ ] **Step 1: Write the failing tests** in `tests/test_config.py`

```python
def test_user_data_dir_per_platform(tmp_path):
    home = tmp_path / "home"
    assert user_data_dir("darwin", {}, home) == home / "Library" / "Application Support" / "PromptDecorators"
    assert user_data_dir("win32", {"APPDATA": str(tmp_path / "roam")}, home) == tmp_path / "roam" / "PromptDecorators"
    assert user_data_dir("win32", {}, home) == home / "AppData" / "Roaming" / "PromptDecorators"
    assert user_data_dir("linux", {}, home) == home / ".config" / "prompt-decorators"

def test_replace_file_retries_permission_error_on_windows(tmp_path, monkeypatch):
    # os.replace fails twice with PermissionError, then works -> file replaced, sleep called twice with 0.05
def test_replace_file_gives_up_after_five_attempts(tmp_path, monkeypatch):
    # always PermissionError, platform="win32" -> raises PermissionError; os.replace called 5 times
def test_replace_file_does_not_retry_elsewhere(tmp_path, monkeypatch):
    # platform="darwin", first call PermissionError -> raises at once, called once
def test_saved_decorators_use_lf(tmp_path):
    path = ensure_user_file(tmp_path)
    save_config(load_config(path), path)
    assert b"\r\n" not in path.read_bytes()
```

  Add `test_saved_settings_use_lf` to `tests/test_settings.py`, with the same assertion for `save_settings`.

- [ ] **Step 2: Run and see them fail**

  Run: `uv run pytest tests/test_config.py tests/test_settings.py -q`
  Expected: `ImportError: cannot import name 'user_data_dir'` (the other new tests fail after it).

- [ ] **Step 3: Implement**
  - In `config.py`: `user_data_dir`, `replace_file`, `USER_DATA_DIR = user_data_dir()`. `save_config` uses `os.fdopen(fd, "w", encoding="utf-8", newline="\n")`.
  - `restore_defaults` and `save_settings` call `replace_file` instead of `os.replace`. `save_settings` writes with `newline="\n"`.
  - In `single_instance.py`, on `sys.platform == "win32"`:
    1. `handle = open(path, "a")`;
    2. `handle.seek(0)`;
    3. `msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)`;
    4. an `OSError` closes the handle and returns `None`.
  - Keep the `fcntl` branch as it is, and import each module only inside its branch.
  - Update the module docstring: "macOS and Windows release the lock when the process ends".
  - `.gitattributes`:

```
* text=auto eol=lf
*.icns binary
*.ico binary
*.png binary
```

- [ ] **Step 4: Run all tests, then renormalize**

  Run: `uv run pytest -q && git add --renormalize . && git status --short`
  Expected: all pass. `git status` shows only the files of this task (renormalizing changes nothing else).

- [ ] **Step 5: Commit** with the subject `feat: add per-platform data folder and safer file saving`. Description: data folder per OS, retried replace on Windows, LF files, msvcrt lock.

### Task 2: Extract the expander and the hotkey gate

**Files:**
- Create: `src/prompt_decorators/expander.py`, `src/prompt_decorators/hotkey_gate.py`, `tests/test_hotkey_gate.py`
- Modify:
  - `src/prompt_decorators/clipboard_hotkey.py`: keep only the Mac parts; import the shared names from `expander`.
  - `src/prompt_decorators/menu_bar.py`: delegate to `ExpandGate`.
  - `tests/test_expander.py`: import from `expander`; `FakeSystem` gets `modifiers_released=True` and returns it from `wait_for_modifiers_released`.
  - `tests/test_menu_bar.py`: move the gating tests out.

**Interfaces:**
- Produces, in `expander.py`:
  - `Snapshot`, `Clipboard` (unchanged);
  - `Keyboard` (`wait_for_modifiers_released(timeout: float) -> bool`, `press(key: Key) -> None`);
  - `Key`;
  - `ExpandResult`, which adds `KEYS_HELD = "keys_held"`;
  - `Expander` (same constructor);
  - `handle_hotkey(expander, *, is_trusted, request_trust, beep) -> ExpandResult | None`, which beeps for `NOTHING_COPIED` and `KEYS_HELD`.
- Produces, in `hotkey_gate.py`:
  - `class HotkeyUnavailable(Exception)`;
  - `class ExpandGate(*, own_app_is_active: Callable[[], bool], frontmost_app: Callable[[], str | None], terminals: frozenset[str], is_trusted: Callable[[], bool], request_trust: Callable[[], object], clock: Callable[[], float] = time.monotonic, cooldown: float = 0.3)`;
  - `.on_hotkey(expander, beep: Callable[[], None]) -> None`.
- `MacKeyboard.wait_for_modifiers_released` returns `True`.
- `MenuBarApp` keeps its constructor parameters, builds `self.gate`, and keeps `on_expand_hotkey(expander, beep)` as a one-line delegate.

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_expander.py
def test_modifiers_still_held_aborts_before_any_key():
    system = FakeSystem("!short Q", "old", modifiers_released=False)
    assert system.expander().run() is ExpandResult.KEYS_HELD
    assert system.log == ["wait"]                       # no key pressed
    assert system.clipboard == [{TEXT: b"old"}]         # clipboard untouched

def test_keys_held_beeps():
    # handle_hotkey on a KEYS_HELD expander -> returns KEYS_HELD, beep called once
```

  `tests/test_hotkey_gate.py` takes over the five gating tests from `test_menu_bar.py`, written against `ExpandGate` directly:
  - `test_ignored_while_own_window_is_active`
  - `test_presses_queued_during_an_expansion_are_dropped` (same numbers: 5 presses 0.01 s apart, a 2.0 s run, then one press 1.0 s later works)
  - `test_beeps_in_terminal_apps` (parametrized over the same four bundle IDs)
  - `test_runs_in_other_apps`
  - `test_untrusted_requests_permission_beeps_and_does_not_run`

  `test_menu_bar.py` keeps one test, `test_on_expand_hotkey_delegates_to_the_gate`: with a terminal bundle ID it beeps without running.

- [ ] **Step 2: Run and see them fail.** Run: `uv run pytest tests/test_expander.py tests/test_hotkey_gate.py -q`. Expected: `ModuleNotFoundError: prompt_decorators.expander`.
- [ ] **Step 3: Implement.** Move the code as is, apart from the `KEYS_HELD` branch: when `wait_for_modifiers_released(1.0)` returns `False`, `run()` returns `KEYS_HELD` before taking the snapshot. `ExpandGate.on_hotkey` is today's `MenuBarApp.on_expand_hotkey` body.
- [ ] **Step 4: Run everything.** Run: `uv run pytest -q`. Expected: all pass, and the count goes up by the new tests.
- [ ] **Step 5: Commit** with the subject `refactor: move the expander and hotkey gate into shared modules`.

### Task 3: Keymaps for macOS and Windows

**Files:**
- Create: `src/prompt_decorators/keymaps.py`, `tests/test_keymaps.py`
- Modify: `src/prompt_decorators/settings.py`, `tests/test_settings.py`

**Interfaces:**
- Produces, in `keymaps.py` (pure, no imports from `settings`):
  - `@dataclass(frozen=True) Modifier(name: str, mask: int, label: str)`.
  - `@dataclass(frozen=True) Keymap` with fields:
    - `modifiers: tuple[Modifier, ...]` (display order);
    - `separator: str`, `required_mask: int`, `required_hint: str`;
    - `key_names: Mapping[int, str]`;
    - `valid_key: Callable[[int], bool]`;
    - `warn: Callable[[int], str | None]`, which receives the modifier mask;
    - `defaults: tuple[tuple[int, int, str], tuple[int, int, str]]` (expand, cheatsheet).
  - `MAC`:
    - modifiers `control/4096/⌃, option/2048/⌥, shift/512/⇧, cmd/256/⌘`, separator `""`;
    - `required_mask` CMD|CONTROL|OPTION, hint `Cmd, Control or Option`;
    - today's `_KEY_NAMES`, `valid_key = 0 <= code <= 127`, `warn` always `None`;
    - defaults `(14, CMD|SHIFT, "E"), (14, CMD|OPTION, "E")`.
  - `WINDOWS`:
    - modifiers `win/8/Win, ctrl/2/Ctrl, alt/1/Alt, shift/4/Shift`, separator `"+"`;
    - `required_mask` CTRL|ALT|WIN, hint `Ctrl, Alt or Win`;
    - `key_names`: F1–F24 (0x70–0x87), Space 0x20, Enter 0x0D, Tab 0x09, Backspace 0x08, Delete 0x2E, Insert 0x2D, Left/Up/Right/Down 0x25–0x28, Home 0x24, End 0x23, Page Up 0x21, Page Down 0x22;
    - `valid_key`: `0x08 <= code <= 0xFE`, except F12 (0x7B) and the modifier keys 0x10–0x12, 0x5B, 0x5C, 0xA0–0xA5;
    - `warn`: the AltGr text when both CTRL and ALT are set;
    - defaults `(0x45, 6, "E"), (0x44, 6, "D")`.
  - `CURRENT = WINDOWS if sys.platform == "win32" else MAC`.
  - Constants `CMD, SHIFT, OPTION, CONTROL` (Carbon) and `MOD_ALT, MOD_CONTROL, MOD_SHIFT, MOD_WIN, MOD_NOREPEAT`.
- Produces, in `settings.py`, keeping today's names:
  - `Shortcut.display(keymap: Keymap = CURRENT) -> str`;
  - `default_settings(keymap=CURRENT) -> Settings` and `DEFAULT_SETTINGS = default_settings()`;
  - `validate(settings, keymap=CURRENT) -> str | None`;
  - `warning(shortcut, keymap=CURRENT) -> str | None`;
  - `load_settings(path, keymap=CURRENT)` and `save_settings(settings, path, keymap=CURRENT)`;
  - `shortcut_from_event(key_code, ns_flags, characters)` (Mac, unchanged);
  - `shortcut_from_virtual_key(vk: int, mods: int) -> Shortcut` (Windows: label from `WINDOWS.key_names`, else `chr(vk)` for 0x30–0x5A, else `f"Key {vk}"`).
  - `settings.py` re-exports `CMD, SHIFT, OPTION, CONTROL` so Mac callers stay unchanged.
  - `validate` no longer imports quickmachotkey.
  - Error texts: `f"{display}: a shortcut needs {hint}."` and `f"{display}: this key cannot be used in a shortcut."`.

- [ ] **Step 1: Write the failing tests** in `tests/test_keymaps.py`. Every existing `tests/test_settings.py` test stays and must still pass on macOS.

```python
def test_windows_display_order_and_separator():
    assert Shortcut(0x45, MOD_CONTROL | MOD_SHIFT, "E").display(WINDOWS) == "Ctrl+Shift+E"
    assert Shortcut(0x45, MOD_WIN | MOD_CONTROL | MOD_ALT | MOD_SHIFT, "E").display(WINDOWS) == "Win+Ctrl+Alt+Shift+E"

def test_windows_defaults():
    assert default_settings(WINDOWS) == Settings(Shortcut(0x45, 6, "E"), Shortcut(0x44, 6, "D"))

def test_windows_needs_ctrl_alt_or_win():
    s = Settings(Shortcut(0x45, MOD_SHIFT, "E"), Shortcut(0x44, 6, "D"))
    assert validate(s, WINDOWS) == "Shift+E: a shortcut needs Ctrl, Alt or Win."

def test_windows_rejects_f12():
    s = Settings(Shortcut(0x7B, MOD_CONTROL, "F12"), Shortcut(0x44, 6, "D"))
    assert validate(s, WINDOWS) == "Ctrl+F12: this key cannot be used in a shortcut."

def test_mac_rejects_codes_outside_carbon_range():      # the old check was dead code
    s = Settings(Shortcut(200, CMD | SHIFT, "X"), DEFAULT_MAC.cheatsheet)
    assert validate(s, MAC) == "⇧⌘X: this key cannot be used in a shortcut."

def test_ctrl_alt_warns_about_altgr_on_windows_only():
    assert warning(Shortcut(0x45, MOD_CONTROL | MOD_ALT, "E"), WINDOWS) == (
        "Ctrl+Alt shortcuts block typing AltGr characters (such as ę or €) on many keyboard layouts.")
    assert warning(Shortcut(14, CMD | OPTION, "E"), MAC) is None

def test_windows_json_round_trip(tmp_path):
    # save_settings(default_settings(WINDOWS), p, WINDOWS); json "modifiers" == ["ctrl", "shift"]; load back equal, error None

def test_mac_modifier_names_are_rejected_on_windows(tmp_path):
    # file with {"expand": {"key_code": 14, "modifiers": ["cmd", "shift"], "key": "E"}}
    # -> load_settings(p, WINDOWS) == (default_settings(WINDOWS), message containing "Invalid settings file")

def test_shortcut_from_virtual_key_labels():
    assert shortcut_from_virtual_key(0x45, 6) == Shortcut(0x45, 6, "E")
    assert shortcut_from_virtual_key(0x70, 2).key == "F1"
    assert shortcut_from_virtual_key(0xBA, 2).key == "Key 186"
```

  `DEFAULT_MAC` in these tests is `default_settings(MAC)`.

- [ ] **Step 2: Run and see them fail.** Run: `uv run pytest tests/test_keymaps.py -q`. Expected: `ModuleNotFoundError: prompt_decorators.keymaps`.
- [ ] **Step 3: Implement** `keymaps.py` and the `settings.py` changes. `display` = `keymap.separator.join([labels of the set modifiers, in keymap order] + [key])`. On the Mac the separator is `""`, so it still prints `⇧⌘E`.
- [ ] **Step 4: Run everything.** Run: `uv run pytest -q`. Expected: all pass, Mac settings tests unchanged.
- [ ] **Step 5: Commit** with the subject `feat: describe shortcuts with a keymap per platform`. Description: adds the Windows keymap and AltGr warning, and fixes the Mac key check that could never fail.

### Task 4: Extract the cheatsheet and settings models

**Files:**
- Create: `src/prompt_decorators/cheatsheet_model.py`, `src/prompt_decorators/settings_model.py`, `tests/test_settings_model.py`
- Modify:
  - `src/prompt_decorators/cheatsheet_window.py` and `src/prompt_decorators/settings_window.py`: import the models from the new modules.
  - Mac `SettingsWindow.finish_recording`: append `model.last_warning` to "Saved: …" when it is set (always `None` on the Mac).
  - `tests/test_cheatsheet_model.py`: change the import.
  - `tests/test_settings.py`: move the `SettingsModel` section into `tests/test_settings_model.py`.

**Interfaces:**
- Produces:
  - `cheatsheet_model`: `Row`, `CheatsheetModel(path, clipboard)`, `TextSink` (moved unchanged).
  - `settings_model.SettingsModel(settings_path, decorators_path, *, apply, on_restored, keymap=CURRENT)` with:
    - `settings`, `error`, `last_warning: str | None`;
    - `set_shortcut(action, shortcut) -> str | None`;
    - `reset_shortcuts() -> str | None`;
    - `restore_decorators() -> str`.
  - `_use` order:
    1. validate;
    2. `apply(new)`. On `HotkeyUnavailable`, call `apply(old)` (ignoring a second `HotkeyUnavailable`) and return `str(exc)`;
    3. save. On `OSError`, call `apply(old)` and return `f"Cannot save settings: {exc}"`;
    4. commit the state, and set `last_warning` to the first non-`None` warning for expand, then cheatsheet.

- [ ] **Step 1: Write the failing tests** in `tests/test_settings_model.py`. The five moved tests come first, and their `applied` assertions stay valid.

```python
def test_unavailable_hotkey_reverts_and_reports(tmp_path):
    # apply raises HotkeyUnavailable("Ctrl+Shift+E is already used by another app.") when given the new settings
    # -> set_shortcut returns that text; applied == [new, old]; model.settings == old; settings.json not created

def test_save_failure_reapplies_old_settings(tmp_path):
    # settings_path = a directory -> returns text starting "Cannot save settings:"; applied == [new, old]

def test_ctrl_alt_saves_with_a_warning(tmp_path):
    # keymap=WINDOWS; set_shortcut("cheatsheet", Shortcut(0x45, MOD_CONTROL | MOD_ALT, "E")) is None
    # last_warning == the AltGr text
```

- [ ] **Step 2: Run and see them fail.** Run: `uv run pytest tests/test_settings_model.py -q`. Expected: `ModuleNotFoundError`.
- [ ] **Step 3: Implement** by moving the classes, plus the new `_use` order.
- [ ] **Step 4: Run everything.** Run: `uv run pytest -q`. Expected: all pass.
- [ ] **Step 5: Commit** with the subject `refactor: move the cheatsheet and settings models out of the AppKit windows`.

### Task 5: Move the Mac code into `macos/` and dispatch by platform

**Files:**
- Move with `git mv`, without editing their logic:
  - `menu_bar.py`, `cheatsheet_window.py`, `settings_window.py`, `permissions.py`, `icons.py` → `macos/<same name>`.
  - `clipboard_hotkey.py` is split into:
    - `macos/clipboard.py`: `MacClipboard`, `TRANSIENT_TYPE`;
    - `macos/keyboard.py`: `MacKeyboard`, `focused_field_is_empty`;
    - `macos/hotkeys.py`: `register_hotkey`.
- Create: `src/prompt_decorators/macos/__init__.py`, `tests/conftest.py`
- Modify:
  - `src/prompt_decorators/main.py`;
  - `scripts/make_icon.py` (import path);
  - `packaging/launcher.py` (no change expected, but check it).
- Move tests into `tests/macos/`, renamed: `test_mac_clipboard.py`, `test_mac_cheatsheet_window.py`, `test_mac_settings_window.py`, `test_mac_menu_bar.py`, `test_mac_icons.py`, `test_mac_permissions.py`. Add `tests/macos/test_mac_check.py`.
- Modify: `tests/test_main.py`

**Interfaces:**
- Produces:
  - `macos.menu_bar` exposes `run_app(user_dir) -> int`, `show_already_running() -> None` and `check(user_dir: Path, path: Path) -> str`. `check` is today's `_check` body minus the config loading, and returns `"menu and cheatsheet built"`.
  - In `main.py`:
    - `_platform_ui(platform: str = sys.platform)` returns the module, or `None` on unsupported systems.
    - `_ensure_streams(user_dir: Path) -> None`: if `sys.stdout is None`, use `open(os.devnull, "w")`. If `sys.stderr is None`, use `open(user_dir / "app.log", "w", encoding="utf-8")`, creating the folder first.
  - `main()`:
    1. calls `_ensure_streams` first;
    2. no arguments on an unsupported system prints `Prompt Decorators runs on macOS and Windows. On other systems use --expand.` and returns 2;
    3. `--check` prints `f"OK: {count} decorators, {ui.check(user_dir, path)}"`.
  - `tests/conftest.py`: `collect_ignore_glob` skips:
    - `macos/*` unless `sys.platform == "darwin"`;
    - `windows/*` unless `"win32"`;
    - `qt/*` when `importlib.util.find_spec("PySide6") is None`.

- [ ] **Step 1: Write the failing tests** in `tests/test_main.py`. They are portable and use a fake UI module.

```python
def fake_ui(calls):  # SimpleNamespace(run_app=..., show_already_running=..., check=lambda d, p: "fake built")
def test_no_arguments_runs_the_platform_app(tmp_path, monkeypatch):
    # monkeypatch main._platform_ui -> fake; main([], user_dir=tmp_path) == 0; run_app called with tmp_path
def test_unsupported_platform_explains_and_exits_2(tmp_path, monkeypatch, capsys):
    # _platform_ui -> None; main([]) == 2; stderr == "Prompt Decorators runs on macOS and Windows. On other systems use --expand.\n"
def test_check_reports_decorators_and_ui(tmp_path, monkeypatch, capsys):
    # main(["--check"]) == 0; stdout == "OK: 14 decorators, fake built\n"
def test_missing_streams_go_to_devnull_and_app_log(tmp_path, monkeypatch):
    # monkeypatch sys.stdout/sys.stderr to None; main(["--expand"]) with stdin "!short Q" returns 0; (tmp_path/"app.log").exists()
```

  `test_second_copy_shows_a_message_and_does_not_start` and `test_expand_and_check_ignore_a_running_app` switch to the fake UI. `tests/macos/test_mac_check.py` keeps the real check:
  `main(["--check"], user_dir=tmp_path)` prints `OK: 14 decorators, menu and cheatsheet built`.

- [ ] **Step 2: Run and see them fail.** Run: `uv run pytest tests/test_main.py -q`. Expected: `AttributeError: ... no attribute '_platform_ui'`.
- [ ] **Step 3: Implement** the moves, imports and `main.py` changes. Monkeypatch targets in the Mac tests change from `prompt_decorators.menu_bar…` to `prompt_decorators.macos.menu_bar…`.
- [ ] **Step 4: Verify on the Mac**
  - Run: `uv run pytest -q`. Expected: all pass, and the total is the old total plus the new tests.
  - Run: `scripts/build_app.sh && dist/PromptDecorators.app/Contents/MacOS/PromptDecorators --check`. Expected: `OK: 14 decorators, menu and cheatsheet built`.
- [ ] **Step 5: Commit** with the subject `refactor: move the macOS code into its own package`.

### Task 6: Dependencies and CI on both platforms (Windows runs the tests only)

**Files:**
- Modify: `pyproject.toml`, `uv.lock`, `packaging/PromptDecorators.spec`, `README.md` (badge line only)
- Move: `.github/workflows/build-mac.yml` → `.github/workflows/build.yml`

**Interfaces:**
- Produces:
  - Workflow `Build` with jobs `build-macos` (the existing matrix) and `build-windows` (`runs-on: windows-2025`).
  - The Windows job's environment: `QT_QPA_PLATFORM: offscreen`, `PD_REAL_CLIPBOARD: "1"`.
  - The `release` job needs `[build-macos, build-windows]`. Task 13 adds the Windows artifact.

- [ ] **Step 1: Edit the dependencies** as the Global Constraints say, plus the Mac spec's `excludes=["tkinter", "pytest", "PySide6", "shiboken6", "prompt_decorators.qt", "prompt_decorators.windows"]`. Then run `uv lock`.
- [ ] **Step 2: Verify the Mac locally**
  - Run: `uv sync --group dev && uv run pytest -q`. Expected: all pass.
  - Run: `scripts/build_app.sh && ! find dist/PromptDecorators.app -iname '*pyside6*' -o -iname '*shiboken6*' | grep -q .`. Expected: exit code 0, meaning no Qt in the bundle.
- [ ] **Step 3: Write `build.yml`**
  - The Mac job: the old steps, plus the same `find` check in "Smoke-test the bundle".
  - The Windows job:
    1. checkout;
    2. `setup-uv`;
    3. the tag check, with `shell: bash` and the same script as the Mac;
    4. `uv sync --locked --group dev`;
    5. `uv run pytest -q`.
  - The README badge points to `build.yml`.
- [ ] **Step 4: Commit** with the subject `ci: test on Windows and keep Qt out of the Mac app`.
- [ ] **Step 5: Ask the user** before the first push and before opening a draft PR (`feat/windows-support` → `main`, title `feat: Windows support`, marked draft). Then push and wait for the run. Expected: both Mac jobs green. The Windows job is green and runs the portable tests, while `macos/` and `qt/` are skipped there (`qt/` is still empty).

## Stage 2: Windows integration (verified on Windows CI)

### Task 7: Win32 bindings, hidden message window, hotkeys (retires risk R1)

**Files:**
- Create: `src/prompt_decorators/windows/__init__.py` (empty, so it imports nothing), `windows/win32.py`, `windows/message_window.py`, `windows/hotkeys.py`, `tests/windows/test_win_hotkeys.py`

**Interfaces:**
- Produces:
  - `win32`: the `user32`/`kernel32` functions with `argtypes`/`restype`, plus the constants `WM_HOTKEY=0x0312`, `HWND_MESSAGE=-3`, `ERROR_HOTKEY_ALREADY_REGISTERED=1409`.
  - `class MessageWindow()` with:
    - `.hwnd: int`;
    - `.add_handler(message: int, handler: Callable[[int, int], None]) -> None`, where the handler receives `(wparam, lparam)`;
    - `.destroy() -> None`.
  - The `WNDPROC` catches every exception, prints the traceback to `sys.stderr` and returns 0.
  - `class Hotkeys(window: MessageWindow)` with `.register(callback: Callable[[], None], *, virtual_key: int, modifiers: int) -> Registration`, which raises `HotkeyUnavailable(f"{shortcut_from_virtual_key(virtual_key, modifiers).display(WINDOWS)} is already used by another app.")`.
  - `Registration.id: int` and `Registration.unregister() -> None`.
  - IDs come from a counter in 1–0xBFFF, and every registration passes `modifiers | MOD_NOREPEAT`.

- [ ] **Step 1: Write the failing tests.** They run on Windows CI. Each needs a `QApplication` (module fixture) and the combination `Win+Ctrl+Alt+Shift+F24` (`0x87`, mask 15), which nothing else uses.

```python
def test_wm_hotkey_reaches_the_callback_through_the_qt_loop(window, hotkeys):
    calls = []
    reg = hotkeys.register(lambda: calls.append(1), virtual_key=0x87, modifiers=15)
    win32.PostMessageW(window.hwnd, win32.WM_HOTKEY, reg.id, 0)
    QCoreApplication.processEvents()
    assert calls == [1]
    reg.unregister()

def test_a_taken_combination_raises_hotkey_unavailable(hotkeys):
    first = hotkeys.register(lambda: None, virtual_key=0x87, modifiers=15)
    with pytest.raises(HotkeyUnavailable, match=r"^Win\+Ctrl\+Alt\+Shift\+F24 is already used by another app\.$"):
        hotkeys.register(lambda: None, virtual_key=0x87, modifiers=15)
    first.unregister()

def test_unregister_frees_the_combination(hotkeys): ...   # register, unregister, register again works

def test_exception_in_callback_is_logged_and_next_hotkey_still_works(window, hotkeys, capsys):
    # first callback raises RuntimeError -> traceback in stderr; a second posted WM_HOTKEY still calls the callback
```

- [ ] **Step 2: Implement.** In `win32.py`, use `ctypes.WinDLL("user32", use_last_error=True)` and read errors with `ctypes.get_last_error()`. Register a window class with a unique name, create the window with parent `HWND_MESSAGE`, and keep the `WNDPROC` object on the instance.
- [ ] **Step 3: Verify on CI** (push). Expected: the four tests pass on `windows-2025`. If `test_wm_hotkey_reaches_the_callback_through_the_qt_loop` fails because the callback is never called, switch `Hotkeys` to a `QAbstractNativeEventFilter` that accepts both `windows_generic_MSG` and `windows_dispatcher_MSG` (spec §6.3), and keep the same interface and tests.
- [ ] **Step 4: Commit** with the subject `feat: register global hotkeys on Windows`.

### Task 8: Windows clipboard

**Files:**
- Create: `src/prompt_decorators/windows/clipboard.py`, `tests/test_win_clipboard_logic.py` (portable), `tests/windows/test_win_clipboard.py`

**Interfaces:**
- Produces:
  - Pure, no ctypes at module level:
    - `to_crlf(text: str) -> str`, `from_crlf(text: str) -> str`;
    - `formats_to_keep(formats: Sequence[int]) -> list[int]`;
    - `format_key(fmt: int, name: str | None) -> str`;
    - `parse_format_key(key: str, register: Callable[[str], int]) -> int`.
  - `class ClipboardBusy(OSError)`.
  - `class WinClipboard(owner_hwnd: int, *, open_attempts: int = 10, open_delay: float = 0.015)`, which implements `expander.Clipboard`. It imports `win32` in `__init__`.
    - Snapshot shape: `[ {format_key: bytes} ]`.
    - `get_text` returns `None` when no `CF_UNICODETEXT` is present or the clipboard stays busy.
    - `snapshot`, `restore` and `set_text` raise `ClipboardBusy` after `open_attempts`.

- [ ] **Step 1: Write the failing portable tests**

```python
def test_newline_conversion():
    assert to_crlf("a\nb\r\nc") == "a\r\nb\r\nc"
    assert from_crlf("a\r\nb\r\n") == "a\nb\n"

def test_formats_to_keep_drops_gdi_and_synthesized_formats():
    # 13 CF_UNICODETEXT, 1 CF_TEXT, 7 CF_OEMTEXT, 16 CF_LOCALE, 2 CF_BITMAP, 8 CF_DIB, 14 CF_ENHMETAFILE, 49345 registered
    assert formats_to_keep([13, 1, 7, 16, 2, 8, 14, 49345]) == [13, 16, 8, 49345]
    assert formats_to_keep([1]) == [1]           # CF_TEXT alone is real data

def test_format_keys_round_trip():
    assert format_key(13, None) == "#13" and format_key(49345, "HTML Format") == "HTML Format"
    assert parse_format_key("#13", lambda n: 0) == 13
    assert parse_format_key("HTML Format", {"HTML Format": 49345}.__getitem__) == 49345
```

  The Windows tests skip unless `os.environ.get("PD_REAL_CLIPBOARD") == "1"`, and use a `MessageWindow` as owner:
  - `test_set_and_get_text_round_trip` uses `"Jak działa 🤔\nline 2"`.
  - `test_set_text_writes_crlf_and_exclusion_formats`: the raw `CF_UNICODETEXT` contains `\r\n`, and all three exclusion formats are available.
  - `test_change_count_increases_on_write`.
  - `test_snapshot_and_restore_keep_text_and_a_custom_format`: the custom format is `"PromptDecoratorsTest"` with `b"\x00\x01raw"`.
  - `test_restore_marks_content_as_not_for_history`: `CanIncludeInClipboardHistory` is available and `ExcludeClipboardContentFromMonitorProcessing` is not.
  - `test_get_text_is_none_without_text`.
  - `test_open_retries_then_raises_clipboard_busy`: another `OpenClipboard` is held by the test through `win32` while `restore` is called. It raises `ClipboardBusy` after about 10 attempts and leaves the clipboard as it was.

- [ ] **Step 2: Run the portable tests and see them fail.** Run: `uv run pytest tests/test_win_clipboard_logic.py -q`. Expected: `ModuleNotFoundError`.
- [ ] **Step 3: Implement**, following spec §6.3. In `set_text`, the "excluded" formats go in the same `OpenClipboard` session as the text.
- [ ] **Step 4: Verify.** Locally: `uv run pytest -q` passes. On CI (push), the Windows clipboard tests pass.
- [ ] **Step 5: Commit** with the subject `feat: save, replace and restore the Windows clipboard`.

### Task 9: Windows keyboard and foreground app

**Files:**
- Create: `src/prompt_decorators/windows/keyboard.py`, `src/prompt_decorators/windows/foreground.py`, `tests/test_win_keyboard_logic.py` (portable), `tests/windows/test_win_foreground.py`

**Interfaces:**
- Produces:
  - `key_events(key: Key) -> list[tuple[int, bool, bool]]`, giving `(vk, key_down, extended)`, and `MASK_KEY = 0xE8`.
  - `class WinKeyboard(*, key_is_down: Callable[[int], bool] | None = None, send: Callable[[list[tuple[int, bool, bool]]], None] | None = None, sleep=time.sleep, clock=time.monotonic)`.
    - A `None` default is replaced by the real `GetAsyncKeyState`/`SendInput` function, imported lazily.
    - Methods: `wait_for_modifiers_released(timeout) -> bool`, `press(key) -> None` (one `send` call, then `sleep(0.02)`), `mask_modifier_release() -> None`.
    - It watches the modifier keys `0x10` Shift, `0x11` Ctrl, `0x12` Alt, `0x5B` LWin and `0x5C` RWin.
  - `foreground`:
    - `TERMINAL_EXE_NAMES: frozenset[str]`: the spec §6.3 list, lower-case, with `.exe`;
    - `foreground_exe() -> str | None`;
    - `own_window_is_active() -> bool`.
  - `TERMINAL_EXE_NAMES` is a plain constant, defined before any ctypes use. The functions import `win32` lazily.

- [ ] **Step 1: Write the failing portable tests**

```python
def test_key_events_send_ctrl_combinations_and_an_extended_right_arrow():
    assert key_events(Key.SELECT_ALL) == [(0x11, True, False), (0x41, True, False), (0x41, False, False), (0x11, False, False)]
    assert key_events(Key.COPY)[1] == (0x43, True, False) and key_events(Key.PASTE)[1] == (0x56, True, False)
    assert key_events(Key.DESELECT) == [(0x27, True, True), (0x27, False, True)]

def test_wait_returns_at_once_when_nothing_is_held(): ...
def test_wait_gives_up_while_shift_is_held():
    # key_is_down = lambda vk: vk == 0x10, fake clock advancing on sleep -> returns False after 1.0 s; no send
def test_wait_succeeds_once_keys_are_released(): ...
def test_mask_sends_the_unassigned_key():
    # sent == [[(0xE8, True, False), (0xE8, False, False)]]
def test_terminal_names_are_lower_case_exe_names():
    assert {"windowsterminal.exe", "cmd.exe", "powershell.exe", "pwsh.exe", "wsl.exe", "mintty.exe"} <= TERMINAL_EXE_NAMES
    assert all(n == n.lower() and n.endswith(".exe") for n in TERMINAL_EXE_NAMES)
```

  The Windows test `test_foreground_helpers_return_plain_values` checks that `foreground_exe()` is `None` or a lower-case `.exe` name, and that `own_window_is_active()` is a `bool`.

- [ ] **Step 2: Run and see them fail.** Run: `uv run pytest tests/test_win_keyboard_logic.py -q`. Expected: `ModuleNotFoundError`.
- [ ] **Step 3: Implement**:
  - `SendInput` with one `INPUT` per tuple: `KEYEVENTF_KEYUP` when the key goes up, `KEYEVENTF_EXTENDEDKEY` when extended, and `wScan = MapVirtualKeyW(vk, 0)`.
  - `foreground_exe` goes `GetForegroundWindow` → `GetWindowThreadProcessId` → `OpenProcess(0x1000)` → `QueryFullProcessImageNameW` → `CloseHandle`, and returns the base name in lower case.
- [ ] **Step 4: Verify** locally with `uv run pytest -q`, then on CI.
- [ ] **Step 5: Commit** with the subject `feat: send keys and find the foreground app on Windows`.

## Stage 3: Qt UI

### Task 10: Qt cheatsheet window

**Files:**
- Create: `src/prompt_decorators/qt/__init__.py`, `src/prompt_decorators/qt/cheatsheet_window.py`, `tests/qt/test_qt_cheatsheet_window.py`

**Interfaces:**
- Consumes: `CheatsheetModel`, `Row`, `TextSink` (Task 4).
- Produces: `class CheatsheetWindow(model: CheatsheetModel, *, confirm: Callable[[str], bool] = <QMessageBox question with "Delete"/"Cancel">)`.
  - Public methods, with the same names and meanings as the Mac class: `show()`, `add_tag()`, `cell_edited(row, column, value)`, `cancel_editing()`, `selection_changed()`, `copy_selected()`, `delete_selected()`, `tooltip_for_row(row) -> str`, `_build()`.
  - Attributes: `window: QWidget | None`, `table: QTableView`, `add_button: QPushButton`, `status_label: QLabel`.
  - Status texts are copied from the Mac window, except `_HINT`, which uses the Windows hint from the Global Constraints.

- [ ] **Step 1: Write the failing tests.** Mirror every test in `tests/macos/test_mac_cheatsheet_window.py` with the same names and the same assertions on model and status, translated to Qt:
  - `test_cmd_c_in_the_table_copies_the_selected_tag` becomes `test_ctrl_c_in_the_table_copies_the_selected_tag`, using `QTest.keyClick(table, Qt.Key_C, Qt.ControlModifier)`.
  - `test_delete_key_deletes_the_selected_tag_after_confirming` uses `Qt.Key_Delete`. Backspace does not delete on Windows; pin that with `test_backspace_does_not_delete`.
  - `test_esc_cancels_editing_a_cell_without_beeping` → `test_esc_cancels_editing_a_cell`: open an editor with `table.edit(index)`, send `Qt.Key_Escape`, and check the value is unchanged.
  - `test_esc_on_a_new_empty_row_removes_it`.
  - `test_context_menu_acts_on_the_clicked_row`: call the actions' slots with the row given.
  - Add `test_f2_starts_editing`.
  - Fixtures: a module-scoped `QApplication.instance() or QApplication([])`, a `FakeClip` and a `confirms` list, the same as the Mac tests.
- [ ] **Step 2: Run and see them fail.** Run: `uv run pytest tests/qt -q`. Expected: `ModuleNotFoundError: prompt_decorators.qt.cheatsheet_window`.
- [ ] **Step 3: Implement**:
  - A `QAbstractTableModel` adapter: three columns `Tag`, `Description`, `Instruction`, widths 110/200/360, `ToolTipRole` gives the instruction, `setData` goes to `cell_edited`.
  - Edit triggers: double-click and F2 (`EditKeyPressed`).
  - Connect the delegate's `closeEditor` signal, so that `RevertModelCache` leads to `cancel_editing()`.
  - Window 720×480, minimum 560×300, title `Prompt Decorators`.
  - Copying a tag uses `QGuiApplication.clipboard().setText` through a `TextSink` adapter supplied by the caller.
- [ ] **Step 4: Run.** Run: `QT_QPA_PLATFORM=offscreen uv run pytest tests/qt -q`. Expected: all pass on the Mac, and on CI on both systems.
- [ ] **Step 5: Commit** with the subject `feat: add the Qt cheatsheet window`.

### Task 11: Qt settings window

**Files:**
- Create: `src/prompt_decorators/qt/settings_window.py`, `tests/qt/test_qt_settings_window.py`

**Interfaces:**
- Consumes: `SettingsModel` (Task 4); `WINDOWS`, `shortcut_from_virtual_key` (Task 3).
- Produces:
  - `class SettingsWindow(model: SettingsModel, *, pause=lambda: None, resume=lambda: None, confirm_restore: Callable[[], bool] = <QMessageBox>, keymap: Keymap = WINDOWS)` with `show()`, `start_recording(action)`, `finish_recording(shortcut | None)`, `cancel_recording()`, `reset_shortcuts()`, `restore_decorators()`, and `buttons: dict[str, QPushButton]`, `status_label`, `recording: str | None`.
  - `qt_modifiers_to_mask(mods: Qt.KeyboardModifier) -> int`: Ctrl→`MOD_CONTROL`, Alt→`MOD_ALT`, Shift→`MOD_SHIFT`, Meta→`MOD_WIN`.
  - While recording, `keyPressEvent`:
    - ignores `Key_Control`, `Key_Shift`, `Key_Alt` and `Key_Meta`;
    - Esc without modifiers cancels;
    - otherwise calls `finish_recording(shortcut_from_virtual_key(event.nativeVirtualKey(), qt_modifiers_to_mask(event.modifiers())))`.
  - Texts: `Type a shortcut…`, `Press the new shortcut, or Esc to cancel.`, `Saved: {display}`, with `" " + model.last_warning` appended when set, `Shortcuts reset to the defaults.`, and the restore message from the model.

- [ ] **Step 1: Write the failing tests.** Mirror the five Mac settings-window tests with the same names, then add:

```python
def key_event(vk, qt_key, mods):
    return QKeyEvent(QEvent.KeyPress, qt_key, mods, 0, vk, 0, "")

def test_recorded_key_event_uses_the_windows_virtual_key(win):
    win.start_recording("expand")
    QApplication.sendEvent(win.window, key_event(0x4B, Qt.Key_K, Qt.ControlModifier | Qt.ShiftModifier))
    assert win.model.settings.expand == Shortcut(0x4B, MOD_CONTROL | MOD_SHIFT, "K")
    assert win.status_label.text() == "Saved: Ctrl+Shift+K"

def test_lone_modifier_press_keeps_recording(win): ...      # Key_Control event -> win.recording == "expand"
def test_ctrl_alt_shortcut_saves_with_the_altgr_warning(win):
    # status == "Saved: Ctrl+Alt+K Ctrl+Alt shortcuts block typing AltGr characters (such as ę or €) on many keyboard layouts."
def test_taken_shortcut_shows_the_error_and_keeps_the_old_one(win):
    # model's apply raises HotkeyUnavailable("Ctrl+Shift+K is already used by another app.") -> status shows it in red; button title unchanged
```

- [ ] **Step 2: Run and see them fail.** Run: `QT_QPA_PLATFORM=offscreen uv run pytest tests/qt/test_qt_settings_window.py -q`. Expected: `ModuleNotFoundError`.
- [ ] **Step 3: Implement.** Use the same layout as the Mac window (spec §6.4), title `Prompt Decorators Settings`, with errors shown in red.
- [ ] **Step 4: Run.** Run: `QT_QPA_PLATFORM=offscreen uv run pytest -q`. Expected: all pass.
- [ ] **Step 5: Commit** with the subject `feat: add the Qt settings window`.

### Task 12: Windows tray app and wiring

**Files:**
- Create: `src/prompt_decorators/windows/tray.py`, `tests/windows/test_win_tray.py`

**Interfaces:**
- Consumes: Tasks 2–4 and 7–11.
- Produces: `class TrayApp(user_dir: Path, *, register=None, clipboard=None, own_app_is_active=None, frontmost_app=None, keyboard=None, beep=None, notify=None, clock=time.monotonic)`. A `None` default is replaced lazily by the real Windows object. One lazily created `self.message_window = MessageWindow()` serves both of the first two:
  - `Hotkeys(self.message_window).register`;
  - `WinClipboard(self.message_window.hwnd)`;
  - `foreground.own_window_is_active`;
  - `foreground.foreground_exe`;
  - `WinKeyboard()`;
  - `winsound.MessageBeep`;
  - `notify(text)`, which calls `tray_icon.showMessage("Prompt Decorators", text)`.
- Methods:
  - `menu_titles() -> list[str]` (the text before any `\t`);
  - `start()`, `show_cheatsheet()`, `show_settings()`, `open_user_file()`;
  - `apply_settings(settings)`, `pause_hotkeys()`, `resume_hotkeys()`;
  - `on_expand() -> None`.
- `resume_hotkeys` registers every shortcut it can, then raises one `HotkeyUnavailable` whose text joins the failed messages with a space.
- `start()`:
  - catches that exception and calls `notify(f"{msg[:-1]}. Choose another shortcut in Settings.")` for each failed shortcut, giving the copy in the Global Constraints;
  - when `decorators.json` did not exist before, notifies `Prompt Decorators is running in the notification area. {expand} expands tags, {cheatsheet} shows the cheatsheet.`
- `on_expand`:
  1. calls `keyboard.mask_modifier_release()` when the expand shortcut has `MOD_ALT` or `MOD_WIN`;
  2. calls `gate.on_hotkey(expander, beep)`;
  3. catches `OSError`, prints it to `sys.stderr` and beeps.
- A left click (`QSystemTrayIcon.Trigger`) opens the cheatsheet.
- The cheatsheet model gets `_QtTextSink`, whose `set_text(text)` calls `QGuiApplication.clipboard().setText(text)`. That is a normal, recorded copy, the same as the Mac's `_PlainClipboard`.
- Module functions:
  - `run_app(user_dir) -> int`, which prints `Prompt Decorators is running in the notification area.` to stderr;
  - `check(user_dir, path) -> str`, which uses a fake `register`, builds the menu and the Qt cheatsheet `_build()`, and returns `"tray menu and cheatsheet built"`;
  - `show_already_running()`, which calls `MessageBoxW` with the title `Prompt Decorators is already running` and the text `Look for its speech bubble icon in the notification area. To start this copy instead, quit the running one first (tray icon → Quit Prompt Decorators).`
- `main._platform_ui("win32")` returns this module.

- [ ] **Step 1: Write the failing tests** (Windows CI, offscreen `QApplication`)

```python
def test_menu_titles(tmp_path):
    assert make_app(tmp_path).menu_titles() == ["Show Cheatsheet", "Open decorators.json", "Settings…", "Quit Prompt Decorators"]
def test_apply_settings_registers_both_default_hotkeys(tmp_path):
    # fake register log == [("register", 0x45, 6), ("register", 0x44, 6)]
def test_taken_cheatsheet_shortcut_is_reported_and_expand_still_works(tmp_path):
    # register raises HotkeyUnavailable for 0x44 -> notified "Ctrl+Shift+D is already used by another app. Choose another shortcut in Settings."
    # and the expand registration is still alive (not unregistered)
def test_first_run_notifies_where_the_icon_is(tmp_path): ...   # second start with existing decorators.json: no first-run notice
def test_alt_shortcut_masks_the_modifier_release(tmp_path):
    # settings expand = Shortcut(0x4B, MOD_CONTROL | MOD_ALT, "K"); on_expand -> keyboard.masked == 1
def test_expand_os_error_beeps_and_app_survives(tmp_path, capsys):
    # clipboard=fake whose snapshot() raises ClipboardBusy("clipboard busy"); keyboard fake releases at once;
    # frontmost_app -> "notepad.exe" -> on_expand(): beep called once, "clipboard busy" in stderr, no exception
def test_open_user_file_uses_notepad(tmp_path, monkeypatch):
    # subprocess.Popen called with ["notepad.exe", str(tmp_path / "decorators.json")]
def test_main_check_on_windows(tmp_path, capsys):
    assert main(["--check"], user_dir=tmp_path) == 0
    assert capsys.readouterr().out == "OK: 14 decorators, tray menu and cheatsheet built\n"
```

- [ ] **Step 2: Implement.** `QApplication.setQuitOnLastWindowClosed(False)`; the tray icon comes from `assets/app.ico`. Until Task 13 adds the file, fall back to `QApplication.style().standardIcon(QStyle.SP_MessageBoxInformation)`. **Quit** calls `QApplication.quit()`.
- [ ] **Step 3: Verify on CI.** Expected: `test_win_tray.py` passes, and the whole Windows suite is green.
- [ ] **Step 4: Run from source on CI.** Add a temporary workflow step, `uv run prompt-decorators --check`, then remove it in Task 13 once the exe smoke test replaces it. Expected: `OK: 14 decorators, tray menu and cheatsheet built`.
- [ ] **Step 5: Commit** with the subject `feat: add the Windows tray app`.

## Stage 4: Packaging

### Task 13: Windows icon, PyInstaller build and release

**Files:**
- Create:
  - `scripts/ico.py`;
  - `tests/test_ico.py` (portable; loads `scripts/ico.py` through `importlib`, like `test_manual_tests_sync.py`);
  - `src/prompt_decorators/assets/app.ico` (generated, committed);
  - `packaging/PromptDecorators-windows.spec`;
  - `scripts/build_app.ps1`.
- Modify: `scripts/make_icon.py`, `.github/workflows/build.yml`

**Interfaces:**
- Produces:
  - `scripts/ico.py: write_ico(images: Mapping[int, bytes], path: Path) -> None`. Images are PNG bytes keyed by pixel size, written as a PNG-compressed ICO: a 6-byte header, then 16-byte entries, with width/height byte `0` for 256.
  - `make_icon.draw(size: int, margin: float = 100) -> NSBitmapImageRep`.
  - `main` also writes `app.ico` with sizes 16, 20, 24, 32, 40, 48, 64 and 256, using `margin=40`.

- [ ] **Step 1: Write the failing test**

```python
def test_write_ico_header_entries_and_png_payloads(tmp_path):
    png = b"\x89PNG\r\n\x1a\n" + b"x" * 10
    ico.write_ico({16: png, 256: png}, tmp_path / "a.ico")
    data = (tmp_path / "a.ico").read_bytes()
    assert struct.unpack_from("<HHH", data, 0) == (0, 1, 2)
    w16, w256 = data[6], data[6 + 16]
    assert (w16, w256) == (16, 0)
    size, offset = struct.unpack_from("<II", data, 6 + 8)
    assert data[offset:offset + 8] == b"\x89PNG\r\n\x1a\n" and size == len(png)
```

- [ ] **Step 2: Run it and see it fail**, then implement `scripts/ico.py` and run it again. Run: `uv run pytest tests/test_ico.py -q`. Expected: fails with a missing file, then passes.
- [ ] **Step 3: Generate the icon on the Mac.** Run: `uv run python scripts/make_icon.py` and check that `AppIcon.icns` has no `git diff` change, because the margin default of 100 keeps the Mac icon. Expected: `Wrote packaging/AppIcon.icns` and `Wrote src/prompt_decorators/assets/app.ico`. Look at a 256 px preview before committing.
- [ ] **Step 4: Write the spec and build script, and extend CI**:
  - The spec, per §6.5: onedir, `console=False`, `upx=False`, `icon=app.ico`, `version=VSVersionInfo(...)` built from `pyproject.toml`, `datas` = the assets, Mac excludes.
  - `build_app.ps1`:
    1. `uv sync --locked --group dev`;
    2. `uv run pyinstaller --noconfirm --clean --distpath dist --workpath build packaging/PromptDecorators-windows.spec`;
    3. `Compress-Archive dist/PromptDecorators/* dist/PromptDecorators-Windows-x64.zip -Force`.
  - The CI Windows job:
    1. `pwsh scripts/build_app.ps1`;
    2. smoke test: `$env:APPDATA="$env:RUNNER_TEMP\appdata"; $p = Start-Process dist\PromptDecorators\PromptDecorators.exe -ArgumentList '--check' -Wait -PassThru; if ($p.ExitCode -ne 0) { exit 1 }`;
    3. print the zip size;
    4. upload the artifact `PromptDecorators-Windows-x64`;
    5. remove the temporary step from Task 12.
  - `release` downloads all artifacts. That is unchanged, because `merge-multiple` picks up the new zip.
- [ ] **Step 5: Verify on CI.** Expected: the smoke test exits with code 0 and the artifact is uploaded. Note the zip size in the PR description. Over 60 MB unzipped means trimming with `excludes` (risk R5).
- [ ] **Step 6: Commit** with the subject `build: package the Windows app and publish it with releases`.

## Stage 5: Docs and the manual round

### Task 14: Documentation

**Files:** `README.md`, `docs/spec.md`, `CHANGELOG.md`, `pyproject.toml` (description), `src/prompt_decorators/__init__.py` (docstring)

- [ ] **Step 1: README.** Restructure it per spec §6.7:
  - Title `Prompt Decorators (macOS & Windows)`, and the platform badge `macOS 12+ | Windows 10+`.
  - Install and Update, with one subsection per OS. Windows:
    - unzip anywhere, then run `PromptDecorators.exe`;
    - SmartScreen: *More info → Run anyway*, or *Properties → Unblock* on the zip;
    - "Update" means quit from the tray and replace the folder;
    - the data folder is `%APPDATA%\PromptDecorators`.
  - Use: a shortcuts table with a Mac column and a Windows column (Cmd+Shift+E / Ctrl+Shift+E, Cmd+Option+E / Ctrl+Shift+D). Windows uses the tray icon; mention the Windows 11 overflow area.
  - Permissions: Windows needs none. Apps running as administrator cannot receive the keys unless Prompt Decorators also runs as administrator.
  - Known limitations, Windows: administrator apps; terminals (Windows Terminal, cmd, PowerShell, Git Bash and similar beep); an empty field beeps after about 2 s; Ctrl+Alt shortcuts and AltGr; the expanded text is kept out of Win+V history, but the copied prompt itself still shows there.
  - The keyboard-layout limitation is Mac only.
  - Development: `scripts\build_app.ps1`, the Windows smoke-test command, and the new file table (shared core, `macos/`, `qt/`, `windows/`).
- [ ] **Step 2:** `docs/spec.md`: the target-platform row becomes `macOS and Windows 10/11 (x64); see docs/superpowers/specs/2026-12-18-windows-support-design.md`. `CHANGELOG.md` gets, under *Unreleased → Added*, `Windows 10 and 11 support: tray app, the same shortcuts with Ctrl, cheatsheet, settings and a zip in GitHub Releases.` In `pyproject.toml`, the description becomes `Expand !tags in any text field on macOS and Windows into LLM answer-style instructions`.
- [ ] **Step 3: Verify.** Run: `uv run pytest -q` (all pass) and `grep -n "macOS only\|any macOS text field" README.md docs/spec.md pyproject.toml`. Expected: no matches.
- [ ] **Step 4: Commit** with the subject `docs: document Windows support`.

### Task 15: Manual test round on the user's Windows PC

**Files:** `docs/manual-tests/tests.js`. It is local and untracked; follow the manual-test loop the user agreed on.

- [ ] **Step 1: Add the Windows tests.** Add an area `Windows` with these tests (ID, then the check):
  - **W1:** Download the CI artifact zip from the draft PR, unzip it and start `PromptDecorators.exe`. SmartScreen and Defender steps are as the README says; note any Defender detection (R6).
  - **W2:** The tray icon appears, possibly in the overflow area. The first-run balloon names Ctrl+Shift+E and Ctrl+Shift+D.
  - **W3:** `!short !nofluff What is DNS?` + Ctrl+Shift+E expands in Notepad, Chrome (ChatGPT or Claude web), Edge, the Claude desktop app, VS Code chat input, Slack and Word (R4).
  - **W4:** Copy an image, then Word rich text, then an Excel range, expanding after each copy. Each time the original clipboard comes back and pastes correctly (R3).
  - **W5:** Win+V history shows no expanded text, and no duplicate of the restored item.
  - **W6:** In Windows Terminal, cmd, PowerShell and Git Bash, the hotkey only beeps.
  - **W7:** In Notepad run as administrator, the hotkey beeps after about 2 s and changes nothing.
  - **W8:** Ctrl+Shift+D brings the cheatsheet to the front over a browser. So does a left click on the tray icon (R2).
  - **W9:** In the cheatsheet: add a tag, edit it with a double-click and with F2, Esc cancels, Delete removes after confirming, and Ctrl+C plus the right-click menu copy the tag.
  - **W10:** In Settings, record Ctrl+Shift+K for expand and check that it works. Recording Win+E shows "is already used by another app." Recording Ctrl+Alt+K shows the AltGr warning.
  - **W11:** With the Polish (Programmers) layout and the app running, AltGr+E types `ę`, AltGr+Z types `ż`, and AltGr+S types `ś`.
  - **W12:** With expand set to Ctrl+Alt+K, expanding in Notepad does not leave its menu bar highlighted.
  - **W13:** Starting a second copy shows "Prompt Decorators is already running", and the first copy keeps running.
  - **W14:** Holding Ctrl+Shift for 2 s after pressing E gives a beep, and the text is unchanged.
  - **W15:** An empty field beeps once, after about 2 s.
  - **W16:** Tray → Open decorators.json opens Notepad. An edit there applies on the next expansion.
  - **W17:** Restore Default Decorators creates `decorators.backup-*.json` in `%APPDATA%\PromptDecorators`.
  - **W18:** Quit from the tray. The icon disappears and the hotkeys stop working.
  - **W19:** With a 150 % display scale, the windows are sharp and the layout is not clipped.
- [ ] **Step 2: Hand over.** Give the user the PR's artifact link and one consolidated checklist, then wait for "done, fix". After that, follow the manual-test loop: `sync.py import`, fix with TDD, then `sync.py retest`.

---

## Stage overview

| Stage | Tasks | Verified on |
|---|---|---|
| 1 Portable core | 1–6 | Mac locally; Windows CI from Task 6 |
| 2 Windows integration | 7, 8, 9 | Windows CI, plus portable tests locally |
| 3 Qt UI | 10, 11, 12 | Mac locally (`qt/`); Windows CI (tray) |
| 4 Packaging | 13 | Windows CI smoke test |
| 5 Docs and manual round | 14, 15 | the user's Windows PC |
