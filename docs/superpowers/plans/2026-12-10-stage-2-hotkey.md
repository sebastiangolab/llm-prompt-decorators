# Stage 2 — Global Hotkey & Clipboard Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Pressing `Cmd+Shift+E` in any text field selects all, copies, expands `!tags`, pastes the result, and restores the user's previous clipboard.

**Architecture:** A pure `Expander` controller drives two small adapters behind protocols (`Clipboard`, `Keyboard`) so the whole flow is unit-tested with fakes. Real adapters use PyObjC: `NSPasteboard` (clipboard), Quartz `CGEventPost` (synthetic keys, needs Accessibility). The hotkey uses Carbon `RegisterEventHotKey` via `quickmachotkey` — it consumes the keystroke and needs **no** Input Monitoring permission; its handler runs on the main run loop, which Stage 3's menu bar app also runs. `prompt-decorators --hotkey` runs the hotkey alone for manual testing until Stage 3.

**Tech Stack:** Python 3.13, pyobjc-framework-Cocoa / -Quartz / -ApplicationServices 13.1, quickmachotkey 2025.7.28, pytest. (Already added to `pyproject.toml` on branch `stage-2-hotkey`.)

**Spec:** `docs/spec.md` (§2 flow, §5 Accessibility, Stage 2 row, Open points "Stage 2").

## Global Constraints

- Hotkey: `Cmd+Shift+E` (spec §2), virtual key `kVK_ANSI_E` (14), modifiers `cmdKey | shiftKey`.
- Synthetic keys use ANSI virtual key codes: A=0, C=8, V=9, Right Arrow=124, each posted with `kCGEventFlagMaskCommand` set explicitly (Right Arrow with no flags) to `kCGHIDEventTap`.
- Never leave the user's clipboard changed: every path after the snapshot restores it (except when nothing was ever written).
- Never leave the whole field selected: paths that did not paste send Right Arrow to collapse the selection (typing over a select-all would delete the prompt).
- Config is re-read on every hotkey press (edits to `decorators.json` apply without restart).
- Accessibility check: `AXIsProcessTrusted`; settings URL exactly `x-apple.systempreferences:com.apple.preference.security?Privacy_Accessibility`.
- Unit tests must never touch the real general pasteboard or post real key events.

## Review Focus

1. **Field is empty or focus is not a text field** (Cmd+C copies nothing) → no paste, clipboard untouched, short beep; must not hang.
2. **User still holds Cmd+Shift when keys are synthesized** → waits up to 1 s for release; the explicit flags make Cmd+A arrive as Cmd+A, not Cmd+Shift+A.
3. **Clipboard held non-text data** (image, file, rich text with several types) → restored with every type intact.
4. **Broken `decorators.json` at press time** → beep + message on stderr, no keys sent, app keeps running.
5. **No Accessibility permission** → system permission prompt is triggered, beep, nothing sent; works after the permission is granted without restarting.

Tests: 1, 4 → Task 2; 3 → Task 1; 5 → Task 3; 2 → Task 2 (call order) + manual check in Task 4.

Known limitation (Ruling, documented in README in Stage 4): fixed key codes assume a layout where A/C/V sit at the ANSI positions (QWERTY, QWERTZ, Polish). AZERTY/Dvorak are not supported in Stage 2.

---

## File Structure

| File | Responsibility |
|---|---|
| `src/prompt_decorators/clipboard_hotkey.py` | `Key`, `Clipboard`/`Keyboard` protocols, `ExpandResult`, `Expander`, `handle_hotkey`, real `MacClipboard`, `MacKeyboard`, `register_hotkey` |
| `src/prompt_decorators/permissions.py` | `is_trusted`, `request_trust`, `open_accessibility_settings` |
| `src/prompt_decorators/main.py` | add `--hotkey` mode |
| `tests/test_expander.py`, `tests/test_mac_clipboard.py`, `tests/test_permissions.py`, `tests/test_main.py` | Tests |

---

### Task 1: `MacClipboard` — snapshot, restore, text in/out

**Files:**
- Create: `src/prompt_decorators/clipboard_hotkey.py`
- Test: `tests/test_mac_clipboard.py`

**Interfaces:**
- Produces:
  - `Snapshot = list[dict[str, bytes]]` (one dict per pasteboard item: type → data)
  - `class Clipboard(Protocol)`: `change_count() -> int`, `snapshot() -> Snapshot`, `restore(snap: Snapshot) -> None`, `get_text() -> str | None`, `set_text(text: str) -> None`
  - `class MacClipboard` implementing it: `__init__(self, pasteboard=None)` (None → `NSPasteboard.generalPasteboard()`). `set_text` also declares the empty marker type `org.nspasteboard.TransientType` so clipboard managers skip our temporary write. `restore([])` just clears.

- [ ] **Step 1: Write the failing tests** (on a private pasteboard; fixture creates `NSPasteboard.pasteboardWithUniqueName()` and calls `releaseGlobally()` on teardown)

```python
def test_set_and_get_text_round_trip(pb):
    clip = MacClipboard(pb)
    clip.set_text("Jak działa 🤔")
    assert clip.get_text() == "Jak działa 🤔"

def test_set_text_marks_write_as_transient(pb):
    MacClipboard(pb).set_text("x")
    assert "org.nspasteboard.TransientType" in pb.types()

def test_change_count_increases_on_write(pb):
    clip = MacClipboard(pb)
    before = clip.change_count()
    clip.set_text("x")
    assert clip.change_count() > before

def test_snapshot_restore_keeps_every_type(pb):            # Review Focus 3
    item = NSPasteboardItem.alloc().init()
    item.setString_forType_("hello", NSPasteboardTypeString)
    item.setData_forType_(NSData.dataWithBytes_length_(b"\x89PNG", 4), "public.png")
    pb.clearContents(); pb.writeObjects_([item])
    clip = MacClipboard(pb)
    snap = clip.snapshot()
    clip.set_text("temporary")
    clip.restore(snap)
    assert clip.get_text() == "hello"
    assert bytes(pb.dataForType_("public.png")) == b"\x89PNG"

def test_get_text_is_none_without_text(pb):
    pb.clearContents()
    pb.setData_forType_(NSData.dataWithBytes_length_(b"\x89PNG", 4), "public.png")
    assert MacClipboard(pb).get_text() is None
```

- [ ] **Step 2: Run to verify failure** — `uv run pytest tests/test_mac_clipboard.py -q` → Expected: `ModuleNotFoundError: prompt_decorators.clipboard_hotkey`.
- [ ] **Step 3: Implement `Snapshot`, `Clipboard`, `MacClipboard`** (snapshot: for each `pasteboardItems()` item, `{t: bytes(item.dataForType_(t)) for t in item.types()}`; restore: `clearContents()` then `writeObjects_` with rebuilt `NSPasteboardItem`s).
- [ ] **Step 4: Run to verify pass** — same command → all PASS.
- [ ] **Step 5: Commit** — `git add pyproject.toml uv.lock src tests && git commit -m "feat: macOS clipboard adapter with full snapshot/restore"`

---

### Task 2: `Expander` — the select/copy/expand/paste flow

**Files:**
- Modify: `src/prompt_decorators/clipboard_hotkey.py`
- Test: `tests/test_expander.py`

**Interfaces:**
- Consumes: Task 1 `Clipboard`, `Snapshot`; Stage 1 `Config`, `ConfigError` (`config.py`), `expand` (`parser.py`).
- Produces:
  - `class Key(Enum)`: `SELECT_ALL`, `COPY`, `PASTE`, `DESELECT`
  - `class Keyboard(Protocol)`: `wait_for_modifiers_released(timeout: float) -> None`, `press(key: Key) -> None`
  - `class ExpandResult(Enum)`: `EXPANDED`, `NO_TAGS`, `NOTHING_COPIED`
  - `class Expander`: `__init__(self, clipboard: Clipboard, keyboard: Keyboard, load_config: Callable[[], Config], *, copy_timeout: float = 0.5, paste_delay: float = 0.4, sleep: Callable[[float], None] = time.sleep, clock: Callable[[], float] = time.monotonic)`; `run(self) -> ExpandResult`

**Algorithm (`run`):** (1) `cfg = load_config()` — `ConfigError` propagates before anything else happens. (2) `keyboard.wait_for_modifiers_released(1.0)`. (3) `snap = clipboard.snapshot()`, `before = clipboard.change_count()`. (4) press `SELECT_ALL`, `COPY`. (5) poll `change_count()` every 0.01 s until it differs or `copy_timeout` elapses → timeout: press `DESELECT`, return `NOTHING_COPIED` (clipboard never changed, no restore). (6) `text = get_text()`; `None` → `restore(snap)`, `DESELECT`, `NOTHING_COPIED`. (7) `result = expand(text, cfg.instructions(), cfg.prefix)`; unchanged → `restore(snap)`, `DESELECT`, `NO_TAGS`. (8) `set_text(result)`, press `PASTE`, `sleep(paste_delay)`, `restore(snap)`, `EXPANDED`.

- [ ] **Step 1: Write the failing tests** — fakes in the test file: `FakeSystem` holds `field: str`, `clipboard: Snapshot`, `count: int`, `log: list`; its keyboard's `COPY` copies `field` into the clipboard and bumps `count` (unless `copy_works=False`), `PASTE` sets `field` from clipboard text; `wait_for_modifiers_released` appends `"wait"` to `log`, `press` appends the `Key`. Use a fake clock advanced by the fake `sleep`.

```python
CFG = Config("!", {"short": Decorator("d", "Be short.")})

def test_expands_field_and_restores_clipboard():
    s = FakeSystem(field="!short Q", clipboard_text="old")
    assert s.expander().run() is ExpandResult.EXPANDED
    assert s.field == "Q\n\nBe short."
    assert s.clipboard_text() == "old"
    assert s.log == ["wait", Key.SELECT_ALL, Key.COPY, Key.PASTE]      # Review Focus 2: wait first

def test_no_tags_leaves_field_restores_clipboard_and_deselects():
    s = FakeSystem(field="Just a question!", clipboard_text="old")
    assert s.expander().run() is ExpandResult.NO_TAGS
    assert s.field == "Just a question!"
    assert s.clipboard_text() == "old"
    assert s.log[-1] is Key.DESELECT and Key.PASTE not in s.log

def test_nothing_copied_times_out_without_paste():                     # Review Focus 1
    s = FakeSystem(field="", clipboard_text="old", copy_works=False)
    assert s.expander().run() is ExpandResult.NOTHING_COPIED
    assert s.clipboard_text() == "old"
    assert s.log == ["wait", Key.SELECT_ALL, Key.COPY, Key.DESELECT]
    assert s.now <= 0.6                                                 # gave up after copy_timeout

def test_config_error_raised_before_any_key():                         # Review Focus 4
    s = FakeSystem(field="!short Q", clipboard_text="old", config_error=True)
    with pytest.raises(ConfigError):
        s.expander().run()
    assert s.log == []

def test_config_is_reloaded_on_every_run():
    s = FakeSystem(field="!short Q", clipboard_text="old")
    e = s.expander()
    e.run(); e.run()
    assert s.config_loads == 2
```

- [ ] **Step 2: Run to verify failure** — `uv run pytest tests/test_expander.py -q` → Expected: `ImportError` (`Expander` not defined).
- [ ] **Step 3: Implement `Key`, `Keyboard`, `ExpandResult`, `Expander`**
- [ ] **Step 4: Run to verify pass** — `uv run pytest -q` → all PASS.
- [ ] **Step 5: Commit** — `git commit -m "feat: Expander flow (select, copy, expand, paste, restore)"`

---

### Task 3: Permissions, hotkey glue, real keyboard, `--hotkey` mode

**Files:**
- Create: `src/prompt_decorators/permissions.py`, `tests/test_permissions.py`
- Modify: `src/prompt_decorators/clipboard_hotkey.py`, `src/prompt_decorators/main.py`, `tests/test_expander.py`, `tests/test_main.py`

**Interfaces:**
- Consumes: Task 2 `Expander`, `ExpandResult`, `Key`; Stage 1 `ConfigError`, `ensure_user_file`, `load_config`, `USER_DATA_DIR`.
- Produces:
  - `permissions.ACCESSIBILITY_SETTINGS_URL = "x-apple.systempreferences:com.apple.preference.security?Privacy_Accessibility"`
  - `permissions.is_trusted() -> bool` (`AXIsProcessTrusted()`), `permissions.request_trust() -> bool` (`AXIsProcessTrustedWithOptions({kAXTrustedCheckOptionPrompt: True})`), `permissions.open_accessibility_settings() -> None` (`subprocess.run(["open", URL], check=False)`)
  - `handle_hotkey(expander: Expander, *, is_trusted: Callable[[], bool], request_trust: Callable[[], object], beep: Callable[[], None]) -> ExpandResult | None` — not trusted → `request_trust()`, `beep()`, return `None` without running; `ConfigError` → print it to stderr, `beep()`, return `None`; `NOTHING_COPIED` → `beep()`; returns the result. Never raises `ConfigError`.
  - `class MacKeyboard` implementing `Keyboard` (key codes and flags per Global Constraints; `wait_for_modifiers_released` polls `CGEventSourceFlagsState(kCGEventSourceStateHIDSystemState)` for Cmd/Shift/Option/Control every 0.01 s up to `timeout`; small 0.02 s pause after each key up).
  - `register_hotkey(callback: Callable[[], None]) -> object` — `quickHotKey(virtualKey=kVK_ANSI_E, modifierMask=mask(cmdKey, shiftKey))(callback)`; returns the registration (keep a reference).
  - `main.py`: `--hotkey` → build `Expander(MacClipboard(), MacKeyboard(), lambda: load_config(ensure_user_file(user_dir or USER_DATA_DIR)))`; if `not is_trusted()` print a stderr note naming the terminal app and the settings pane, and call `request_trust()`; register `lambda: handle_hotkey(...)` with `NSBeep` as `beep`; print `Press Cmd+Shift+E in any text field. Ctrl+C to quit.`; `NSApplication.sharedApplication().setActivationPolicy_(NSApplicationActivationPolicyAccessory)`; `AppHelper.runConsoleEventLoop(installInterrupt=True)`; return 0. `--expand` and no-argument behaviour unchanged.

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_permissions.py
def test_settings_url_matches_spec():
    assert ACCESSIBILITY_SETTINGS_URL == "x-apple.systempreferences:com.apple.preference.security?Privacy_Accessibility"

def test_open_accessibility_settings_runs_open(monkeypatch):
    calls = []
    monkeypatch.setattr("subprocess.run", lambda args, **kw: calls.append(args))
    open_accessibility_settings()
    assert calls == [["open", ACCESSIBILITY_SETTINGS_URL]]

def test_is_trusted_returns_bool():
    assert isinstance(is_trusted(), bool)

# tests/test_expander.py (append)
def test_untrusted_requests_permission_and_does_not_run():            # Review Focus 5
    s = FakeSystem(field="!short Q", clipboard_text="old"); asked, beeps = [], []
    assert handle_hotkey(s.expander(), is_trusted=lambda: False,
                         request_trust=lambda: asked.append(1), beep=lambda: beeps.append(1)) is None
    assert asked == [1] and beeps == [1] and s.log == []

def test_trust_is_checked_on_every_press():                           # Review Focus 5
    s = FakeSystem(field="!short Q", clipboard_text="old"); trusted = iter([False, True])
    kw = dict(is_trusted=lambda: next(trusted), request_trust=lambda: None, beep=lambda: None)
    e = s.expander()
    assert handle_hotkey(e, **kw) is None
    assert handle_hotkey(e, **kw) is ExpandResult.EXPANDED

def test_config_error_beeps_and_reports(capsys):                       # Review Focus 4
    s = FakeSystem(field="!short Q", clipboard_text="old", config_error=True); beeps = []
    assert handle_hotkey(s.expander(), is_trusted=lambda: True,
                         request_trust=lambda: None, beep=lambda: beeps.append(1)) is None
    assert beeps == [1] and "decorators" in capsys.readouterr().err

def test_nothing_copied_beeps():
    s = FakeSystem(field="", clipboard_text="old", copy_works=False); beeps = []
    handle_hotkey(s.expander(), is_trusted=lambda: True, request_trust=lambda: None,
                  beep=lambda: beeps.append(1))
    assert beeps == [1]
```

(`FakeSystem`'s config error must be a `ConfigError` whose message contains `decorators`.)

- [ ] **Step 2: Run to verify failure** — `uv run pytest -q` → Expected: `ImportError` for `permissions` / `handle_hotkey`.
- [ ] **Step 3: Implement `permissions.py`, `handle_hotkey`, `MacKeyboard`, `register_hotkey`, `--hotkey` in `main.py`**
- [ ] **Step 4: Run to verify pass** — `uv run pytest -q` → all PASS; `uv run prompt-decorators --help` lists `--hotkey`.
- [ ] **Step 5: Commit** — `git commit -m "feat: global Cmd+Shift+E hotkey with Accessibility check"`

---

### Task 4: Manual end-to-end check (human partner)

Not automatable: needs the Accessibility grant and real apps.

- [ ] **Step 1:** Human grants Accessibility to the terminal app they run it from (System Settings → Privacy & Security → Accessibility).
- [ ] **Step 2:** Human runs `uv run prompt-decorators --hotkey` in that terminal.
- [ ] **Step 3:** In TextEdit and in a browser chat field, type `!short !nofluff How does indexing work?`, press `Cmd+Shift+E` while still holding the keys a moment. Expected: field replaced by the question + 2 instructions; clipboard content from before is still pasteable.
- [ ] **Step 4:** Press `Cmd+Shift+E` in an empty field → beep, nothing pasted. Press it on text without tags → text unchanged, not left selected.
- [ ] **Step 5:** Record the outcome in the ledger.
