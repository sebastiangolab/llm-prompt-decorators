"""ctypes bindings for the few Win32 functions the app uses (Windows only).

Every function gets explicit argtypes/restype: handles are 64-bit and ctypes would
otherwise truncate them to C ints.
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes as w

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

LRESULT = w.LPARAM
ULONG_PTR = ctypes.c_size_t

# Messages, errors, flags
WM_HOTKEY = 0x0312
WM_CLOSE = 0x0010
HWND_MESSAGE = -3
ERROR_HOTKEY_ALREADY_REGISTERED = 1409
GMEM_MOVEABLE = 0x0002
CF_UNICODETEXT = 13
INPUT_KEYBOARD = 1
KEYEVENTF_EXTENDEDKEY = 0x0001
KEYEVENTF_KEYUP = 0x0002
MAPVK_VK_TO_VSC = 0
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
MB_OK, MB_ICONINFORMATION = 0x0, 0x40
QS_SENDMESSAGE = 0x0040
PM_NOREMOVE = 0x0000
PM_QS_SENDMESSAGE = QS_SENDMESSAGE << 16

WNDPROC = ctypes.WINFUNCTYPE(LRESULT, w.HWND, w.UINT, w.WPARAM, w.LPARAM)


class WNDCLASSEXW(ctypes.Structure):
    _fields_ = [("cbSize", w.UINT), ("style", w.UINT), ("lpfnWndProc", WNDPROC),
                ("cbClsExtra", ctypes.c_int), ("cbWndExtra", ctypes.c_int),
                ("hInstance", w.HINSTANCE), ("hIcon", w.HICON), ("hCursor", w.HANDLE),
                ("hbrBackground", w.HBRUSH), ("lpszMenuName", w.LPCWSTR),
                ("lpszClassName", w.LPCWSTR), ("hIconSm", w.HICON)]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", w.WORD), ("wScan", w.WORD), ("dwFlags", w.DWORD), ("time", w.DWORD),
                ("dwExtraInfo", ULONG_PTR)]


class MOUSEINPUT(ctypes.Structure):   # only here so INPUT has its real size (40 bytes on x64)
    _fields_ = [("dx", w.LONG), ("dy", w.LONG), ("mouseData", w.DWORD), ("dwFlags", w.DWORD),
                ("time", w.DWORD), ("dwExtraInfo", ULONG_PTR)]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [("uMsg", w.DWORD), ("wParamL", w.WORD), ("wParamH", w.WORD)]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("hi", HARDWAREINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", w.DWORD), ("u", _INPUTUNION)]


def _bind(dll, name, restype, *argtypes):
    func = getattr(dll, name)
    func.restype, func.argtypes = restype, list(argtypes)
    return func


# Windows and messages
RegisterClassExW = _bind(user32, "RegisterClassExW", w.ATOM, ctypes.POINTER(WNDCLASSEXW))
UnregisterClassW = _bind(user32, "UnregisterClassW", w.BOOL, w.LPCWSTR, w.HINSTANCE)
CreateWindowExW = _bind(user32, "CreateWindowExW", w.HWND, w.DWORD, w.LPCWSTR, w.LPCWSTR, w.DWORD,
                        ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, w.HWND, w.HMENU,
                        w.HINSTANCE, w.LPVOID)
DestroyWindow = _bind(user32, "DestroyWindow", w.BOOL, w.HWND)
DefWindowProcW = _bind(user32, "DefWindowProcW", LRESULT, w.HWND, w.UINT, w.WPARAM, w.LPARAM)
PostMessageW = _bind(user32, "PostMessageW", w.BOOL, w.HWND, w.UINT, w.WPARAM, w.LPARAM)
PeekMessageW = _bind(user32, "PeekMessageW", w.BOOL, ctypes.POINTER(w.MSG), w.HWND, w.UINT, w.UINT,
                     w.UINT)
MsgWaitForMultipleObjectsEx = _bind(user32, "MsgWaitForMultipleObjectsEx", w.DWORD, w.DWORD,
                                    ctypes.POINTER(w.HANDLE), w.DWORD, w.DWORD, w.DWORD)
GetModuleHandleW = _bind(kernel32, "GetModuleHandleW", w.HMODULE, w.LPCWSTR)
MessageBoxW = _bind(user32, "MessageBoxW", ctypes.c_int, w.HWND, w.LPCWSTR, w.LPCWSTR, w.UINT)

# Hotkeys
RegisterHotKey = _bind(user32, "RegisterHotKey", w.BOOL, w.HWND, ctypes.c_int, w.UINT, w.UINT)
UnregisterHotKey = _bind(user32, "UnregisterHotKey", w.BOOL, w.HWND, ctypes.c_int)

# Keyboard
SendInput = _bind(user32, "SendInput", w.UINT, w.UINT, ctypes.POINTER(INPUT), ctypes.c_int)
GetAsyncKeyState = _bind(user32, "GetAsyncKeyState", w.SHORT, ctypes.c_int)
MapVirtualKeyW = _bind(user32, "MapVirtualKeyW", w.UINT, w.UINT, w.UINT)

# Foreground app
GetForegroundWindow = _bind(user32, "GetForegroundWindow", w.HWND)
GetWindowThreadProcessId = _bind(user32, "GetWindowThreadProcessId", w.DWORD, w.HWND,
                                 ctypes.POINTER(w.DWORD))
OpenProcess = _bind(kernel32, "OpenProcess", w.HANDLE, w.DWORD, w.BOOL, w.DWORD)
CloseHandle = _bind(kernel32, "CloseHandle", w.BOOL, w.HANDLE)
QueryFullProcessImageNameW = _bind(kernel32, "QueryFullProcessImageNameW", w.BOOL, w.HANDLE,
                                   w.DWORD, w.LPWSTR, ctypes.POINTER(w.DWORD))

# Clipboard
OpenClipboard = _bind(user32, "OpenClipboard", w.BOOL, w.HWND)
CloseClipboard = _bind(user32, "CloseClipboard", w.BOOL)
EmptyClipboard = _bind(user32, "EmptyClipboard", w.BOOL)
EnumClipboardFormats = _bind(user32, "EnumClipboardFormats", w.UINT, w.UINT)
GetClipboardData = _bind(user32, "GetClipboardData", w.HANDLE, w.UINT)
SetClipboardData = _bind(user32, "SetClipboardData", w.HANDLE, w.UINT, w.HANDLE)
GetClipboardSequenceNumber = _bind(user32, "GetClipboardSequenceNumber", w.DWORD)
IsClipboardFormatAvailable = _bind(user32, "IsClipboardFormatAvailable", w.BOOL, w.UINT)
RegisterClipboardFormatW = _bind(user32, "RegisterClipboardFormatW", w.UINT, w.LPCWSTR)
GetClipboardFormatNameW = _bind(user32, "GetClipboardFormatNameW", ctypes.c_int, w.UINT, w.LPWSTR,
                                ctypes.c_int)

# Global memory (clipboard data)
GlobalAlloc = _bind(kernel32, "GlobalAlloc", w.HGLOBAL, w.UINT, ctypes.c_size_t)
GlobalLock = _bind(kernel32, "GlobalLock", w.LPVOID, w.HGLOBAL)
GlobalUnlock = _bind(kernel32, "GlobalUnlock", w.BOOL, w.HGLOBAL)
GlobalSize = _bind(kernel32, "GlobalSize", ctypes.c_size_t, w.HGLOBAL)
GlobalFree = _bind(kernel32, "GlobalFree", w.HGLOBAL, w.HGLOBAL)
