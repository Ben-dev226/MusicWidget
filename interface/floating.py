"""Comportements communs aux widgets (§7.3 à §7.5)."""
from PySide6.QtCore import QEvent, QRect, Qt, QTimer
from PySide6.QtGui import QColor, QGuiApplication, QKeySequence, QLinearGradient, QPainter, QPen, QShortcut
from PySide6.QtWidgets import (QAbstractButton, QApplication, QLabel, QSizeGrip, QSlider, QToolButton,
                               QWidget)

from interface import icons, theme

MODES = {"top": "Toujours au premier plan", "normal": "Fenêtre normale",
         "discreet": "Mode discret"}


def tool_button(name, tip, slot, size=20, object_name=""):
    button = QToolButton()
    button.setIcon(icons.icon(name))
    button.setIconSize(button.iconSize().scaled(size, size, Qt.IgnoreAspectRatio))
    button.setToolTip(tip)
    button.setCursor(Qt.PointingHandCursor)
    button.setFocusPolicy(Qt.TabFocus)
    if object_name:
        button.setObjectName(object_name)
    button.clicked.connect(lambda _=False: slot())
    return button


class SeekSlider(QSlider):
    """Un clic sur la barre saute directement à l'endroit visé."""

    def __init__(self, player):
        super().__init__(Qt.Horizontal)
        self.player = player
        self.setCursor(Qt.PointingHandCursor)
        self.sliderReleased.connect(lambda: player.seek(self.value()))

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and self.maximum() > 0:
            ratio = max(0.0, min(1.0, event.position().x() / max(1, self.width())))
            self.setValue(int(ratio * self.maximum()))
        super().mousePressEvent(event)

    def wheelEvent(self, event):
        event.ignore()          # la molette règle l'opacité du widget

    def follow(self, position, duration):
        if not self.isSliderDown():
            self.setRange(0, max(duration, 0))
            self.setValue(position)


class ElidedLabel(QLabel):
    def __init__(self, size=11, color=theme.TEXT, bold=False):
        super().__init__()
        self._text = ""
        self._base = size
        self._style = f"color:{color}; font-weight:{700 if bold else 400};"
        self.setMinimumWidth(40)
        self.set_scale(1.0)

    def set_scale(self, scale):
        self.setStyleSheet(f"{self._style} font-size:{self._base * scale:.1f}pt;")
        self._elide()

    def setText(self, text):
        self._text = text
        self.setToolTip(text)
        self._elide()

    def _elide(self):
        super().setText(self.fontMetrics().elidedText(self._text, Qt.ElideRight, self.width()))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._elide()


class FloatingWidget(QWidget):
    name = "widget"
    base_width = 480
    default_size = (480, 520)
    default_opacity = 0.97

    def __init__(self, app):
        super().__init__()
        self.app = app
        self.setObjectName(self.name)
        self.setWindowTitle(f"MusicWidget — {self.name.capitalize()}")
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setStyleSheet(theme.FLOATING)
        db = app.db
        self.mode = db.get(f"{self.name}.mode", "top")
        self.locked = db.get(f"{self.name}.locked", False)
        self.opacity = db.get(f"{self.name}.opacity", self.default_opacity)
        self.passthrough = False      # jamais restauré : évite un widget « bloqué » au démarrage
        self._save_timer = QTimer(self, singleShot=True, interval=500)
        self._save_timer.timeout.connect(lambda: app.quitting or self._save_geometry())
        self._press = None
        self.resize(*self.default_size)
        self.build()
        self.grip = QSizeGrip(self)
        self.grip.setFixedSize(18, 18)
        self.grip.setVisible(not self.locked)
        self._restore_geometry()
        self.apply_flags()

        self._shortcuts()
        app.player.track_changed.connect(self.on_track)
        app.player.position_changed.connect(self.on_position)
        app.player.playing_changed.connect(self.on_playing)
        app.lyrics.changed.connect(self.on_lyrics)
        app.lyrics.status.connect(self.on_lyrics_status)

    # -- à définir par les sous-classes ----------------------------------------
    def build(self): ...
    def on_track(self, track): ...
    def on_position(self, position, duration): ...
    def on_playing(self, playing): ...
    def rescale(self, scale): ...

    def _shortcuts(self):
        """Raccourcis quand le widget a le focus (les globaux restent Ctrl+Alt+…)."""
        player = self.app.player
        keys = {"Space": player.toggle, "Left": lambda: player.seek(player.position - 5000),
                "Right": lambda: player.seek(player.position + 5000),
                "Up": lambda: self.app.set_volume(self.app.db.get("volume", 80) + 5),
                "Down": lambda: self.app.set_volume(self.app.db.get("volume", 80) - 5),
                "N": player.next, "P": player.previous}
        for key, action in keys.items():
            QShortcut(QKeySequence(key), self, activated=action).setContext(
                Qt.WidgetWithChildrenShortcut)

    # -- paroles -----------------------------------------------------------------
    def on_lyrics(self, track_id, lines, source):
        track = self.app.player.track
        if track and track["track_id"] == track_id:
            self.view.set_lines(lines)
            self.view.set_position(self.app.player.position)

    def on_lyrics_status(self, track_id, message):
        track = self.app.player.track
        if track and track["track_id"] == track_id and not self.view.lines:
            self.view.set_lines([], message or "Aucune parole")

    # -- fenêtre -------------------------------------------------------------------
    def apply_flags(self):
        visible = self.isVisible()
        flags = Qt.Tool if self.mode == "discreet" else Qt.Window
        flags |= Qt.FramelessWindowHint
        if self.mode != "normal":
            flags |= Qt.WindowStaysOnTopHint
        if self.passthrough:
            flags |= Qt.WindowTransparentForInput
        self.setWindowFlags(flags)
        self.apply_opacity()
        if visible:
            self.show()

    def apply_opacity(self, hover=False):
        value = self.opacity
        if self.mode == "discreet" and not hover:
            value = min(value, 0.4)
        self.setWindowOpacity(value)

    def set_mode(self, mode):
        self.mode = mode
        self.app.db.set(f"{self.name}.mode", mode)
        self.apply_flags()

    def set_locked(self, locked):
        self.locked = locked
        self.app.db.set(f"{self.name}.locked", locked)
        self.grip.setVisible(not locked)

    def set_passthrough(self, enabled):
        self.passthrough = enabled
        self.apply_flags()

    def set_opacity(self, value):
        self.opacity = round(max(0.2, min(1.0, value)), 2)
        self.app.db.set(f"{self.name}.opacity", self.opacity)
        self.apply_opacity(hover=True)

    def reset_geometry(self):
        area = QGuiApplication.primaryScreen().availableGeometry()
        self.resize(*self.default_size)
        self.move(area.center() - self.rect().center())

    def _restore_geometry(self):
        saved = self.app.db.get(f"{self.name}.geometry")
        if saved and any(s.availableGeometry().intersects(QRect(*saved))
                         for s in QGuiApplication.screens()):
            self.setGeometry(QRect(*saved))
        else:                      # premier lancement ou écran débranché
            self.reset_geometry()
            if self.name == "zen":
                self.move(self.x() + 260, self.y() + 40)

    def _save_geometry(self):
        if not self.isMinimized():
            g = self.geometry()
            self.app.db.set(f"{self.name}.geometry", [g.x(), g.y(), g.width(), g.height()])

    # -- événements ------------------------------------------------------------------
    def showEvent(self, event):
        super().showEvent(event)
        self.on_position(self.app.player.position, self.app.player.duration)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.grip.move(self.width() - 22, self.height() - 22)
        self.grip.raise_()
        self.rescale(max(0.8, min(1.8, self.width() / self.base_width)))
        self._save_timer.start()

    def moveEvent(self, event):
        super().moveEvent(event)
        self._save_timer.start()

    def mousePressEvent(self, event):
        target = self.childAt(event.position().toPoint())
        if (event.button() == Qt.LeftButton and not self.locked
                and not isinstance(target, (QAbstractButton, QSlider))):
            self._press = event.position()

    def mouseMoveEvent(self, event):
        # Le déplacement ne commence qu'après un vrai glissement : le double-clic
        # sur une ligne de paroles reste possible.
        if (self._press is not None and self.windowHandle()
                and (event.position() - self._press).manhattanLength()
                >= QApplication.startDragDistance()):
            self._press = None
            self.windowHandle().startSystemMove()

    def mouseReleaseEvent(self, event):
        self._press = None

    def wheelEvent(self, event):
        step = event.angleDelta().y()
        if step:
            self.set_opacity(self.opacity + (0.05 if step > 0 else -0.05))
            event.accept()

    def enterEvent(self, event):
        self.apply_opacity(hover=True)

    def leaveEvent(self, event):
        self.apply_opacity()

    def closeEvent(self, event):
        if self.app.quitting:
            event.accept()
        else:
            event.ignore()
            self.app.request_close(self)

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.WindowStateChange:
            self._save_timer.stop()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        area = self.rect().adjusted(1, 1, -1, -1)
        gradient = QLinearGradient(0, 0, self.width(), self.height())
        gradient.setColorAt(0, QColor(38, 66, 150, 238))
        gradient.setColorAt(0.5, QColor(16, 30, 80, 238))
        gradient.setColorAt(1, QColor(30, 40, 100, 238))
        painter.setBrush(gradient)
        painter.setPen(QPen(QColor(90, 160, 255, 170), 1.5))
        painter.drawRoundedRect(area, 18, 18)


def clock(millis: int) -> str:
    seconds = max(0, millis) // 1000
    return f"{seconds // 60:02d}:{seconds % 60:02d}"


