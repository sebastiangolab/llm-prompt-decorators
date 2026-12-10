import pytest

from prompt_decorators.config import (
    Config,
    ConfigError,
    Decorator,
    default_decorators_path,
    load_config,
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
