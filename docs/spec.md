# LLM Prompt Decorators (macOS) — Specification

English version of the original technical plan, which was written in Polish. Where this
document's **Decisions** section conflicts with the original plan, the Decisions section wins.

## 1. Goal

A lightweight background tool for macOS that lets the user control the length, style and
form of any LLM's answer with short tags typed directly into a text field
(e.g. `!oneline`, `!short`, `!bullets`).

It is independent of any particular platform's settings (ChatGPT, Claude, local UIs) and
works in any text field in the system, using a global keyboard shortcut and the system
clipboard.

| Area | Decision |
|---|---|
| Target platform | macOS and Windows 10/11 (x64); see docs/superpowers/specs/2026-12-18-windows-support-design.md |
| App form | Background app with a menu bar icon, no Dock icon (`LSUIElement = true`). |
| Environment | Packages managed by `uv` (`pyproject.toml` + `uv.lock`). No containers (the tool needs direct access to the desktop, clipboard and macOS permissions). |
| Distribution | One codebase, two ways to run: from the terminal with `uv` (developers), and a ready `.app` built by GitHub Actions and published in GitHub Releases. |
| Prefix and syntax | Default prefix `!` (configurable; avoids clashing with `@` in chats and IDEs). Tags are removed from the text and their instructions are appended at the end of the prompt after a blank line, with no artificial headers. |
| Combining tags | Any number of decorators can be combined in one prompt; the parser does not block conflicting tags (the user is responsible). |
| Managing tags | A JSON file is the source of truth, plus a cheatsheet window (opened by shortcut or from the menu bar) with copy buttons and a form for adding new decorators. |

## 2. Flow

The app does **not** show automatic pop-ups while typing, to avoid focus-stealing problems
in browsers and editors. It relies on two predictable actions:

1. **Expand shortcut** (e.g. `Cmd+Shift+E`): in the active text field the app simulates
   select-all (`Cmd+A`) and copy (`Cmd+C`), parses the text for defined `!name` tags,
   removes them from the question, appends their instructions at the end after a blank
   line, then pastes the result (`Cmd+V`).
2. **Cheatsheet / editor window** (shortcut or menu bar icon): lists the available
   decorators with quick copy of a tag, and a form for adding custom definitions to the
   JSON file.

### Example

Typed by the user:

```
!short !nofluff How does indexing work in a database?
```

After the expand shortcut (pasted back into the field):

```
How does indexing work in a database?

Limit your answer to at most 3 short sentences. Get straight to the point, skip the introduction and conclusion.
Start directly with the actual answer in the first word. Completely remove greetings, introductions, filler and summaries.
```

## 3. Architecture and file layout

One repository and one entry point that behaves the same when run from source and when
packaged as `PromptDecorators.app`.

```
llm-prompt-decorators/
├── .github/workflows/build-mac.yml   # Builds the .app (uv + PyInstaller) and publishes a Release
├── src/prompt_decorators/
│   ├── __init__.py
│   ├── main.py               # Entry point: script vs frozen (.app) mode, starts the menu bar
│   ├── config.py             # Paths (repo vs Application Support), "!" prefix, JSON read/write
│   ├── parser.py             # Finds !name tags, cleans the text, appends instructions
│   ├── permissions.py        # macOS Accessibility permission check
│   ├── clipboard_hotkey.py   # Global shortcuts and clipboard handling (Cmd+A/C/V)
│   ├── menu_bar.py           # Menu bar icon (rumps / PyObjC)
│   ├── cheatsheet_window.py  # Cheatsheet window: list + "add decorator" form
│   └── assets/
│       ├── decorators.default.json
│       └── tray_icon.png
├── pyproject.toml            # Project config, dependencies, dev group (pyinstaller)
├── uv.lock
├── .gitignore
├── LICENSE
└── README.md                 # Quick start (uv), downloading the .app, permissions, flow
```

### User data vs bundled resources

- **Prefix:** stored in the app configuration as `"prefix": "!"`. JSON keys stay clean
  (e.g. `"short"`, `"table"`), so changing the prefix later needs no edits to decorator
  definitions.
- **Default resources:** `decorators.default.json` is in the repository and bundled inside
  the `.app` (read via `sys._MEIPASS` when frozen, or relative to the package directory
  when run from the terminal).
- **User data:** on first run the app copies the default file to
  `~/Library/Application Support/PromptDecorators/decorators.json`. Decorators added
  through the form are saved there, so code updates or a new `.app` version never
  overwrite the user's configuration.

## 4. Default decorators (`decorators.default.json`)

| Tag | Short description | Instruction appended at the end |
|---|---|---|
| `!oneline` | Exactly one sentence | Answer in exactly one concise sentence. No introduction, no context and no summary. |
| `!short` | At most 3 sentences | Limit your answer to at most 3 short sentences. Get straight to the point, skip the introduction and conclusion. |
| `!tldr` | Short summary of conclusions | Give only the key takeaway in 2-3 short sentences (TL;DR). Skip background, examples and digressions. |
| `!deep` | Exhaustive analysis | Explain the topic in depth and exhaustively. Cover how it works, edge cases, pros and cons, and concrete examples. |
| `!bullets` | Bulleted list only | Present the answer only as a bulleted list (at most 7 points, each at most 15 words). No text before or after the list. |
| `!steps` | Step-by-step instructions | Write the answer as numbered step-by-step instructions. Each step must be a concrete action to perform, without unnecessary descriptions. |
| `!table` | Markdown table | Present the answer only as a clear Markdown table. Do not add any text before or after the table. |
| `!code` | Code block only | Provide only a working code block. Do not add any text, introduction or explanation before or after the code. |
| `!eli5` | Simple explanation with an analogy | Explain this in simple, non-technical language so that someone with no knowledge of the topic would understand it. Use one short analogy from everyday life. |
| `!expert` | Senior level | Answer at an expert level. Skip the basics, use precise technical terminology and focus on nuances and best practices. |
| `!proscons` | Pros and cons | List only the main advantages (Pros) and disadvantages/risks (Cons) as two short bulleted lists. No introduction or summary. |
| `!nofluff` | No intros or pleasantries | Start directly with the actual answer in the first word. Completely remove greetings, introductions, filler and summaries. |
| `!critique` | Critical review of an idea | Evaluate this critically like a skeptical reviewer. Point out logical gaps, hidden risks and weak points, and propose concrete improvements. |
| `!ask` | Ask about missing information | Before giving a full answer, ask at most 3 short, key clarifying questions if you are missing important information. |

## 5. macOS requirements, packaging and CI/CD

### Accessibility permission

macOS requires explicit user consent for listening to global shortcuts and simulating
keyboard events (`Cmd+A/C/V`). At startup `permissions.py` checks whether the process is
trusted (`AXIsProcessTrusted`). If not, the app shows a message with a button that opens
the right Settings pane:

```
open "x-apple.systempreferences:com.apple.preference.security?Privacy_Accessibility"
```

In development mode (`uv run` from a terminal) the **terminal app** (Terminal, iTerm2,
VS Code…) needs the permission. When running the `.app`, `PromptDecorators.app` itself
gets it.

### Building the .app and GitHub Actions

PyInstaller, run inside the `uv` environment with `--windowed` (no console window), a
fixed `CFBundleIdentifier`, and `LSUIElement = True` in `Info.plist` (no Dock icon).

`.github/workflows/build-mac.yml` runs when a version tag (e.g. `v1.0.0`) is pushed:

1. Set up the runner with `astral-sh/setup-uv`.
2. Sync dependencies from `uv.lock` (`uv sync --group dev`).
3. Build `PromptDecorators.app` with `uv run pyinstaller`, bundling the icons and
   `decorators.default.json`.
4. Zip the app and publish it to GitHub Releases.

## 6. Implementation stages

| Stage | Scope | Result |
|---|---|---|
| 1 | Core logic and uv setup (`pyproject.toml`, `parser.py`, `config.py`) | uv environment, loading decorators, detecting `!name` tags, building the prompt without headers, copying the file to Application Support. |
| 2 | Global shortcuts and clipboard (`clipboard_hotkey.py`, `permissions.py`) | Working expansion via Cmd+A/C/V with safe clipboard restore, and detection of missing Accessibility permission. |
| 3 | Menu bar icon and cheatsheet window (`menu_bar.py`, `cheatsheet_window.py`) | App running in the background in the menu bar, decorator list preview, one-click copy, form for adding new tags. |
| 4 | `.app` packaging and GitHub Actions pipeline | PyInstaller config (`LSUIElement`), GitHub repo with README (uv and .app instructions), automatic `.zip` builds to Releases. |

## Decisions (2026-12-10)

These override the original where they differ.

1. **Cheatsheet window uses native PyObjC/AppKit**, not tkinter. `rumps` and `tkinter`
   both need the main thread's run loop on macOS and conflict in one process.
2. **Release builds for both arm64 and Intel (x86_64)**: two runners, two zips
   (`macos-latest` alone is arm64-only and would not run on Intel Macs).
3. **Everything in English**: code, comments, README and the default decorator
   instructions (section 4 above is the English source of truth).
4. **Git repository** initialised on branch `main`.

## Known limitations (ruled in Stage 2; to be documented in the README)

- **Cmd+A scope:** the hotkey expands the whole content of the focused field. In code
  editors (VS Code etc.) that is the whole file — use it in chat/prompt fields.
- **Hotkey clash:** `Cmd+Shift+E` is taken globally while the app runs (e.g. VS Code's
  Explorer shortcut stops working).
- **Keyboard layouts:** synthetic keys use ANSI key codes; QWERTY/QWERTZ/Polish work.
  AZERTY/Dvorak are not supported (on AZERTY Cmd+A would arrive as Cmd+Q).
- **Timing:** the app waits up to 2 s for the copy and 0.8 s before restoring the
  clipboard after paste; a very slow app may still paste the old clipboard (undo with Cmd+Z).

## Open points to settle in the stage plans

Found during analysis; each stage plan must rule on them.

- **Stage 1 — tag matching:** match `!name` only at the start of the text or after
  whitespace, and only for keys defined in the JSON; leave unknown tags (`!foo`),
  `Hello!` and `!important` untouched; deduplicate repeated tags; keep the order typed.
- **Stage 1 — entry point:** `uv run python src/.../main.py` breaks package imports; use a
  `[project.scripts]` entry point or `python -m prompt_decorators`.
- **Stage 1 — Python version:** pin a `uv`-managed version that PyInstaller and PyObjC
  support (the system has 3.15).
- **Stage 2 — hotkey library:** `pynput` vs PyObjC/Quartz event taps; listening may also
  need the **Input Monitoring** permission.
- **Stage 2 — held modifiers:** when the hotkey fires, Cmd+Shift are still held; synthetic
  key events must set explicit modifier flags. Wait for the copy using the pasteboard's
  `changeCount`, not fixed sleeps.
- **Stage 2 — Cmd+A scope:** in code editors Cmd+A selects the whole file; document it or
  expand only the existing selection when there is one.
- **Stage 4 — signing:** an unsigned or ad-hoc-signed `.app` triggers Gatekeeper, and the
  Accessibility permission may reset after each update; document in the README.
