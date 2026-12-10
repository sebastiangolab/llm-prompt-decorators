# Stage 3 — Menu Bar App & Cheatsheet Window Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `prompt-decorators` (no arguments) runs as a Dock-less menu bar app with the expand hotkey, a cheatsheet window (list + copy tag + add-decorator form) and an Accessibility prompt at startup.

**Architecture:** Logic lives in a pure `CheatsheetModel` (rows, copy, add-and-save) tested with temp files and a fake clipboard. Thin PyObjC views on top: `CheatsheetWindow` (NSWindow + NSTableView + form) and `MenuBarApp` (NSStatusItem, menu, hotkeys, startup alert). Everything runs on the main run loop; no rumps, no tkinter.

**Tech Stack:** Python 3.13, PyObjC 13.1 (AppKit), quickmachotkey, pytest.

**Spec:** `docs/spec.md` (§1 "Managing tags", §2 item 2, §3, §5 Accessibility, Stage 3 row, Decisions 1).

## Global Constraints

- Menu bar only: `NSApplicationActivationPolicyAccessory` (no Dock icon). Status item image: SF Symbol `wand.and.stars`, template; fallback title `!` if the symbol is missing.
- Hotkeys: expand `Cmd+Shift+E` (Stage 2); cheatsheet `Cmd+Option+E` (`kVK_ANSI_E`, `cmdKey | optionKey`).
- Menu items, in order: `Show Cheatsheet` (key equivalent shown `⌥⌘E`), `Open decorators.json`, separator, `Grant Accessibility Permission…` (only when not trusted at menu open), separator, `Quit Prompt Decorators`.
- Startup: if not trusted, an `NSAlert` — title `Accessibility permission needed`, text explaining that Prompt Decorators needs it to select, copy and paste in other apps, buttons `Open Settings` (→ `open_accessibility_settings()`) and `Later`.
- Copying a tag writes `prefix + name + " "` as text to the general clipboard (a normal user copy — not transient).
- The cheatsheet always reads the user file fresh when shown and after adding; adding re-reads the file before `add_decorator` so external edits are not lost.
- Tests may create windows and a status item but must not run the event loop, post key events, or touch the real general pasteboard.

## Review Focus

1. **User file broken when the cheatsheet opens** → window shows the error text instead of rows; form disabled; no crash.
2. **Add form input errors** (duplicate, spaces, empty instruction, name typed with `!`) → message shown in the window, nothing written.
3. **User edited `decorators.json` by hand while the window was open** → adding keeps those edits.
4. **Window opened repeatedly** (hotkey pressed many times) → one window, brought to front, not a new one each time.
5. **Long instruction texts / many decorators** → table scrolls, text truncates in the row, full instruction visible as tooltip.

Tests: 1–3 → Task 1; 4–5 → Task 2.

---

## File Structure

| File | Responsibility |
|---|---|
| `src/prompt_decorators/cheatsheet_window.py` | `Row`, `CheatsheetModel`, `CheatsheetWindow` |
| `src/prompt_decorators/menu_bar.py` | `MenuBarApp` (status item, menu, hotkeys, alert), `run_app(user_dir)` |
| `src/prompt_decorators/clipboard_hotkey.py` | `register_hotkey` gains key/modifier parameters |
| `src/prompt_decorators/main.py` | no args → `run_app`; `--hotkey` removed |
| `tests/test_cheatsheet_model.py`, `tests/test_cheatsheet_window.py`, `tests/test_menu_bar.py`, `tests/test_main.py` | Tests |

---

### Task 1: `CheatsheetModel`

**Files:** Create `src/prompt_decorators/cheatsheet_window.py`; Test `tests/test_cheatsheet_model.py`

**Interfaces:**
- Consumes: `Config`, `ConfigError`, `add_decorator`, `load_config`, `save_config` (config.py); `Clipboard` protocol (only `set_text` is used).
- Produces:
  - `@dataclass(frozen=True) Row(tag: str, description: str, instruction: str)` — `tag` includes the prefix.
  - `class CheatsheetModel(path: Path, clipboard)`: `reload() -> str | None` (re-reads; returns the error message or None); `rows: list[Row]`; `error: str | None`; `copy_tag(index: int) -> str` (writes `tag + " "` via `clipboard.set_text`, returns it); `add(name: str, description: str, instruction: str) -> str | None` (reload, `add_decorator`, `save_config`, reload; returns error message or None).

- [ ] **Step 1: Write the failing tests** (fixture: `path = ensure_user_file(tmp_path)`; `FakeClip` records `set_text`)

```python
def test_rows_list_default_decorators_with_prefix(model):
    assert len(model.rows) == 14
    assert model.rows[1] == Row("!short", "At most 3 sentences",
        "Limit your answer to at most 3 short sentences. Get straight to the point, skip the introduction and conclusion.")

def test_copy_tag_writes_tag_and_space(model, clip):
    assert model.copy_tag(1) == "!short "
    assert clip.texts == ["!short "]

def test_add_persists_and_shows_new_row(model, path):
    assert model.add("haiku", "Haiku form", "Answer as a haiku.") is None
    assert model.rows[-1] == Row("!haiku", "Haiku form", "Answer as a haiku.")
    assert "haiku" in load_config(path).decorators

@pytest.mark.parametrize("name,instr", [("short", "x"), ("two words", "x"), ("!bang", "x"), ("ok", " ")])
def test_add_errors_are_returned_and_nothing_written(model, path, name, instr):   # Focus 2
    before = path.read_text(encoding="utf-8")
    assert model.add(name, "d", instr)
    assert path.read_text(encoding="utf-8") == before

def test_add_keeps_external_edits(model, path):                                    # Focus 3
    cfg = load_config(path)
    save_config(add_decorator(cfg, "mine", "d", "Mine."), path)                   # edited elsewhere
    assert model.add("haiku", "d", "Haiku.") is None
    assert {"mine", "haiku"} <= set(load_config(path).decorators)

def test_broken_file_reports_error_and_no_rows(model, path):                      # Focus 1
    path.write_text("{", encoding="utf-8")
    assert model.reload() is not None
    assert model.rows == [] and "decorators.json" in model.error
    assert model.add("haiku", "d", "Haiku.") is not None
```

- [ ] **Step 2: Run to verify failure** — `uv run pytest tests/test_cheatsheet_model.py -q` → `ModuleNotFoundError`.
- [ ] **Step 3: Implement `Row`, `CheatsheetModel`.**
- [ ] **Step 4: Run to verify pass** — `uv run pytest -q` → all PASS.
- [ ] **Step 5: Commit** — `feat: cheatsheet model (rows, copy tag, add decorator)`

---

### Task 2: `CheatsheetWindow` (PyObjC view)

**Files:** Modify `cheatsheet_window.py`; Test `tests/test_cheatsheet_window.py`

**Interfaces:**
- Consumes: Task 1 `CheatsheetModel`.
- Produces: `class CheatsheetWindow(model: CheatsheetModel)`: `show() -> None` (reload model, refresh, `makeKeyAndOrderFront_`, `NSApp.activateIgnoringOtherApps_(True)`; reuses one `NSWindow`); attributes for tests: `window`, `table`, `status_label`, `name_field`, `description_field`, `instruction_field`, `add_button`; `submit() -> None` (reads the three fields, calls `model.add`; on error shows it in `status_label`, keeps the fields; on success clears fields, shows `Added !name`); `copy_selected() -> None` (copies the selected row, shows `Copied !name`). Table: columns `Tag`, `Description`, `Instruction` inside an `NSScrollView`; single-line truncating cells; tooltip = full instruction; double-click copies. Data source/delegate is an `NSObject` subclass holding a Python reference to the model. Window title `Prompt Decorators`, ~720×480, closable, resizable, `setReleasedWhenClosed_(False)`.

- [ ] **Step 1: Write the failing tests** (create `NSApplication.sharedApplication()` in a module fixture; never run the loop)

```python
def test_table_shows_all_rows(win):
    win.show()
    assert win.table.numberOfRows() == 14

def test_show_twice_reuses_one_window(win):                                      # Focus 4
    win.show(); first = win.window
    win.show()
    assert win.window is first and win.table.numberOfRows() == 14

def test_submit_adds_row_and_clears_form(win):
    win.show()
    win.name_field.setStringValue_("haiku"); win.description_field.setStringValue_("d")
    win.instruction_field.setStringValue_("Answer as a haiku.")
    win.submit()
    assert win.table.numberOfRows() == 15
    assert win.name_field.stringValue() == "" and "!haiku" in win.status_label.stringValue()

def test_submit_error_is_shown_and_fields_kept(win):                             # Focus 2
    win.show()
    win.name_field.setStringValue_("short"); win.instruction_field.setStringValue_("x")
    win.submit()
    assert "already exists" in win.status_label.stringValue()
    assert win.name_field.stringValue() == "short" and win.table.numberOfRows() == 14

def test_long_instruction_has_tooltip(win):                                      # Focus 5
    win.show()
    assert "Limit your answer" in win.tooltip_for_row(1)

def test_broken_file_shows_error_and_disables_form(win, path):                   # Focus 1
    path.write_text("{", encoding="utf-8")
    win.show()
    assert win.table.numberOfRows() == 0
    assert "decorators.json" in win.status_label.stringValue()
    assert not win.add_button.isEnabled()

def test_copy_selected_uses_clipboard(win, clip):
    win.show()
    win.table.selectRowIndexes_byExtendingSelection_(NSIndexSet.indexSetWithIndex_(0), False)
    win.copy_selected()
    assert clip.texts == ["!oneline "]
```

- [ ] **Step 2: Run to verify failure** — `ImportError: CheatsheetWindow`.
- [ ] **Step 3: Implement `CheatsheetWindow`** (plus `tooltip_for_row(row: int) -> str`, used by the table delegate's tooltip method).
- [ ] **Step 4: Run to verify pass** — `uv run pytest -q` → all PASS.
- [ ] **Step 5: Commit** — `feat: native cheatsheet window with copy and add form`

---

### Task 3: Menu bar app and entry point

**Files:** Create `src/prompt_decorators/menu_bar.py`; Modify `clipboard_hotkey.py`, `main.py`; Tests `tests/test_menu_bar.py`, `tests/test_main.py`

**Interfaces:**
- Consumes: Stage 2 `Expander`, `MacClipboard`, `MacKeyboard`, `handle_hotkey`; `permissions`; Tasks 1–2.
- Produces:
  - `register_hotkey(callback, *, virtual_key: int = kVK_ANSI_E, modifiers: int | None = None) -> object` (None → `cmdKey | shiftKey`); add constants `EXPAND_HOTKEY = (kVK_ANSI_E, cmdKey | shiftKey)`, `CHEATSHEET_HOTKEY = (kVK_ANSI_E, cmdKey | optionKey)`.
  - `class MenuBarApp(user_dir: Path, *, is_trusted=permissions.is_trusted)`: `menu_titles() -> list[str]` (current visible titles, refreshed as on menu open), `show_cheatsheet()`, `open_user_file()` (`open` the JSON with the default app), `start()` (creates status item, registers both hotkeys, shows the startup alert when not trusted); `status_item` attribute.
  - `run_app(user_dir: Path) -> int` — `NSApplication` accessory policy, `MenuBarApp(user_dir).start()`, `AppHelper.runEventLoop()`, return 0.
  - `main`: no arguments → `run_app(user_dir)`; `--expand` unchanged; `--hotkey` removed.

- [ ] **Step 1: Write the failing tests**

```python
def test_menu_titles_when_trusted(tmp_path):
    app = MenuBarApp(tmp_path, is_trusted=lambda: True)
    assert app.menu_titles() == ["Show Cheatsheet", "Open decorators.json", "Quit Prompt Decorators"]

def test_menu_offers_permission_when_untrusted(tmp_path):
    app = MenuBarApp(tmp_path, is_trusted=lambda: False)
    assert "Grant Accessibility Permission…" in app.menu_titles()

def test_status_item_uses_template_symbol(tmp_path):
    app = MenuBarApp(tmp_path, is_trusted=lambda: True)
    app.create_status_item()
    try:
        assert app.status_item.button().image().isTemplate()
    finally:
        NSStatusBar.systemStatusBar().removeStatusItem_(app.status_item)

# tests/test_main.py — replaces test_no_arguments_exits_2
def test_no_arguments_runs_menu_bar_app(tmp_path, monkeypatch):
    called = []
    monkeypatch.setattr("prompt_decorators.menu_bar.run_app", lambda d: called.append(d) or 0)
    assert main([], user_dir=tmp_path) == 0 and called == [tmp_path]
```

(`menu_titles` lists non-separator items only. `create_status_item()` is the part of `start()` that makes the status item and menu; `start()` = `create_status_item()` + hotkeys + alert.)

- [ ] **Step 2: Run to verify failure** — `ModuleNotFoundError: prompt_decorators.menu_bar`.
- [ ] **Step 3: Implement** `register_hotkey` parameters, `MenuBarApp`, `run_app`, `main` change (import `menu_bar` lazily inside `main`).
- [ ] **Step 4: Run to verify pass** — `uv run pytest -q` → all PASS. Smoke: run the app for 2 s with a timer that stops the loop (startup alert path skipped by passing `is_trusted=lambda: True`) → no exception.
- [ ] **Step 5: Commit** — `feat: menu bar app with cheatsheet and startup permission alert`
