import pytest

from prompt_decorators.config import (
    Config,
    ConfigError,
    Decorator,
    add_decorator,
    default_decorators_path,
    ensure_user_file,
    load_config,
    remove_decorator,
    replace_file,
    save_config,
    update_decorator,
    user_data_dir,
)

EXPECTED_NAMES = ["oneline", "short", "tldr", "deep", "bullets", "steps", "table",
                  "code", "eli5", "expert", "proscons", "nofluff", "critique", "ask"]


def test_default_asset_loads_with_all_decorators_in_order():
    cfg = load_config(default_decorators_path())
    assert cfg.prefix == "!"
    assert list(cfg.decorators) == EXPECTED_NAMES


def test_default_asset_texts_match_spec():
    cfg = load_config(default_decorators_path())
    assert cfg.decorators["short"] == Decorator(
        description="At most 3 sentences",
        instruction="Limit your answer to at most 3 short sentences. Get straight to the point, skip the introduction and conclusion.")
    assert cfg.decorators["nofluff"].instruction == (
        "Start directly with the actual answer in the first word. "
        "Completely remove greetings, introductions, filler and summaries.")


def test_instructions_maps_name_to_instruction():
    cfg = Config(prefix="!", decorators={"a": Decorator("d", "Do A."), "b": Decorator("d", "Do B.")})
    assert cfg.instructions() == {"a": "Do A.", "b": "Do B."}


@pytest.mark.parametrize("content", [
    "{not json",
    '{"decorators": {}}',                                          # missing prefix
    '{"prefix": "", "decorators": {}}',                            # empty prefix
    '{"prefix": "!", "decorators": {"x": {"description": "d"}}}',  # missing instruction
    '{"prefix": "!", "decorators": []}',                           # wrong type
])
def test_load_config_rejects_invalid_files(tmp_path, content):
    p = tmp_path / "decorators.json"
    p.write_text(content, encoding="utf-8")
    with pytest.raises(ConfigError, match="decorators.json"):
        load_config(p)


def test_load_config_missing_file_raises_config_error(tmp_path):
    with pytest.raises(ConfigError):
        load_config(tmp_path / "nope.json")


def test_ensure_user_file_copies_default_on_first_run(tmp_path):
    user_dir = tmp_path / "Application Support" / "PromptDecorators"
    path = ensure_user_file(user_dir)
    assert path == user_dir / "decorators.json"
    assert load_config(path) == load_config(default_decorators_path())


def test_ensure_user_file_never_overwrites_existing(tmp_path):
    (tmp_path / "decorators.json").write_text('{"prefix": "#", "decorators": {}}', encoding="utf-8")
    path = ensure_user_file(tmp_path)
    assert load_config(path).prefix == "#"


def test_corrupted_user_file_is_reported_not_replaced(tmp_path):
    (tmp_path / "decorators.json").write_text("{broken", encoding="utf-8")
    path = ensure_user_file(tmp_path)
    with pytest.raises(ConfigError):
        load_config(path)
    assert path.read_text(encoding="utf-8") == "{broken"


def test_save_and_reload_round_trip_keeps_unicode_readable(tmp_path):
    cfg = Config(prefix="!", decorators={"pl": Decorator("Po polsku 🇵🇱", "Odpowiedz zwięźle, łącznie z przykładem.")})
    path = tmp_path / "decorators.json"
    save_config(cfg, path)
    assert load_config(path) == cfg
    text = path.read_text(encoding="utf-8")
    assert "zwięźle" in text and "\\u" not in text


def test_add_decorator_normalises_and_appends():
    cfg = Config(prefix="!", decorators={"short": Decorator("d", "Be short.")})
    new = add_decorator(cfg, "  Haiku ", "Haiku form", "  Answer as a haiku.  ")
    assert list(new.decorators) == ["short", "haiku"]
    assert new.decorators["haiku"] == Decorator("Haiku form", "Answer as a haiku.")
    assert "haiku" not in cfg.decorators


@pytest.mark.parametrize("name,instruction", [
    ("short", "dup"),
    ("has space", "x"),
    ("!bang", "x"),
    ("", "x"),
    ("ok", "   "),
])
def test_add_decorator_rejects_invalid(name, instruction):
    cfg = Config(prefix="!", decorators={"short": Decorator("d", "Be short.")})
    with pytest.raises(ValueError):
        add_decorator(cfg, name, "desc", instruction)


def test_non_utf8_file_raises_config_error(tmp_path):
    p = tmp_path / "decorators.json"
    p.write_bytes(b'{"prefix": "!", "decorators": {"x": {"description": "caf\xe9", "instruction": "i"}}}')
    with pytest.raises(ConfigError, match="decorators.json"):
        load_config(p)


THREE = Config("!", {"a": Decorator("da", "Ia."), "b": Decorator("db", "Ib."), "c": Decorator("dc", "Ic.")})


def test_update_decorator_changes_fields_in_place():
    new = update_decorator(THREE, "b", description="  new d ", instruction=" New. ")
    assert list(new.decorators) == ["a", "b", "c"]
    assert new.decorators["b"] == Decorator("new d", "New.")
    assert THREE.decorators["b"] == Decorator("db", "Ib.")


def test_update_decorator_renames_keeping_position():
    new = update_decorator(THREE, "b", name=" Bee ")
    assert list(new.decorators) == ["a", "bee", "c"]
    assert new.decorators["bee"] == Decorator("db", "Ib.")


def test_update_decorator_same_name_is_not_a_duplicate():
    assert update_decorator(THREE, "b", name="b").decorators == THREE.decorators


@pytest.mark.parametrize("changes", [
    {"name": "a"}, {"name": "two words"}, {"name": "!b"}, {"name": ""}, {"instruction": "  "},
])
def test_update_decorator_rejects_invalid(changes):
    with pytest.raises(ValueError):
        update_decorator(THREE, "b", **changes)


def test_update_decorator_unknown_name():
    with pytest.raises(ValueError):
        update_decorator(THREE, "zzz", description="x")


def test_remove_decorator_keeps_order_of_the_rest():
    new = remove_decorator(THREE, "b")
    assert list(new.decorators) == ["a", "c"]
    assert "b" in THREE.decorators
    with pytest.raises(ValueError):
        remove_decorator(THREE, "zzz")


# --- per-platform data folder and saving --------------------------------------

def test_user_data_dir_per_platform(tmp_path):
    home = tmp_path / "home"
    assert user_data_dir("darwin", {}, home) == home / "Library" / "Application Support" / "PromptDecorators"
    assert user_data_dir("win32", {"APPDATA": str(tmp_path / "roam")}, home) == tmp_path / "roam" / "PromptDecorators"
    assert user_data_dir("win32", {}, home) == home / "AppData" / "Roaming" / "PromptDecorators"
    assert user_data_dir("linux", {}, home) == home / ".config" / "prompt-decorators"


class _FlakyReplace:
    """os.replace that raises PermissionError `failures` times, then really replaces."""

    def __init__(self, failures):
        self.failures, self.calls = failures, 0
        self._real = __import__("os").replace

    def __call__(self, src, dst):
        self.calls += 1
        if self.calls <= self.failures:
            raise PermissionError(13, "The process cannot access the file")
        self._real(src, dst)


def _files(tmp_path):
    src, dst = tmp_path / "new.tmp", tmp_path / "decorators.json"
    src.write_text("new", encoding="utf-8")
    dst.write_text("old", encoding="utf-8")
    return src, dst


def test_replace_file_retries_permission_error_on_windows(tmp_path, monkeypatch):
    flaky, slept = _FlakyReplace(2), []
    monkeypatch.setattr("os.replace", flaky)
    src, dst = _files(tmp_path)
    replace_file(src, dst, platform="win32", sleep=slept.append)
    assert dst.read_text(encoding="utf-8") == "new"
    assert flaky.calls == 3 and slept == [0.05, 0.05]


def test_replace_file_gives_up_after_five_attempts(tmp_path, monkeypatch):
    flaky = _FlakyReplace(99)
    monkeypatch.setattr("os.replace", flaky)
    src, dst = _files(tmp_path)
    with pytest.raises(PermissionError):
        replace_file(src, dst, platform="win32", sleep=lambda s: None)
    assert flaky.calls == 5
    assert dst.read_text(encoding="utf-8") == "old"


def test_replace_file_does_not_retry_elsewhere(tmp_path, monkeypatch):
    flaky = _FlakyReplace(1)
    monkeypatch.setattr("os.replace", flaky)
    src, dst = _files(tmp_path)
    with pytest.raises(PermissionError):
        replace_file(src, dst, platform="darwin", sleep=lambda s: None)
    assert flaky.calls == 1


def test_saved_decorators_use_lf(tmp_path):
    path = ensure_user_file(tmp_path)
    save_config(load_config(path), path)
    assert b"\r\n" not in path.read_bytes()


def test_write_text_atomic_writes_lf_and_leaves_no_temp_file(tmp_path):
    from prompt_decorators.config import write_text_atomic

    target = tmp_path / "new" / "x.json"
    write_text_atomic(target, "a\nb\n")
    write_text_atomic(target, "c\n")
    assert target.read_bytes() == b"c\n"
    assert [p.name for p in target.parent.iterdir()] == ["x.json"]
