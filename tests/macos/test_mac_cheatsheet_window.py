import pytest
from AppKit import NSApplication
from Foundation import NSIndexSet

from prompt_decorators.cheatsheet_model import CheatsheetModel
from prompt_decorators.macos.cheatsheet_window import CheatsheetWindow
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
def confirms():
    return []          # each entry: the question asked; the answer comes from `answer`


@pytest.fixture
def win(path, clip, confirms):
    answer = {"yes": True}

    def confirm(question):
        confirms.append(question)
        return answer["yes"]

    w = CheatsheetWindow(CheatsheetModel(path, clip), confirm=confirm)
    w.answer = answer
    yield w
    if w.window is not None:
        w.window.orderOut_(None)


def _select(win, row):
    win.table.selectRowIndexes_byExtendingSelection_(NSIndexSet.indexSetWithIndex_(row), False)


def _column(win, ident):
    return win.table.tableColumnWithIdentifier_(ident)


def test_table_shows_all_rows(win):
    win.show()
    assert win.table.numberOfRows() == 14


def test_show_twice_reuses_one_window(win):
    win.show()
    first = win.window
    win.show()
    assert win.window is first and win.table.numberOfRows() == 14


def test_first_row_is_selected_on_show(win):
    win.show()
    assert win.table.selectedRow() == 0


def test_all_columns_are_editable_and_double_click_does_not_copy(win, clip):
    win.show()
    assert all(c.isEditable() for c in win.table.tableColumns())
    assert win.table.doubleAction() is None


def test_editing_a_cell_saves_it(win, path):
    win.show()
    win.bridge.tableView_setObjectValue_forTableColumn_row_(
        win.table, "Be brief.", _column(win, "instruction"), 1)
    assert win.model.rows[1].instruction == "Be brief."
    assert "Saved" in win.status_label.stringValue()


def test_editing_error_is_shown_and_value_reverts(win):
    win.show()
    win.bridge.tableView_setObjectValue_forTableColumn_row_(win.table, "tldr", _column(win, "tag"), 1)
    assert "already exists" in win.status_label.stringValue()
    assert win.model.rows[1].tag == "!short"


def test_add_tag_appends_an_empty_row_and_selects_it(win):
    win.show()
    win.add_tag()
    assert win.table.numberOfRows() == 15 and win.table.selectedRow() == 14
    assert "instruction" in win.status_label.stringValue()


def test_add_tag_row_is_saved_when_complete(win):
    win.show()
    win.add_tag()
    for ident, value in (("tag", "haiku"), ("instruction", "Answer as a haiku.")):
        win.bridge.tableView_setObjectValue_forTableColumn_row_(win.table, value, _column(win, ident), 14)
    assert win.model.rows[14].tag == "!haiku" and not win.model.is_draft(14)
    assert "!haiku" in win.status_label.stringValue()


def test_empty_draft_is_dropped_when_selection_moves_away(win):
    win.show()
    win.add_tag()
    _select(win, 0)
    assert win.table.numberOfRows() == 14


def test_delete_asks_first_and_can_be_cancelled(win, confirms):
    win.show()
    _select(win, 1)
    win.answer["yes"] = False
    win.delete_selected()
    assert win.table.numberOfRows() == 14 and "!short" in confirms[0]
    win.answer["yes"] = True
    win.delete_selected()
    assert win.table.numberOfRows() == 13 and "!short" not in [r.tag for r in win.model.rows]


def test_long_instruction_has_tooltip(win):
    win.show()
    assert "Limit your answer" in win.tooltip_for_row(1)


def test_broken_file_shows_error_and_disables_add(win, path):
    path.write_text("{", encoding="utf-8")
    win.show()
    assert win.table.numberOfRows() == 0
    assert "decorators.json" in win.status_label.stringValue()
    assert not win.add_button.isEnabled()


def test_copy_selected_uses_clipboard(win, clip):
    win.show()
    _select(win, 0)
    win.copy_selected()
    assert clip.texts == ["!oneline "]
    assert "!oneline" in win.status_label.stringValue()


def test_cmd_c_in_the_table_copies_the_selected_tag(win, clip):
    win.show()
    _select(win, 1)
    assert win.table.respondsToSelector_("copy:")
    win.table.copy_(None)
    assert clip.texts == ["!short "]


def test_context_menu_acts_on_the_clicked_row(win, clip):
    win.show()
    titles = [str(i.title()) for i in win.table.menu().itemArray() if not i.isSeparatorItem()]
    assert titles == ["Copy Tag", "Delete…"]


def _key(code, chars):
    from AppKit import NSEvent, NSEventTypeKeyDown
    return NSEvent.keyEventWithType_location_modifierFlags_timestamp_windowNumber_context_characters_charactersIgnoringModifiers_isARepeat_keyCode_(
        NSEventTypeKeyDown, (0, 0), 0, 0, 0, None, chars, chars, False, code)


@pytest.mark.parametrize("code,chars", [(51, "\x7f"), (117, "")])   # ⌫ and forward delete
def test_delete_key_deletes_the_selected_tag_after_confirming(win, confirms, code, chars):
    win.show()
    _select(win, 1)
    win.answer["yes"] = False
    win.table.keyDown_(_key(code, chars))
    assert confirms == ["Delete !short?"] and win.table.numberOfRows() == 14
    win.answer["yes"] = True
    win.table.keyDown_(_key(code, chars))
    assert win.table.numberOfRows() == 13 and "!short" not in [r.tag for r in win.model.rows]


def test_other_keys_still_reach_the_table(win, confirms):
    win.show()
    _select(win, 1)
    win.table.keyDown_(_key(125, ""))   # down arrow moves the selection
    assert confirms == [] and win.table.selectedRow() == 2


def test_esc_cancels_editing_a_cell_without_beeping(win):
    win.show()
    win.table.editColumn_row_withEvent_select_(1, 1, None, True)
    editor = win.window.fieldEditor_forObject_(True, win.table)
    editor.setString_("half-typed")
    handled = win.bridge.control_textView_doCommandBySelector_(win.table, editor, "cancelOperation:")
    assert handled                                   # handled: no beep
    assert win.table.editedRow() == -1
    assert win.model.rows[1].description == "At most 3 sentences"


def test_esc_on_a_new_empty_row_removes_it(win):
    win.show()
    win.add_tag()
    editor = win.window.fieldEditor_forObject_(True, win.table)
    assert win.bridge.control_textView_doCommandBySelector_(win.table, editor, "cancelOperation:")
    assert win.table.numberOfRows() == 14


def test_other_editing_commands_are_left_to_the_table(win):
    win.show()
    win.table.editColumn_row_withEvent_select_(1, 1, None, True)
    editor = win.window.fieldEditor_forObject_(True, win.table)
    assert not win.bridge.control_textView_doCommandBySelector_(win.table, editor, "insertTab:")
