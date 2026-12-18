"""The Windows app: Win32 hotkeys, keys, clipboard and foreground app, plus the Qt tray app.

Modules here import ctypes.WinDLL (via win32.py) only when they need it, so the pure helpers
can be tested on any system.
"""
