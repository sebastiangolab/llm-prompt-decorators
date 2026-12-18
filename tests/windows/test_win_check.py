from prompt_decorators.main import main


def test_check_builds_the_windows_app_objects_without_running(tmp_path, capsys):
    assert main(["--check"], user_dir=tmp_path) == 0
    assert capsys.readouterr().out == "OK: 14 decorators, tray menu and cheatsheet built\n"
