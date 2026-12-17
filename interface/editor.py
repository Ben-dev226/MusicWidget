"""Éditeur et synchronisation des paroles (§6)."""
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QBrush, QColor, QKeySequence, QShortcut
from PySide6.QtWidgets import (QAbstractItemView, QDialog, QDoubleSpinBox, QFileDialog,
                               QHBoxLayout, QHeaderView, QInputDialog, QLabel, QMessageBox,
                               QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout)

from interface import theme
from interface.floating import clock
from lyrics import estimate, lrc


class LyricsEditor(QDialog):
    def __init__(self, app, track: dict):
        super().__init__()
        self.app = app
        self.track = track
        self.dirty = False
        self._highlight = -1
        self.setWindowTitle(f"Paroles — {track['artist']} – {track['title']}")
        self.setStyleSheet(theme.WINDOW)
        self.resize(760, 640)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 20, 22, 16)
        layout.setSpacing(10)

        def row(*specs):
            box = QHBoxLayout()
            box.setSpacing(8)
            for text, slot in specs:
                b = QPushButton(text)
                b.setAutoDefault(False)
                b.setCursor(Qt.PointingHandCursor)
                if text == "Enregistrer":
                    b.setObjectName("primary")
                b.clicked.connect(lambda _=False, s=slot: s())
                box.addWidget(b)
            layout.addLayout(box)
            return box

        transport = row(("Lecture / pause (F5)", self.toggle), ("−5 s", lambda: self.skip(-5000)),
                        ("+5 s", lambda: self.skip(5000)), ("Marquer la ligne (F8)", self.stamp))
        self.clock = QLabel("00:00")
        transport.addWidget(self.clock)

        self.table = QTableWidget(0, 2)
        self.table.verticalHeader().setDefaultSectionSize(34)
        self.table.setCornerButtonEnabled(False)
        self.table.setShowGrid(False)
        self.table.setHorizontalHeaderLabels(["Temps (mm:ss.cc)", "Paroles"])
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.table.setColumnWidth(0, 140)
        self.table.itemChanged.connect(self._changed)
        layout.addWidget(self.table)

        row(("Ajouter une ligne", self.add_line), ("Supprimer", self.remove_lines),
            ("Monter", lambda: self.move_line(-1)), ("Descendre", lambda: self.move_line(1)),
            ("Coller un texte…", self.paste_text))
        shift = row(("Avancer la sélection", lambda: self.shift(-1)),
                    ("Retarder la sélection", lambda: self.shift(1)))
        self.step = QDoubleSpinBox()
        self.step.setRange(0.01, 60)
        self.step.setValue(0.1)
        self.step.setSuffix(" s")
        shift.addWidget(self.step)
        row(("Estimation automatique", self.auto_estimate), ("Importer…", self.import_file),
            ("Exporter LRC…", lambda: self.export("lrc")),
            ("Exporter TXT…", lambda: self.export("txt")), ("Enregistrer", self.save))
        note = QLabel("L'estimation automatique est un calcul à partir du texte et de la durée, "
                      "pas une reconnaissance du chant : vérifiez et corrigez.")
        note.setWordWrap(True)
        note.setObjectName("muted")
        layout.addWidget(note)

        for key, slot in (("F5", self.toggle), ("F8", self.stamp),
                          (QKeySequence.Save, self.save)):
            QShortcut(QKeySequence(key), self, activated=slot)
        app.player.position_changed.connect(self.on_position)
        lines, _ = app.store.load(track["track_id"])
        self.set_lines(lines)
        self.dirty = False

    # -- table -----------------------------------------------------------------
    def set_lines(self, lines):
        self.table.blockSignals(True)
        self._highlight = -1
        self.table.setRowCount(len(lines))
        for number, line in enumerate(lines):
            self._put(number, line.time, line.text)
        self.table.blockSignals(False)
        self.dirty = True

    def _put(self, row, time, text):
        stamp = "" if time is None else lrc.format_time(time)
        self.table.setItem(row, 0, QTableWidgetItem(stamp))
        self.table.setItem(row, 1, QTableWidgetItem(text))

    def time_at(self, row):
        return lrc.parse_time(self.table.item(row, 0).text())

    def lines(self) -> list[lrc.Line]:
        return [lrc.Line(self.time_at(r), self.table.item(r, 1).text().strip())
                for r in range(self.table.rowCount())]

    def set_time(self, row, time):
        self.table.item(row, 0).setText("" if time is None else lrc.format_time(max(0, time)))

    def _changed(self, item):
        self.dirty = True
        if item.column() == 0 and item.text().strip() and lrc.parse_time(item.text()) is None:
            item.setText("")

    def selected_rows(self):
        return sorted({i.row() for i in self.table.selectedIndexes()})

    def add_line(self):
        row = self.table.currentRow() + 1 if self.table.rowCount() else 0
        self.table.blockSignals(True)
        self.table.insertRow(row)
        self._put(row, None, "")
        self.table.blockSignals(False)
        self.table.selectRow(row)
        self.dirty = True

    def remove_lines(self):
        for row in reversed(self.selected_rows()):
            self.table.removeRow(row)
            self.dirty = True
        self._highlight = -1

    def move_line(self, direction):
        """Déplace le texte ; les horodatages restent à leur place dans la chronologie."""
        row = self.table.currentRow()
        other = row + direction
        if row < 0 or not 0 <= other < self.table.rowCount():
            return
        first, second = self.table.item(row, 1).text(), self.table.item(other, 1).text()
        self.table.item(row, 1).setText(second)
        self.table.item(other, 1).setText(first)
        self.table.selectRow(other)

    def shift(self, direction):
        delta = int(self.step.value() * 1000) * direction
        for row in self.selected_rows():
            time = self.time_at(row)
            if time is not None:
                self.set_time(row, time + delta)

    def paste_text(self):
        text, ok = QInputDialog.getMultiLineText(self, "Coller un texte", "Une ligne par vers :")
        if ok and text.strip() and self._confirm_replace():
            self.set_lines(lrc.parse(text))

    def _confirm_replace(self):
        return not self.table.rowCount() or QMessageBox.question(
            self, "Remplacer", "Remplacer les lignes actuelles ?") == QMessageBox.Yes

    def auto_estimate(self):
        texts = [line.text for line in self.lines()]
        if not texts:
            return
        duration = self.track["duration"] * 1000
        current = self.app.player.track
        if current and current["track_id"] == self.track["track_id"]:
            duration = self.app.player.duration or duration
        if duration <= 0:
            QMessageBox.information(self, "Estimation", "Durée inconnue : lisez d'abord le "
                                    "morceau.")
            return
        if any(line.time is not None for line in self.lines()) and QMessageBox.question(
                self, "Estimation", "Remplacer les horodatages existants ?") != QMessageBox.Yes:
            return
        self.set_lines(estimate.estimate(texts, duration))

    # -- lecture -----------------------------------------------------------------
    def _is_current(self):
        track = self.app.player.track
        return bool(track and track["track_id"] == self.track["track_id"])

    def toggle(self):
        if self._is_current():
            self.app.player.toggle()
        else:
            self.app.player.play_track(self.track["track_id"])

    def skip(self, delta):
        if self._is_current():
            self.app.player.seek(self.app.player.position + delta)

    def stamp(self):
        row = self.table.currentRow()
        if row < 0 and self.table.rowCount():
            row = 0
        if row < 0 or not self._is_current():
            return
        self.set_time(row, self.app.player.position)
        self.table.selectRow(min(row + 1, self.table.rowCount() - 1))

    def on_position(self, position, duration):
        if not self._is_current():
            return
        self.clock.setText(f"{clock(position)} / {clock(duration)}")
        active, best = -1, -1
        for row in range(self.table.rowCount()):
            time = self.time_at(row)
            if time is not None and best <= time <= position:
                active, best = row, time
        if active != self._highlight:          # aperçu pendant la lecture
            self.table.blockSignals(True)
            for row, color in ((self._highlight, None), (active, QColor("#2f6fd0"))):
                if 0 <= row < self.table.rowCount():
                    for column in range(2):
                        self.table.item(row, column).setBackground(
                            QBrush(color) if color else QBrush())
            self.table.blockSignals(False)
            self._highlight = active

    # -- fichiers ------------------------------------------------------------------
    def import_file(self):
        path, _ = QFileDialog.getOpenFileName(self, "Importer", "", "Paroles (*.lrc *.txt)")
        if path and self._confirm_replace():
            try:
                self.set_lines(self.app.store.read_file(path))
            except OSError as error:
                QMessageBox.warning(self, "Import", str(error))

    def export(self, kind):
        lines = self.lines()
        if kind == "lrc" and any(line.time is None for line in lines):
            QMessageBox.information(self, "Export LRC", "Toutes les lignes doivent avoir un "
                                    "horodatage.")
            return
        name = f"{self.track['artist']} - {self.track['title']}.{kind}"
        name = "".join(c for c in name if c not in '<>:"/\\|?*').strip(" -")
        path, _ = QFileDialog.getSaveFileName(self, "Exporter", name, f"*.{kind}")
        if path:
            content = (lrc.to_lrc(lines, self.track["title"], self.track["artist"])
                       if kind == "lrc" else lrc.to_txt(lines))
            try:
                Path(path).write_text(content, encoding="utf-8")
            except OSError as error:
                QMessageBox.warning(self, "Export", str(error))

    def save(self) -> bool:
        lines = self.lines()
        if not lines:
            QMessageBox.information(self, "Enregistrer", "Il n'y a aucune ligne à enregistrer.")
            return False
        missing = [i for i, line in enumerate(lines) if line.time is None]
        if missing and len(missing) < len(lines):
            answer = QMessageBox.question(
                self, "Horodatages incomplets",
                f"{len(missing)} ligne(s) sans horodatage (la première : {missing[0] + 1}).\n"
                "Enregistrer en texte simple, sans synchronisation ?")
            if answer != QMessageBox.Yes:
                return False
            lines = [lrc.Line(None, line.text) for line in lines]
        track_id = self.track["track_id"]
        self.app.store.save(track_id, "user", lines)
        self.app.lyrics.changed.emit(track_id, *self.app.store.load(track_id))
        self.dirty = False
        return True

    def reject(self):
        if self.dirty:
            answer = QMessageBox.question(
                self, "Modifications non enregistrées", "Enregistrer avant de fermer ?",
                QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel)
            if answer == QMessageBox.Cancel or (answer == QMessageBox.Save and not self.save()):
                return
            self.dirty = False
        self.app.player.position_changed.disconnect(self.on_position)
        super().reject()

    def keyPressEvent(self, event):
        if event.key() not in (Qt.Key_Return, Qt.Key_Enter):
            super().keyPressEvent(event)
