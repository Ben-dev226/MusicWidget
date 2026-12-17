"""Système graphique : couleurs, composants dessinés à la main, pochettes et flou."""
import os
from collections import OrderedDict

from PySide6.QtCore import (QEasingCurve, QObject, QPointF, QRectF, QSize, Qt,
                            QVariantAnimation, Signal)
from PySide6.QtGui import (QColor, QImage, QLinearGradient, QPainter, QPainterPath, QPen,
                           QPixmap, QRadialGradient)
from PySide6.QtWidgets import QAbstractButton, QWidget

from interface import icons

TEXT = "#f2f5ff"
MUTED = "#a9b4da"
FAINT = "#6f7cab"
DEFAULT_ACCENT = "#2f9bff"
BG = "#0a0f22"
SURFACE = "#121a3a"
SURFACE_2 = "#1a2451"
BORDER = "#28366a"
FONT = '"Segoe UI Variable Text", "Segoe UI", "Inter", "Noto Sans", "DejaVu Sans", sans-serif'


class Theme(QObject):
    """Couleur d'accent partagée : elle suit la pochette du morceau en cours."""
    changed = Signal()

    def __init__(self):
        super().__init__()
        self.accent = QColor(DEFAULT_ACCENT)

    def set_accent(self, color):
        color = QColor(color)
        if color != self.accent:
            self.accent = color
            self.changed.emit()

    def tone(self, value: float, saturation: float = 0.6, alpha: int = 255) -> QColor:
        """Teinte de l'accent, plus ou moins sombre (value 0..1)."""
        hue = max(self.accent.hsvHueF(), 0.0)
        return QColor.fromHsvF(hue, saturation, value, alpha / 255)


theme = Theme()


# -- couleurs et pochettes -------------------------------------------------------
def dominant_color(source) -> QColor:
    """Couleur marquante d'une image : les pixels vifs et clairs comptent le plus."""
    if isinstance(source, str):
        image = QImage(source)
    else:
        image = source if isinstance(source, QImage) else source.toImage()
    if image.isNull():
        return QColor(DEFAULT_ACCENT)
    small = image.scaled(24, 24, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    red = green = blue = total = 0.0
    for y in range(24):
        for x in range(24):
            color = QColor(small.pixel(x, y))
            weight = color.saturationF() ** 2 * (0.25 + color.valueF())
            red += color.redF() * weight
            green += color.greenF() * weight
            blue += color.blueF() * weight
            total += weight
    if total < 0.6:                       # image presque grise : on garde le bleu par défaut
        return QColor(DEFAULT_ACCENT)
    mixed = QColor.fromRgbF(red / total, green / total, blue / total)
    return QColor.fromHsvF(mixed.hueF(), min(0.95, max(0.55, mixed.saturationF())),
                           min(0.95, max(0.68, mixed.valueF())))


def hue_color(text: str, value=0.62) -> QColor:
    """Couleur stable dérivée d'un nom (pochette de remplacement)."""
    number = sum((i + 1) * ord(c) for i, c in enumerate(text)) % 360
    return QColor.fromHsvF(number / 360, 0.55, value)


def blurred(source: QPixmap, size: QSize) -> QPixmap:
    """Flou économique : réduction forte puis agrandissement lissé en deux temps."""
    if source.isNull():
        return QPixmap()
    tiny = source.scaled(max(6, size.width() // 24), max(6, size.height() // 24),
                         Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
    middle = tiny.scaled(tiny.width() * 4, tiny.height() * 4, Qt.IgnoreAspectRatio,
                         Qt.SmoothTransformation)
    big = middle.scaled(size, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
    x, y = (big.width() - size.width()) // 2, (big.height() - size.height()) // 2
    return big.copy(x, y, size.width(), size.height())


_covers = OrderedDict()


def _stamp(path: str) -> float:
    try:
        return os.path.getmtime(path)
    except OSError:
        return 0.0


def cover(path: str, size: int, radius: float = 12, name: str = "") -> QPixmap:
    """Pochette carrée aux coins arrondis (ou dégradé de remplacement), mise en cache."""
    key = (path, _stamp(path) if path else 0.0, size, radius, name)
    cached = _covers.get(key)
    if cached is not None:
        _covers.move_to_end(key)
        return cached
    pixels = size * 2
    result = QPixmap(pixels, pixels)
    result.fill(Qt.transparent)
    painter = QPainter(result)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setRenderHint(QPainter.SmoothPixmapTransform)
    clip = QPainterPath()
    clip.addRoundedRect(QRectF(0, 0, pixels, pixels), radius * 2, radius * 2)
    painter.setClipPath(clip)
    source = QPixmap(path) if path else QPixmap()
    if source.isNull():
        base = hue_color(name) if name else theme.accent
        gradient = QLinearGradient(0, 0, pixels, pixels)
        gradient.setColorAt(0, base.lighter(125))
        gradient.setColorAt(1, base.darker(190))
        painter.fillRect(result.rect(), gradient)
        note = icons.pixmap("note", "#ffffffcc", max(12, size // 3))
        side = pixels * 0.42
        painter.drawPixmap(QRectF((pixels - side) / 2, (pixels - side) / 2, side, side),
                           note, QRectF(note.rect()))
    else:
        source = source.scaled(pixels, pixels, Qt.KeepAspectRatioByExpanding,
                               Qt.SmoothTransformation)
        painter.drawPixmap((pixels - source.width()) // 2, (pixels - source.height()) // 2,
                           source)
    painter.end()
    result.setDevicePixelRatio(2)
    _covers[key] = result
    if len(_covers) > 400:
        _covers.popitem(last=False)
    return result


# -- composants ----------------------------------------------------------------------
class _KeyboardFocus:
    """Mémorise si le focus vient de la touche Tab : l'anneau ne s'affiche qu'alors."""
    keyboard_focus = False

    def focusInEvent(self, event):
        self.keyboard_focus = event.reason() in (Qt.TabFocusReason, Qt.BacktabFocusReason)
        super().focusInEvent(event)
        self.update()

    def focusOutEvent(self, event):
        self.keyboard_focus = False
        super().focusOutEvent(event)
        self.update()


class _Hover(QVariantAnimation):
    def __init__(self, widget, duration=140):
        super().__init__(widget, duration=duration)
        self.setEasingCurve(QEasingCurve.OutCubic)
        self.value_now = 0.0
        self.valueChanged.connect(self._set)
        self.widget = widget

    def _set(self, value):
        self.value_now = float(value)
        self.widget.update()

    def go(self, target: float):
        self.stop()
        self.setStartValue(self.value_now)
        self.setEndValue(float(target))
        self.start()


class IconButton(_KeyboardFocus, QAbstractButton):
    """Bouton rond ou arrondi avec une icône vectorielle.

    variant : "ghost" (discret), "round" (fond translucide), "primary" (halo d'accent).
    """

    def __init__(self, name, tip="", size=36, icon_size=18, variant="ghost", parent=None):
        super().__init__(parent)
        self.name, self.variant, self.icon_size = name, variant, icon_size
        self.color = TEXT
        self.setToolTip(tip)
        self.setAccessibleName(tip)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setFixedSize(size, size)
        self._hover = _Hover(self)
        theme.changed.connect(self.update)

    def set_icon(self, name, color=None):
        self.name = name
        if color:
            self.color = color
        self.update()

    def enterEvent(self, event):
        self._hover.go(1)

    def leaveEvent(self, event):
        self._hover.go(0)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        if not self.isEnabled():
            painter.setOpacity(0.4)
        accent, hover = theme.accent, self._hover.value_now
        rect = QRectF(self.rect())
        center = rect.center()
        if self.isDown():
            painter.translate(center)
            painter.scale(0.94, 0.94)
            painter.translate(-center)
        icon_color = self.color
        if self.variant == "primary":
            diameter = min(rect.width(), rect.height()) - 12
            glow = QRadialGradient(center, rect.width() / 2)
            glow_color = QColor(accent)
            glow_color.setAlpha(int(70 + 50 * hover))
            glow.setColorAt(0.55, glow_color)
            glow_color.setAlpha(0)
            glow.setColorAt(1, glow_color)
            painter.setPen(Qt.NoPen)
            painter.setBrush(glow)
            painter.drawEllipse(rect)
            circle = QRectF(0, 0, diameter, diameter)
            circle.moveCenter(center)
            fill = QColor(accent)
            fill.setAlpha(int(55 + 45 * hover))
            painter.setBrush(fill)
            painter.setPen(QPen(accent, 2))
            painter.drawEllipse(circle)
            icon_color = "#ffffff"
        elif self.variant == "round":
            circle = rect.adjusted(1, 1, -1, -1)
            painter.setBrush(QColor(255, 255, 255, int(20 + 24 * hover)))
            painter.setPen(QPen(QColor(255, 255, 255, int(40 + 30 * hover)), 1))
            painter.drawEllipse(circle)
        else:
            shade = QColor(accent) if self.isChecked() else QColor(255, 255, 255)
            shade.setAlpha(int((50 if self.isChecked() else 0) + 34 * hover))
            painter.setBrush(shade)
            painter.setPen(Qt.NoPen)
            painter.drawRoundedRect(rect.adjusted(1, 1, -1, -1), rect.height() / 2.4,
                                    rect.height() / 2.4)
            if self.isChecked():
                icon_color = accent.lighter(135).name()
        pixmap = icons.pixmap(self.name, icon_color, self.icon_size)
        painter.drawPixmap(QPointF(center.x() - self.icon_size / 2,
                                   center.y() - self.icon_size / 2), pixmap)
        if self.keyboard_focus:
            painter.setBrush(Qt.NoBrush)
            painter.setPen(QPen(accent.lighter(140), 1.5, Qt.DashLine))
            painter.drawEllipse(rect.adjusted(2, 2, -2, -2))


class Toggle(_KeyboardFocus, QAbstractButton):
    """Interrupteur animé."""

    def __init__(self, checked=False, parent=None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setChecked(checked)
        self.setFixedSize(42, 24)
        self.setCursor(Qt.PointingHandCursor)
        self._slide = _Hover(self, 160)
        self._slide.value_now = 1.0 if checked else 0.0
        self.toggled.connect(lambda on: self._slide.go(1 if on else 0))
        theme.changed.connect(self.update)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        t = self._slide.value_now
        off, on = QColor(255, 255, 255, 46), QColor(theme.accent)
        track = QColor(int(off.red() + (on.red() - off.red()) * t),
                       int(off.green() + (on.green() - off.green()) * t),
                       int(off.blue() + (on.blue() - off.blue()) * t),
                       int(off.alpha() + (255 - off.alpha()) * t))
        painter.setPen(Qt.NoPen)
        painter.setBrush(track)
        painter.drawRoundedRect(QRectF(0, 2, 42, 20), 10, 10)
        painter.setBrush(QColor("white"))
        painter.drawEllipse(QRectF(3 + 20 * t, 3.5, 17, 17))
        if self.keyboard_focus:
            painter.setBrush(Qt.NoBrush)
            painter.setPen(QPen(theme.accent.lighter(140), 1.5, Qt.DashLine))
            painter.drawRoundedRect(QRectF(0.5, 1.5, 41, 21), 10.5, 10.5)


class GlowSlider(_KeyboardFocus, QWidget):
    """Curseur : piste fine, remplissage d'accent, poignée lumineuse au survol."""
    valueChanged = Signal(int)
    sliderPressed = Signal()
    sliderReleased = Signal()
    userChanged = Signal(int)

    def __init__(self, maximum=100, parent=None):
        super().__init__(parent)
        self._min, self._max, self._value = 0, maximum, 0
        self._down = False
        self.setFixedHeight(22)
        self.setMinimumWidth(40)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setMouseTracking(True)
        self._hover = _Hover(self)
        theme.changed.connect(self.update)

    # API proche de QSlider
    def setRange(self, low, high):
        self._min, self._max = low, max(low, high)
        self._value = max(low, min(self._max, self._value))
        self.update()

    def maximum(self):
        return self._max

    def value(self):
        return self._value

    def isSliderDown(self):
        return self._down

    def setValue(self, value):
        value = max(self._min, min(self._max, int(value)))
        if value != self._value:
            self._value = value
            self.valueChanged.emit(value)
            self.update()

    def _from_x(self, x):
        left, right = 9, self.width() - 9
        ratio = 0.0 if right <= left else max(0.0, min(1.0, (x - left) / (right - left)))
        return self._min + round(ratio * (self._max - self._min))

    def _set_user(self, value):
        before = self._value
        self.setValue(value)
        if self._value != before:
            self.userChanged.emit(self._value)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and self._max > self._min:
            self._down = True
            self.sliderPressed.emit()
            self._set_user(self._from_x(event.position().x()))
            self._hover.go(1)

    def mouseMoveEvent(self, event):
        if self._down:
            self._set_user(self._from_x(event.position().x()))

    def mouseReleaseEvent(self, event):
        if self._down:
            self._down = False
            self.sliderReleased.emit()
            self.update()

    def wheelEvent(self, event):
        event.ignore()

    def keyPressEvent(self, event):
        step = max(1, (self._max - self._min) // 50)
        moves = {Qt.Key_Left: -step, Qt.Key_Right: step, Qt.Key_Home: self._min - self._value,
                 Qt.Key_End: self._max - self._value}
        if event.key() in moves:
            self.sliderPressed.emit()
            self._set_user(self._value + moves[event.key()])
            self.sliderReleased.emit()
        else:
            super().keyPressEvent(event)

    def enterEvent(self, event):
        self._hover.go(1)

    def leaveEvent(self, event):
        if not self._down:
            self._hover.go(0)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        left, right, middle = 9.0, self.width() - 9.0, self.height() / 2
        span = self._max - self._min
        x = left + (right - left) * ((self._value - self._min) / span if span else 0)
        hover, accent = self._hover.value_now, theme.accent
        thickness = 4 + 1.5 * hover
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(255, 255, 255, 46))
        painter.drawRoundedRect(QRectF(left, middle - thickness / 2, right - left, thickness),
                                thickness / 2, thickness / 2)
        if x > left:
            gradient = QLinearGradient(left, 0, max(x, left + 1), 0)
            gradient.setColorAt(0, accent.lighter(115))
            gradient.setColorAt(1, accent.lighter(150))
            painter.setBrush(gradient)
            painter.drawRoundedRect(QRectF(left, middle - thickness / 2, x - left, thickness),
                                    thickness / 2, thickness / 2)
        radius = 5.5 + 2 * hover
        if hover > 0.01:
            halo = QRadialGradient(QPointF(x, middle), radius * 2.6)
            tint = QColor(accent.lighter(140))
            tint.setAlpha(int(110 * hover))
            halo.setColorAt(0, tint)
            tint.setAlpha(0)
            halo.setColorAt(1, tint)
            painter.setBrush(halo)
            painter.drawEllipse(QPointF(x, middle), radius * 2.6, radius * 2.6)
        painter.setBrush(QColor("white"))
        painter.drawEllipse(QPointF(x, middle), radius, radius)
        if self.keyboard_focus:
            painter.setBrush(Qt.NoBrush)
            painter.setPen(QPen(accent.lighter(140), 1.5, Qt.DashLine))
            painter.drawEllipse(QPointF(x, middle), radius + 3, radius + 3)
