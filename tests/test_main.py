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


def test_no_arguments_runs_menu_bar_app(tmp_path, monkeypatch):
    called = []
    monkeypatch.setattr("prompt_decorators.menu_bar.run_app", lambda d: called.append(d) or 0)
    assert main([], user_dir=tmp_path) == 0 and called == [tmp_path]


def test_check_builds_app_objects_without_running(tmp_path, capsys):
    assert main(["--check"], user_dir=tmp_path) == 0
    assert "OK: 14 decorators" in capsys.readouterr().out


def test_second_copy_shows_a_message_and_does_not_start(tmp_path, monkeypatch):
    from prompt_decorators.single_instance import acquire_lock

    started, told = [], []
    monkeypatch.setattr("prompt_decorators.menu_bar.run_app", lambda d: started.append(d) or 0)
    monkeypatch.setattr("prompt_decorators.menu_bar.show_already_running", lambda: told.append(1))
    held = acquire_lock(tmp_path)       # the copy that is already running
    try:
        assert main([], user_dir=tmp_path) == 1
    finally:
        held.close()
    assert started == [] and told == [1]


def test_expand_and_check_ignore_a_running_app(tmp_path, monkeypatch, capsys):
    from prompt_decorators.single_instance import acquire_lock

    held = acquire_lock(tmp_path)
    try:
        monkeypatch.setattr("sys.stdin", io.StringIO("!short Q"))
        assert main(["--expand"], user_dir=tmp_path) == 0
        assert main(["--check"], user_dir=tmp_path) == 0
    finally:
        held.close()
