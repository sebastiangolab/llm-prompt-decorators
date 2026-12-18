from prompt_decorators.windows.foreground import foreground_exe, own_window_is_active


def test_foreground_helpers_return_plain_values():
    exe = foreground_exe()
    assert exe is None or (exe == exe.lower() and exe.endswith(".exe"))
    assert isinstance(own_window_is_active(), bool)
