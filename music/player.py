"""Moteur de lecture Qt Multimedia relié au téléchargeur."""
from PySide6.QtCore import QObject, QTimer, QUrl, Signal
from PySide6.QtMultimedia import QAudioOutput, QMediaDevices, QMediaPlayer

from music import output
from music.queue import PlayQueue


class Player(QObject):
    track_changed = Signal(object)        # dict ou None
    playing_changed = Signal(bool)
    position_changed = Signal(int, int)   # position, durée (ms)
    queue_changed = Signal()
    status = Signal(str)
    stopped_after_track = Signal()        # minuteur « fin du morceau »
    rate_changed = Signal(float)

    def __init__(self, db, downloader, parent=None):
        super().__init__(parent)
        self.db = db
        self.downloader = downloader
        self.queue = PlayQueue()
        self.track = None
        self.loaded = False
        self._want_play = False
        self._seek_to = 0
        self._errors = 0
        self.stop_after_track = False
        self._queue_dirty = False
        self._saved = None

        self.media = QMediaPlayer(self)
        self.audio = QAudioOutput(self)
        self.media.setAudioOutput(self.audio)
        self.devices = QMediaDevices(self)
        self.devices.audioOutputsChanged.connect(self.sync_output)
        # Un simple changement de sortie par défaut n'est pas toujours signalé.
        self._output_timer = QTimer(self, interval=2000)
        self._output_timer.timeout.connect(self.sync_output)
        self._output_timer.start()
        self.sync_output()
        self.set_volume(db.get("volume", 80))
        self.queue.shuffle = db.get("shuffle", False)
        self.queue.repeat = db.get("repeat", "off")
        self.media.setPlaybackRate(db.get("rate", 1.0))
        self.queue_changed.connect(self._mark_queue_dirty)

        self.media.positionChanged.connect(self._on_position)
        self.media.durationChanged.connect(lambda _: self._on_position(self.media.position()))
        self.media.playbackStateChanged.connect(
            lambda s: self.playing_changed.emit(s == QMediaPlayer.PlayingState))
        self.media.mediaStatusChanged.connect(self._on_media_status)
        self.media.errorOccurred.connect(self._on_error)
        downloader.playable.connect(self._on_playable)
        downloader.completed.connect(self._on_completed)
        downloader.failed.connect(self._on_download_failed)

    # -- état ---------------------------------------------------------------
    @property
    def playing(self) -> bool:
        return self.media.playbackState() == QMediaPlayer.PlayingState

    @property
    def position(self) -> int:
        return self.media.position() if self.loaded else self._seek_to

    @property
    def duration(self) -> int:
        if self.loaded and self.media.duration() > 0:
            return self.media.duration()
        return (self.track or {}).get("duration", 0) * 1000

    # -- sortie audio ---------------------------------------------------------
    def sync_output(self):
        device = output.choose(QMediaDevices.audioOutputs(), QMediaDevices.defaultAudioOutput(),
                               self.db.get("audio_device", ""))
        if not device.isNull() and device.id() != self.audio.device().id():
            self.audio.setDevice(device)

    def set_output(self, wanted: str):
        """wanted="" : suivre la sortie par défaut de Windows."""
        self.db.set("audio_device", wanted)
        self.sync_output()

    # -- commandes ------------------------------------------------------------
    def play_track(self, track_id: int, context: list[int] | None = None):
        self.queue.set(context or [track_id], track_id)
        self._load(track_id)

    def _load(self, track_id, autoplay=True, position=0):
        track = self.db.track(track_id) if track_id is not None else None
        self.media.stop()
        self.media.setSource(QUrl())
        self.loaded = False
        self.track = track
        self._want_play = autoplay
        self._seek_to = position
        self.track_changed.emit(track)
        self.queue_changed.emit()
        self.position_changed.emit(position, self.duration)
        if track and autoplay:
            self.db.mark_played(track_id)
            self.status.emit("Chargement…")
            self.downloader.request(track)

    def restore(self):
        """Reprend le dernier morceau et la file, en pause, sans rien télécharger."""
        saved = self.db.last_playback()
        if not saved or not self.db.track(saved["track_id"]):
            return
        data = self.db.get("queue") or {}
        ids = [i for i in data.get("ids", []) if isinstance(i, int)]
        alive = self.db.existing_ids(ids)
        ids = [i for i in ids if i in alive]
        if saved["track_id"] in ids:
            self.queue.restore(ids, ids.index(saved["track_id"]))
        else:
            self.queue.set(self.db.track_ids(limit=2000), saved["track_id"])
        self._load(saved["track_id"], autoplay=False, position=saved["position"])
        self._queue_dirty = False

    def toggle(self):
        if self.playing:
            self.pause()
        else:
            self.play()

    def play(self):
        self.sync_output()
        if self.loaded:
            self.media.play()
        elif self.track:
            self._want_play = True
            self.status.emit("Chargement…")
            self.downloader.request(self.track)
        else:
            ids = self.db.track_ids(limit=2000)
            if ids:
                self.play_track(ids[0], ids)

    def pause(self):
        self._want_play = False
        self.media.pause()
        self.save_state()

    def stop(self):
        self.save_state()
        self._want_play = False
        self.downloader.cancel()
        self._seek_to = self.position
        self.media.stop()
        self.media.setSource(QUrl())
        self.loaded = False

    def next(self, automatic=False):
        track_id = self.queue.next(automatic)
        if track_id is not None:
            self._load(track_id)

    def previous(self):
        if self.position > 3000:
            self.seek(0)
            return
        track_id = self.queue.previous()
        if track_id is not None:
            self._load(track_id)

    def seek(self, position_ms: int):
        position_ms = max(0, min(position_ms, self.duration or position_ms))
        if self.loaded:
            self.media.setPosition(position_ms)
        else:
            self._seek_to = position_ms
            self.position_changed.emit(position_ms, self.duration)

    def set_volume(self, percent: int):
        percent = max(0, min(100, int(percent)))
        self.audio.setVolume(percent / 100)
        self.db.set("volume", percent)

    def toggle_shuffle(self) -> bool:
        self.queue.set_shuffle(not self.queue.shuffle)
        self.db.set("shuffle", self.queue.shuffle)
        self.queue_changed.emit()
        return self.queue.shuffle

    def cycle_repeat(self) -> str:
        mode = self.queue.cycle_repeat()
        self.db.set("repeat", mode)
        return mode

    def _mark_queue_dirty(self):
        self._queue_dirty = True

    def save_state(self):
        """Écrit la position et la file seulement si elles ont changé."""
        if not self.track or not self.db.track(self.track["track_id"]):
            return
        state = (self.track["track_id"], self.position // 1000,
                 "playing" if self.playing else "paused")
        if state != self._saved:
            self._saved = state
            self.db.save_playback(self.track["track_id"], self.position, state[2])
        if self._queue_dirty:
            self._queue_dirty = False
            self.db.set("queue", {"ids": self.queue.play_order()[:5000]})

    # -- file d'attente -------------------------------------------------------
    def play_queue_item(self, offset: int):
        track_id = self.queue.jump(offset)
        if track_id is not None:
            self._load(track_id)

    def reorder_upcoming(self, new_offsets: list[int]):
        self.queue.reorder_upcoming(new_offsets)
        self.queue_changed.emit()

    # -- vitesse ----------------------------------------------------------------
    def set_rate(self, rate: float):
        rate = max(0.5, min(2.0, float(rate)))
        self.media.setPlaybackRate(rate)
        self.db.set("rate", rate)
        self.rate_changed.emit(rate)

    @property
    def rate(self) -> float:
        return self.db.get("rate", 1.0)

    # -- préchargement ------------------------------------------------------------
    def _prefetch_next(self):
        next_id = self.queue.peek_next()
        if next_id is None or next_id == (self.track or {}).get("track_id"):
            return
        track = self.db.track(next_id)
        if track:
            self.downloader.prefetch(track)

    def _on_completed(self, track_id):
        # Le morceau en cours est entièrement reçu : la bande passante est libre.
        if self.track and self.track["track_id"] == track_id:
            self._prefetch_next()

    def refresh_track(self):
        """Relit le morceau courant (album, pochette, favori mis à jour)."""
        if self.track:
            updated = self.db.track(self.track["track_id"])
            if updated and updated != self.track:
                self.track = updated
                self.track_changed.emit(updated)

    # -- événements ------------------------------------------------------------
    def _on_playable(self, track_id, source):
        if not self.track or self.track["track_id"] != track_id:
            return
        url = QUrl(source) if source.startswith("http://") else QUrl.fromLocalFile(source)
        self.loaded = True
        self.media.setSource(url)
        if self._want_play:
            self.sync_output()
            self.media.play()
        self.status.emit("")
        if not source.startswith("http://"):       # déjà complet : on prépare le suivant
            self._prefetch_next()

    def _on_download_failed(self, track_id, message):
        if self.track and self.track["track_id"] == track_id:
            self._want_play = False
            self.status.emit(message)

    def _on_position(self, position):
        if self.loaded:
            self.position_changed.emit(position, self.duration)

    def _on_media_status(self, status):
        ready = (QMediaPlayer.LoadedMedia, QMediaPlayer.BufferedMedia)
        if status in ready and self._seek_to and self.loaded:
            position, self._seek_to = self._seek_to, 0      # reprise à la position sauvegardée
            self.media.setPosition(position)
        if status == QMediaPlayer.EndOfMedia:
            self._errors = 0
            if self.stop_after_track:                 # minuteur : on s'arrête ici
                self.stop_after_track = False
                self.stopped_after_track.emit()
                return
            # Différé : on ne change pas de source depuis le signal du lecteur.
            QTimer.singleShot(0, lambda: self.next(automatic=True))
        elif status == QMediaPlayer.BufferedMedia:
            self._errors = 0

    def _on_error(self, error, message):
        if error == QMediaPlayer.NoError:
            return
        self.loaded = False
        self.status.emit(f"Lecture impossible : {message}")
        self._errors += 1
        if self._errors < 3:          # évite de parcourir toute la file en boucle
            QTimer.singleShot(0, self.next)
