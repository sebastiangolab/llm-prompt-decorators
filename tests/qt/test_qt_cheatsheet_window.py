import pytest
from PySide6.QtCore import QItemSelectionModel, Qt, qInstallMessageHandler
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QAbstractItemView, QApplication

from prompt_decorators.cheatsheet_model import CheatsheetModel
from prompt_decorators.config import ensure_user_file
from prompt_decorators.qt.cheatsheet_window import CheatsheetWindow


class FakeClip:
    def __init__(self):
        self.texts = []

    def set_text(self, text):
        self.texts.append(text)


@pytest.fixture(scope="module", autouse=True)
def app():
    return QApplication.instance() or QApplication([])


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
        w.window.close()


@pytest.fixture
def qt_messages():
    messages = []
    previous = qInstallMessageHandler(lambda mode, context, text: messages.append(text))
    yield messages
    qInstallMessageHandler(previous)


def _rows(win):
    return win.table.model().rowCount()


def _selected(win):
    rows = win.table.selectionModel().selectedRows()
    return rows[0].row() if rows else -1


def _select(win, row):
    index = win.table.model().index(row, 0)
    win.table.selectionModel().setCurrentIndex(
        index, QItemSelectionModel.SelectionFlag.ClearAndSelect | QItemSelectionModel.SelectionFlag.Rows)


def _set(win, row, column, value):
    model = win.table.model()
    model.setData(model.index(row, column), value)


def _open_editor(win, row, column):
    index = win.table.model().index(row, column)
    win.table.setCurrentIndex(index)
    win.table.edit(index)
    return win.table.indexWidget(index)


TAG, DESCRIPTION, INSTRUCTION = 0, 1, 2


def test_window_size_and_title(win):
    win.show()
    assert win.window.windowTitle() == "Prompt Decorators"
    assert (win.window.width(), win.window.height()) == (720, 480)
    assert (win.window.minimumWidth(), win.window.minimumHeight()) == (560, 300)
    model = win.table.model()
    assert [model.headerData(c, Qt.Orientation.Horizontal) for c in range(3)] == \
        ["Tag", "Description", "Instruction"]


def test_table_shows_all_rows(win):
    win.show()
    assert _rows(win) == 14


def test_show_twice_reuses_one_window(win):
    win.show()
    first = win.window
    win.show()
    assert win.window is first and _rows(win) == 14


def test_first_row_is_selected_on_show(win):
    win.show()
    assert _selected(win) == 0


def test_all_columns_are_editable_and_double_click_does_not_copy(win, clip):
    win.show()
    model = win.table.model()
    assert all(model.flags(model.index(0, c)) & Qt.ItemFlag.ItemIsEditable for c in range(3))
    triggers = QAbstractItemView.EditTrigger
    assert win.table.editTriggers() == triggers.DoubleClicked | triggers.EditKeyPressed
    assert clip.texts == []


def test_editing_a_cell_saves_it(win, path):
    win.show()
    _set(win, 1, INSTRUCTION, "Be brief.")
    assert win.model.rows[1].instruction == "Be brief."
    assert "Saved" in win.status_label.text()


def test_typing_in_a_cell_and_pressing_enter_saves_it(win, qt_messages):
    win.show()
    editor = _open_editor(win, 1, DESCRIPTION)
    editor.setText("Very short")
    QTest.keyClick(editor, Qt.Key.Key_Return)
    QApplication.processEvents()
    assert win.model.rows[1].description == "Very short"
    assert "Saved !short" in win.status_label.text()
    assert win.table.state() != QAbstractItemView.State.EditingState
    assert not [m for m in qt_messages if "editor" in m.lower()]


def test_editing_error_is_shown_and_value_reverts(win):
    win.show()
    _set(win, 1, TAG, "tldr")
    assert "already exists" in win.status_label.text()
    assert win.model.rows[1].tag == "!short"


def test_add_tag_appends_an_empty_row_and_selects_it(win):
    win.show()
    win.add_tag()
    assert _rows(win) == 15 and _selected(win) == 14
    assert win.table.state() == QAbstractItemView.State.EditingState
    assert "instruction" in win.status_label.text()


def test_add_tag_row_is_saved_when_complete(win):
    win.show()
    win.add_tag()
    _set(win, 14, TAG, "haiku")
    _set(win, 14, INSTRUCTION, "Answer as a haiku.")
    assert win.model.rows[14].tag == "!haiku" and not win.model.is_draft(14)
    assert "!haiku" in win.status_label.text()


def test_empty_draft_is_dropped_when_selection_moves_away(win):
    win.show()
    win.add_tag()
    _select(win, 0)
    assert _rows(win) == 14


def test_delete_asks_first_and_can_be_cancelled(win, confirms):
    win.show()
    _select(win, 1)
    win.answer["yes"] = False
    win.delete_selected()
    assert _rows(win) == 14 and "!short" in confirms[0]
    win.answer["yes"] = True
    win.delete_selected()
    assert _rows(win) == 13 and "!short" not in [r.tag for r in win.model.rows]


def test_long_instruction_has_tooltip(win):
    win.show()
    assert "Limit your answer" in win.tooltip_for_row(1)
    model = win.table.model()
    assert "Limit your answer" in model.data(model.index(1, TAG), Qt.ItemDataRole.ToolTipRole)


def test_broken_file_shows_error_and_disables_add(win, path):
    path.write_text("{", encoding="utf-8")
    win.show()
    assert _rows(win) == 0
    assert "decorators.json" in win.status_label.text()
    assert not win.add_button.isEnabled()


def test_copy_selected_uses_clipboard(win, clip):
    win.show()
    _select(win, 0)
    win.copy_selected()
    assert clip.texts == ["!oneline "]
    assert "!oneline" in win.status_label.text()


def test_ctrl_c_in_the_table_copies_the_selected_tag(win, clip):
    win.show()
    _select(win, 1)
    QTest.keyClick(win.table, Qt.Key.Key_C, Qt.KeyboardModifier.ControlModifier)
    assert clip.texts == ["!short "]


def test_context_menu_acts_on_the_clicked_row(win, clip, confirms):
    win.show()
    menu = win._context_menu(1)
    actions = [a for a in menu.actions() if not a.isSeparator()]
    assert [a.text() for a in actions] == ["Copy Tag", "Delete…"]
    assert _selected(win) == 1
    actions[0].trigger()
    assert clip.texts == ["!short "]
    actions[1].trigger()
    assert confirms == ["Delete !short?"] and _rows(win) == 13


def test_delete_key_deletes_the_selected_tag_after_confirming(win, confirms):
    win.show()
    _select(win, 1)
    win.answer["yes"] = False
    QTest.keyClick(win.table, Qt.Key.Key_Delete)
    assert confirms == ["Delete !short?"] and _rows(win) == 14
    win.answer["yes"] = True
    QTest.keyClick(win.table, Qt.Key.Key_Delete)
    assert _rows(win) == 13 and "!short" not in [r.tag for r in win.model.rows]


def test_backspace_does_not_delete(win, confirms):
    win.show()
    _select(win, 1)
    QTest.keyClick(win.table, Qt.Key.Key_Backspace)
    assert confirms == [] and _rows(win) == 14


def test_other_keys_still_reach_the_table(win, confirms):
    win.show()
    _select(win, 1)
    QTest.keyClick(win.table, Qt.Key.Key_Down)
    assert confirms == [] and _selected(win) == 2


def test_f2_starts_editing(win):
    win.show()
    _select(win, 1)
    QTest.keyClick(win.table, Qt.Key.Key_F2)
    assert win.table.state() == QAbstractItemView.State.EditingState


def test_esc_cancels_editing_a_cell(win):
    win.show()
    editor = _open_editor(win, 1, DESCRIPTION)
    editor.setText("half-typed")
    QTest.keyClick(editor, Qt.Key.Key_Escape)
    assert win.table.state() != QAbstractItemView.State.EditingState
    assert win.model.rows[1].description == "At most 3 sentences"


def test_esc_on_a_new_empty_row_removes_it(win):
    win.show()
    win.add_tag()
    editor = win.table.indexWidget(win.table.model().index(14, TAG))
    QTest.keyClick(editor, Qt.Key.Key_Escape)
    assert _rows(win) == 14


def test_show_brings_back_a_minimized_window(win):
    win.show()
    win.window.showMinimized()
    win.show()
    assert not win.window.isMinimized()
