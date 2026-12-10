import pytest
from AppKit import NSPasteboard, NSPasteboardItem, NSPasteboardTypeString
from Foundation import NSData

from prompt_decorators.clipboard_hotkey import MacClipboard


@pytest.fixture
def pb():
    board = NSPasteboard.pasteboardWithUniqueName()  # private: never the user's clipboard
    yield board
    board.releaseGlobally()


def png() -> NSData:
    return NSData.dataWithBytes_length_(b"\x89PNG", 4)


def test_set_and_get_text_round_trip(pb):
    clip = MacClipboard(pb)
    clip.set_text("Jak działa 🤔")
    assert clip.get_text() == "Jak działa 🤔"


def test_set_text_marks_write_as_transient(pb):
    MacClipboard(pb).set_text("x")
    assert "org.nspasteboard.TransientType" in pb.types()


def test_change_count_increases_on_write(pb):
    clip = MacClipboard(pb)
    before = clip.change_count()
    clip.set_text("x")
    assert clip.change_count() > before


def test_snapshot_restore_keeps_every_type(pb):
    item = NSPasteboardItem.alloc().init()
    item.setString_forType_("hello", NSPasteboardTypeString)
    item.setData_forType_(png(), "public.png")
    pb.clearContents()
    pb.writeObjects_([item])
    clip = MacClipboard(pb)
    snap = clip.snapshot()
    clip.set_text("temporary")
    clip.restore(snap)
    assert clip.get_text() == "hello"
    assert bytes(pb.dataForType_("public.png")) == b"\x89PNG"


def test_get_text_is_none_without_text(pb):
    pb.clearContents()
    pb.setData_forType_(png(), "public.png")
    assert MacClipboard(pb).get_text() is None
