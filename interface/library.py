"""Bibliothèque, file d'attente et réglages (fenêtre complète)."""
from PySide6.QtCore import QAbstractTableModel, QModelIndex, Qt, QTimer
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QFormLayout,
                               QGroupBox, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
                               QListWidget, QMenu, QMessageBox, QPushButton, QScrollArea,
                               QSlider, QSpinBox, QTableView, QTabWidget, QVBoxLayout, QWidget)

from interface import theme
from interface.floating import MODES, clock

PAGE = 500
COLUMNS = ("Titre", "Artiste", "Album", "Durée", "Hors ligne")
TABS = {"library": 0, "queue": 1, "settings": 2}


def button(text, slot):
    result = QPushButton(text)
    result.setAutoDefault(False)
    result.clicked.connect(lambda _=False: slot())
    return result


class TrackModel(QAbstractTableModel):
    """Chargement progressif par pages (§13)."""

    def __init__(self, db):
        super().__init__()
        self.db = db
        self.rows, self.more = [], True
        self.filters = {}

    def reload(self, **filters):
        self.beginResetModel()
        self.filters = filters
        self.rows = self.db.tracks(limit=PAGE, **filters)
        self.more = len(self.rows) == PAGE
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent=QModelIndex()):
        return len(COLUMNS)

    def canFetchMore(self, parent):
        return self.more

    def fetchMore(self, parent):
        batch = self.db.tracks(limit=PAGE, offset=len(self.rows), **self.filters)
        self.more = len(batch) == PAGE
        if batch:
            start = len(self.rows)
            self.beginInsertRows(QModelIndex(), start, start + len(batch) - 1)
            self.rows += batch
            self.endInsertRows()

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if role == Qt.DisplayRole and orientation == Qt.Horizontal:
            return COLUMNS[section]

    def data(self, index, role=Qt.DisplayRole):
        if role != Qt.DisplayRole:
            return None
        track = self.rows[index.row()]
        return (("♥ " if track["favorite"] else "") + track["title"], track["artist"],
                track["album"], clock(track["duration"] * 1000),
                "✓" if track["local_path"] else "")[index.column()]


class LibraryWindow(QWidget):
    def __init__(self, app):
        super().__init__()
        self.app = app
        self.setWindowTitle("MusicWidget — Bibliothèque")
        self.setStyleSheet(theme.WINDOW)
        self.resize(900, 620)
        layout = QVBoxLayout(self)
        self.tabs = QTabWidget()
        self.tabs.addTab(self._library_tab(), "Bibliothèque")
        self.tabs.addTab(self._queue_tab(), "File d'attente")
        self.tabs.addTab(self._settings_tab(), "Réglages")
        self.tabs.currentChanged.connect(lambda _: self.refresh_all())
        layout.addWidget(self.tabs)
        self.status = QLabel()
        layout.addWidget(self.status)
        self._refresh_timer = QTimer(self, singleShot=True, interval=700)
        self._refresh_timer.timeout.connect(self.refresh)
        app.indexer.progress.connect(self.status.setText)
        app.indexer.library_changed.connect(self.schedule_refresh)
        app.downloader.completed.connect(lambda _: self.schedule_refresh())
        app.player.status.connect(self.status.setText)
        app.player.queue_changed.connect(self.refresh_queue)

    # -- bibliothèque ------------------------------------------------------------
    def _library_tab(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        row = QHBoxLayout()
        self.search = QLineEdit(placeholderText="Rechercher un titre, un artiste, un album…")
        self.search.textChanged.connect(lambda _: self.schedule_refresh())
        row.addWidget(self.search, 1)
        self.favorites = QCheckBox("Favoris")
        self.favorites.toggled.connect(lambda _: self.refresh())
        row.addWidget(self.favorites)
        row.addWidget(button("Synchroniser", self.app.indexer.sync))
        layout.addLayout(row)
        self.model = TrackModel(self.app.db)
        self.table = QTableView()
        self.table.setModel(self.model)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().hide()
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.Stretch)
        for column, width in ((1, 190), (2, 160), (3, 60), (4, 80)):
            self.table.setColumnWidth(column, width)
        self.table.doubleClicked.connect(lambda index: self.play(index.row()))
        self.table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._menu)
        layout.addWidget(self.table)
        return page

    def selected(self) -> list[dict]:
        return [self.model.rows[i.row()]
                for i in self.table.selectionModel().selectedRows()]

    def play(self, row):
        context = [t["track_id"] for t in self.app.db.tracks(**self.model.filters)]
        self.app.player.play_track(self.model.rows[row]["track_id"], context)

    def _menu(self, point):
        tracks = self.selected()
        if not tracks:
            return
        menu = QMenu(self)
        menu.addAction("Lire", lambda: self.play(self.table.currentIndex().row()))
        menu.addAction("Lire ensuite", lambda: self.app.enqueue(tracks, next_up=True))
        menu.addAction("Ajouter à la file", lambda: self.app.enqueue(tracks))
        menu.addAction("Modifier les paroles", lambda: self.app.open_editor(tracks[0]["track_id"]))
        menu.addAction("Favori (oui / non)",
                       lambda: [self.app.toggle_favorite(t["track_id"]) for t in tracks])
        menu.addAction("Supprimer du cache", lambda: self.app.remove_from_cache(tracks))
        menu.exec(self.table.viewport().mapToGlobal(point))

    def schedule_refresh(self):
        if not self._refresh_timer.isActive():
            self._refresh_timer.start()

    def refresh(self):
        scroll = self.table.verticalScrollBar().value()
        self.model.reload(chat_id=self.app.indexer.chat_id, search=self.search.text(),
                          favorites=self.favorites.isChecked())
        self.table.verticalScrollBar().setValue(scroll)

    # -- file d'attente -------------------------------------------------------------
    def _queue_tab(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.addWidget(QLabel("À suivre"))
        self.queue_list = QListWidget()
        layout.addWidget(self.queue_list)
        layout.addWidget(button("Retirer de la file", self.remove_queued))
        return page

    def refresh_queue(self):
        if not self.isVisible():
            return
        self.queue_list.clear()
        for track_id in self.app.player.queue.upcoming()[:200]:
            track = self.app.db.track(track_id)
            self.queue_list.addItem(f"{track['artist']} – {track['title']}" if track
                                    else "(morceau supprimé)")

    def remove_queued(self):
        row = self.queue_list.currentRow()
        if row >= 0:
            self.app.player.queue.remove_upcoming(row)
            self.refresh_queue()

    # -- réglages ------------------------------------------------------------------
    def _settings_tab(self):
        db = self.app.db
        page = QWidget()
        layout = QVBoxLayout(page)

        def group(title):
            box = QGroupBox(title)
            form = QFormLayout(box)
            layout.addWidget(box)
            return form

        def check(text, key, default, on_change=None):
            box = QCheckBox(text)
            box.setChecked(db.get(key, default))

            def changed(value):
                db.set(key, value)
                if on_change:
                    on_change(value)
            box.toggled.connect(changed)
            return box

        form = group("Telegram")
        self.account = QLabel()
        form.addRow("État", self.account)
        self.channels = QComboBox()
        self.channels.activated.connect(
            lambda i: self.app.select_channel(self.channels.itemData(i)))
        form.addRow("Canal", self.channels)
        row = QHBoxLayout()
        row.addWidget(button("Connexion / configuration", self.app.open_login))
        row.addWidget(button("Déconnecter le compte", self.confirm_logout))
        form.addRow(row)

        form = group("Cache audio")
        self.cache_label = QLabel()
        form.addRow("Espace occupé", self.cache_label)
        self.limit = QSpinBox()
        self.limit.setRange(0, 1000)
        self.limit.setSuffix(" Go")
        self.limit.setSpecialValueText("Illimité")
        self.limit.setValue(db.get("cache_limit_gb", 0))
        self.limit.valueChanged.connect(lambda v: db.set("cache_limit_gb", v))
        form.addRow("Limite", self.limit)
        form.addRow(button("Vider le cache", self.confirm_clear))

        form = group("Paroles")
        form.addRow(check("Rechercher automatiquement (LRCLIB)", "auto_lyrics", True))
        token = QLineEdit(db.get("genius_token", ""))
        token.setEchoMode(QLineEdit.Password)
        token.setPlaceholderText("Facultatif : lien vers la page Genius (pas le texte)")
        token.editingFinished.connect(lambda: db.set("genius_token", token.text().strip()))
        form.addRow("Jeton Genius", token)

        form = group("Widgets")
        for name, widget in self.app.widgets.items():
            row = QHBoxLayout()
            mode = QComboBox()
            for key, label in MODES.items():
                mode.addItem(label, key)
            mode.setCurrentIndex(mode.findData(widget.mode))
            mode.activated.connect(lambda _, n=name, m=mode:
                                   self.app.set_widget_mode(n, m.currentData()))
            opacity = QSlider(Qt.Horizontal)
            opacity.setRange(20, 100)
            opacity.setValue(int(widget.opacity * 100))
            opacity.valueChanged.connect(lambda v, w=widget: w.set_opacity(v / 100))
            locked = QCheckBox("Verrouillé")
            locked.setChecked(widget.locked)
            locked.toggled.connect(widget.set_locked)
            row.addWidget(mode)
            row.addWidget(QLabel("Opacité"))
            row.addWidget(opacity, 1)
            row.addWidget(locked)
            row.addWidget(button("Afficher / masquer",
                                 lambda n=name: self.app.toggle_widget(n)))
            row.addWidget(button("Recentrer", widget.reset_geometry))
            form.addRow(name.capitalize(), row)
        form.addRow(QLabel("Molette sur un widget : opacité (Ctrl + molette sur les paroles "
                           "quand le défilement auto est coupé)."))

        form = group("Application")
        close = QComboBox()
        for key, label in (("ask", "Demander à chaque fois"),
                           ("tray", "Réduire dans la zone de notification"),
                           ("quit", "Quitter complètement")):
            close.addItem(label, key)
        close.setCurrentIndex(close.findData(db.get("close_behavior", "ask")))
        close.activated.connect(lambda _: db.set("close_behavior", close.currentData()))
        form.addRow("À la fermeture", close)
        form.addRow(check("Démarrer avec Windows", "autostart", False, self.app.set_autostart))
        form.addRow("Raccourcis", QLabel("Ctrl+Alt+M : afficher / masquer les widgets\n"
                                         "Ctrl+Alt+T : ignorer la souris (oui / non)\n"
                                         "Ctrl+Alt+P : lecture / pause — touches multimédia"))
        layout.addStretch()
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setWidget(page)
        return area

    def refresh_account(self):
        states = {"ready": "Connecté", "need_credentials": "Non configuré",
                  "need_phone": "Numéro demandé", "need_code": "Code demandé",
                  "need_password": "Mot de passe demandé", "logged_out": "Déconnexion…",
                  "closed": "Fermé"}
        self.account.setText(states.get(self.app.session.state, self.app.session.state))

    def set_channels(self, channels: dict):
        self.channels.clear()
        for chat_id, title in channels.items():
            self.channels.addItem(title, chat_id)
        self.channels.setCurrentIndex(self.channels.findData(self.app.indexer.chat_id))

    def refresh_all(self):
        self.refresh()
        self.refresh_queue()
        self.refresh_account()
        usage = self.app.downloader.cache_usage() / 1024 ** 2
        self.cache_label.setText(f"{usage:,.0f} Mo".replace(",", " "))
        if self.app.session.ready and not self.channels.count():
            self.app.session.load_channels(self.set_channels)

    def confirm_clear(self):
        if QMessageBox.question(self, "Vider le cache",
                                "Supprimer les morceaux téléchargés ?") == QMessageBox.Yes:
            self.app.clear_cache()
            self.refresh_all()

    def confirm_logout(self):
        if QMessageBox.question(self, "Déconnexion",
                                "Déconnecter le compte Telegram ?") == QMessageBox.Yes:
            self.app.log_out()

    def open_tab(self, tab="library", search=None):
        if search is not None:
            self.search.setText(search)
        self.tabs.setCurrentIndex(TABS[tab])
        self.show()
        self.raise_()
        self.activateWindow()
        self.refresh_all()
