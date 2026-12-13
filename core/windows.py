"""Intégration Windows : mutex, démarrage automatique, raccourcis globaux (§8, §9)."""
import sys

from PySide6.QtCore import QAbstractNativeEventFilter

from core.version import APP_NAME

IS_WINDOWS = sys.platform == "win32"
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
WM_HOTKEY = 0x0312
MOD_ALT, MOD_CONTROL, MOD_NOREPEAT = 0x1, 0x2, 0x4000
# action -> (modificateurs, touche virtuelle)
HOTKEYS = {
    "widgets": (MOD_CONTROL | MOD_ALT, ord("M")),
    "passthrough": (MOD_CONTROL | MOD_ALT, ord("T")),
    "toggle": (MOD_CONTROL | MOD_ALT, ord("P")),
    "media_toggle": (0, 0xB3),
    "media_next": (0, 0xB0),
    "media_previous": (0, 0xB1),
}
_mutex = None


def create_mutex():
    """Permet à l'installateur de détecter que l'application tourne (AppMutex)."""
    global _mutex
    if IS_WINDOWS:
        import ctypes
        _mutex = ctypes.windll.kernel32.CreateMutexW(None, False, "MusicWidgetRunning")
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_NAME)


def set_autostart(enabled: bool):
    if not IS_WINDOWS:
        return
    import winreg
    command = (f'"{sys.executable}" --tray' if getattr(sys, "frozen", False)
               else f'"{sys.executable}" "{sys.argv[0]}" --tray')
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
        if enabled:
            winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ, command)
        else:
            try:
                winreg.DeleteValue(key, APP_NAME)
            except FileNotFoundError:
                pass


class Hotkeys(QAbstractNativeEventFilter):
    def __init__(self, callback):
        super().__init__()
        self.callback = callback
        self.names = []
        self.failed = []
        if not IS_WINDOWS:
            return
        import ctypes
        for number, (name, (modifiers, key)) in enumerate(HOTKEYS.items(), start=1):
            self.names.append(name)
            if not ctypes.windll.user32.RegisterHotKey(None, number, modifiers | MOD_NOREPEAT, key):
                self.failed.append(name)     # déjà pris par un autre logiciel

    def nativeEventFilter(self, event_type, message):
        if IS_WINDOWS and bytes(event_type) == b"windows_generic_MSG":
            from ctypes import wintypes
            msg = wintypes.MSG.from_address(int(message))
            if msg.message == WM_HOTKEY and 1 <= msg.wParam <= len(self.names):
                self.callback(self.names[msg.wParam - 1])
                return True, 0
        return False, 0

    def unregister(self):
        if IS_WINDOWS:
            import ctypes
            for number in range(1, len(self.names) + 1):
                ctypes.windll.user32.UnregisterHotKey(None, number)
