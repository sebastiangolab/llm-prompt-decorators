from prompt_decorators.macos.icons import menu_bar_image


def test_menu_bar_image_is_a_menu_bar_sized_template():
    image = menu_bar_image()
    assert image.isTemplate()                      # tinted by macOS for light/dark menu bars
    assert tuple(image.size()) == (18.0, 18.0)
    assert image.accessibilityDescription() == "Prompt Decorators"
