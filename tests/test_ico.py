import importlib.util
import struct
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("ico", ROOT / "scripts" / "ico.py")
ico = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ico)

PNG = b"\x89PNG\r\n\x1a\n"


def test_write_ico_header_entries_and_png_payloads(tmp_path):
    png = PNG + b"x" * 10
    ico.write_ico({16: png, 256: png}, tmp_path / "a.ico")
    data = (tmp_path / "a.ico").read_bytes()
    assert struct.unpack_from("<HHH", data, 0) == (0, 1, 2)
    w16, w256 = data[6], data[6 + 16]
    assert (w16, w256) == (16, 0)
    size, offset = struct.unpack_from("<II", data, 6 + 8)
    assert data[offset:offset + 8] == PNG and size == len(png)


def test_entries_are_sorted_and_payloads_follow_each_other(tmp_path):
    big, small = PNG + b"b" * 20, PNG + b"s" * 5
    ico.write_ico({256: big, 16: small}, tmp_path / "a.ico")
    data = (tmp_path / "a.ico").read_bytes()
    entries = [struct.unpack_from("<BBBBHHII", data, 6 + 16 * i) for i in range(2)]
    assert [e[0] for e in entries] == [16, 0]                     # smallest first
    assert all(e[4:6] == (1, 32) for e in entries)               # planes, bits per pixel
    (_, _, _, _, _, _, size1, off1), (_, _, _, _, _, _, size2, off2) = entries
    assert off1 == 6 + 16 * 2 and off2 == off1 + size1 and off2 + size2 == len(data)


def test_committed_app_icon_has_every_windows_size():
    data = (ROOT / "src" / "prompt_decorators" / "assets" / "app.ico").read_bytes()
    count = struct.unpack_from("<HHH", data, 0)[2]
    widths = sorted(data[6 + 16 * i] or 256 for i in range(count))
    assert widths == [16, 20, 24, 32, 40, 48, 64, 256]
