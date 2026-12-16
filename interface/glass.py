"""Concept Glass / OS Native (§7.1)."""
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import (QCheckBox, QFrame, QHBoxLayout, QLabel, QLineEdit, QMenu,
                               QSlider, QVBoxLayout)

from interface import icons, theme
from interface.floating import (MODES, ElidedLabel, FloatingWidget, SeekSlider, clock,
                                tool_button)
from interface.lyrics_view import LyricsView

PANEL = ("QFrame#panel { background: rgba(8,16,48,110); border: 1px solid rgba(120,160,255,55);"
         " border-radius: 14px; }")


def rounded_cover(path: str, size: int) -> QPixmap:
    source = QPixmap(path) if path else QPixmap()
    if source.isNull():
        source = icons.app_pixmap(size * 2)
    source = source.scaled(size * 2, size * 2, Qt.KeepAspectRatioByExpanding,
                           Qt.SmoothTransformation)
    result = QPixmap(size * 2, size * 2)
    result.fill(Qt.transparent)
    painter = QPainter(result)
    painter.setRenderHint(QPainter.Antialiasing)
    clip = QPainterPath()
    clip.addRoundedRect(QRectF(0, 0, size * 2, size * 2), 24, 24)
    painter.setClipPath(clip)
    painter.drawPixmap((size * 2 - source.width()) // 2, (size * 2 - source.height()) // 2, source)
    painter.end()
    result.setDevicePixelRatio(2)
    return result


class GlassWidget(FloatingWidget):
    name = "glass"
    base_width = 480
    default_size = (480, 540)

    def panel(self):
        frame = QFrame()
        frame.setObjectName("panel")
        frame.setStyleSheet(PANEL)
        return frame

    def build(self):
        player = self.app.player
        self.setMinimumSize(400, 420)
        root = QVBoxLayout(self)
        root.setContentsMargins(10, 8, 10, 10)
        root.setSpacing(8)

        # barre de titre
        title_bar = QHBoxLayout()
        logo = QLabel()
        logo.setPixmap(icons.app_pixmap(56).scaled(28, 28, Qt.KeepAspectRatio,
                                                   Qt.SmoothTransformation))
        title_bar.addWidget(logo)
        title_bar.addWidget(QLabel("Paroles Musique"))
        title_bar.addStretch()
        title_bar.addWidget(tool_button("minimize", "Réduire", self.minimize, 16))
        title_bar.addWidget(tool_button("maximize", "Agrandir / restaurer", self.enlarge, 16))
        title_bar.addWidget(tool_button("close", "Fermer", self.close, 16))
        root.addLayout(title_bar)

        # morceau et commandes
        top = self.panel()
        row = QHBoxLayout(top)
        row.setContentsMargins(14, 12, 14, 12)
        self.cover = QLabel()
        row.addWidget(self.cover)
        middle = QVBoxLayout()
        head = QHBoxLayout()
        names = QVBoxLayout()
        self.title = ElidedLabel(13, bold=True)
        self.artist = ElidedLabel(10, theme.MUTED)
        names.addWidget(self.title)
        names.addWidget(self.artist)
        head.addLayout(names, 1)
        head.addWidget(tool_button("previous", "Précédent", player.previous, 20, "round"))
        self.play_button = tool_button("play", "Lecture / pause", player.toggle, 30, "play")
        head.addWidget(self.play_button)
        head.addWidget(tool_button("next", "Suivant", player.next, 20, "round"))
        for button, radius in zip((head.itemAt(1).widget(), self.play_button,
                                   head.itemAt(3).widget()), (19, 26, 19)):
            button.setFixedSize(radius * 2, radius * 2)
            button.setStyleSheet(f"border-radius:{radius}px;")
        middle.addLayout(head)
        self.seek = SeekSlider(player)
        middle.addWidget(self.seek)
        under = QHBoxLayout()
        self.elapsed = QLabel("00:00")
        self.total = QLabel("00:00")
        self.shuffle_button = tool_button("shuffle", "Lecture aléatoire", self.toggle_shuffle, 18)
        self.shuffle_button.setCheckable(True)
        self.shuffle_button.setChecked(player.queue.shuffle)
        self.repeat_button = tool_button("repeat", "Répétition", self.cycle_repeat, 18)
        self.repeat_button.setCheckable(True)
        self.favorite_button = tool_button("heart", "Favori", self.app.toggle_favorite, 18)
        under.addWidget(self.elapsed)
        under.addWidget(self.total)
        under.addStretch()
        under.addWidget(self.shuffle_button)
        under.addWidget(self.repeat_button)
        under.addWidget(self.favorite_button)
        middle.addLayout(under)
        self.volume = QSlider(Qt.Horizontal)
        self.volume.setRange(0, 100)
        self.volume.setValue(self.app.db.get("volume", 80))
        self.volume.setToolTip("Volume")
        self.volume.valueChanged.connect(self.app.set_volume)
        volume_row = QHBoxLayout()
        volume_row.addWidget(QLabel("Volume"))
        volume_row.addWidget(self.volume)
        middle.addLayout(volume_row)
        row.addLayout(middle, 1)
        root.addWidget(top)

        # paroles
        lyrics_panel = self.panel()
        inside = QVBoxLayout(lyrics_panel)
        header = QHBoxLayout()
        bars = QLabel()
        bars.setPixmap(icons.pixmap("bars", theme.ACCENT, 18))
        header.addWidget(bars)
        self.status = ElidedLabel(10, theme.MUTED)
        self.status.setText("Paroles")
        header.addWidget(self.status, 1)
        self.auto = QCheckBox("Auto-scroll")
        self.auto.setChecked(True)
        header.addWidget(self.auto)
        inside.addLayout(header)
        self.view = LyricsView()
        self.view.seek_requested.connect(player.seek)
        self.auto.toggled.connect(self.view.set_auto_scroll)
        inside.addWidget(self.view, 1)
        root.addWidget(lyrics_panel, 1)

        # recherche et réglages
        bottom = self.panel()
        bar = QHBoxLayout(bottom)
        bar.setContentsMargins(12, 4, 24, 4)
        glass = QLabel()
        glass.setPixmap(icons.pixmap("search", theme.TEXT, 18))
        bar.addWidget(glass)
        self.search = QLineEdit(placeholderText="Recherche…")
        self.search.returnPressed.connect(
            lambda: self.app.open_library(search=self.search.text()))
        bar.addWidget(self.search, 1)
        bar.addWidget(tool_button("gear", "Réglages",
                                  lambda: self.app.open_library(tab="settings")))
        self.pin = tool_button("pin", "Toujours au premier plan", self.toggle_pin)
        self.pin.setCheckable(True)
        self.pin.setChecked(self.mode == "top")
        bar.addWidget(self.pin)
        bar.addWidget(tool_button("more", "Plus", self.open_menu))
        root.addWidget(bottom)
        player.status.connect(lambda text: self.status.setText(text or "Paroles en cours…"))

    def rescale(self, scale):
        self.title.set_scale(scale)
        self.artist.set_scale(scale)
        self.view.set_scale(scale)
        self.cover.setPixmap(rounded_cover(self._cover_path(), int(108 * scale)))

    def _cover_path(self):
        track = self.app.player.track
        return track["cover_path"] if track else ""

    def on_track(self, track):
        self.title.setText(track["title"] if track else "Aucun morceau")
        self.artist.setText(track["artist"] if track else "")
        self.cover.setPixmap(rounded_cover(self._cover_path(),
                                           int(108 * max(.8, self.width() / self.base_width))))
        favorite = bool(track and track["favorite"])
        self.favorite_button.setIcon(
            icons.icon("heart_full", "#ff5c8a") if favorite else icons.icon("heart"))

    def on_position(self, position, duration):
        if not self.isVisible():      # masqué : aucun travail inutile en arrière-plan
            return
        self.seek.follow(position, duration)
        self.elapsed.setText(clock(position))
        self.total.setText(f"/ {clock(duration)}")
        self.view.set_position(position)

    def on_playing(self, playing):
        self.play_button.setIcon(icons.icon("pause" if playing else "play"))

    def on_lyrics_status(self, track_id, message):
        super().on_lyrics_status(track_id, message)
        self.status.setText(message or "Paroles en cours…")

    def toggle_shuffle(self):
        self.shuffle_button.setChecked(self.app.player.toggle_shuffle())

    def cycle_repeat(self):
        self.show_repeat(self.app.player.cycle_repeat())

    def show_repeat(self, mode):
        self.repeat_button.setIcon(icons.icon("repeat_one" if mode == "one" else "repeat"))
        self.repeat_button.setChecked(mode != "off")

    def minimize(self):
        if self.mode == "discreet":
            self.app.set_widget_visible(self.name, False)
        else:
            self.showMinimized()

    def enlarge(self):
        if self.locked:
            return
        big = self.width() < 600
        self.resize(*((680, 760) if big else self.default_size))

    def toggle_pin(self):
        self.set_mode("normal" if self.mode == "top" else "top")
        self.pin.setChecked(self.mode == "top")

    def open_menu(self):
        menu = QMenu(self)
        menu.addAction("Bibliothèque", self.app.open_library)
        menu.addAction("File d'attente", lambda: self.app.open_library(tab="queue"))
        menu.addAction("Modifier les paroles", self.app.open_editor)
        menu.addAction("Rechercher à nouveau les paroles", self.app.search_lyrics_again)
        self.app.current_playlist_menu(menu)
        self.app.add_player_actions(menu)
        if self.app.db.get("genius_token"):
            menu.addAction("Ouvrir la page Genius", self.app.open_genius)
        menu.addSeparator()
        for key, label in MODES.items():
            action = menu.addAction(label, lambda k=key: self.app.set_widget_mode(self.name, k))
            action.setCheckable(True)
            action.setChecked(self.mode == key)
        lock = menu.addAction("Verrouiller la position", lambda: self.set_locked(not self.locked))
        lock.setCheckable(True)
        lock.setChecked(self.locked)
        menu.addAction("Ignorer la souris (Ctrl+Alt+T)", self.app.toggle_passthrough)
        menu.addAction("Afficher le widget Zen",
                       lambda: self.app.set_widget_visible("zen", True))
        menu.addAction("Masquer ce widget",
                       lambda: self.app.set_widget_visible(self.name, False))
        menu.exec(self.cursor().pos())

    def showEvent(self, event):
        super().showEvent(event)
        self.show_repeat(self.app.player.queue.repeat)

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setPen(QColor(255, 255, 255, 30))
        painter.drawLine(18, 2, self.width() - 18, 2)   # reflet du « verre »
