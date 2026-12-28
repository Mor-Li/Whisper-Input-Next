"""Windows tray, streaming preview and system-wide hotkeys (Qt main thread)."""

import ctypes
from ctypes import wintypes
from datetime import date
from pathlib import Path

from PySide6.QtCore import QAbstractNativeEventFilter, QObject, Qt, Signal, Slot
from PySide6.QtGui import QCursor, QIcon
from PySide6.QtWidgets import QApplication, QLabel, QMenu, QSystemTrayIcon

from src.audio.usage_stats import UsageStatsReader
from src.keyboard.inputState import InputState

ICON_DIR = Path(__file__).resolve().parents[2] / "assets" / "icons"
WM_HOTKEY = 0x0312
MOD_NOREPEAT = 0x4000


class _Notifications(QObject):
    message = Signal(str, str)


notifications = _Notifications()


class Hotkeys(QAbstractNativeEventFilter):
    """Register only configured shortcuts, without installing a keyboard hook."""

    def __init__(self):
        super().__init__()
        self.callbacks = {}
        self.user32 = ctypes.WinDLL("user32", use_last_error=True)

    def register(self, manager, cloud, local):
        from pynput.keyboard import Key

        modifiers = {Key.alt: 1, Key.ctrl: 2, Key.shift: 4, Key.cmd: 8}
        modifier = modifiers.get(manager.modifier_key)
        if not modifier:
            raise ValueError("HOTKEY_MODIFIER must be ctrl, alt, shift or cmd")
        bindings = []
        if cloud:
            key = manager.transcriptions_button
            if not isinstance(key, str) or not key.isascii() or not key.isalpha():
                raise ValueError("TRANSCRIPTIONS_BUTTON must be A-Z")
            bindings.append((key.upper(), manager.toggle_recording))
        if local:
            bindings.append(("I", manager.toggle_local_recording))
        if not bindings:
            raise ValueError("请检查 TRANSCRIPTION_SERVICE 与对应服务的配置")
        if len(bindings) == 2 and bindings[0][0] == "I":
            raise ValueError("本地转录已使用 I，请更换 TRANSCRIPTIONS_BUTTON")

        for ident, (key, callback) in enumerate(bindings, 1):
            if not self.user32.RegisterHotKey(None, ident, modifier | MOD_NOREPEAT, ord(key)):
                error = ctypes.WinError(ctypes.get_last_error())
                self.close()
                raise RuntimeError(f"无法注册 {manager.modifier_key.name}+{key}，请检查热键冲突: {error}")
            self.callbacks[ident] = callback

    def nativeEventFilter(self, event_type, message):
        msg = wintypes.MSG.from_address(int(message))
        if msg.message == WM_HOTKEY and msg.wParam in self.callbacks:
            self.callbacks[msg.wParam]()
            return True, 0
        return False, 0

    def close(self):
        for ident in self.callbacks:
            self.user32.UnregisterHotKey(None, ident)
        self.callbacks.clear()


class StatusBarController(QObject):
    changed = Signal(object, int)

    def __init__(self):
        app = QApplication.instance() or QApplication([])
        super().__init__()
        self.app = app
        app.setQuitOnLastWindowClosed(False)
        self.hotkeys = Hotkeys()
        self.tray = QSystemTrayIcon(self)
        self.icons = {name: QIcon(str(ICON_DIR / f"{name}.png"))
                      for name in ("idle", "recording", "transcripting")}
        self.stats = UsageStatsReader()
        self.menu = QMenu()
        self.counts = [self.menu.addAction("") for _ in range(4)]
        for action in self.counts:
            action.setEnabled(False)
        self.menu.addSeparator()
        self.menu.addAction("退出 Whisper-Input", app.quit)
        self.menu.aboutToShow.connect(self.refresh_stats)
        self.tray.setContextMenu(self.menu)
        self.changed.connect(self.render)
        notifications.message.connect(self.notify)
        self.render(InputState.IDLE, 0)

    def register_hotkeys(self, manager, *, cloud, local):
        self.hotkeys.register(manager, cloud, local)
        self.app.installNativeEventFilter(self.hotkeys)

    def refresh_stats(self):
        stats = self.stats.read()
        for action, label, days in zip(self.counts, ("今天", "近 7 天", "近 30 天", "全部"), (1, 7, 30, 0)):
            count, chars = stats.window(days, date.today()) if days else (stats.total_count, stats.total_chars)
            action.setText(f"{label}   {count} 次 · {chars} 字")

    @Slot(str, str)
    def notify(self, title, message):
        self.tray.showMessage(title, message)

    def update_state(self, state, *, queue_length=0):
        self.changed.emit(state, queue_length)

    @Slot(object, int)
    def render(self, state, queue_length):
        if state in (InputState.RECORDING, InputState.RECORDING_LOCAL, InputState.DOUBAO_STREAMING):
            icon, label = "recording", "正在录音"
        elif state in (InputState.PROCESSING, InputState.PROCESSING_LOCAL) or queue_length:
            icon, label = "transcripting", "正在转写"
        elif state in (InputState.ERROR, InputState.WARNING):
            icon, label = "idle", "请检查 logs/app.log"
            self.notify("Whisper-Input", label)
        else:
            icon, label = "idle", "就绪"
        self.tray.setIcon(self.icons[icon])
        self.tray.setToolTip(f"Whisper-Input · {label}")

    def start(self):
        try:
            if not self.tray.isSystemTrayAvailable():
                raise RuntimeError("Windows 系统托盘不可用")
            self.tray.show()
            self.app.exec()
        finally:
            self.app.removeNativeEventFilter(self.hotkeys)
            self.hotkeys.close()
            self.tray.hide()


class FloatingPreviewWindow(QObject):
    # The streaming worker never touches a widget directly.
    visibility = Signal(bool)
    text = Signal(str)

    def __init__(self):
        super().__init__()
        self.label = QLabel()
        self.label.setWindowFlags(Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint
                                  | Qt.WindowDoesNotAcceptFocus | Qt.WindowTransparentForInput)
        self.label.setAttribute(Qt.WA_ShowWithoutActivating)
        self.label.setTextFormat(Qt.PlainText)
        self.label.setWordWrap(True)
        self.label.setStyleSheet("background: #202531; color: white; font-size: 17px; padding: 14px")
        self.visibility.connect(self.set_visible)
        self.text.connect(self.render)

    def show(self):
        self.visibility.emit(True)

    def hide(self):
        self.visibility.emit(False)

    def update_text(self, text):
        self.text.emit(text)

    @Slot(bool)
    def set_visible(self, visible):
        if visible:
            self.render("")
        self.label.setVisible(visible)

    @Slot(str)
    def render(self, text):
        screen = QApplication.screenAt(QCursor.pos()) or QApplication.primaryScreen()
        rect = screen.availableGeometry()
        self.label.setFixedWidth(min(560, rect.width() - 32))
        self.label.setText(text[-160:] or "正在聆听…")
        self.label.adjustSize()
        self.label.move(rect.center().x() - self.label.width() // 2,
                        rect.bottom() - self.label.height() - 48)
