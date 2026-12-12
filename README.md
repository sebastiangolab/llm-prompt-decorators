# Prompt Decorators (macOS)

[![Build](https://github.com/sebastiangolab/llm-prompt-decorators/actions/workflows/build-mac.yml/badge.svg)](https://github.com/sebastiangolab/llm-prompt-decorators/actions/workflows/build-mac.yml)
[![Latest release](https://img.shields.io/github/v/release/sebastiangolab/llm-prompt-decorators)](https://github.com/sebastiangolab/llm-prompt-decorators/releases/latest)
![Platform: macOS 12+](https://img.shields.io/badge/platform-macOS%2012%2B-lightgrey)
![Python 3.13](https://img.shields.io/badge/python-3.13-blue)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

<!-- Demo GIF: record ~5 s of typing a prompt with !tags and pressing Cmd+Shift+E,
     save it as docs/demo.gif, then replace this comment with:
     ![Demo](docs/demo.gif)
-->

Control the length, style and form of any LLM's answer with short tags typed straight into
the prompt — in ChatGPT, Claude, a local UI or any other text field on your Mac.

```
!short !nofluff How does indexing work in a database?
```

Press **Cmd+Shift+E** and the field becomes:

```
How does indexing work in a database?

Limit your answer to at most 3 short sentences. Get straight to the point, skip the introduction and conclusion.
Start directly with the actual answer in the first word. Completely remove greetings, introductions, filler and summaries.
```

The app lives in the menu bar (no Dock icon) and works in any app, independent of each
platform's own settings.

## Install

### Download the app

1. Download the zip for your Mac from **Releases**:
   - `PromptDecorators-macOS-arm64.zip` — Apple Silicon (M1/M2/M3/M4…)
   - `PromptDecorators-macOS-x86_64.zip` — Intel
2. Unzip it and move `PromptDecorators.app` to `Applications`.
3. The app is not notarized by Apple, so macOS blocks the first launch. Double-click it
   once and close the warning, then open **System Settings → Privacy & Security**, scroll
   down, click **Open Anyway** next to *PromptDecorators* and confirm with your password.
   Alternatively, before the first launch run:
   ```sh
   xattr -dr com.apple.quarantine /Applications/PromptDecorators.app
   ```
4. Grant Accessibility permission when asked (see [Permissions](#permissions)).

### Update

1. Quit the running app: menu bar icon → **Quit Prompt Decorators**.
2. Download the new zip from **Releases** and replace `PromptDecorators.app` in
   `Applications` with the new one. See [CHANGELOG.md](CHANGELOG.md) for what changed.
3. The new download is blocked on first launch again, the same way as at install
   (step 3 above).
4. **Allow it again in Accessibility.** macOS may treat the new version as a different app,
   so the permission alert appears even though the switch for *PromptDecorators* looks on.
   Toggling the switch does not help: open **System Settings → Privacy & Security →
   Accessibility**, select *PromptDecorators*, click **−** to remove it, then start the app
   and allow it again.

Your decorators and settings stay as they were: they live in
`~/Library/Application Support/PromptDecorators/`, not inside the app.

### Run from source (developers)

Requires [uv](https://docs.astral.sh/uv/). uv downloads the pinned Python (3.13) itself.

```sh
git clone <this repository>
cd llm-prompt-decorators
uv run prompt-decorators
```

## Use

| Action | How |
|---|---|
| Expand the tags in the focused text field | **Cmd+Shift+E** |
| Show the cheatsheet (list, copy, add, edit or delete decorators) | **Cmd+Option+E** or menu bar icon → *Show Cheatsheet* |
| Edit the decorators file in a text editor | menu bar icon → *Open decorators.json* |
| Change the shortcuts, restore the default decorators | menu bar icon → *Settings…* |
| Quit | menu bar icon → *Quit Prompt Decorators* |

Put tags at the start or the end of the prompt (or both), on the same line or on their own
lines, and combine them freely: `!short Explain DNS !table`. A tag in the middle of the
text is left as written, and so are `Hello!`, `a!b` and an unknown `!foo`, which also ends
a group of tags. Your clipboard is restored
after each expansion. A beep means nothing was expanded (empty field, no text, a broken
`decorators.json`, or missing permission).

Only one copy of the app runs at a time. Starting a second one (for example `uv run` while
the downloaded app is open) shows a message and quits; the first copy keeps running.

From the terminal you can also expand text without the app:

```sh
printf '!short What is DNS?' | uv run prompt-decorators --expand
```

## Built-in decorators

| Tag | What it asks for |
|---|---|
| `!oneline` | Exactly one sentence |
| `!short` | At most 3 sentences |
| `!tldr` | Short summary of conclusions |
| `!deep` | Exhaustive analysis |
| `!bullets` | Bulleted list only |
| `!steps` | Step-by-step instructions |
| `!table` | Markdown table |
| `!code` | Code block only |
| `!eli5` | Simple explanation with an analogy |
| `!expert` | Senior level |
| `!proscons` | Pros and cons |
| `!nofluff` | No intros or pleasantries |
| `!critique` | Critical review of an idea |
| `!ask` | Ask about missing information |

## Your own decorators

In the cheatsheet click **+ Add Tag**, double-click any cell to edit it, and copy a tag
with Cmd+C or the right-click menu. Select a tag and press Delete (or use **Delete…**) to
remove it after a confirmation. Or edit the file directly:

```
~/Library/Application Support/PromptDecorators/decorators.json
```

```json
{
  "prefix": "!",
  "decorators": {
    "haiku": {
      "description": "Answer as a haiku",
      "instruction": "Answer as a single haiku."
    }
  }
}
```

The file is created from the built-in defaults on first run and is never overwritten by
updates. Changes apply on the next Cmd+Shift+E — no restart needed. To use another prefix
(e.g. `;`), change `"prefix"`; decorator names stay the same.

To start over, open **Settings… → Restore Default Decorators…**. After you confirm, the
current file is saved next to it as `decorators.backup-<date>-<time>.json` and replaced with
the built-in set.

## Shortcuts

Both shortcuts can be changed in **Settings…**: click a shortcut, press the new combination
(it must include Cmd, Control or Option), or press Esc to cancel. **Reset Shortcuts** brings
back Cmd+Shift+E and Cmd+Option+E. They are stored in `settings.json` next to
`decorators.json`, so restoring the default decorators keeps them.

## Permissions

macOS must allow the app to send the select-all / copy / paste keystrokes:
**System Settings → Privacy & Security → Accessibility**.

- **The `.app`:** enable *PromptDecorators*. The app offers to open this pane at startup.
- **From source (`uv run`):** enable the **terminal app** you run it from (Terminal,
  iTerm2, VS Code…), not Python.
- **After updating the `.app`** macOS may treat the new build as a different app (it is
  signed ad hoc, not with a developer certificate), so the permission has to be given
  again. See [Update](#update), step 4.

No Input Monitoring permission is needed: the hotkey is registered with the system's
hotkey API, not by watching every keystroke.

## How it works

```
Cmd+Shift+E
  → save the clipboard
  → Cmd+A, Cmd+C            (select and copy the field's text)
  → find !tags, remove them, append their instructions after a blank line
  → Cmd+V                   (paste the result over the selection)
  → restore the clipboard
```

No pop-ups appear while you type, so focus is never stolen from browsers or editors.

## Known limitations

- **Whole field:** Cmd+A selects everything in the focused field. In code editors that is
  the whole file — use the hotkey in chat or prompt fields. Undo with Cmd+Z.
- **Terminals:** in Terminal, iTerm2, Ghostty, Warp, kitty, Alacritty, WezTerm and similar
  apps the hotkey only beeps. There Cmd+A selects the whole window, not your input line, so
  CLI tools like Claude Code in a terminal are not supported. In Claude Code's input in the
  desktop app or an IDE, put tags at the end: a `!` at the start switches it to shell mode.
- **Hotkey clash:** while the app runs, its shortcuts belong to it (e.g. with the default
  Cmd+Shift+E, VS Code's *Show Explorer* stops working). Pick another one in *Settings…*;
  the app cannot tell whether another app already uses a combination.
- **Keyboard layouts:** QWERTY, QWERTZ and Polish layouts work. AZERTY and Dvorak are not
  supported (the synthetic Cmd+A would arrive as a different shortcut).
- **Slow apps:** the app waits up to 2 s for the copy and 0.8 s before restoring the
  clipboard. A very busy app can still paste the old clipboard; undo with Cmd+Z.

## Development

```sh
uv sync --group dev        # dependencies incl. pytest and PyInstaller
uv run pytest              # tests
scripts/build_app.sh       # dist/PromptDecorators.app + dist/PromptDecorators-macOS-<arch>.zip
dist/PromptDecorators.app/Contents/MacOS/PromptDecorators --check   # smoke-test the bundle
```

| Path | Role |
|---|---|
| `src/prompt_decorators/parser.py` | Finds `!tags`, removes them, appends instructions |
| `src/prompt_decorators/config.py` | Decorator file: defaults, user copy, load/save |
| `src/prompt_decorators/clipboard_hotkey.py` | Hotkey, clipboard snapshot/restore, synthetic keys |
| `src/prompt_decorators/permissions.py` | Accessibility check |
| `src/prompt_decorators/menu_bar.py` | Menu bar icon, menu, startup alert |
| `src/prompt_decorators/cheatsheet_window.py` | Cheatsheet window: editable table of decorators |
| `src/prompt_decorators/settings.py` | Shortcut settings: defaults, load/save, validation |
| `src/prompt_decorators/settings_window.py` | Settings window: shortcut recorder, restore defaults |
| `packaging/PromptDecorators.spec` | PyInstaller bundle (`LSUIElement`, bundled defaults, icon) |
| `src/prompt_decorators/icons.py` | Speech bubble and sparkle shapes; the menu bar icon |
| `scripts/make_icon.py` | Draws the app icon and writes `packaging/AppIcon.icns` |
| `.github/workflows/build-mac.yml` | Tests + builds for arm64 and Intel; releases on `v*` tags |

### Releasing

1. In `CHANGELOG.md`, move the entries under *Unreleased* to a new version heading with
   today's date, and update the compare links at the bottom.
2. Bump `version` in `pyproject.toml` (the only place it is stored) and refresh the
   lockfile.
3. Commit and push, and only then tag. The build fails if the tag does not match the
   version in `pyproject.toml`.

```sh
uv lock
git commit -am "chore: release 0.2.1"
git push origin main
git tag v0.2.1 && git push origin v0.2.1
```

GitHub Actions tests and builds both architectures and attaches the two zips to a new
GitHub Release.

## License

[MIT](LICENSE)
