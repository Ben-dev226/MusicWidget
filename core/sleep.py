"""Minuteur de sommeil : pause après N minutes ou à la fin du morceau."""
import time

from PySide6.QtCore import QObject, QTimer, Signal


class SleepTimer(QObject):
    changed = Signal()

    def __init__(self, player, parent=None):
        super().__init__(parent)
        self.player = player
        self.deadline = None
        self.at_end = False
        self._timer = QTimer(self, singleShot=True)
        self._timer.timeout.connect(self._fire)
        player.stopped_after_track.connect(self.cancel)

    @property
    def active(self) -> bool:
        return self.deadline is not None or self.at_end

    def start(self, minutes: int):
        self.cancel()
        self.deadline = time.monotonic() + minutes * 60
        self._timer.start(minutes * 60 * 1000)
        self.changed.emit()

    def at_end_of_track(self):
        self.cancel()
        self.at_end = True
        self.player.stop_after_track = True
        self.changed.emit()

    def cancel(self):
        self._timer.stop()
        self.deadline = None
        self.at_end = False
        self.player.stop_after_track = False
        self.changed.emit()

    def _fire(self):
        self.player.pause()
        self.cancel()

    def text(self) -> str:
        if self.at_end:
            return "Arrêt à la fin du morceau"
        if self.deadline is not None:
            remaining = max(0, int(self.deadline - time.monotonic()))
            return f"Arrêt dans {remaining // 60 + (1 if remaining % 60 else 0)} min"
        return ""
