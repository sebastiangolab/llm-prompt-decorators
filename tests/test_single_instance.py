from prompt_decorators.single_instance import LOCK_FILE_NAME, acquire_lock


def test_second_lock_fails_while_the_first_is_held(tmp_path):
    first = acquire_lock(tmp_path)
    assert first is not None
    assert acquire_lock(tmp_path) is None
    first.close()                       # the app quitting (or crashing) releases it
    again = acquire_lock(tmp_path)
    assert again is not None
    again.close()


def test_lock_file_lives_in_the_user_folder_which_is_created(tmp_path):
    folder = tmp_path / "missing"
    lock = acquire_lock(folder)
    assert (folder / LOCK_FILE_NAME).exists()
    lock.close()
