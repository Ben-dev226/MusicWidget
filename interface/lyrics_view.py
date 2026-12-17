"""Paroles peintes à la main : ligne actuelle mise en évidence et défilement doux."""
from PySide6.QtCore import QEasingCurve, QRectF, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPen
from PySide6.QtWidgets import QWidget

from interface import design
from lyrics import lrc


class LyricsView(QWidget):
    seek_requested = Signal(int)

    def __init__(self, zen=False, parent=None):
        super().__init__(parent)
        self.zen = zen
        self.lines: list[lrc.Line] = []
        self.message = "Aucune parole"
        self.index = -1
        self.auto_scroll = True
        self.scale = 1.0
        self._offset = 0.0
        self._rects: list[QRectF] = []
        self._animation = QVariantAnimation(self, duration=350)
        self._animation.setEasingCurve(QEasingCurve.OutCubic)
        self._animation.valueChanged.connect(self._set_offset)
        self.setMinimumHeight(90)
        design.theme.changed.connect(self.update)

    def set_lines(self, lines, message="Aucune parole"):
        self.lines, self.message, self.index = lines, message, -1
        self._animation.stop()
        self._layout()
        self._offset = self._target(0)
        self.update()

    def set_position(self, position_ms: int):
        if not lrc.is_synced(self.lines):
            return
        index = lrc.current_index(self.lines, position_ms)
        if index != self.index:
            self.index = index
            self._layout()
            if self.auto_scroll:
                self._scroll_to(self._target(max(index, 0)))
            self.update()

    def set_auto_scroll(self, enabled: bool):
        self.auto_scroll = enabled
        if enabled:
            self._scroll_to(self._target(max(self.index, 0)))

    def set_scale(self, scale: float):
        self.scale = scale
        self._layout()
        self._offset = self._target(max(self.index, 0))
        self.update()

    # -- mise en page --------------------------------------------------------
    def _font(self, current: bool) -> QFont:
        font = QFont(self.font())
        base = (25 if current else 16) if self.zen else (14 if current else 12.5)
        font.setPointSizeF(base * self.scale)
        font.setBold(current)
        return font

    def _layout(self):
        self._rects = []
        top, width = 0.0, max(50, self.width() - 40)
        for number, line in enumerate(self.lines):
            metrics = QFontMetricsF(self._font(number == self.index))
            height = metrics.boundingRect(QRectF(0, 0, width, 10000),
                                          Qt.TextWordWrap | Qt.AlignHCenter,
                                          line.text or "♪").height()
            height += (18 if self.zen else 12) * self.scale
            self._rects.append(QRectF(20, top, width, height))
            top += height

    def _target(self, index: int) -> float:
        if not self._rects:
            return 0.0
        if not lrc.is_synced(self.lines):
            return 0.0
        return self._rects[min(index, len(self._rects) - 1)].center().y() - self.height() / 2

    def _scroll_to(self, target: float):
        self._animation.stop()
        self._animation.setStartValue(float(self._offset))
        self._animation.setEndValue(float(target))
        self._animation.start()

    def _set_offset(self, value):
        self._offset = value
        self.update()

    # -- événements -----------------------------------------------------------
    def resizeEvent(self, event):
        self._layout()
        self._offset = self._target(max(self.index, 0))

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        if not self.lines:
            painter.setPen(QColor("#a8b4d8"))
            painter.setFont(self._font(False))
            painter.drawText(self.rect(), Qt.AlignCenter | Qt.TextWordWrap, self.message)
            return
        synced = lrc.is_synced(self.lines)
        for number, (line, rect) in enumerate(zip(self.lines, self._rects)):
            area = rect.translated(0, -self._offset)
            if area.bottom() < 0 or area.top() > self.height():
                continue
            current = synced and number == self.index
            if current and not self.zen:
                accent = design.theme.accent
                fill = QColor(accent)
                fill.setAlpha(58)
                painter.setPen(QPen(accent.lighter(125), 1.6))
                painter.setBrush(fill)
                pill = area.adjusted(-6, 1, 6, -1)
                painter.drawRoundedRect(pill, min(18, pill.height() / 2), min(18, pill.height() / 2))
            if current:
                color = QColor("#ffffff")
            else:
                distance = abs(number - self.index) if synced and self.index >= 0 else 0
                color = QColor("#c3cdee")
                color.setAlpha(max(90, 235 - 40 * distance) if self.zen else 205)
            # Fondu près des bords.
            edge = min(area.center().y(), self.height() - area.center().y())
            color.setAlphaF(color.alphaF() * max(0.15, min(1.0, edge / 30)))
            painter.setPen(color)
            painter.setFont(self._font(current))
            painter.drawText(area, Qt.AlignCenter | Qt.TextWordWrap, line.text or "♪")

    def mouseDoubleClickEvent(self, event):
        y = event.position().y() + self._offset
        for line, rect in zip(self.lines, self._rects):
            if rect.top() <= y < rect.bottom() and line.time is not None:
                self.seek_requested.emit(line.time)
                return

    def wheelEvent(self, event):
        # Ctrl + molette, ou défilement automatique actif : la molette règle l'opacité.
        manual = not self.auto_scroll or not lrc.is_synced(self.lines)
        if not manual or not self.lines or event.modifiers() & Qt.ControlModifier:
            event.ignore()
            return
        self._animation.stop()
        lowest = -self.height() / 2
        highest = max(lowest, self._rects[-1].bottom() - self.height() / 2)
        self._set_offset(max(lowest, min(highest, self._offset - event.angleDelta().y() / 3)))
        event.accept()
