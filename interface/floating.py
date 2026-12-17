"""Comportements communs aux widgets (§7.3 à §7.5) et leur habillage."""
from PySide6.QtCore import QEvent, QRect, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import (QColor, QFontMetrics, QGuiApplication, QKeySequence,
                           QLinearGradient, QPainter, QPainterPath, QPen, QPixmap,
                           QRadialGradient, QShortcut)
from PySide6.QtWidgets import QApplication, QLabel, QSizeGrip, QWidget

from interface import design, theme
from interface.design import GlowSlider, IconButton

MODES = {"top": "Toujours au premier plan", "normal": "Fenêtre normale",
         "discreet": "Mode discret"}
MARGIN = 16          # marge transparente autour de la carte : sert à l'ombre
RADIUS = 20


def tool_button(name, tip, slot, size=34, icon_size=17, variant="ghost"):
    button = IconButton(name, tip, size, icon_size, variant)
    button.clicked.connect(lambda _=False: slot())
    return button


class SeekSlider(GlowSlider):
    """Barre de progression : un clic saute à l'endroit visé, le lâcher déplace la lecture."""

    def __init__(self, player):
        super().__init__(0)
        self.player = player
        self.sliderReleased.connect(lambda: player.seek(self.value()))

    def follow(self, position, duration):
        if not self.isSliderDown():
            self.setRange(0, max(duration, 0))
            self.setValue(position)


class ElidedLabel(QLabel):
    def __init__(self, size=11, color=design.TEXT, bold=False):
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
    base_width = 520           # largeur de la carte à l'échelle 1
    default_size = (552, 640)  # carte + marges
    default_opacity = 0.97
    uses_backdrop = False      # fond = pochette floutée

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
        self._backdrop = (None, None)
        self._toast = ""
        self._toast_timer = QTimer(self, singleShot=True, interval=1100)
        self._toast_timer.timeout.connect(self._clear_toast)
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
        design.theme.changed.connect(self.update)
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

    def pads(self, x, top, bottom=None):
        """Marges d'une disposition interne : marge de l'ombre + remplissage de la carte."""
        return (MARGIN + x, MARGIN + top, MARGIN + x,
                MARGIN + (top if bottom is None else bottom))

    def card(self) -> QRectF:
        return QRectF(self.rect()).adjusted(MARGIN, MARGIN, -MARGIN, -MARGIN)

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
        self.flash("Position verrouillée" if locked else "Position libre")

    def set_passthrough(self, enabled):
        self.passthrough = enabled
        self.apply_flags()

    def set_opacity(self, value):
        self.opacity = round(max(0.2, min(1.0, value)), 2)
        self.app.db.set(f"{self.name}.opacity", self.opacity)
        self.apply_opacity(hover=True)
        self.flash(f"Opacité {round(self.opacity * 100)} %")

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
                self.move(self.x() + 300, self.y() + 40)

    def _save_geometry(self):
        if not self.isMinimized():
            g = self.geometry()
            self.app.db.set(f"{self.name}.geometry", [g.x(), g.y(), g.width(), g.height()])

    # -- retour visuel ------------------------------------------------------------
    def flash(self, text):
        self._toast = text
        self._toast_timer.start()
        self.update()

    def _clear_toast(self):
        self._toast = ""
        self.update()

    # -- événements ------------------------------------------------------------------
    def showEvent(self, event):
        super().showEvent(event)
        self.on_position(self.app.player.position, self.app.player.duration)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.grip.move(self.width() - MARGIN - 24, self.height() - MARGIN - 24)
        self.grip.raise_()
        self.rescale(max(0.8, min(1.8, (self.width() - 2 * MARGIN) / self.base_width)))
        self._save_timer.start()

    def moveEvent(self, event):
        super().moveEvent(event)
        self._save_timer.start()

    def mousePressEvent(self, event):
        target = self.childAt(event.position().toPoint())
        if (event.button() == Qt.LeftButton and not self.locked
                and not isinstance(target, (IconButton, GlowSlider))):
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

    # -- peinture ---------------------------------------------------------------------
    def backdrop_pixmap(self, size: QSize):
        track = self.app.player.track
        path = (track or {}).get("cover_path", "")
        key = (path, design._stamp(path) if path else 0, size.width(), size.height())
        if self._backdrop[0] != key:
            source = QPixmap(path) if path else QPixmap()
            self._backdrop = (key, design.blurred(source, size) if not source.isNull() else None)
        return self._backdrop[1]

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        card = self.card()
        # ombre portée : traits concentriques de plus en plus pâles
        painter.setBrush(Qt.NoBrush)
        for i in range(MARGIN):
            alpha = 46 * (1 - i / MARGIN) ** 2.2
            painter.setPen(QPen(QColor(0, 0, 0, int(alpha)), 1.2))
            painter.drawRoundedRect(card.adjusted(-i, -i + 3, i, i + 3), RADIUS + i, RADIUS + i)
        clip = QPainterPath()
        clip.addRoundedRect(card, RADIUS, RADIUS)
        painter.save()
        painter.setClipPath(clip)
        accent = design.theme
        gradient = QLinearGradient(card.topLeft(), card.bottomRight())
        gradient.setColorAt(0, accent.tone(0.36, 0.62, 244))
        gradient.setColorAt(0.55, accent.tone(0.17, 0.66, 246))
        gradient.setColorAt(1, accent.tone(0.10, 0.60, 248))
        painter.fillRect(card, gradient)
        if self.uses_backdrop:
            backdrop = self.backdrop_pixmap(card.size().toSize())
            if backdrop:
                painter.setOpacity(0.9)
                painter.drawPixmap(card.topLeft(), backdrop)
                painter.setOpacity(1)
                scrim = QLinearGradient(card.topLeft(), card.bottomLeft())
                scrim.setColorAt(0, QColor(4, 8, 24, 120))
                scrim.setColorAt(0.5, QColor(4, 8, 24, 90))
                scrim.setColorAt(1, QColor(4, 8, 24, 190))
                painter.fillRect(card, scrim)
        glow = QRadialGradient(card.topLeft(), card.width() * 0.85)
        tint = QColor(accent.accent)
        tint.setAlpha(70)
        glow.setColorAt(0, tint)
        tint.setAlpha(0)
        glow.setColorAt(1, tint)
        painter.fillRect(card, glow)
        painter.restore()
        # reflet du « verre » sur le bord supérieur, puis liseré
        edge = QLinearGradient(card.topLeft(), card.bottomLeft())
        edge.setColorAt(0, QColor(255, 255, 255, 90))
        edge.setColorAt(0.25, QColor(255, 255, 255, 30))
        edge.setColorAt(1, QColor(255, 255, 255, 20))
        painter.setPen(QPen(edge, 1.2))
        painter.setBrush(Qt.NoBrush)
        painter.drawRoundedRect(card.adjusted(0.6, 0.6, -0.6, -0.6), RADIUS, RADIUS)
        if self._toast:
            self._paint_toast(painter, card)

    def _paint_toast(self, painter, card):
        font = painter.font()
        font.setPointSizeF(10)
        font.setBold(True)
        painter.setFont(font)
        width = QFontMetrics(font).horizontalAdvance(self._toast) + 34
        pill = QRectF(0, 0, width, 30)
        pill.moveCenter(card.center())
        pill.moveTop(card.top() + 14)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(5, 10, 28, 215))
        painter.drawRoundedRect(pill, 15, 15)
        painter.setPen(QColor(design.TEXT))
        painter.drawText(pill, Qt.AlignCenter, self._toast)


def clock(millis: int) -> str:
    seconds = max(0, millis) // 1000
    return f"{seconds // 60:02d}:{seconds % 60:02d}"
