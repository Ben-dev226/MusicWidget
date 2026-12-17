"""Concept Zen / Texte pur (§7.2) : paroles sur un fond de pochette floutée."""
from PySide6.QtCore import QPropertyAnimation
from PySide6.QtWidgets import QGraphicsOpacityEffect, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from interface import design, icons
from interface.floating import ElidedLabel, FloatingWidget, SeekSlider, clock, tool_button
from interface.lyrics_view import LyricsView

DIM = 0.38      # commandes discrètes : pleinement visibles seulement au survol


class ZenWidget(FloatingWidget):
    name = "zen"
    base_width = 620
    default_size = (652, 520)
    default_opacity = 0.94
    uses_backdrop = True

    def build(self):
        player = self.app.player
        self.setMinimumSize(380 + 32, 300 + 32)
        root = QVBoxLayout(self)
        root.setContentsMargins(*self.pads(28, 18, 18))
        root.setSpacing(6)

        header = QHBoxLayout()
        header.setSpacing(10)
        self.note = QLabel()
        self.note.setPixmap(icons.pixmap("moon", design.theme.accent.lighter(135).name(), 22))
        header.addWidget(self.note)
        self.heading = ElidedLabel(12, design.MUTED)
        header.addWidget(self.heading, 1)
        self.favorite_button = tool_button("heart", "Favori", self.app.toggle_favorite)
        header.addWidget(self.favorite_button)
        header.addWidget(tool_button("gear", "Réglages",
                                     lambda: self.app.open_library(tab="settings")))
        header.addWidget(tool_button("close", "Fermer", self.close, 32, 15))
        root.addLayout(header)

        self.view = LyricsView(zen=True)
        self.view.seek_requested.connect(player.seek)
        root.addWidget(self.view, 1)

        self.seek = SeekSlider(player)
        root.addWidget(self.seek)
        footer = QHBoxLayout()
        self.time = QLabel("00:00 / 00:00")
        self.time.setStyleSheet(f"color:{design.MUTED}; font-size:10pt;")
        footer.addWidget(self.time)
        footer.addStretch()
        self.controls = QWidget()
        inner = QHBoxLayout(self.controls)
        inner.setContentsMargins(0, 0, 0, 0)
        inner.setSpacing(8)
        inner.addWidget(tool_button("previous", "Précédent", player.previous, 38, 16))
        self.play_button = tool_button("play", "Lecture / pause", player.toggle, 46, 20, "round")
        inner.addWidget(self.play_button)
        inner.addWidget(tool_button("next", "Suivant", player.next, 38, 16))
        self.effect = QGraphicsOpacityEffect(self.controls)
        self.effect.setOpacity(DIM)
        self.controls.setGraphicsEffect(self.effect)
        self.fade = QPropertyAnimation(self.effect, b"opacity", self)
        self.fade.setDuration(180)
        footer.addWidget(self.controls)
        footer.addStretch()
        footer.addWidget(tool_button("bars", "Widget Glass",
                                     lambda: self.app.set_widget_visible("glass", True)))
        footer.addSpacing(18)
        root.addLayout(footer)
        design.theme.changed.connect(lambda: self.note.setPixmap(
            icons.pixmap("moon", design.theme.accent.lighter(135).name(), 22)))

    def _fade_to(self, value):
        self.fade.stop()
        self.fade.setStartValue(self.effect.opacity())
        self.fade.setEndValue(value)
        self.fade.start()

    def enterEvent(self, event):
        super().enterEvent(event)
        self._fade_to(1.0)

    def leaveEvent(self, event):
        super().leaveEvent(event)
        self._fade_to(DIM)

    def rescale(self, scale):
        self.heading.set_scale(scale)
        self.view.set_scale(scale)

    def on_track(self, track):
        if not track:
            self.heading.setText("Aucun morceau")
        else:
            self.heading.setText(" – ".join(filter(None, (track["artist"], track["title"]))))
        favorite = bool(track and track["favorite"])
        self.favorite_button.set_icon("heart_full" if favorite else "heart",
                                      "#ff6b95" if favorite else design.TEXT)
        self.update()

    def on_position(self, position, duration):
        if not self.isVisible():
            return
        self.seek.follow(position, duration)
        self.time.setText(f"{clock(position)} / {clock(duration)}")
        self.view.set_position(position)

    def on_playing(self, playing):
        self.play_button.set_icon("pause" if playing else "play")

    def contextMenuEvent(self, event):
        self.app.widget_menu(self).exec(event.globalPos())
