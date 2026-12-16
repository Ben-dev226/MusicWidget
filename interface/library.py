"""Bibliothèque (navigation, pochettes, playlists), file d'attente et réglages."""
import random
from collections import OrderedDict

from PySide6.QtCore import QAbstractTableModel, QModelIndex, QSize, Qt, QTimer
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtMultimedia import QMediaDevices
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QFormLayout,
                               QGroupBox, QHBoxLayout, QHeaderView, QLabel,
                               QLineEdit, QListWidget, QListWidgetItem, QMenu, QMessageBox,
                               QPushButton, QScrollArea, QSlider, QSpinBox, QSplitter,
                               QTableView, QTabWidget, QTreeWidget, QTreeWidgetItem,
                               QVBoxLayout, QWidget)

from interface import icons, theme
from interface.floating import MODES, clock
from music.output import device_id

PAGE = 500
COLUMNS = ("Titre", "Artiste", "Album", "Durée", "Hors ligne")
TABS = {"library": 0, "queue": 1, "settings": 2}
COVER = 40
COVER_CACHE = 600
RATES = (0.75, 1.0, 1.25, 1.5, 2.0)
SLEEPS = (("Désactivé", 0), ("15 minutes", 15), ("30 minutes", 30), ("45 minutes", 45),
          ("1 heure", 60), ("90 minutes", 90), ("Fin du morceau", -1))


def button(text, slot):
    result = QPushButton(text)
    result.setAutoDefault(False)
    result.clicked.connect(lambda _=False: slot())
    return result


class TrackModel(QAbstractTableModel):
    """Chargement progressif par pages (§13) ; pochettes chargées pour les lignes visibles."""

    def __init__(self, db, covers=None):
        super().__init__()
        self.db = db
        self.covers = covers
        self.rows, self.more = [], True
        self.filters = {}
        self.row_of = {}
        self._icons = OrderedDict()
        self._placeholder = QIcon(icons.pixmap("note", "#5f6fa8", COVER // 2))
        if covers:
            covers.fetched.connect(self._cover_arrived)

    def _index_rows(self, start=0):
        for number in range(start, len(self.rows)):
            self.row_of[self.rows[number]["track_id"]] = number

    def reload(self, **filters):
        self.beginResetModel()
        self.filters = filters
        self.rows = self.db.tracks(limit=PAGE, **filters)
        self.row_of = {}
        self._index_rows()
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
            self._index_rows(start)
            self.endInsertRows()

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if role == Qt.DisplayRole and orientation == Qt.Horizontal:
            return COLUMNS[section]

    def _icon(self, path):
        icon = self._icons.get(path)
        if icon is None:
            pixmap = QPixmap(path)
            if pixmap.isNull():
                return self._placeholder
            icon = QIcon(pixmap.scaled(COVER * 2, COVER * 2, Qt.KeepAspectRatioByExpanding,
                                       Qt.SmoothTransformation))
            self._icons[path] = icon
            if len(self._icons) > COVER_CACHE:
                self._icons.popitem(last=False)
        else:
            self._icons.move_to_end(path)
        return icon

    def _cover_arrived(self, track_id):
        row = self.row_of.get(track_id)
        if row is not None:
            fresh = self.db.track(track_id)
            if fresh:
                self.rows[row] = fresh
                self.dataChanged.emit(self.index(row, 0), self.index(row, 0),
                                      [Qt.DecorationRole])

    def data(self, index, role=Qt.DisplayRole):
        track = self.rows[index.row()]
        if role == Qt.DecorationRole and index.column() == 0:
            if track["cover_path"]:
                return self._icon(track["cover_path"])
            if self.covers:
                self.covers.want(track)       # lignes affichées seulement
            return self._placeholder
        if role == Qt.TextAlignmentRole and index.column() in (3, 4):
            return int(Qt.AlignCenter)
        if role != Qt.DisplayRole:
            return None
        return (("♥ " if track["favorite"] else "") + track["title"], track["artist"],
                track["album"], clock(track["duration"] * 1000),
                "✓" if track["local_path"] else "")[index.column()]


class LibraryWindow(QWidget):
    def __init__(self, app):
        super().__init__()
        self.app = app
        self.setWindowTitle("MusicWidget — Bibliothèque")
        self.setStyleSheet(theme.WINDOW)
        self.resize(1040, 660)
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
        split = QSplitter()
        layout.addWidget(split)

        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.setMinimumWidth(190)
        self.tree.itemSelectionChanged.connect(self.refresh)
        self.tree.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self._tree_menu)
        split.addWidget(self.tree)

        right = QWidget()
        column = QVBoxLayout(right)
        column.setContentsMargins(0, 0, 0, 0)
        row = QHBoxLayout()
        self.search = QLineEdit(placeholderText="Rechercher un titre, un artiste, un album…")
        self.search.textChanged.connect(lambda _: self.schedule_refresh())
        row.addWidget(self.search, 1)
        row.addWidget(button("Tout lire", lambda: self.play_all(False)))
        row.addWidget(button("Aléatoire", lambda: self.play_all(True)))
        row.addWidget(button("Synchroniser", self.app.indexer.sync))
        column.addLayout(row)
        self.model = TrackModel(self.app.db, self.app.covers)
        self.table = QTableView()
        self.table.setModel(self.model)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setAlternatingRowColors(True)
        self.table.setIconSize(QSize(COVER, COVER))
        self.table.setShowGrid(False)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(COVER + 8)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.Stretch)
        for number, width in ((1, 180), (2, 150), (3, 60), (4, 80)):
            self.table.setColumnWidth(number, width)
        self.table.doubleClicked.connect(lambda index: self.play(index.row()))
        self.table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._menu)
        column.addWidget(self.table)
        split.addWidget(right)
        split.setStretchFactor(1, 1)
        split.setSizes([230, 800])
        self.refresh_groups()
        return page

    def _group_filters(self) -> dict:
        items = self.tree.selectedItems()
        return dict(items[0].data(0, Qt.UserRole) or {}) if items else {}

    def refresh_groups(self):
        """Reconstruit la navigation en gardant la sélection et les branches ouvertes."""
        db, chat = self.app.db, self.app.indexer.chat_id
        wanted = repr(sorted(self._group_filters().items()))
        opened = {self.tree.topLevelItem(i).text(0)
                  for i in range(self.tree.topLevelItemCount())
                  if self.tree.topLevelItem(i).isExpanded()}
        self.tree.blockSignals(True)
        self.tree.clear()
        selected = None

        def add(parent, text, filters, count=None):
            nonlocal selected
            item = QTreeWidgetItem(parent or self.tree,
                                   [text if count is None else f"{text}   ({count})"])
            item.setData(0, Qt.UserRole, filters)
            if repr(sorted(filters.items())) == wanted and (selected is None or filters):
                selected = item
            return item

        add(None, "Tous les titres", {})
        add(None, "Favoris", {"favorites": True})
        add(None, "Récemment lus", {"recent": True})
        branches = (
            ("Albums", [(a["album"] or "Sans album", {"album": a["album"]}, a["n"])
                        for a in db.albums(chat)]),
            ("Artistes", [(a["artist"] or "Artiste inconnu", {"artist": a["artist"]}, a["n"])
                          for a in db.artists(chat)]),
            ("Playlists", [(p["name"], {"playlist_id": p["playlist_id"]}, p["n"])
                           for p in db.playlists()]))
        for title, children in branches:
            root = add(None, title, {})
            for text, filters, count in children:
                add(root, text, filters, count)
            root.setExpanded(title in opened or (title == "Playlists" and bool(children)))
        self.tree.setCurrentItem(selected or self.tree.topLevelItem(0))
        self.tree.blockSignals(False)

    def _tree_menu(self, point):
        item = self.tree.itemAt(point)
        filters = (item.data(0, Qt.UserRole) or {}) if item else {}
        menu = QMenu(self)
        menu.addAction("Nouvelle playlist…", self.app.new_playlist)
        if "playlist_id" in filters:
            pid = filters["playlist_id"]
            menu.addAction("Lire", lambda: self.play_all(False, pid))
            menu.addAction("Renommer…", lambda: self.app.rename_playlist(pid))
            menu.addAction("Supprimer", lambda: self.app.delete_playlist(pid, self))
        menu.exec(self.tree.viewport().mapToGlobal(point))

    def selected(self) -> list[dict]:
        return [self.model.rows[i.row()]
                for i in self.table.selectionModel().selectedRows()]

    def play(self, row):
        ids = self.app.db.track_ids(**self.model.filters)
        self.app.player.play_track(self.model.rows[row]["track_id"], ids)

    def play_all(self, shuffle: bool, playlist_id=None):
        filters = ({"playlist_id": playlist_id} if playlist_id is not None
                   else self.model.filters)
        ids = self.app.db.track_ids(**filters)
        if not ids:
            return
        player = self.app.player
        if shuffle and not player.queue.shuffle:
            player.toggle_shuffle()
        player.play_track(random.choice(ids) if shuffle else ids[0], ids)

    def _menu(self, point):
        tracks = self.selected()
        if not tracks:
            return
        ids = [t["track_id"] for t in tracks]
        playlist = self.model.filters.get("playlist_id")
        menu = QMenu(self)
        menu.addAction("Lire", lambda: self.play(self.table.currentIndex().row()))
        menu.addAction("Lire ensuite", lambda: self.app.enqueue(tracks, next_up=True))
        menu.addAction("Ajouter à la file", lambda: self.app.enqueue(tracks))
        self.app.playlist_menu(menu, ids)
        if playlist is not None:
            menu.addAction("Retirer de la playlist", lambda: self._remove_from(playlist, ids))
            if len(ids) == 1:
                menu.addAction("Monter", lambda: self._move(playlist, ids[0], -1))
                menu.addAction("Descendre", lambda: self._move(playlist, ids[0], 1))
        menu.addSeparator()
        menu.addAction("Modifier les paroles", lambda: self.app.open_editor(ids[0]))
        menu.addAction("Favori (oui / non)",
                       lambda: [self.app.toggle_favorite(i) for i in ids])
        menu.addAction("Supprimer du cache", lambda: self.app.remove_from_cache(tracks))
        menu.exec(self.table.viewport().mapToGlobal(point))

    def _remove_from(self, playlist, ids):
        self.app.db.remove_from_playlist(playlist, ids)
        self.refresh()

    def _move(self, playlist, track_id, direction):
        self.app.db.move_in_playlist(playlist, track_id, direction)
        self.refresh()
        row = self.model.row_of.get(track_id)
        if row is not None:
            self.table.selectRow(row)

    def schedule_refresh(self):
        if not self._refresh_timer.isActive():
            self._refresh_timer.start()

    def refresh(self):
        scroll = self.table.verticalScrollBar().value()
        self.model.reload(chat_id=self.app.indexer.chat_id, search=self.search.text(),
                          **self._group_filters())
        self.table.verticalScrollBar().setValue(scroll)

    def refresh_library(self):
        self.refresh_groups()
        self.refresh()

    # -- file d'attente -------------------------------------------------------------
    def _queue_tab(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        self.queue_now = QLabel()
        layout.addWidget(self.queue_now)
        layout.addWidget(QLabel("À suivre (glissez pour réordonner, double-clic pour lire)"))
        self.queue_list = QListWidget()
        self.queue_list.setDragDropMode(QAbstractItemView.InternalMove)
        self.queue_list.setDefaultDropAction(Qt.MoveAction)
        self.queue_list.model().rowsMoved.connect(
            lambda *_: QTimer.singleShot(0, self._queue_moved))
        self.queue_list.itemDoubleClicked.connect(
            lambda item: self.app.player.play_queue_item(item.data(Qt.UserRole)))
        layout.addWidget(self.queue_list)
        row = QHBoxLayout()
        row.addWidget(button("Retirer de la file", self.remove_queued))
        row.addWidget(button("Enregistrer la file en playlist…", self.queue_to_playlist))
        row.addStretch()
        layout.addLayout(row)
        return page

    def refresh_queue(self):
        if not self.isVisible():
            return
        track = self.app.player.track
        self.queue_now.setText(f"En cours : {track['artist']} – {track['title']}"
                               if track else "Aucun morceau en cours")
        self.queue_list.clear()
        for offset, track_id in enumerate(self.app.player.queue.upcoming()[:200]):
            row = self.app.db.track(track_id)
            item = QListWidgetItem(f"{row['artist']} – {row['title']}" if row
                                   else "(morceau supprimé)")
            item.setData(Qt.UserRole, offset)
            self.queue_list.addItem(item)

    def _queue_moved(self):
        offsets = [self.queue_list.item(i).data(Qt.UserRole)
                   for i in range(self.queue_list.count())]
        self.app.player.reorder_upcoming(offsets)

    def remove_queued(self):
        item = self.queue_list.currentItem()
        if item:
            self.app.player.queue.remove_upcoming(item.data(Qt.UserRole))
            self.app.player.queue_changed.emit()

    def queue_to_playlist(self):
        ids = self.app.player.queue.play_order()
        if ids:
            self.app.new_playlist(ids)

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

        form = group("Lecture")
        self.outputs = QComboBox()
        self.outputs.activated.connect(
            lambda i: self.app.player.set_output(self.outputs.itemData(i)))
        form.addRow("Sortie audio", self.outputs)
        self.app.player.devices.audioOutputsChanged.connect(self.refresh_outputs)
        self.rate = QComboBox()
        for value in RATES:
            self.rate.addItem(f"{value:g}×", value)
        self.rate.setCurrentIndex(max(0, self.rate.findData(self.app.player.rate)))
        self.rate.activated.connect(lambda _: self.app.player.set_rate(self.rate.currentData()))
        form.addRow("Vitesse", self.rate)
        self.sleep = QComboBox()
        for label, minutes in SLEEPS:
            self.sleep.addItem(label, minutes)
        self.sleep.activated.connect(lambda _: self.app.set_sleep(self.sleep.currentData()))
        form.addRow("Minuteur de sommeil", self.sleep)
        form.addRow(check("Précharger le morceau suivant", "prefetch", True))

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
        form.addRow("Raccourcis", QLabel(
            "Ctrl+Alt+M : afficher / masquer les widgets\n"
            "Ctrl+Alt+T : ignorer la souris (oui / non)\n"
            "Ctrl+Alt+P : lecture / pause — touches multimédia\n"
            "Dans un widget : Espace lecture/pause, ← → ±5 s, ↑ ↓ volume, N / P suivant / précédent"))
        layout.addStretch()
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setWidget(page)
        return area

    def refresh_outputs(self):
        wanted = self.app.db.get("audio_device", "")
        self.outputs.clear()
        self.outputs.addItem("Par défaut de Windows (suit vos écouteurs)", "")
        for device in QMediaDevices.audioOutputs():
            self.outputs.addItem(device.description(), device_id(device))
        self.outputs.setCurrentIndex(max(0, self.outputs.findData(wanted)))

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
        self.refresh_outputs()
        self.refresh_library()
        self.refresh_queue()
        self.refresh_account()
        usage = self.app.downloader.cache_usage() / 1024 ** 2
        self.cache_label.setText(f"{usage:,.0f} Mo".replace(",", " "))
        self.rate.setCurrentIndex(max(0, self.rate.findData(self.app.player.rate)))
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
