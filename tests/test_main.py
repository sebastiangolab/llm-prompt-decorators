import io
import sys
from types import SimpleNamespace

from prompt_decorators import main as main_module
from prompt_decorators.main import main


def fake_ui(calls):
    return SimpleNamespace(
        run_app=lambda d: calls.append(("run", d)) or 0,
        show_already_running=lambda: calls.append(("told",)),
        check=lambda d, p: "fake built",
    )


def use_fake_ui(monkeypatch, calls):
    monkeypatch.setattr(main_module, "_platform_ui", lambda platform=None: fake_ui(calls))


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


def test_no_arguments_runs_the_platform_app(tmp_path, monkeypatch):
    calls = []
    use_fake_ui(monkeypatch, calls)
    assert main([], user_dir=tmp_path) == 0
    assert calls == [("run", tmp_path)]


def test_unsupported_platform_explains_and_exits_2(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(main_module, "_platform_ui", lambda platform=None: None)
    assert main([], user_dir=tmp_path) == 2
    assert capsys.readouterr().err == (
        "Prompt Decorators runs on macOS and Windows. On other systems use --expand.\n")


def test_platform_ui_is_none_on_other_systems():
    assert main_module._platform_ui("linux") is None


def test_check_reports_decorators_and_ui(tmp_path, monkeypatch, capsys):
    use_fake_ui(monkeypatch, [])
    assert main(["--check"], user_dir=tmp_path) == 0
    assert capsys.readouterr().out == "OK: 14 decorators, fake built\n"


def test_missing_streams_go_to_devnull_and_app_log(tmp_path, monkeypatch):
    monkeypatch.setattr("sys.stdout", None)
    monkeypatch.setattr("sys.stderr", None)
    monkeypatch.setattr("sys.stdin", io.StringIO("!short Q"))
    assert main(["--expand"], user_dir=tmp_path) == 0
    assert (tmp_path / "app.log").exists()
    sys.stdout.close()
    sys.stderr.close()


def test_second_copy_shows_a_message_and_does_not_start(tmp_path, monkeypatch):
    from prompt_decorators.single_instance import acquire_lock

    calls = []
    use_fake_ui(monkeypatch, calls)
    held = acquire_lock(tmp_path)       # the copy that is already running
    try:
        assert main([], user_dir=tmp_path) == 1
    finally:
        held.close()
    assert calls == [("told",)]


def test_expand_and_check_ignore_a_running_app(tmp_path, monkeypatch, capsys):
    from prompt_decorators.single_instance import acquire_lock

    use_fake_ui(monkeypatch, [])
    held = acquire_lock(tmp_path)
    try:
        monkeypatch.setattr("sys.stdin", io.StringIO("!short Q"))
        assert main(["--expand"], user_dir=tmp_path) == 0
        assert main(["--check"], user_dir=tmp_path) == 0
    finally:
        held.close()


def test_app_log_keeps_earlier_lines_and_is_written_at_once(tmp_path, monkeypatch):
    (tmp_path / "app.log").write_text("from the running copy\n", encoding="utf-8")
    (tmp_path / "decorators.json").write_text("{", encoding="utf-8")
    monkeypatch.setattr("sys.stdout", None)
    monkeypatch.setattr("sys.stderr", None)
    monkeypatch.setattr("sys.stdin", io.StringIO("!short Q"))
    assert main(["--expand"], user_dir=tmp_path) == 1
    log = (tmp_path / "app.log").read_text(encoding="utf-8")   # still open: must be flushed
    sys.stdout.close()
    sys.stderr.close()
    assert log.startswith("from the running copy\n") and "decorators.json" in log
