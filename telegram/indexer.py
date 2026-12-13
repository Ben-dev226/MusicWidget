"""Indexation initiale, incrémentale et temps réel (§3.3, §3.4).

Le curseur est enregistré après chaque lot : une coupure ne fait rien recommencer.
"""
from PySide6.QtCore import QObject, QTimer, Signal

from music.metadata import extract

FILTERS = ("searchMessagesFilterAudio", "searchMessagesFilterDocument")
BATCH = 100
RETRY_MS = 15000


class Indexer(QObject):
    progress = Signal(str)
    library_changed = Signal()
    finished = Signal()

    def __init__(self, session, db, parent=None):
        super().__init__(parent)
        self.session = session
        self.db = db
        self.running = False
        self._jobs = []
        self._chat_id = None
        self._retry = QTimer(self, singleShot=True, interval=RETRY_MS)
        self._retry.timeout.connect(self._next_page)

    @property
    def chat_id(self):
        return self.db.get("channel_id")

    def _key(self, name, filter_name):
        return f"{name}:{self._chat_id}:{filter_name}"

    def sync(self):
        if self.running or not self.session.ready or self.chat_id is None:
            return
        self.running = True
        self._chat_id = self.chat_id
        self._jobs = []
        for filter_name in FILTERS:
            newest = self.db.get(self._key("newest", filter_name), 0)
            done = self.db.get(self._key("done", filter_name), False)
            if newest or done:   # nouveautés depuis la dernière fois
                self._jobs.append({"mode": "new", "filter": filter_name, "from": 0,
                                   "stop": newest, "top": 0})
            if not done:         # historique, repris au curseur enregistré
                cursor = self.db.get(self._key("cursor", filter_name), 0)
                self._jobs.append({"mode": "history", "filter": filter_name, "from": cursor,
                                   "stop": 0, "top": 0})
        # La discussion doit être connue de TDLib avant toute recherche.
        self.session.client.send({"@type": "getChat", "chat_id": self._chat_id},
                                 self._on_chat)

    def _on_chat(self, reply):
        if reply.get("@type") != "error":
            self._next_page()
            return
        self.session.load_channels(lambda _: self.session.client and self.session.client.send(
            {"@type": "getChat", "chat_id": self._chat_id}, self._on_chat_loaded))

    def _on_chat_loaded(self, reply):
        if reply.get("@type") == "error":
            self.running = False
            self.progress.emit("Canal inaccessible avec ce compte.")
        else:
            self._next_page()

    def stop(self):
        self.running = False
        self._jobs = []
        self._retry.stop()

    def _next_page(self):
        if not self.running:
            return
        if not self._jobs or not self.session.client:
            self.running = False
            total = self.db.count_tracks(self._chat_id)
            self.progress.emit(f"Bibliothèque à jour : {total} morceaux")
            self.finished.emit()
            return
        job = self._jobs[0]
        self.session.client.send({
            "@type": "searchChatMessages", "chat_id": self._chat_id, "query": "",
            "from_message_id": job["from"], "offset": 0, "limit": BATCH,
            "filter": {"@type": job["filter"]},
        }, lambda reply, job=job: self._on_page(job, reply))

    def _on_page(self, job, reply):
        if not self.running or not self._jobs or self._jobs[0] is not job:
            return
        if reply.get("@type") == "error":
            self.progress.emit(f"Synchronisation en pause ({reply.get('message')}), "
                               "nouvel essai dans 15 s")
            self._retry.start()
            return
        messages = reply.get("messages", [])
        tracks = [t for t in map(extract, filter(None, messages)) if t]
        added = self.db.upsert_tracks(tracks) if tracks else 0
        if messages and not job["top"]:
            job["top"] = messages[0]["id"]

        next_from = reply.get("next_from_message_id", 0)
        reached_known = job["mode"] == "new" and any(m["id"] <= job["stop"] for m in messages if m)
        newest_key = self._key("newest", job["filter"])
        if job["mode"] == "history":
            # Le premier lot donne le repère des futures synchronisations.
            if job["from"] == 0 and job["top"]:
                self.db.set(newest_key, job["top"])
            self.db.set(self._key("cursor", job["filter"]), next_from)

        if not next_from or reached_known:
            if job["mode"] == "history":
                self.db.set(self._key("done", job["filter"]), True)
            elif job["top"]:
                # Repère mis à jour seulement quand la passe est complète.
                self.db.set(newest_key, max(job["top"], job["stop"]))
            self._jobs.pop(0)
        else:
            job["from"] = next_from

        if added:
            self.library_changed.emit()
        self.progress.emit(f"Indexation… {self.db.count_tracks(self._chat_id)} morceaux")
        QTimer.singleShot(150, self._next_page)

    def on_update(self, event: dict):
        kind = event.get("@type")
        chat_id = self.chat_id
        if chat_id is None:
            return
        if kind == "updateNewMessage" and event["message"].get("chat_id") == chat_id:
            self._store(event["message"])
        elif kind == "updateMessageSendSucceeded" and event["message"].get("chat_id") == chat_id:
            self.db.delete_messages(chat_id, [event["old_message_id"]])
            self._store(event["message"])
        elif kind == "updateMessageContent" and event.get("chat_id") == chat_id:
            self._store({"chat_id": chat_id, "id": event["message_id"],
                         "content": event["new_content"]})
        elif (kind == "updateDeleteMessages" and event.get("chat_id") == chat_id
              and event.get("is_permanent") and not event.get("from_cache")):
            self.db.delete_messages(chat_id, event["message_ids"])
            self.library_changed.emit()

    def _store(self, message):
        # Les messages encore en cours d'envoi ont un identifiant provisoire.
        if message.get("sending_state"):
            return
        track = extract(message)
        if track:
            self.db.upsert_tracks([track])
            self.library_changed.emit()
