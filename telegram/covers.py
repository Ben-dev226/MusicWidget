"""Pochettes téléchargées à la demande pour les lignes visibles de la bibliothèque."""
import sqlite3
from pathlib import Path

from PySide6.QtCore import QObject, Signal

from core.paths import sub_dir

MAX_PARALLEL = 3


class CoverFetcher(QObject):
    fetched = Signal(int)          # track_id

    def __init__(self, session, db, parent=None):
        super().__init__(parent)
        self.session = session
        self.db = db
        self.pending = []          # morceaux en attente
        self.seen = set()          # un seul essai par session et par morceau
        self.running = 0

    def want(self, track: dict):
        if (track["cover_path"] or not track["cover_remote_id"]
                or track["track_id"] in self.seen):
            return
        self.seen.add(track["track_id"])
        self.pending.append(track)
        self._pump()

    def resume(self):
        self._pump()

    def clear(self):
        self.pending.clear()

    def _pump(self):
        while self.pending and self.running < MAX_PARALLEL and self.session.ready:
            # Les lignes les plus récemment affichées d'abord.
            track = self.pending.pop()
            self.running += 1
            self.session.client.send(
                {"@type": "getRemoteFile", "remote_file_id": track["cover_remote_id"],
                 "file_type": {"@type": "fileTypeThumbnail"}},
                lambda reply, t=track: self._on_file(t, reply))

    def _finish(self):
        self.running -= 1
        self._pump()

    def _on_file(self, track, reply):
        if reply.get("@type") == "error" or not self.session.client:
            self._finish()
            return
        self.session.client.send(
            {"@type": "downloadFile", "file_id": reply["id"], "priority": 1,
             "offset": 0, "limit": 0, "synchronous": True},
            lambda answer, t=track: self._on_downloaded(t, answer))

    def _on_downloaded(self, track, reply):
        path = "" if reply.get("@type") == "error" else reply.get("local", {}).get("path", "")
        try:
            current = self.db.track(track["track_id"])
            if path and current and not current["cover_path"]:
                target = sub_dir("covers") / f"{track['track_id']}.img"
                target.write_bytes(Path(path).read_bytes())
                self.db.update_track(track["track_id"], cover_path=str(target))
                self.fetched.emit(track["track_id"])
        except (OSError, sqlite3.ProgrammingError):    # base déjà fermée à l'arrêt
            pass
        self._finish()
