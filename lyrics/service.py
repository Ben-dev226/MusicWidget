"""Recherche automatique des paroles en arrière-plan."""
import threading

from PySide6.QtCore import QObject, Qt, Signal

from lyrics import lrc, providers


class LyricsService(QObject):
    changed = Signal(int, object, str)    # track_id, lignes, source
    status = Signal(int, str)
    _done = Signal(int, object, str)

    def __init__(self, db, store, parent=None):
        super().__init__(parent)
        self.db = db
        self.store = store
        self._pending = set()
        self._done.connect(self._on_done, Qt.QueuedConnection)

    def load(self, track: dict, search: bool = True, force: bool = False):
        track_id = track["track_id"]
        lines, source = self.store.load(track_id)
        if lines and not force:
            self.changed.emit(track_id, lines, source)
            return
        self.changed.emit(track_id, lines, source)
        if not (force or (search and self.db.get("auto_lyrics", True))):
            return
        if track_id in self._pending:
            return
        self._pending.add(track_id)
        self.status.emit(track_id, "Recherche des paroles…")
        args = (track["title"], track["artist"], track["duration"], track["album"])
        threading.Thread(target=self._work, args=(track_id, args), daemon=True).start()

    def _work(self, track_id, args):
        try:
            self._done.emit(track_id, providers.search_lrclib(*args), "")
        except providers.LyricsError as error:
            self._done.emit(track_id, None, str(error))
        except Exception as error:     # réponse inattendue : ne pas rester bloqué
            self._done.emit(track_id, None, f"Recherche impossible ({error})")

    def _on_done(self, track_id, result, error):
        self._pending.discard(track_id)
        if not self.db.track(track_id):
            return
        text = result and (result["synced"] or result["plain"])
        if not text:
            self.status.emit(track_id, error or "Aucune parole trouvée")
            return
        self.store.save(track_id, "lrclib", lrc.parse(text))
        current = self.db.track(track_id)
        if result.get("album") and current and not current["album"]:
            self.db.update_track(track_id, album=result["album"])    # complète l'album manquant
        lines, source = self.store.load(track_id)
        self.status.emit(track_id, "")
        self.changed.emit(track_id, lines, source)
