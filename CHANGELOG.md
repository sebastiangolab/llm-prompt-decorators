# Changelog

All notable changes to Prompt Decorators are listed here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow
[Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added
- Windows 10 and 11 support: tray app, the same shortcuts with Ctrl, cheatsheet, settings and a zip
  in GitHub Releases.

### Changed
- **Quit Prompt Decorators** in the menu bar no longer shows the ⌘Q shortcut.

## [0.3.0] - 2026-12-12

### Added
- Only one copy of the app runs at a time. Starting a second one, for example `uv run`
  while the downloaded app is open, shows a message and quits.

## [0.2.0] - 2026-12-12

### Added
- Settings window (menu bar → Settings…): change the shortcuts for expanding tags and
  showing the cheatsheet, or reset them. They are saved in `settings.json`.
- Restore the default decorators from Settings, after a confirmation. The current
  `decorators.json` is first saved next to it as a dated backup.
- Editable cheatsheet: double-click a cell to edit it, add a tag with **+ Add Tag**, and
  delete one with the **Delete…** button or the Delete key after a confirmation.
- Copy the selected tag with Cmd+C or the right-click menu. The first row is selected when
  the cheatsheet opens.
- New app icon and menu bar icon: a speech bubble with sparkles.

### Changed
- Tags are recognized only at the start or the end of a prompt, including on their own
  lines at the end. A tag in the middle of the text is left as written.
- The add form in the cheatsheet is replaced by adding and editing rows in the table.
- In terminal apps (Terminal, iTerm2, Ghostty, Warp and others) the hotkey only beeps:
  there Cmd+A selects the whole window, not the input line.

### Fixed
- Pressing the hotkey repeatedly no longer replays every press afterwards.
- With an autocomplete popup open, one press of the hotkey is enough.
- An empty text field gives a single beep instead of three.
- Esc cancels editing a cheatsheet cell instead of beeping.

## [0.1.0] - 2026-12-10

### Added
- Menu bar app that expands `!tags` in the focused text field of any app with
  Cmd+Shift+E and appends their instructions; the clipboard is restored afterwards.
- 14 built-in decorators, stored in an editable `decorators.json` in Application Support.
- Cheatsheet window (Cmd+Option+E) listing the decorators, with copying and adding.
- Accessibility permission prompt and a menu item to grant it.
- `prompt-decorators --expand` command for expanding text from the terminal.
- `.app` builds for Apple Silicon and Intel, published by GitHub Actions on
  version tags.

[Unreleased]: https://github.com/sebastiangolab/llm-prompt-decorators/compare/v0.3.0...HEAD
[0.3.0]: https://github.com/sebastiangolab/llm-prompt-decorators/compare/v0.2.0...v0.3.0
[0.2.0]: https://github.com/sebastiangolab/llm-prompt-decorators/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/sebastiangolab/llm-prompt-decorators/releases/tag/v0.1.0
