import pytest

from prompt_decorators.cheatsheet_window import CheatsheetModel, Row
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
