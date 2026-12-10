from prompt_decorators.parser import expand, find_tags

I = {"short": "Be short.", "nofluff": "No fluff.", "table": "Use a table."}


def test_spec_example():
    assert expand("!short !nofluff How does indexing work in a database?", I) == (
        "How does indexing work in a database?\n\nBe short.\nNo fluff.")


def test_tags_anywhere_on_the_line():
    assert expand("How !short does it work?", I) == "How does it work?\n\nBe short."
    assert expand("How does it work? !short", I) == "How does it work?\n\nBe short."


def test_no_known_tags_returns_text_byte_identical():
    text = "  Hello!  Use !important in CSS and !foo here. a!b\n\n"
    assert expand(text, I) == text


def test_ordinary_exclamation_marks_are_left_alone():
    assert expand("Wow! !short Is a!b valid? !foo stays. !short,", I) == (
        "Wow! Is a!b valid? !foo stays. !short,\n\nBe short.")


def test_duplicates_and_order_of_first_appearance():
    assert expand("!table Q !short !table", I) == "Q\n\nUse a table.\nBe short."
    assert find_tags("!table Q !short !table", I) == ["table", "short"]


def test_case_insensitive_names():
    assert expand("!SHORT Q", I) == "Q\n\nBe short."


def test_multiline_structure_preserved():
    text = "!short\nFix this code:\n    def f():\n        return 1 !nofluff\nThanks"
    assert expand(text, I) == (
        "Fix this code:\n    def f():\n        return 1\nThanks\n\nBe short.\nNo fluff.")


def test_only_tags_returns_only_instructions():
    assert expand("!short !table", I) == "Be short.\nUse a table."


def test_custom_prefix_including_regex_characters():
    assert expand("+short Q", I, prefix="+") == "Q\n\nBe short."
    assert expand("!short Q", I, prefix="+") == "!short Q"


def test_unicode_text_preserved():
    assert expand("Jak działa indeks? 🤔 !short", I) == "Jak działa indeks? 🤔\n\nBe short."


def test_no_trailing_whitespace_left_after_line_ending_tag():
    assert expand("x !short  \nnext", I) == "x\nnext\n\nBe short."
    assert expand("x\t!short\t\nnext", I) == "x\nnext\n\nBe short."
    assert expand("x !short \r\nnext", I) == "x\r\nnext\n\nBe short."


def test_first_line_indentation_preserved():
    assert expand("!short\n    def f():\n        return 1", I) == (
        "    def f():\n        return 1\n\nBe short.")
    assert expand("    indented code\n!short", I) == "    indented code\n\nBe short."
