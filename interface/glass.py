"""Concept Glass / OS Native (§7.1)."""
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QLinearGradient, QPainter
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QLineEdit, QMenu, QVBoxLayout, QWidget

from interface import design, icons
from interface.design import GlowSlider, IconButton, Toggle
from interface.floating import (MODES, ElidedLabel, FloatingWidget, SeekSlider, clock,
                                tool_button)
from interface.lyrics_view import LyricsView

PANEL = ("QFrame#panel { background: rgba(255,255,255,16); border: 1px solid rgba(255,255,255,28);"
         " border-radius: 18px; }")
COVER = 132


class Logo(QWidget):
    def __init__(self, size=30):
        super().__init__()
        self.setFixedSize(size, size)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        gradient = QLinearGradient(0, 0, self.width(), self.height())
        gradient.setColorAt(0, design.theme.accent.lighter(140))
        gradient.setColorAt(1, design.theme.accent.darker(150))
        painter.setPen(Qt.NoPen)
        painter.setBrush(gradient)
        painter.drawEllipse(self.rect())
        side = self.width() * 0.56
        painter.drawPixmap(QRectF((self.width() - side) / 2, (self.height() - side) / 2,
                                  side, side), icons.pixmap("note", "#ffffff", 20),
                           QRectF(0, 0, 40, 40))


def label(text, size=10, color=design.MUTED, bold=False):
    result = QLabel(text)
    result.setStyleSheet(f"color:{color}; font-size:{size}pt; font-weight:{700 if bold else 400};")
    return result


class GlassWidget(FloatingWidget):
    name = "glass"

    def panel(self):
        frame = QFrame()
        frame.setObjectName("panel")
        frame.setStyleSheet(PANEL)
        return frame

    def build(self):
        player = self.app.player
        self.setMinimumSize(440 + 32, 500 + 32)
        root = QVBoxLayout(self)
        root.setContentsMargins(*self.pads(18, 14, 18))
        root.setSpacing(12)

        # barre de titre
        title_bar = QHBoxLayout()
        title_bar.setSpacing(10)
        title_bar.addWidget(Logo())
        name = label("Paroles Musique", 11, design.TEXT, True)
        title_bar.addWidget(name)
        title_bar.addStretch()
        title_bar.addWidget(tool_button("minimize", "Réduire", self.minimize, 30, 14))
        title_bar.addWidget(tool_button("maximize", "Agrandir / restaurer", self.enlarge, 30, 14))
        title_bar.addWidget(tool_button("close", "Fermer", self.close, 30, 14))
        root.addLayout(title_bar)

        # morceau et commandes
        top = self.panel()
        row = QHBoxLayout(top)
        row.setContentsMargins(14, 14, 16, 14)
        row.setSpacing(16)
        self.cover = QLabel()
        self.cover.setFixedSize(COVER, COVER)
        row.addWidget(self.cover, 0, Qt.AlignTop)
        middle = QVBoxLayout()
        middle.setSpacing(2)
        self.title = ElidedLabel(15, bold=True)
        self.artist = ElidedLabel(11, design.MUTED)
        middle.addWidget(self.title)
        middle.addWidget(self.artist)
        middle.addStretch()
        controls = QHBoxLayout()
        controls.setSpacing(6)
        self.shuffle_button = tool_button("shuffle", "Lecture aléatoire", self.toggle_shuffle)
        self.shuffle_button.setCheckable(True)
        self.shuffle_button.setChecked(player.queue.shuffle)
        self.repeat_button = tool_button("repeat", "Répétition", self.cycle_repeat)
        self.repeat_button.setCheckable(True)
        self.favorite_button = tool_button("heart", "Favori", self.app.toggle_favorite)
        controls.addWidget(self.shuffle_button)
        controls.addStretch()
        controls.addWidget(tool_button("previous", "Précédent", player.previous, 42, 17, "round"))
        self.play_button = tool_button("play", "Lecture / pause", player.toggle, 68, 26,
                                       "primary")
        controls.addWidget(self.play_button)
        controls.addWidget(tool_button("next", "Suivant", player.next, 42, 17, "round"))
        controls.addStretch()
        controls.addWidget(self.repeat_button)
        controls.addWidget(self.favorite_button)
        middle.addLayout(controls)
        seek_row = QHBoxLayout()
        seek_row.setSpacing(8)
        self.elapsed = label("00:00", 9)
        self.total = label("00:00", 9)
        self.seek = SeekSlider(player)
        seek_row.addWidget(self.elapsed)
        seek_row.addWidget(self.seek, 1)
        seek_row.addWidget(self.total)
        middle.addLayout(seek_row)
        row.addLayout(middle, 1)
        root.addWidget(top)

        # paroles
        lyrics_panel = self.panel()
        inside = QVBoxLayout(lyrics_panel)
        inside.setContentsMargins(16, 12, 16, 10)
        header = QHBoxLayout()
        header.setSpacing(8)
        bars = QLabel()
        bars.setPixmap(icons.pixmap("bars", design.theme.accent.lighter(130).name(), 18))
        self.bars = bars
        header.addWidget(bars)
        self.status = ElidedLabel(10, design.MUTED)
        self.status.setText("Paroles")
        header.addWidget(self.status, 1)
        header.addWidget(label("Auto-scroll", 10))
        self.auto = Toggle(True)
        header.addWidget(self.auto)
        inside.addLayout(header)
        self.view = LyricsView()
        self.view.seek_requested.connect(player.seek)
        self.auto.toggled.connect(self.view.set_auto_scroll)
        inside.addWidget(self.view, 1)
        root.addWidget(lyrics_panel, 1)

        # recherche, volume et réglages
        bottom = self.panel()
        bar = QHBoxLayout(bottom)
        bar.setContentsMargins(14, 6, 28, 6)
        bar.setSpacing(6)
        glass = QLabel()
        glass.setPixmap(icons.pixmap("search", design.MUTED, 18))
        bar.addWidget(glass)
        self.search = QLineEdit(placeholderText="Recherche…")
        self.search.returnPressed.connect(
            lambda: self.app.open_library(search=self.search.text()))
        bar.addWidget(self.search, 1)
        bar.addWidget(IconButton("volume", "Volume", 30, 16))
        self.volume = GlowSlider(100)
        self.volume.setFixedWidth(84)
        self.volume.setValue(self.app.db.get("volume", 80))
        self.volume.setToolTip("Volume")
        self.volume.valueChanged.connect(self.app.set_volume)
        bar.addWidget(self.volume)
        bar.addWidget(tool_button("gear", "Réglages",
                                  lambda: self.app.open_library(tab="settings")))
        self.pin = tool_button("pin", "Toujours au premier plan", self.toggle_pin)
        self.pin.setCheckable(True)
        self.pin.setChecked(self.mode == "top")
        bar.addWidget(self.pin)
        bar.addWidget(tool_button("more", "Plus", self.open_menu))
        root.addWidget(bottom)
        player.status.connect(lambda text: self.status.setText(text or "Paroles en cours…"))
        design.theme.changed.connect(lambda: self.bars.setPixmap(
            icons.pixmap("bars", design.theme.accent.lighter(130).name(), 18)))

    def rescale(self, scale):
        self.title.set_scale(scale)
        self.artist.set_scale(scale)
        self.view.set_scale(scale)
        self.cover.setPixmap(self._cover_pixmap())

    def _cover_pixmap(self):
        track = self.app.player.track or {}
        return design.cover(track.get("cover_path", ""), COVER, 16, track.get("title", ""))

    def on_track(self, track):
        self.title.setText(track["title"] if track else "Aucun morceau")
        self.artist.setText(track["artist"] if track else "")
        self.cover.setPixmap(self._cover_pixmap())
        favorite = bool(track and track["favorite"])
        self.favorite_button.set_icon("heart_full" if favorite else "heart",
                                      "#ff6b95" if favorite else design.TEXT)

    def on_position(self, position, duration):
        if not self.isVisible():      # masqué : aucun travail inutile en arrière-plan
            return
        self.seek.follow(position, duration)
        self.elapsed.setText(clock(position))
        self.total.setText(clock(duration))
        self.view.set_position(position)

    def on_playing(self, playing):
        self.play_button.set_icon("pause" if playing else "play")

    def on_lyrics_status(self, track_id, message):
        super().on_lyrics_status(track_id, message)
        self.status.setText(message or "Paroles en cours…")

    def toggle_shuffle(self):
        self.shuffle_button.setChecked(self.app.player.toggle_shuffle())

    def cycle_repeat(self):
        self.show_repeat(self.app.player.cycle_repeat())

    def show_repeat(self, mode):
        self.repeat_button.set_icon("repeat_one" if mode == "one" else "repeat")
        self.repeat_button.setChecked(mode != "off")

    def minimize(self):
        if self.mode == "discreet":
            self.app.set_widget_visible(self.name, False)
        else:
            self.showMinimized()

    def enlarge(self):
        if self.locked:
            return
        big = self.width() < 700
        self.resize(*((760, 860) if big else self.default_size))

    def toggle_pin(self):
        self.set_mode("normal" if self.mode == "top" else "top")
        self.pin.setChecked(self.mode == "top")
        self.flash("Toujours au premier plan" if self.mode == "top" else "Fenêtre normale")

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
        for key, label_text in MODES.items():
            action = menu.addAction(label_text,
                                    lambda k=key: self.app.set_widget_mode(self.name, k))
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
