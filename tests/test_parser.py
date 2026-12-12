from prompt_decorators.parser import expand, find_tags

I = {"short": "Be short.", "nofluff": "No fluff.", "table": "Use a table."}


def test_spec_example():
    assert expand("!short !nofluff How does indexing work in a database?", I) == (
        "How does indexing work in a database?\n\nBe short.\nNo fluff.")


def test_tags_at_start_or_end_only():
    assert expand("How does it work? !short", I) == "How does it work?\n\nBe short."
    assert expand("!short How does it work? !table", I) == (
        "How does it work?\n\nBe short.\nUse a table.")


def test_tag_in_the_middle_is_left_alone():
    assert expand("How !short does it work?", I) == "How !short does it work?"
    assert expand("Explain recursion !short with an example !table", I) == (
        "Explain recursion !short with an example\n\nUse a table.")


def test_tags_on_their_own_line_at_the_end():
    assert expand("How does it work?\n\n!short\n!table\n", I) == (
        "How does it work?\n\nBe short.\nUse a table.")


def test_unknown_tag_ends_the_group():
    assert expand("!foo !short Q", I) == "!foo !short Q"
    assert expand("Q !short !foo", I) == "Q !short !foo"
    assert expand("!short !foo Q", I) == "!foo Q\n\nBe short."


def test_no_known_tags_returns_text_byte_identical():
    text = "  Hello!  Use !important in CSS and !foo here. a!b\n\n"
    assert expand(text, I) == text


def test_ordinary_exclamation_marks_are_left_alone():
    assert expand("!short Wow! Is a!b valid? !foo stays. !short,", I) == (
        "Wow! Is a!b valid? !foo stays. !short,\n\nBe short.")


def test_duplicates_and_order_of_first_appearance():
    assert expand("!table Q !short !table", I) == "Q\n\nUse a table.\nBe short."
    assert find_tags("!table Q !short !table", I) == ["table", "short"]


def test_case_insensitive_names():
    assert expand("!SHORT Q", I) == "Q\n\nBe short."


def test_multiline_structure_preserved():
    text = "!short\nFix this code:\n    def f():\n        return 1 !nofluff\nThanks !table"
    assert expand(text, I) == (
        "Fix this code:\n    def f():\n        return 1 !nofluff\nThanks\n\nBe short.\nUse a table.")


def test_only_tags_returns_only_instructions():
    assert expand("!short !table", I) == "Be short.\nUse a table."


def test_custom_prefix_including_regex_characters():
    assert expand("+short Q", I, prefix="+") == "Q\n\nBe short."
    assert expand("!short Q", I, prefix="+") == "!short Q"


def test_unicode_text_preserved():
    assert expand("Jak działa indeks? 🤔 !short", I) == "Jak działa indeks? 🤔\n\nBe short."


def test_no_trailing_whitespace_left_after_line_ending_tag():
    assert expand("x  \nnext !short  \n", I) == "x  \nnext\n\nBe short."
    assert expand("x\tnext\t!short\t", I) == "x\tnext\n\nBe short."
    assert expand("x\r\nnext\r\n!short \r\n", I) == "x\r\nnext\n\nBe short."


def test_first_line_indentation_preserved():
    assert expand("!short\n    def f():\n        return 1", I) == (
        "    def f():\n        return 1\n\nBe short.")
    assert expand("    indented code\n!short", I) == "    indented code\n\nBe short."
