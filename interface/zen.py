"""Concept Zen / Texte pur (§7.2)."""
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout

from interface import icons, theme
from interface.floating import ElidedLabel, FloatingWidget, SeekSlider, clock, tool_button
from interface.lyrics_view import LyricsView


class ZenWidget(FloatingWidget):
    name = "zen"
    base_width = 620
    default_size = (620, 480)
    default_opacity = 0.9

    def build(self):
        player = self.app.player
        self.setMinimumSize(380, 260)
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 16, 24, 16)

        header = QHBoxLayout()
        note = QLabel()
        note.setPixmap(icons.pixmap("note", theme.ACCENT, 22))
        header.addWidget(note)
        self.heading = ElidedLabel(11)
        header.addWidget(self.heading, 1)
        self.favorite_button = tool_button("heart", "Favori", self.app.toggle_favorite, 20)
        header.addWidget(self.favorite_button)
        header.addWidget(tool_button("gear", "Réglages",
                                     lambda: self.app.open_library(tab="settings")))
        header.addWidget(tool_button("close", "Fermer", self.close, 16))
        root.addLayout(header)

        self.view = LyricsView(zen=True)
        self.view.seek_requested.connect(player.seek)
        root.addWidget(self.view, 1)

        self.seek = SeekSlider(player)
        root.addWidget(self.seek)
        footer = QHBoxLayout()
        self.time = QLabel("00:00 / 00:00")
        footer.addWidget(self.time)
        footer.addStretch()
        footer.addWidget(tool_button("previous", "Précédent", player.previous, 16))
        self.play_button = tool_button("play", "Lecture / pause", player.toggle, 18)
        footer.addWidget(self.play_button)
        footer.addWidget(tool_button("next", "Suivant", player.next, 16))
        footer.addStretch()
        footer.addWidget(tool_button("bars", "Widget Glass",
                                     lambda: self.app.set_widget_visible("glass", True), 18))
        footer.addSpacing(14)
        root.addLayout(footer)

    def rescale(self, scale):
        self.heading.set_scale(scale)
        self.view.set_scale(scale)

    def on_track(self, track):
        if not track:
            self.heading.setText("Aucun morceau")
        else:
            self.heading.setText(" – ".join(filter(None, (track["artist"], track["title"]))))
        favorite = bool(track and track["favorite"])
        self.favorite_button.setIcon(
            icons.icon("heart_full", "#ff5c8a") if favorite else icons.icon("heart"))

    def on_position(self, position, duration):
        if not self.isVisible():
            return
        self.seek.follow(position, duration)
        self.time.setText(f"{clock(position)} / {clock(duration)}")
        self.view.set_position(position)

    def on_playing(self, playing):
        self.play_button.setIcon(icons.icon("pause" if playing else "play"))

    def contextMenuEvent(self, event):
        self.app.widget_menu(self).exec(event.globalPos())
