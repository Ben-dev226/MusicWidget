"""Barre de lecture permanente en bas de la fenêtre principale."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from interface import design
from interface.design import GlowSlider, IconButton
from interface.floating import ElidedLabel, SeekSlider, clock, tool_button

COVER = 58


class NowBar(QFrame):
    def __init__(self, app):
        super().__init__()
        self.app = app
        player = app.player
        self.setObjectName("nowbar")
        self.setFixedHeight(92)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(20, 8, 20, 8)
        layout.setSpacing(18)

        left = QWidget()
        left.setFixedWidth(310)
        row = QHBoxLayout(left)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(12)
        self.cover = QLabel()
        self.cover.setFixedSize(COVER, COVER)
        row.addWidget(self.cover)
        names = QVBoxLayout()
        names.setSpacing(1)
        names.addStretch()
        self.title = ElidedLabel(11.5, bold=True)
        self.artist = ElidedLabel(9.5, design.MUTED)
        names.addWidget(self.title)
        names.addWidget(self.artist)
        names.addStretch()
        row.addLayout(names, 1)
        self.favorite = tool_button("heart", "Favori", app.toggle_favorite)
        row.addWidget(self.favorite)
        layout.addWidget(left)

        center = QVBoxLayout()
        center.setSpacing(0)
        controls = QHBoxLayout()
        controls.setSpacing(8)
        controls.addStretch()
        self.shuffle = tool_button("shuffle", "Lecture aléatoire", self.toggle_shuffle)
        self.shuffle.setCheckable(True)
        self.shuffle.setChecked(player.queue.shuffle)
        self.repeat = tool_button("repeat", "Répétition", self.cycle_repeat)
        self.repeat.setCheckable(True)
        self.repeat.set_icon("repeat_one" if player.queue.repeat == "one" else "repeat")
        self.repeat.setChecked(player.queue.repeat != "off")
        controls.addWidget(self.shuffle)
        controls.addWidget(tool_button("previous", "Précédent", player.previous, 38, 16))
        self.play_button = tool_button("play", "Lecture / pause", player.toggle, 58, 22,
                                       "primary")
        controls.addWidget(self.play_button)
        controls.addWidget(tool_button("next", "Suivant", player.next, 38, 16))
        controls.addWidget(self.repeat)
        controls.addStretch()
        center.addLayout(controls)
        seek = QHBoxLayout()
        seek.setSpacing(10)
        self.elapsed = QLabel("00:00")
        self.total = QLabel("00:00")
        for text in (self.elapsed, self.total):
            text.setStyleSheet(f"color:{design.MUTED}; font-size:9pt;")
            text.setFixedWidth(40)
        self.elapsed.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.seek = SeekSlider(player)
        seek.addWidget(self.elapsed)
        seek.addWidget(self.seek, 1)
        seek.addWidget(self.total)
        center.addLayout(seek)
        layout.addLayout(center, 1)

        right = QHBoxLayout()
        right.setSpacing(4)
        right.addWidget(tool_button("mic", "Afficher / masquer les paroles (Glass)",
                                    lambda: app.toggle_widget("glass")))
        right.addWidget(tool_button("queue", "File d'attente",
                                    lambda: app.open_library(tab="queue")))
        right.addWidget(IconButton("volume", "Volume", 32, 17))
        self.volume = GlowSlider(100)
        self.volume.setFixedWidth(104)
        self.volume.setValue(app.db.get("volume", 80))
        self.volume.valueChanged.connect(app.set_volume)
        right.addWidget(self.volume)
        holder = QWidget()
        holder.setFixedWidth(250)
        holder.setLayout(right)
        right.setContentsMargins(0, 0, 0, 0)
        right.insertStretch(0)
        layout.addWidget(holder)

        player.track_changed.connect(self.on_track)
        player.position_changed.connect(self.on_position)
        player.playing_changed.connect(
            lambda playing: self.play_button.set_icon("pause" if playing else "play"))
        player.queue_changed.connect(self._sync_modes)
        self.on_track(player.track)

    def _sync_modes(self):
        queue = self.app.player.queue
        self.shuffle.setChecked(queue.shuffle)
        self.repeat.set_icon("repeat_one" if queue.repeat == "one" else "repeat")
        self.repeat.setChecked(queue.repeat != "off")

    def toggle_shuffle(self):
        self.shuffle.setChecked(self.app.player.toggle_shuffle())

    def cycle_repeat(self):
        self.app.player.cycle_repeat()
        self._sync_modes()

    def on_track(self, track):
        track = track or {}
        self.title.setText(track.get("title", "Aucun morceau"))
        self.artist.setText(track.get("artist", ""))
        self.cover.setPixmap(design.cover(track.get("cover_path", ""), COVER, 10,
                                          track.get("title", "")))
        favorite = bool(track.get("favorite"))
        self.favorite.set_icon("heart_full" if favorite else "heart",
                               "#ff6b95" if favorite else design.TEXT)

    def on_position(self, position, duration):
        if self.isVisible():
            self.seek.follow(position, duration)
            self.elapsed.setText(clock(position))
            self.total.setText(clock(duration))
