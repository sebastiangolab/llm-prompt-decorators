import pytest

from prompt_decorators.cheatsheet_model import CheatsheetModel, Row
from prompt_decorators.config import add_decorator, ensure_user_file, load_config, save_config


class FakeClip:
    def __init__(self):
        self.texts = []

    def set_text(self, text):
        self.texts.append(text)


@pytest.fixture
def path(tmp_path):
    return ensure_user_file(tmp_path)


@pytest.fixture
def clip():
    return FakeClip()


@pytest.fixture
def model(path, clip):
    m = CheatsheetModel(path, clip)
    m.reload()
    return m


def test_rows_list_default_decorators_with_prefix(model):
    assert len(model.rows) == 14
    assert model.rows[1] == Row(
        "!short", "At most 3 sentences",
        "Limit your answer to at most 3 short sentences. Get straight to the point, skip the introduction and conclusion.")


def test_copy_tag_writes_tag_and_space(model, clip):
    assert model.copy_tag(1) == "!short "
    assert clip.texts == ["!short "]


def test_add_persists_and_shows_new_row(model, path):
    assert model.add("haiku", "Haiku form", "Answer as a haiku.") is None
    assert model.rows[-1] == Row("!haiku", "Haiku form", "Answer as a haiku.")
    assert "haiku" in load_config(path).decorators


@pytest.mark.parametrize("name,instr", [("short", "x"), ("two words", "x"), ("!bang", "x"), ("ok", " ")])
def test_add_errors_are_returned_and_nothing_written(model, path, name, instr):
    before = path.read_text(encoding="utf-8")
    assert model.add(name, "d", instr)
    assert path.read_text(encoding="utf-8") == before


def test_add_keeps_external_edits(model, path):
    cfg = load_config(path)
    save_config(add_decorator(cfg, "mine", "d", "Mine."), path)
    assert model.add("haiku", "d", "Haiku.") is None
    assert {"mine", "haiku"} <= set(load_config(path).decorators)


def test_broken_file_reports_error_and_no_rows(model, path):
    path.write_text("{", encoding="utf-8")
    assert model.reload() is not None
    assert model.rows == [] and "decorators.json" in model.error
    assert model.add("haiku", "d", "Haiku.") is not None


def test_edit_description_and_instruction_persist(model, path):
    assert model.edit(1, "description", "Short one") is None
    assert model.edit(1, "instruction", "Be brief.") is None
    assert model.rows[1] == Row("!short", "Short one", "Be brief.")
    assert load_config(path).decorators["short"].instruction == "Be brief."


@pytest.mark.parametrize("typed", ["brief", "!brief", " Brief "])
def test_edit_tag_renames_with_or_without_prefix(model, path, typed):
    assert model.edit(1, "tag", typed) is None
    assert model.rows[1].tag == "!brief"
    assert list(load_config(path).decorators)[1] == "brief"


@pytest.mark.parametrize("column,value", [("tag", "tldr"), ("tag", "two words"), ("instruction", " ")])
def test_edit_errors_are_returned_and_nothing_written(model, path, column, value):
    before = path.read_text(encoding="utf-8")
    assert model.edit(1, column, value)
    assert path.read_text(encoding="utf-8") == before
    assert model.rows[1].tag == "!short"


def test_edit_with_unchanged_value_does_not_rewrite_the_file(model, path):
    before = path.stat().st_mtime_ns
    assert model.edit(1, "description", model.rows[1].description) is None
    assert path.stat().st_mtime_ns == before


def test_delete_removes_row_and_persists(model, path):
    assert model.delete(1) is None
    assert len(model.rows) == 13 and "short" not in load_config(path).decorators


def test_new_draft_row_is_saved_once_name_and_instruction_are_set(model, path):
    index = model.start_draft()
    assert index == 14 and model.rows[index] == Row("", "", "") and model.is_draft(index)
    assert model.edit(index, "tag", "haiku") is None
    assert "haiku" not in load_config(path).decorators     # no instruction yet
    assert model.edit(index, "description", "Haiku form") is None
    assert model.edit(index, "instruction", "Answer as a haiku.") is None
    assert load_config(path).decorators["haiku"].description == "Haiku form"
    assert not model.is_draft(index) and model.rows[index].tag == "!haiku"


def test_draft_with_invalid_name_reports_error_and_stays(model, path):
    index = model.start_draft()
    assert model.edit(index, "instruction", "Answer as a haiku.") is None
    assert model.edit(index, "tag", "short")              # duplicate
    assert model.is_draft(index) and "short" in load_config(path).decorators


def test_second_start_draft_reuses_the_open_draft(model):
    assert model.start_draft() == model.start_draft() == 14


def test_discard_draft_and_reload_drop_it(model):
    model.start_draft()
    model.discard_draft()
    assert len(model.rows) == 14
    model.start_draft()
    model.reload()
    assert len(model.rows) == 14


def test_untouched_draft(model):
    assert not model.is_untouched_draft(0)
    index = model.start_draft()
    assert model.is_untouched_draft(index)
    model.edit(index, "description", "d")
    assert not model.is_untouched_draft(index)
