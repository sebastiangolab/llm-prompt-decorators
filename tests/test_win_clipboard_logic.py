"""The Windows clipboard's pure helpers: they run on any system."""

from prompt_decorators.windows.clipboard import formats_to_keep, format_key, from_crlf, parse_format_key, to_crlf


def test_newline_conversion():
    assert to_crlf("a\nb\r\nc") == "a\r\nb\r\nc"
    assert from_crlf("a\r\nb\r\n") == "a\nb\n"


def test_formats_to_keep_drops_gdi_and_synthesized_formats():
    # 13 CF_UNICODETEXT, 1 CF_TEXT, 7 CF_OEMTEXT, 16 CF_LOCALE, 2 CF_BITMAP, 8 CF_DIB,
    # 14 CF_ENHMETAFILE, 49345 a registered format
    assert formats_to_keep([13, 1, 7, 16, 2, 8, 14, 49345]) == [13, 16, 8, 49345]
    assert formats_to_keep([1]) == [1]           # CF_TEXT alone is real data


def test_format_keys_round_trip():
    assert format_key(13, None) == "#13"
    assert format_key(49345, "HTML Format") == "HTML Format"
    assert parse_format_key("#13", lambda name: 0) == 13
    assert parse_format_key("HTML Format", {"HTML Format": 49345}.__getitem__) == 49345
