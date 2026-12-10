import io

from prompt_decorators.main import main


def test_expand_reads_stdin_and_writes_stdout(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr("sys.stdin", io.StringIO("!short Q"))
    assert main(["--expand"], user_dir=tmp_path) == 0
    out = capsys.readouterr().out
    assert out.startswith("Q\n\nLimit your answer to at most 3 short sentences.")
    assert (tmp_path / "decorators.json").exists()


def test_broken_user_file_exits_1_with_message(tmp_path, monkeypatch, capsys):
    (tmp_path / "decorators.json").write_text("{", encoding="utf-8")
    monkeypatch.setattr("sys.stdin", io.StringIO("!short Q"))
    assert main(["--expand"], user_dir=tmp_path) == 1
    assert "decorators.json" in capsys.readouterr().err


def test_no_arguments_exits_2(tmp_path):
    assert main([], user_dir=tmp_path) == 2
