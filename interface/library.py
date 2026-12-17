"""Fenêtre principale : navigation latérale, bibliothèque, file d'attente et réglages."""
import random

from PySide6.QtCore import (QAbstractTableModel, QModelIndex, QPointF, QRectF, QSize, Qt,
                            QTimer)
from PySide6.QtGui import (QColor, QFont, QFontMetrics, QKeySequence, QPainter,
                           QPainterPath, QShortcut)
from PySide6.QtMultimedia import QMediaDevices
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QFormLayout, QFrame,
                               QGroupBox, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
                               QListView, QListWidget, QListWidgetItem, QMenu, QMessageBox,
                               QPushButton, QScrollArea, QSpinBox, QStackedWidget,
                               QStyle, QStyledItemDelegate, QTableView, QTreeWidget,
                               QTreeWidgetItem, QVBoxLayout, QWidget)

from interface import design, icons, theme
from interface.design import GlowSlider, Toggle
from interface.floating import MODES, clock
from interface.glass import Logo
from interface.nowbar import NowBar
from music.output import device_id

PAGE = 500
COLUMNS = ("Titre", "Album", "Durée", "")
TABS = {"library": 0, "queue": 1, "settings": 2}
TRACK = Qt.UserRole                      # dict du morceau pour la liste
ROW_HEIGHT = 60
ROW_COVER = 44
RADIUS = 12
GROUPS = {"Albums": "album", "Artistes": "artist", "Playlists": "playlist"}
ROOT_ICONS = {"Tous les titres": "note", "Favoris": "heart", "Récemment lus": "clock",
              "Albums": "disc", "Artistes": "user", "Playlists": "list"}
# rôles des éléments de l'arbre / de la grille
FILTERS, NAME, COUNT, COVER_PATH = Qt.UserRole, Qt.UserRole + 1, Qt.UserRole + 2, Qt.UserRole + 3
RATES = (0.75, 1.0, 1.25, 1.5, 2.0)
SLEEPS = (("Désactivé", 0), ("15 minutes", 15), ("30 minutes", 30), ("45 minutes", 45),
          ("1 heure", 60), ("90 minutes", 90), ("Fin du morceau", -1))


def button(text, slot, name=None, icon=None):
    result = QPushButton(text)
    result.setAutoDefault(False)
    result.setCursor(Qt.PointingHandCursor)
    if name:
        result.setObjectName(name)
    if icon:
        color = "#04101f" if name == "primary" else design.TEXT
        result.setIcon(icons.icon(icon, color))
        result.setIconSize(QSize(16, 16))
    result.clicked.connect(lambda _=False: slot())
    return result


def label(text="", name=None, wrap=False):
    result = QLabel(text)
    if name:
        result.setObjectName(name)
    result.setWordWrap(wrap)
    return result


def duration_text(seconds: int) -> str:
    minutes = round(seconds / 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours} h {minutes:02d} min" if hours else f"{minutes} min"


def plural(count: int, word: str) -> str:
    return f"{count} {word}{'s' if count > 1 else ''}"


def card_path(rect: QRectF, radius: float, left=True, right=True) -> QPainterPath:
    """Rectangle arrondi ; un côté non arrondi est rallongé hors de la cellule (rognée)."""
    x = rect.left() - (0 if left else radius)
    width = rect.right() + (0 if right else radius) - x
    path = QPainterPath()
    path.addRoundedRect(QRectF(x, rect.top(), width, rect.height()), radius, radius)
    return path


class TrackModel(QAbstractTableModel):
    """Chargement progressif par pages (§13) ; pochettes demandées pour les lignes visibles."""

    def __init__(self, db, covers=None):
        super().__init__()
        self.db = db
        self.covers = covers
        self.rows, self.more = [], True
        self.filters = {}
        self.row_of = {}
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
        if orientation != Qt.Horizontal:
            return None
        if role == Qt.DisplayRole:
            return COLUMNS[section]
        if role == Qt.TextAlignmentRole:
            return int((Qt.AlignRight if section == 2 else Qt.AlignLeft) | Qt.AlignVCenter)

    def need_cover(self, track):
        if self.covers and not track["cover_path"]:
            self.covers.want(track)

    def _cover_arrived(self, track_id):
        row = self.row_of.get(track_id)
        if row is not None:
            fresh = self.db.track(track_id)
            if fresh:
                self.rows[row] = fresh
                self.dataChanged.emit(self.index(row, 0), self.index(row, len(COLUMNS) - 1))

    def data(self, index, role=Qt.DisplayRole):
        track = self.rows[index.row()]
        if role == TRACK:
            return track
        if role != Qt.DisplayRole:
            return None
        return (track["title"] + " — " + track["artist"], track["album"],
                clock(track["duration"] * 1000),
                ("♥" if track["favorite"] else "") + ("✓" if track["local_path"] else ""))[
            index.column()]


class TrackDelegate(QStyledItemDelegate):
    """Dessine une ligne de titre : pochette arrondie, deux lignes de texte, états."""

    def __init__(self, window):
        super().__init__(window)
        self.window_ = window

    def sizeHint(self, option, index):
        return QSize(60, ROW_HEIGHT)

    def paint(self, painter, option, index):
        track = index.data(TRACK)
        if not track:
            return
        column, last = index.column(), index.model().columnCount() - 1
        cell = QRectF(option.rect).adjusted(0, 3, 0, -3)
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setClipRect(option.rect)
        selected = bool(option.state & QStyle.State_Selected)
        hover = bool(option.state & QStyle.State_MouseOver)
        if selected or hover:
            accent = QColor(design.theme.accent)
            accent.setAlpha(72 if selected else 0)
            painter.setPen(Qt.NoPen)
            painter.setBrush(accent if selected else QColor(255, 255, 255, 16))
            painter.drawPath(card_path(cell, RADIUS, column == 0, column == last))
        current = track["track_id"] == self.window_.current_id()
        text_color = QColor(design.theme.accent).lighter(135) if current else QColor(design.TEXT)
        muted = QColor(design.MUTED)
        font = QFont(option.font)
        metrics_for = lambda f: QFontMetrics(f)             # noqa: E731

        if column == 0:
            self.window_.model.need_cover(track)
            pix = design.cover(track["cover_path"], ROW_COVER, 9, track["title"])
            top = cell.top() + (cell.height() - ROW_COVER) / 2
            painter.drawPixmap(QPointF(cell.left() + 12, top), pix)
            left = cell.left() + 12 + ROW_COVER + 14
            width = cell.right() - left - 10
            bold = QFont(font)
            bold.setBold(True)
            bold.setPointSizeF(font.pointSizeF() + 0.5)
            small = QFont(font)
            small.setPointSizeF(max(8.0, font.pointSizeF() - 1))
            painter.setFont(bold)
            painter.setPen(text_color)
            title = metrics_for(bold).elidedText(track["title"], Qt.ElideRight, int(width))
            painter.drawText(QRectF(left, cell.top() + 8, width, 22),
                             Qt.AlignLeft | Qt.AlignVCenter, title)
            painter.setFont(small)
            painter.setPen(muted)
            artist = metrics_for(small).elidedText(track["artist"] or "Artiste inconnu",
                                                   Qt.ElideRight, int(width))
            painter.drawText(QRectF(left, cell.top() + 30, width, 20),
                             Qt.AlignLeft | Qt.AlignVCenter, artist)
        elif column == 1:
            painter.setFont(font)
            painter.setPen(muted)
            width = cell.width() - 20
            text = QFontMetrics(font).elidedText(track["album"], Qt.ElideRight, int(width))
            painter.drawText(cell.adjusted(10, 0, -10, 0), Qt.AlignLeft | Qt.AlignVCenter, text)
        elif column == 2:
            painter.setFont(font)
            painter.setPen(muted)
            painter.drawText(cell.adjusted(0, 0, -14, 0), Qt.AlignRight | Qt.AlignVCenter,
                             clock(track["duration"] * 1000))
        else:
            icons_to_draw = []
            if track["favorite"]:
                icons_to_draw.append(("heart_full", "#ff6b95"))
            if track["local_path"]:
                icons_to_draw.append(("check", "#7fe3b0"))
            x = cell.right() - 12 - 18 * len(icons_to_draw) - 4 * max(0, len(icons_to_draw) - 1)
            for name, color in icons_to_draw:
                painter.drawPixmap(QPointF(x, cell.center().y() - 9), icons.pixmap(name, color, 18))
                x += 22
        painter.restore()


class GroupDelegate(QStyledItemDelegate):
    """Carte d'album, d'artiste ou de playlist : grande pochette, nom, nombre de titres."""
    SIZE = QSize(188, 238)
    COVER = 164

    def sizeHint(self, option, index):
        return self.SIZE

    def paint(self, painter, option, index):
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)
        card = QRectF(option.rect).adjusted(6, 6, -6, -6)
        if option.state & QStyle.State_Selected:
            accent = QColor(design.theme.accent)
            accent.setAlpha(70)
            painter.setBrush(accent)
        elif option.state & QStyle.State_MouseOver:
            painter.setBrush(QColor(255, 255, 255, 20))
        else:
            painter.setBrush(QColor(255, 255, 255, 8))
        painter.setPen(Qt.NoPen)
        painter.drawRoundedRect(card, 16, 16)
        name = index.data(NAME) or ""
        pix = design.cover(index.data(COVER_PATH) or "", self.COVER, 12, name)
        painter.drawPixmap(QPointF(card.left() + 8, card.top() + 8), pix)
        font = QFont(option.font)
        bold = QFont(font)
        bold.setBold(True)
        width = int(card.width() - 20)
        painter.setFont(bold)
        painter.setPen(QColor(design.TEXT))
        painter.drawText(QRectF(card.left() + 10, card.top() + self.COVER + 14, width, 20),
                         Qt.AlignLeft | Qt.AlignVCenter,
                         QFontMetrics(bold).elidedText(name, Qt.ElideRight, width))
        small = QFont(font)
        small.setPointSizeF(max(8.0, font.pointSizeF() - 1))
        painter.setFont(small)
        painter.setPen(QColor(design.MUTED))
        painter.drawText(QRectF(card.left() + 10, card.top() + self.COVER + 36, width, 18),
                         Qt.AlignLeft | Qt.AlignVCenter, index.data(COUNT) or "")
        painter.restore()


class QueueDelegate(QStyledItemDelegate):
    """Ligne de la file d'attente : pochette, titre, artiste."""

    def sizeHint(self, option, index):
        return QSize(60, 58)

    def paint(self, painter, option, index):
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)
        cell = QRectF(option.rect).adjusted(0, 2, 0, -2)
        if option.state & QStyle.State_Selected:
            accent = QColor(design.theme.accent)
            accent.setAlpha(72)
            painter.setBrush(accent)
        elif option.state & QStyle.State_MouseOver:
            painter.setBrush(QColor(255, 255, 255, 16))
        else:
            painter.setBrush(Qt.NoBrush)
        painter.setPen(Qt.NoPen)
        painter.drawRoundedRect(cell, RADIUS, RADIUS)
        data = index.data(TRACK) or {}
        pix = design.cover(data.get("cover_path", ""), 40, 8, data.get("title", ""))
        painter.drawPixmap(QPointF(cell.left() + 10, cell.center().y() - 20), pix)
        left, width = cell.left() + 62, int(cell.width() - 74)
        bold = QFont(option.font)
        bold.setBold(True)
        painter.setFont(bold)
        painter.setPen(QColor(design.TEXT))
        painter.drawText(QRectF(left, cell.top() + 7, width, 21), Qt.AlignLeft | Qt.AlignVCenter,
                         QFontMetrics(bold).elidedText(data.get("title", "(supprimé)"),
                                                       Qt.ElideRight, width))
        small = QFont(option.font)
        small.setPointSizeF(max(8.0, small.pointSizeF() - 1))
        painter.setFont(small)
        painter.setPen(QColor(design.MUTED))
        painter.drawText(QRectF(left, cell.top() + 28, width, 20), Qt.AlignLeft | Qt.AlignVCenter,
                         QFontMetrics(small).elidedText(data.get("artist", ""),
                                                        Qt.ElideRight, width))
        painter.restore()


class LibraryWindow(QWidget):
    def __init__(self, app):
        super().__init__()
        self.app = app
        self.setObjectName("window")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setWindowTitle("MusicWidget — Bibliothèque")
        self.setWindowIcon(icons.icon("note"))
        self._apply_style()
        design.theme.changed.connect(self._apply_style)
        self.resize(1180, 760)
        self.setMinimumSize(960, 600)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        body = QHBoxLayout()
        body.setSpacing(0)
        self.tree = QTreeWidget()
        self.status = label("", "muted", wrap=True)
        self.nav = []
        body.addWidget(self._sidebar())
        self.stack = QStackedWidget()
        self.tabs = self.stack                        # nom historique
        self.queue_page = self._queue_page()
        self.stack.addWidget(self._library_page())
        self.stack.addWidget(self.queue_page)
        self.stack.addWidget(self._settings_page())
        self.stack.currentChanged.connect(self._tab_changed)
        body.addWidget(self.stack, 1)
        root.addLayout(body, 1)
        self.nowbar = NowBar(app)
        root.addWidget(self.nowbar)

        self.refresh_groups()
        self._refresh_timer = QTimer(self, singleShot=True, interval=700)
        self._refresh_timer.timeout.connect(self.refresh)
        app.indexer.progress.connect(self.status.setText)
        app.indexer.library_changed.connect(self.schedule_refresh)
        app.downloader.completed.connect(lambda _: self.schedule_refresh())
        app.player.status.connect(self.status.setText)
        app.player.queue_changed.connect(self.refresh_queue)
        app.player.track_changed.connect(lambda _: self.table.viewport().update())

    def _apply_style(self):
        """Feuille de style de la fenêtre, teintée de la couleur d'accent courante."""
        accent = QColor(design.theme.accent)
        sheet = (theme.WINDOW.replace("#5ab3ff", accent.lighter(125).name())
                 .replace(design.DEFAULT_ACCENT, accent.name())
                 .replace("47,155,255", f"{accent.red()},{accent.green()},{accent.blue()}"))
        self.setStyleSheet(sheet)

    def current_id(self):
        return (self.app.player.track or {}).get("track_id")

    # -- barre latérale ---------------------------------------------------------------
    def _sidebar(self):
        side = QFrame()
        side.setObjectName("sidebar")
        side.setFixedWidth(250)
        column = QVBoxLayout(side)
        column.setContentsMargins(14, 20, 8, 14)
        column.setSpacing(4)
        brand = QHBoxLayout()
        brand.setContentsMargins(6, 0, 0, 10)
        brand.addWidget(Logo(34))
        name = label("MusicWidget", "h2")
        brand.addWidget(name)
        brand.addStretch()
        column.addLayout(brand)
        for number, (text, icon) in enumerate((("Bibliothèque", "library"),
                                                ("File d'attente", "queue"),
                                                ("Réglages", "gear"))):
            nav = button("  " + text, lambda n=number: self.stack.setCurrentIndex(n), "nav", icon)
            nav.setCheckable(True)
            column.addWidget(nav)
            self.nav.append(nav)
        self.nav[0].setChecked(True)
        column.addSpacing(10)
        column.addWidget(label("COLLECTION", "muted"))

        self.tree.setHeaderHidden(True)
        self.tree.setRootIsDecorated(False)
        self.tree.setIndentation(10)
        self.tree.setIconSize(QSize(16, 16))
        self.tree.setFrameShape(QFrame.NoFrame)
        self.tree.itemSelectionChanged.connect(self.refresh)
        self.tree.itemClicked.connect(self._tree_clicked)
        self.tree.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self._tree_menu)
        column.addWidget(self.tree, 1)
        column.addWidget(button("  Nouvelle playlist", self.app.new_playlist, "flat", "plus"))
        column.addWidget(self.status)
        return side

    def _tree_clicked(self, item):
        if item.parent() is None and item.childCount():
            item.setExpanded(not item.isExpanded())

    def _group_filters(self) -> dict:
        items = self.tree.selectedItems()
        return dict(items[0].data(0, FILTERS) or {}) if items else {}

    def refresh_groups(self):
        """Reconstruit la navigation en gardant la sélection et les branches ouvertes."""
        db, chat = self.app.db, self.app.indexer.chat_id
        wanted = repr(sorted(self._group_filters().items()))
        opened = {self.tree.topLevelItem(i).text(0).split("   ")[0]
                  for i in range(self.tree.topLevelItemCount())
                  if self.tree.topLevelItem(i).isExpanded()}
        self.tree.blockSignals(True)
        self.tree.clear()
        selected = None

        def add(parent, text, filters, count=None, cover="", plain=None):
            nonlocal selected
            item = QTreeWidgetItem(parent or self.tree,
                                   [text if count is None else f"{text}   ({count})"])
            item.setData(0, FILTERS, filters)
            item.setData(0, NAME, plain or text)
            item.setData(0, COUNT, count)
            item.setData(0, COVER_PATH, cover)
            if parent is None:
                item.setIcon(0, icons.icon(ROOT_ICONS.get(text, "note"), design.MUTED))
            if repr(sorted(filters.items())) == wanted and (selected is None or filters):
                selected = item
            return item

        add(None, "Tous les titres", {})
        add(None, "Favoris", {"favorites": True})
        add(None, "Récemment lus", {"recent": True})
        branches = (
            ("Albums", [(a["album"] or "Sans album", {"album": a["album"]}, a["n"], a["cover"])
                        for a in db.albums(chat)]),
            ("Artistes", [(a["artist"] or "Artiste inconnu", {"artist": a["artist"]}, a["n"],
                           a["cover"]) for a in db.artists(chat)]),
            ("Playlists", [(p["name"], {"playlist_id": p["playlist_id"]}, p["n"], p["cover"])
                           for p in db.playlists()]))
        for title, children in branches:
            root = add(None, title, {})
            for text, filters, count, cover in children:
                add(root, text, filters, count, cover or "")
            root.setExpanded(title in opened or (title == "Playlists" and bool(children)))
        self.tree.setCurrentItem(selected or self.tree.topLevelItem(0))
        self.tree.blockSignals(False)

    def _group_menu(self, filters, global_pos):
        menu = QMenu(self)
        menu.addAction("Nouvelle playlist…", self.app.new_playlist)
        if "playlist_id" in filters:
            pid = filters["playlist_id"]
            menu.addAction("Lire", lambda: self.play_all(False, pid))
            menu.addAction("Renommer…", lambda: self.app.rename_playlist(pid))
            menu.addAction("Supprimer", lambda: self.app.delete_playlist(pid, self))
        menu.exec(global_pos)

    def _tree_menu(self, point):
        item = self.tree.itemAt(point)
        self._group_menu((item.data(0, FILTERS) or {}) if item else {},
                         self.tree.viewport().mapToGlobal(point))

    # -- page bibliothèque ---------------------------------------------------------------
    def _library_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(34, 26, 28, 12)
        layout.setSpacing(14)

        self.back = button("‹  Retour", lambda: None, "flat")
        self.back.hide()
        layout.addWidget(self.back, 0, Qt.AlignLeft)
        hero = QHBoxLayout()
        titles = QVBoxLayout()
        titles.setSpacing(2)
        self.heading = label("Tous les titres", "h1")
        self.subheading = label("", "muted")
        titles.addWidget(self.heading)
        titles.addWidget(self.subheading)
        hero.addLayout(titles, 1)
        hero.addWidget(button("Tout lire", lambda: self.play_all(False), "primary", "play"),
                       0, Qt.AlignBottom)
        hero.addWidget(button("Aléatoire", lambda: self.play_all(True), None, "shuffle"),
                       0, Qt.AlignBottom)
        self.bot_button = button("Ajouter", self.app.open_bot, None, "plus")
        self.bot_button.setToolTip("Chercher des titres via votre bot Telegram")
        hero.addWidget(self.bot_button, 0, Qt.AlignBottom)
        hero.addWidget(button("Synchroniser", self.app.indexer.sync, None, "sync"),
                       0, Qt.AlignBottom)
        layout.addLayout(hero)
        self.search = QLineEdit(placeholderText="Rechercher un titre, un artiste, un album…")
        self.search.setObjectName("search")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(lambda _: self.schedule_refresh())
        layout.addWidget(self.search)

        self.content = QStackedWidget()
        self.model = TrackModel(self.app.db, self.app.covers)
        self.table = QTableView()
        self.table.setModel(self.model)
        self.table.setItemDelegate(TrackDelegate(self))
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.table.setShowGrid(False)
        self.table.setMouseTracking(True)
        self.table.setFrameShape(QFrame.NoFrame)
        self.table.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(ROW_HEIGHT)
        header = self.table.horizontalHeader()
        header.setSectionsClickable(False)
        header.setHighlightSections(False)
        header.setSectionResizeMode(0, QHeaderView.Stretch)
        for number, width in ((1, 260), (2, 90), (3, 86)):
            header.setSectionResizeMode(number, QHeaderView.Fixed)
            self.table.setColumnWidth(number, width)
        self.table.doubleClicked.connect(lambda index: self.play(index.row()))
        enter = QShortcut(QKeySequence(Qt.Key_Return), self.table)
        enter.setContext(Qt.WidgetShortcut)
        enter.activated.connect(lambda: self.table.currentIndex().isValid()
                                and self.play(self.table.currentIndex().row()))
        self.table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._menu)
        self.content.addWidget(self.table)

        self.grid = QListWidget()
        self.grid.setViewMode(QListView.IconMode)
        self.grid.setResizeMode(QListView.Adjust)
        self.grid.setMovement(QListView.Static)
        self.grid.setUniformItemSizes(True)
        self.grid.setSpacing(0)
        self.grid.setMouseTracking(True)
        self.grid.setFrameShape(QFrame.NoFrame)
        self.grid.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.grid.setItemDelegate(GroupDelegate(self))
        self.grid.setGridSize(GroupDelegate.SIZE)
        self.grid.itemClicked.connect(self._open_group)
        self.grid.setContextMenuPolicy(Qt.CustomContextMenu)
        self.grid.customContextMenuRequested.connect(self._grid_menu)
        self.content.addWidget(self.grid)

        self.empty = label("", "muted", wrap=True)
        self.empty.setAlignment(Qt.AlignCenter)
        self.empty.setStyleSheet("font-size: 12pt;")
        self.content.addWidget(self.empty)
        layout.addWidget(self.content, 1)
        return page

    def _current_item(self):
        items = self.tree.selectedItems()
        return items[0] if items else self.tree.topLevelItem(0)

    def _open_group(self, card):
        root = self._current_item()
        row = self.grid.row(card)
        if root.parent() is None and 0 <= row < root.childCount():
            self.tree.setCurrentItem(root.child(row))

    def _grid_menu(self, point):
        card = self.grid.itemAt(point)
        if card:
            self._group_menu(card.data(FILTERS) or {}, self.grid.viewport().mapToGlobal(point))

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
        item = self._current_item()
        search = self.search.text().strip()
        chat = self.app.indexer.chat_id
        filters = self._group_filters()
        scroll = self.table.verticalScrollBar().value()
        self.model.reload(chat_id=chat, search=self.search.text(), **filters)
        self.table.verticalScrollBar().setValue(scroll)

        name = item.data(0, NAME) or item.text(0)
        parent = item.parent()
        is_group_root = parent is None and name in GROUPS
        grid_mode = is_group_root and not search
        self.back.setVisible(parent is not None and not search)
        if parent is not None:
            self.back.setText(f"‹  {parent.data(0, NAME)}")
            try:
                self.back.clicked.disconnect()
            except RuntimeError:
                pass
            self.back.clicked.connect(lambda _=False, root=parent: self.tree.setCurrentItem(root))
        self.heading.setText(f"Résultats pour « {search} »" if search else name)

        if grid_mode:
            words = {"Albums": "album", "Artistes": "artiste", "Playlists": "playlist"}
            self.subheading.setText(plural(item.childCount(), words[name]))
            self.grid.clear()
            for row in range(item.childCount()):
                child = item.child(row)
                card = QListWidgetItem()
                for role in (FILTERS, NAME, COVER_PATH):
                    card.setData(role, child.data(0, role))
                count = child.data(0, COUNT) or 0
                card.setData(COUNT, plural(count, "titre"))
                self.grid.addItem(card)
            if item.childCount():
                self.content.setCurrentWidget(self.grid)
            else:
                self.empty.setText("Aucune playlist pour l'instant.\nFaites un clic droit sur "
                                   "un titre, puis « Ajouter à une playlist »."
                                   if name == "Playlists" else
                                   "Rien à afficher.\nLes albums apparaissent après l'écoute "
                                   "ou le téléchargement des morceaux." if name == "Albums"
                                   else "Rien à afficher pour l'instant.")
                self.content.setCurrentWidget(self.empty)
            return
        count, seconds = self.app.db.summary(chat_id=chat, search=self.search.text(), **filters)
        self.subheading.setText(f"{plural(count, 'titre')} · {duration_text(seconds)}"
                                if count else "Aucun titre")
        if count:
            self.content.setCurrentWidget(self.table)
            return
        if search:
            self.empty.setText("Aucun résultat.")
        elif filters.get("favorites"):
            self.empty.setText("Aucun favori pour l'instant.\nCliquez sur le cœur d'un morceau.")
        elif filters.get("recent"):
            self.empty.setText("Rien n'a encore été lu.")
        elif "playlist_id" in filters:
            self.empty.setText("Cette playlist est vide.\nAjoutez-y des titres depuis la "
                               "bibliothèque (clic droit).")
        else:
            self.empty.setText("Votre bibliothèque est vide.\nConnectez Telegram dans "
                               "« Réglages », puis cliquez sur « Synchroniser ».")
        self.content.setCurrentWidget(self.empty)

    def refresh_library(self):
        self.refresh_groups()
        self.refresh()

    # -- file d'attente -------------------------------------------------------------
    def _queue_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(34, 26, 28, 12)
        layout.setSpacing(12)
        layout.addWidget(label("File d'attente", "h1"))
        self.queue_now = label("", "muted")
        layout.addWidget(self.queue_now)
        layout.addWidget(label("À suivre · glissez pour réordonner, double-clic pour lire",
                               "muted"))
        self.queue_list = QListWidget()
        self.queue_list.setItemDelegate(QueueDelegate(self))
        self.queue_list.setDragDropMode(QAbstractItemView.InternalMove)
        self.queue_list.setDefaultDropAction(Qt.MoveAction)
        self.queue_list.setMouseTracking(True)
        self.queue_list.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.queue_list.model().rowsMoved.connect(
            lambda *_: QTimer.singleShot(0, self._queue_moved))
        self.queue_list.itemDoubleClicked.connect(
            lambda item: self.app.player.play_queue_item(item.data(Qt.UserRole + 5)))
        layout.addWidget(self.queue_list, 1)
        row = QHBoxLayout()
        row.addWidget(button("Retirer de la file", self.remove_queued, None, "close"))
        row.addWidget(button("Enregistrer en playlist…", self.queue_to_playlist, None, "plus"))
        row.addStretch()
        layout.addLayout(row)
        return page

    def refresh_queue(self):
        if not self.queue_page.isVisible():
            return
        track = self.app.player.track
        self.queue_now.setText(f"En cours : {track['artist']} – {track['title']}"
                               if track else "Aucun morceau en cours")
        self.queue_list.clear()
        for offset, track_id in enumerate(self.app.player.queue.upcoming()[:200]):
            row = self.app.db.track(track_id)
            item = QListWidgetItem()
            item.setData(TRACK, row or {})
            item.setData(Qt.UserRole + 5, offset)
            self.queue_list.addItem(item)

    def _queue_moved(self):
        offsets = [self.queue_list.item(i).data(Qt.UserRole + 5)
                   for i in range(self.queue_list.count())]
        self.app.player.reorder_upcoming(offsets)

    def remove_queued(self):
        item = self.queue_list.currentItem()
        if item:
            self.app.player.queue.remove_upcoming(item.data(Qt.UserRole + 5))
            self.app.player.queue_changed.emit()

    def queue_to_playlist(self):
        ids = self.app.player.queue.play_order()
        if ids:
            self.app.new_playlist(ids)

    # -- réglages ------------------------------------------------------------------
    def _settings_page(self):
        db = self.app.db
        content = QWidget()
        content.setObjectName("settings")
        layout = QVBoxLayout(content)
        layout.setContentsMargins(34, 26, 28, 20)
        layout.setSpacing(6)
        layout.addWidget(label("Réglages", "h1"))

        def group(title):
            box = QGroupBox(title)
            form = QFormLayout(box)
            form.setHorizontalSpacing(18)
            form.setVerticalSpacing(12)
            form.setFieldGrowthPolicy(QFormLayout.ExpandingFieldsGrow)
            layout.addWidget(box)
            return form

        def switch(text, key, default, on_change=None):
            row = QWidget()
            line = QHBoxLayout(row)
            line.setContentsMargins(0, 0, 0, 0)
            line.addWidget(QLabel(text), 1)
            toggle = Toggle(db.get(key, default))

            def changed(value):
                db.set(key, value)
                if on_change:
                    on_change(value)
            toggle.toggled.connect(changed)
            line.addWidget(toggle)
            return row

        form = group("Telegram")
        self.account = QLabel()
        form.addRow("État", self.account)
        self.channels = QComboBox()
        self.channels.activated.connect(
            lambda i: self.app.select_channel(self.channels.itemData(i)))
        form.addRow("Canal", self.channels)
        row = QHBoxLayout()
        row.addWidget(button("Connexion / configuration", self.app.open_login))
        row.addWidget(button("Déconnecter le compte", self.confirm_logout, "flat"))
        row.addStretch()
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
        for text, minutes in SLEEPS:
            self.sleep.addItem(text, minutes)
        self.sleep.activated.connect(lambda _: self.app.set_sleep(self.sleep.currentData()))
        form.addRow("Minuteur de sommeil", self.sleep)
        form.addRow(switch("Précharger le morceau suivant", "prefetch", True))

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
        clear = QHBoxLayout()
        clear.addWidget(button("Vider le cache", self.confirm_clear))
        clear.addStretch()
        form.addRow(clear)

        form = group("Bot de recherche")
        bot = QLineEdit(db.get("bot_username", ""))
        bot.setPlaceholderText("@nom_du_bot (bot inline que vous contrôlez)")
        bot.editingFinished.connect(lambda: (db.set("bot_username", bot.text().strip()),
                                             self._sync_bot_button()))
        form.addRow("Nom du bot", bot)
        form.addRow(label("Le résultat choisi est envoyé dans le canal de votre bibliothèque, "
                          "puis indexé comme les autres titres.", "muted", wrap=True))

        form = group("Paroles")
        form.addRow(switch("Rechercher automatiquement (LRCLIB)", "auto_lyrics", True))
        token = QLineEdit(db.get("genius_token", ""))
        token.setEchoMode(QLineEdit.Password)
        token.setPlaceholderText("Facultatif : lien vers la page Genius (pas le texte)")
        token.editingFinished.connect(lambda: db.set("genius_token", token.text().strip()))
        form.addRow("Jeton Genius", token)

        form = group("Widgets")
        for name, widget in self.app.widgets.items():
            column = QVBoxLayout()
            column.setSpacing(8)
            first = QHBoxLayout()
            mode = QComboBox()
            for key, text in MODES.items():
                mode.addItem(text, key)
            mode.setCurrentIndex(mode.findData(widget.mode))
            mode.activated.connect(lambda _, n=name, m=mode:
                                   self.app.set_widget_mode(n, m.currentData()))
            first.addWidget(mode, 1)
            first.addWidget(button("Afficher / masquer",
                                   lambda n=name: self.app.toggle_widget(n)))
            first.addWidget(button("Recentrer", widget.reset_geometry, "flat"))
            second = QHBoxLayout()
            second.addWidget(QLabel("Opacité"))
            opacity = GlowSlider(100)
            opacity.setRange(20, 100)
            opacity.setValue(int(widget.opacity * 100))
            opacity.valueChanged.connect(lambda v, w=widget: w.set_opacity(v / 100))
            second.addWidget(opacity, 1)
            second.addSpacing(14)
            second.addWidget(QLabel("Verrouillé"))
            locked = Toggle(widget.locked)
            locked.toggled.connect(widget.set_locked)
            second.addWidget(locked)
            column.addLayout(first)
            column.addLayout(second)
            form.addRow(name.capitalize(), column)
        hint = label("Molette sur un widget : opacité (Ctrl + molette sur les paroles quand le "
                     "défilement auto est coupé).", "muted", wrap=True)
        form.addRow(hint)

        form = group("Application")
        close = QComboBox()
        for key, text in (("ask", "Demander à chaque fois"),
                          ("tray", "Réduire dans la zone de notification"),
                          ("quit", "Quitter complètement")):
            close.addItem(text, key)
        close.setCurrentIndex(close.findData(db.get("close_behavior", "ask")))
        close.activated.connect(lambda _: db.set("close_behavior", close.currentData()))
        form.addRow("À la fermeture", close)
        form.addRow(switch("Démarrer avec Windows", "autostart", False, self.app.set_autostart))
        form.addRow("Raccourcis", label(
            "Ctrl+Alt+M : afficher / masquer les widgets\n"
            "Ctrl+Alt+T : ignorer la souris (oui / non)\n"
            "Ctrl+Alt+P : lecture / pause — touches multimédia\n"
            "Dans un widget : Espace lecture/pause, ← → ±5 s, ↑ ↓ volume, "
            "N / P suivant / précédent", "muted", wrap=True))
        layout.addStretch()
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setFrameShape(QFrame.NoFrame)
        area.setStyleSheet("QScrollArea, QWidget#settings { background: transparent; }")
        area.viewport().setAutoFillBackground(False)
        area.setWidget(content)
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

    def _sync_bot_button(self):
        self.bot_button.setVisible(bool(self.app.botsearch.username))

    def _tab_changed(self, number):
        for index, nav in enumerate(self.nav):
            nav.setChecked(index == number)
        self.refresh_all()

    def refresh_all(self):
        self._sync_bot_button()
        self.refresh_outputs()
        self.refresh_library()
        self.refresh_queue()
        self.refresh_account()
        self.nowbar.on_track(self.app.player.track)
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
        self.show()
        self.raise_()
        self.activateWindow()
        if self.stack.currentIndex() == TABS[tab]:
            self.refresh_all()
        else:
            self.stack.setCurrentIndex(TABS[tab])
