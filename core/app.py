"""Assemble les modules et porte la politique de fermeture (§8)."""
import threading

from PySide6.QtCore import QObject, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QIcon
from PySide6.QtWidgets import QApplication, QMenu, QMessageBox, QSystemTrayIcon

from core import windows
from core.paths import data_dir
from database.db import Database
from interface import icons, theme
from interface.editor import LyricsEditor
from interface.floating import MODES
from interface.glass import GlassWidget
from interface.library import LibraryWindow
from interface.login import LoginDialog
from interface.zen import ZenWidget
from lyrics import providers
from lyrics.service import LyricsService
from lyrics.store import LyricsStore
from music.player import Player
from music.stream import StreamServer
from telegram.client import TdClient
from telegram.downloader import Downloader
from telegram.indexer import Indexer
from telegram.session import TelegramSession


class MusicWidgetApp(QObject):
    _genius_found = Signal(str, str)      # adresse, erreur

    def __init__(self, client_factory=TdClient):
        super().__init__()
        self.quitting = False
        self._asking = False
        self.editor = None
        self.db = Database(data_dir() / "musicwidget.db")
        self.server = StreamServer()
        self.session = TelegramSession(client_factory, self.db, self)
        self._client_factory = client_factory
        self.session.client_factory = self._new_client
        self.indexer = Indexer(self.session, self.db, self)
        self.downloader = Downloader(self.session, self.db, self.server, self)
        self.player = Player(self.db, self.downloader, self)
        self.store = LyricsStore(self.db)
        self.lyrics = LyricsService(self.db, self.store, self)

        self._genius_found.connect(self._on_genius, Qt.QueuedConnection)
        self.player.track_changed.connect(self._on_track)
        self.session.error.connect(self._on_session_error)
        self.downloader.completed.connect(self._on_downloaded)
        self.session.state_changed.connect(self._on_session_state)

        self.widgets = {"glass": GlassWidget(self), "zen": ZenWidget(self)}
        self.library = LibraryWindow(self)
        self.login = LoginDialog(self)
        self._build_tray()
        self.hotkeys = windows.Hotkeys(self._on_hotkey)
        QApplication.instance().installNativeEventFilter(self.hotkeys)

        self._autosave = QTimer(self, interval=10000)
        self._autosave.timeout.connect(self.player.save_state)
        self._autosave.start()
        # Rattrapage périodique, en plus des mises à jour temps réel.
        self._resync = QTimer(self, interval=15 * 60 * 1000)
        self._resync.timeout.connect(self.indexer.sync)
        self._resync.start()

    def _new_client(self):
        client = self._client_factory()
        client.update.connect(self.indexer.on_update)
        client.update.connect(self.downloader.on_update)
        return client

    def start(self, in_tray=False):
        self.player.restore()
        if not in_tray:
            visible = [n for n in self.widgets if self.db.get(f"{n}.visible", n == "glass")]
            for name in visible or ["glass"]:
                self.widgets[name].show()
        self.tray.show()
        self.session.start()
        if self.session.state == "need_credentials" and not in_tray:
            self.login.open_current()

    # -- Telegram ----------------------------------------------------------------------
    def _on_session_state(self, state, _detail):
        self.library.refresh_account()
        if state == "ready":
            if self.indexer.chat_id is None:
                self.login.open_current()
            else:
                self.indexer.sync()
        elif state in ("need_phone", "need_code", "need_password") and not self.login.isVisible():
            self.login.open_current()

    def _on_session_error(self, message):
        if not self.login.isVisible():
            self.login.open_current()
            self.login.error.setText(message)

    def log_out(self):
        self.indexer.stop()
        self.player.stop()
        self.db.set("channel_id", None)
        self.library.channels.clear()
        self.session.log_out()

    def select_channel(self, chat_id):
        if chat_id is None:
            return
        self.indexer.stop()
        self.db.set("channel_id", chat_id)
        self.indexer.sync()
        self.library.open_tab("library")

    def open_login(self):
        self.login.open_current()

    # -- lecture et paroles ---------------------------------------------------------------
    def _on_track(self, track):
        if not track:
            return
        label = f"{track['artist']} – {track['title']}".strip(" –")
        self.tray.setToolTip(label[:120])
        self.now_playing.setText(label[:60])
        previous = getattr(self, "_lyrics_track", None)
        if previous != track["track_id"]:
            self._lyrics_track = track["track_id"]
            self.lyrics.load(track)

    def _on_downloaded(self, track_id):
        self.player.refresh_track()
        limit = self.db.get("cache_limit_gb", 0)
        if limit:
            current = (self.player.track or {}).get("telegram_file_id", "")
            self.downloader.clear_cache(limit * 1024 ** 3, keep=current)

    def set_volume(self, value):
        self.player.set_volume(value)

    def enqueue(self, tracks, next_up=False):
        for track in (reversed(tracks) if next_up else tracks):
            self.player.queue.add(track["track_id"], next_up)
        self.player.queue_changed.emit()

    def toggle_favorite(self, track_id=None):
        track_id = track_id or (self.player.track or {}).get("track_id")
        track = self.db.track(track_id) if track_id else None
        if track:
            self.db.update_track(track_id, favorite=0 if track["favorite"] else 1)
            self.player.refresh_track()
            self.library.schedule_refresh()

    def remove_from_cache(self, tracks):
        wanted = {t["telegram_file_id"] for t in tracks}
        if (self.player.track or {}).get("telegram_file_id") in wanted:
            self.player.stop()
        self.downloader.remove(wanted)
        self.library.schedule_refresh()

    def clear_cache(self):
        self.player.stop()
        self.downloader.clear_cache(0)

    def search_lyrics_again(self):
        if self.player.track:
            self.lyrics.load(self.player.track, force=True)

    def open_genius(self):
        track, token = self.player.track, self.db.get("genius_token", "")
        if not track or not token:
            return

        def work():
            try:
                url = providers.genius_page(track["title"], track["artist"], token)
                self._genius_found.emit(url or "", "" if url else "Introuvable sur Genius")
            except providers.LyricsError as error:
                self._genius_found.emit("", str(error))

        threading.Thread(target=work, daemon=True).start()

    def _on_genius(self, url, error):
        if url.startswith("https://"):
            QDesktopServices.openUrl(QUrl(url))
        elif error:
            self.player.status.emit(error)

    def open_editor(self, track_id=None):
        track_id = track_id or (self.player.track or {}).get("track_id")
        track = self.db.track(track_id) if track_id else None
        if not track:
            return
        if self.editor and self.editor.isVisible():
            self.editor.reject()
            if self.editor.isVisible():       # annulé par l'utilisateur
                return
        self.editor = LyricsEditor(self, track)
        self.editor.show()

    def open_library(self, tab="library", search=None):
        self.library.open_tab(tab, search)

    # -- widgets ----------------------------------------------------------------------
    def set_widget_visible(self, name, visible):
        widget = self.widgets[name]
        if visible:
            widget.showNormal()
            widget.raise_()
        else:
            widget.hide()
        self.db.set(f"{name}.visible", visible)

    def toggle_widget(self, name):
        widget = self.widgets[name]
        self.set_widget_visible(name, not widget.isVisible() or widget.isMinimized())

    def toggle_all_widgets(self):
        shown = [n for n, w in self.widgets.items() if w.isVisible() and not w.isMinimized()]
        if shown:                      # masquage temporaire : la préférence est conservée
            for name in shown:
                self.widgets[name].hide()
        else:
            self.restore_windows()

    def restore_windows(self):
        names = [n for n in self.widgets if self.db.get(f"{n}.visible", n == "glass")]
        for name in names or ["glass"]:
            self.set_widget_visible(name, True)

    def set_widget_mode(self, name, mode):
        widget = self.widgets[name]
        widget.set_mode(mode)
        if name == "glass":
            widget.pin.setChecked(mode == "top")

    def toggle_passthrough(self):
        enabled = not any(w.passthrough for w in self.widgets.values())
        for widget in self.widgets.values():
            widget.set_passthrough(enabled)
        self.passthrough_action.setChecked(enabled)
        if enabled:
            self.tray.showMessage("Widgets non interactifs",
                                  "Ctrl+Alt+T ou le menu de l'icône pour les réactiver.")

    def widget_menu(self, widget):
        menu = QMenu(widget)
        menu.setStyleSheet(theme.FLOATING)
        menu.addAction("Modifier les paroles", self.open_editor)
        menu.addAction("Bibliothèque", self.open_library)
        for key, label in MODES.items():
            action = menu.addAction(label, lambda k=key: self.set_widget_mode(widget.name, k))
            action.setCheckable(True)
            action.setChecked(widget.mode == key)
        menu.addAction("Verrouiller / déverrouiller",
                       lambda: widget.set_locked(not widget.locked))
        menu.addAction("Ignorer la souris (Ctrl+Alt+T)", self.toggle_passthrough)
        menu.addAction("Masquer ce widget",
                       lambda: self.set_widget_visible(widget.name, False))
        return menu

    def _on_hotkey(self, name):
        {"widgets": self.toggle_all_widgets, "passthrough": self.toggle_passthrough,
         "toggle": self.player.toggle, "media_toggle": self.player.toggle,
         "media_next": self.player.next, "media_previous": self.player.previous}[name]()

    def set_autostart(self, enabled):
        try:
            windows.set_autostart(enabled)
        except OSError as error:
            self.player.status.emit(f"Démarrage automatique : {error}")

    # -- zone de notification et fermeture ------------------------------------------------
    def _build_tray(self):
        self.tray = QSystemTrayIcon(QIcon(icons.app_pixmap(64)), self)
        menu = QMenu()
        self.now_playing = menu.addAction("Aucun morceau")
        self.now_playing.setEnabled(False)
        menu.addAction("Lecture / pause", self.player.toggle)
        menu.addAction("Précédent", self.player.previous)
        menu.addAction("Suivant", self.player.next)
        menu.addSeparator()
        menu.addAction("Restaurer", self.restore_windows)
        menu.addAction("Afficher / masquer Glass", lambda: self.toggle_widget("glass"))
        menu.addAction("Afficher / masquer Zen", lambda: self.toggle_widget("zen"))
        self.passthrough_action = menu.addAction("Widgets non interactifs",
                                                 self.toggle_passthrough)
        self.passthrough_action.setCheckable(True)
        menu.addAction("Bibliothèque et réglages", self.open_library)
        menu.addSeparator()
        menu.addAction("Quitter complètement", self.quit)
        self._tray_menu = menu
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(
            lambda reason: self.restore_windows()
            if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick) else None)

    def hide_to_tray(self):
        self.player.save_state()
        for window in (*self.widgets.values(), self.library, self.login, self.editor):
            if window:
                window.hide()

    def request_close(self, parent=None):
        behavior = self.db.get("close_behavior", "ask")
        if behavior == "ask":
            if self._asking:
                return
            self._asking = True
            box = QMessageBox(parent)
            box.setWindowTitle("Fermer MusicWidget")
            box.setText("Que souhaitez-vous faire ?")
            box.setStyleSheet(theme.WINDOW)
            to_tray = box.addButton("Réduire dans la zone de notification",
                                    QMessageBox.AcceptRole)
            leave = box.addButton("Quitter complètement", QMessageBox.DestructiveRole)
            cancel = box.addButton("Annuler", QMessageBox.RejectRole)
            box.setEscapeButton(cancel)
            box.exec()
            self._asking = False
            clicked = box.clickedButton()
            behavior = "tray" if clicked is to_tray else "quit" if clicked is leave else None
        if behavior == "tray" and QSystemTrayIcon.isSystemTrayAvailable():
            self.hide_to_tray()
        elif behavior == "quit":
            self.quit()

    def shutdown(self):
        """Arrêt propre, une seule fois (quitter, ou arrêt de Windows)."""
        if self.quitting:
            return
        self.quitting = True
        self._autosave.stop()
        self._resync.stop()
        self.indexer.stop()
        for widget in self.widgets.values():
            widget._save_geometry()
        self.player.stop()
        if self.session.client:
            self.session.client.close()
        self.server.close()
        # Plus aucune fenêtre ne doit interroger la base après sa fermeture.
        self.library.model.more = False
        self.library._refresh_timer.stop()
        for window in (*self.widgets.values(), self.library, self.login, self.editor):
            if window:
                window.hide()
        self.hotkeys.unregister()
        QApplication.instance().removeNativeEventFilter(self.hotkeys)
        self.tray.hide()
        self.db.close()

    def quit(self):
        if self.editor and self.editor.isVisible():
            self.editor.reject()
            if self.editor.isVisible():
                return
        self.shutdown()
        QApplication.instance().quit()
