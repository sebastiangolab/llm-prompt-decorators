import pytest
from AppKit import NSApplication
from Foundation import NSIndexSet

from prompt_decorators.cheatsheet_window import CheatsheetModel, CheatsheetWindow
from prompt_decorators.config import ensure_user_file


class FakeClip:
    def __init__(self):
        self.texts = []

    def set_text(self, text):
        self.texts.append(text)


@pytest.fixture(scope="module", autouse=True)
def app():
    return NSApplication.sharedApplication()


@pytest.fixture
def path(tmp_path):
    return ensure_user_file(tmp_path)


@pytest.fixture
def clip():
    return FakeClip()


@pytest.fixture
def win(path, clip):
    w = CheatsheetWindow(CheatsheetModel(path, clip))
    yield w
    if w.window is not None:
        w.window.orderOut_(None)


def test_table_shows_all_rows(win):
    win.show()
    assert win.table.numberOfRows() == 14


def test_show_twice_reuses_one_window(win):
    win.show()
    first = win.window
    win.show()
    assert win.window is first and win.table.numberOfRows() == 14


def test_submit_adds_row_and_clears_form(win):
    win.show()
    win.name_field.setStringValue_("haiku")
    win.description_field.setStringValue_("d")
    win.instruction_field.setStringValue_("Answer as a haiku.")
    win.submit()
    assert win.table.numberOfRows() == 15
    assert win.name_field.stringValue() == "" and "!haiku" in win.status_label.stringValue()


def test_submit_error_is_shown_and_fields_kept(win):
    win.show()
    win.name_field.setStringValue_("short")
    win.instruction_field.setStringValue_("x")
    win.submit()
    assert "already exists" in win.status_label.stringValue()
    assert win.name_field.stringValue() == "short" and win.table.numberOfRows() == 14


def test_long_instruction_has_tooltip(win):
    win.show()
    assert "Limit your answer" in win.tooltip_for_row(1)


def test_broken_file_shows_error_and_disables_form(win, path):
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
    assert "!oneline" in win.status_label.stringValue()
