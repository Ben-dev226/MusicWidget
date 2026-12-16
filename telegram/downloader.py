"""Mode hybride (§4.1) et cache audio (§4.3), avec préchargement du morceau suivant."""
import os
from pathlib import Path

from PySide6.QtCore import QObject, Signal

from core.paths import sub_dir
from music import metadata
from music.stream import StreamState

# Octets minimum avant de démarrer la lecture progressive.
START_BYTES = 512 * 1024
# Formats lisibles avant la fin du téléchargement (MP4/M4A placent souvent l'index à la fin).
PROGRESSIVE = {"audio/mpeg", "audio/mp3", "audio/ogg", "audio/flac", "audio/x-flac",
               "audio/aac", "audio/opus"}
CURRENT_PRIORITY, AHEAD_PRIORITY = 32, 1


def cached_path(track: dict) -> str:
    """Chemin local si le fichier est présent et complet, sinon ""."""
    path = track.get("local_path") or ""
    if not path or not os.path.isfile(path):
        return ""
    size = track.get("file_size") or 0
    if size and os.path.getsize(path) != size:
        return ""
    return path


class Downloader(QObject):
    playable = Signal(int, str)        # track_id, chemin local ou URL http locale
    progress = Signal(int, int)        # track_id, pourcentage
    completed = Signal(int)            # track_id : fichier audio entièrement téléchargé
    cover_ready = Signal(int)          # track_id : pochette enregistrée
    failed = Signal(int, str)

    def __init__(self, session, db, stream_server, parent=None):
        super().__init__(parent)
        self.session = session
        self.db = db
        self.server = stream_server
        self.current = None            # téléchargement demandé par l'utilisateur
        self.ahead = None              # préchargement du morceau suivant

    # -- lecture demandée -------------------------------------------------------
    def request(self, track: dict):
        self.cancel()
        # Le morceau demandé était déjà en préchargement : on continue sans le relancer.
        if self.ahead and self.ahead["track"]["track_id"] != track["track_id"]:
            self._cancel_ahead()
        elif self.ahead:
            self.ahead = None
        path = cached_path(track)
        if path:                       # réutilisation / lecture hors connexion
            self.db.cache_put(track["telegram_file_id"], path, "complete")
            self.playable.emit(track["track_id"], path)
            return
        if not self.session.ready:
            self.failed.emit(track["track_id"],
                             "Morceau non téléchargé : connexion Telegram nécessaire.")
            return
        job = {"track": track, "file_id": None, "state": None, "started": False,
               "noted": False, "percent": -1}
        self.current = job
        # Les file_id TDLib changent d'une session à l'autre : on repart du message.
        self.session.client.send({
            "@type": "getMessage", "chat_id": track["telegram_chat_id"],
            "message_id": track["telegram_message_id"],
        }, lambda reply: self._on_message(job, reply))

    def cancel(self):
        job, self.current = self.current, None
        if job and job["state"]:
            job["state"].fail()
        if job and job["file_id"] and self.session.client:
            self.session.client.send({"@type": "cancelDownloadFile",
                                      "file_id": job["file_id"], "only_if_pending": False})

    def _on_message(self, job, reply):
        if job is not self.current:
            return
        file = None if reply.get("@type") == "error" else metadata.message_file(reply)
        if file is None:
            self._fail(job, "Publication introuvable dans le canal.")
            return
        job["file_id"] = file["id"]
        self._fetch_cover(job["track"], reply)
        self.session.client.send({
            "@type": "downloadFile", "file_id": file["id"], "priority": CURRENT_PRIORITY,
            "offset": 0, "limit": 0, "synchronous": False,
        }, lambda answer: self._on_download_reply(job, answer))

    def _on_download_reply(self, job, reply):
        if job is not self.current:
            return
        if reply.get("@type") == "error":
            self._fail(job, f"Téléchargement impossible : {reply.get('message')}")
        else:
            self._on_file(reply)

    def _fail(self, job, message):
        self.current = None
        if job["state"]:
            job["state"].fail()
        self.failed.emit(job["track"]["track_id"], message)

    # -- préchargement -------------------------------------------------------------
    def prefetch(self, track: dict):
        """Télécharge discrètement le morceau suivant (priorité basse)."""
        if not self.session.ready or not self.db.get("prefetch", True) or cached_path(track):
            return
        for job in (self.current, self.ahead):
            if job and job["track"]["track_id"] == track["track_id"]:
                return
        self._cancel_ahead()
        job = {"track": track, "file_id": None}
        self.ahead = job
        self.session.client.send({
            "@type": "getMessage", "chat_id": track["telegram_chat_id"],
            "message_id": track["telegram_message_id"],
        }, lambda reply: self._on_ahead_message(job, reply))

    def _cancel_ahead(self):
        job, self.ahead = self.ahead, None
        if job and job["file_id"] and self.session.client:
            self.session.client.send({"@type": "cancelDownloadFile",
                                      "file_id": job["file_id"], "only_if_pending": False})

    def _on_ahead_message(self, job, reply):
        if job is not self.ahead:
            return
        file = None if reply.get("@type") == "error" else metadata.message_file(reply)
        if file is None:
            self.ahead = None
            return
        job["file_id"] = file["id"]
        self.session.client.send({
            "@type": "downloadFile", "file_id": file["id"], "priority": AHEAD_PRIORITY,
            "offset": 0, "limit": 0, "synchronous": False,
        }, lambda answer: self._on_file(answer) if answer.get("@type") != "error" else None)

    # -- mises à jour TDLib --------------------------------------------------------
    def on_update(self, event: dict):
        if event.get("@type") == "updateFile":
            self._on_file(event["file"])

    def _on_file(self, file: dict):
        job = self.current
        if job and file.get("id") == job["file_id"]:
            self._on_current_file(job, file)
        elif self.ahead and file.get("id") == self.ahead["file_id"]:
            self._on_ahead_file(file)

    def _finish_file(self, track, path):
        """Fichier complet : enregistre l'emplacement, lit les tags, prévient."""
        self.db.update_track(track["track_id"], local_path=path, file_size=os.path.getsize(path))
        self.db.cache_put(track["telegram_file_id"], path, "complete")
        self._apply_tags(track["track_id"], path)

    def _on_ahead_file(self, file: dict):
        local = file.get("local", {})
        path = local.get("path", "")
        if local.get("is_downloading_completed") and path:
            track = self.ahead["track"]
            self.ahead = None
            self._finish_file(track, path)
            self.completed.emit(track["track_id"])

    def _on_current_file(self, job, file: dict):
        track = job["track"]
        local = file.get("local", {})
        size = file.get("size") or file.get("expected_size") or track["file_size"]
        path = local.get("path", "")
        if local.get("is_downloading_completed") and path:
            if job["state"]:
                job["state"].update(path, job["state"].size)
            self._finish_file(track, path)
            self.current = None
            self.progress.emit(track["track_id"], 100)
            if not job["started"]:
                self.playable.emit(track["track_id"], path)
            self.completed.emit(track["track_id"])
            return
        prefix = local.get("downloaded_prefix_size", 0) if not local.get("download_offset") else 0
        if size:
            percent = int(100 * local.get("downloaded_size", 0) / size)
            if percent != job["percent"]:
                job["percent"] = percent
                self.progress.emit(track["track_id"], percent)
        if path and not job["noted"]:        # une seule écriture, pas une par mise à jour
            job["noted"] = True
            self.db.cache_put(track["telegram_file_id"], path, "partial")
        # Le flux HTTP exige la taille exacte (file.size), pas une estimation.
        exact = file.get("size", 0)
        if not exact or not path or track["mime_type"] not in PROGRESSIVE:
            return
        if job["state"] is None:
            job["state"] = StreamState(exact, track["mime_type"])
        job["state"].update(path, prefix)
        if not job["started"] and prefix >= min(START_BYTES, exact):
            job["started"] = True
            self.playable.emit(track["track_id"], self.server.register(job["state"]))

    # -- pochettes ---------------------------------------------------------
    def _fetch_cover(self, track, message):
        thumb = metadata.thumbnail_file(message)
        if track.get("cover_path") or not thumb:
            return

        def done(reply):
            path = reply.get("local", {}).get("path", "")
            current = self.db.track(track["track_id"])
            if path and os.path.isfile(path) and current and not current["cover_path"]:
                self._save_cover(track["track_id"], Path(path).read_bytes())
                self.cover_ready.emit(track["track_id"])

        self.session.client.send({"@type": "downloadFile", "file_id": thumb["id"], "priority": 1,
                                  "offset": 0, "limit": 0, "synchronous": True}, done)

    def _save_cover(self, track_id, data: bytes):
        target = sub_dir("covers") / f"{track_id}.img"
        target.write_bytes(data)
        self.db.update_track(track_id, cover_path=str(target))

    def _apply_tags(self, track_id, path):
        tags = metadata.read_tags(path)
        if tags["album"]:
            self.db.update_track(track_id, album=tags["album"])
        if tags["cover"]:
            self._save_cover(track_id, tags["cover"])

    # -- gestion de l'espace ----------------------------------------------
    def cache_usage(self) -> int:
        return sum(os.path.getsize(e["local_path"]) for e in self.db.cache_entries()
                   if os.path.isfile(e["local_path"]))

    def remove(self, file_ids):
        """Supprime du cache les morceaux choisis."""
        for entry in self.db.cache_entries():
            if entry["file_id"] not in file_ids:
                continue
            try:
                os.remove(entry["local_path"])
            except FileNotFoundError:
                pass
            except OSError:
                continue
            self.db.cache_remove(entry["file_id"])

    def clear_cache(self, limit_bytes: int = 0, keep: str = "") -> int:
        """Supprime les fichiers les moins récemment lus jusqu'à passer sous la limite."""
        usage = self.cache_usage()
        removed = 0
        for entry in self.db.cache_entries():
            if usage <= limit_bytes:
                break
            if entry["file_id"] == keep:
                continue
            path = entry["local_path"]
            size = os.path.getsize(path) if os.path.isfile(path) else 0
            try:
                if size:
                    os.remove(path)
            except OSError:
                continue               # fichier utilisé par le lecteur
            self.db.cache_remove(entry["file_id"])
            usage -= size
            removed += 1
        return removed
