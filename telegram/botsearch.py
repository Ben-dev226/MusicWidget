"""Recherche via un bot inline que l'utilisateur configure (par exemple son propre serveur).

Le résultat choisi est envoyé dans le canal de la bibliothèque : l'indexeur le détecte comme
n'importe quel autre message audio.
"""
from PySide6.QtCore import QObject, Signal

from telegram.session import translate_error


def describe(result: dict) -> dict | None:
    """Normalise un résultat inline en {id, title, subtitle, kind} ; None si non audio/document."""
    kind = result.get("@type")
    if kind == "inlineQueryResultAudio":
        audio = result.get("audio") or {}
        return {"id": result["id"], "kind": "audio", "title": audio.get("title") or
                audio.get("file_name") or "Sans titre", "subtitle": audio.get("performer", "")}
    if kind == "inlineQueryResultDocument":
        return {"id": result["id"], "kind": "document",
                "title": result.get("title") or (result.get("document") or {}).get("file_name", ""),
                "subtitle": result.get("description", "")}
    if kind == "inlineQueryResultArticle":
        return {"id": result["id"], "kind": "article", "title": result.get("title", ""),
                "subtitle": result.get("description", "")}
    return None


class BotSearch(QObject):
    results = Signal(list)
    error = Signal(str)
    added = Signal(str)

    def __init__(self, session, indexer, db, parent=None):
        super().__init__(parent)
        self.session, self.indexer, self.db = session, indexer, db
        self.query_id = 0
        self._bot = None            # (username, user_id)

    @property
    def username(self) -> str:
        return self.db.get("bot_username", "").strip().lstrip("@")

    def _fail(self, reply):
        self.error.emit(translate_error(reply.get("message", "")) or reply.get("message", ""))

    def _resolve(self, then):
        name = self.username
        if not name:
            self.error.emit("Aucun bot configuré (Réglages → Bot de recherche).")
            return
        if self._bot and self._bot[0] == name:
            then(self._bot[1])
            return

        def found(reply):
            chat_type = reply.get("type") or {}
            if reply.get("@type") == "error" or chat_type.get("@type") != "chatTypePrivate":
                self.error.emit(f"Bot « @{name} » introuvable.")
                return
            self._bot = (name, chat_type["user_id"])
            then(self._bot[1])
        self.session.client.send({"@type": "searchPublicChat", "username": name}, found)

    def search(self, query: str):
        query = query.strip()
        chat_id = self.indexer.chat_id
        if not self.session.ready or not self.session.client:
            self.error.emit("Telegram n'est pas connecté.")
            return
        if chat_id is None:
            self.error.emit("Choisissez d'abord un canal de bibliothèque.")
            return
        if not query:
            self.results.emit([])
            return

        def ask(bot_id):
            def done(reply):
                if reply.get("@type") == "error":
                    self._fail(reply)
                    return
                self.query_id = int(reply.get("inline_query_id", 0))
                items = [d for r in reply.get("results", []) if (d := describe(r))]
                self.results.emit(items)
            self.session.client.send({"@type": "getInlineQueryResults", "bot_user_id": bot_id,
                                      "chat_id": chat_id, "query": query, "offset": ""}, done)
        self._resolve(ask)

    def add(self, result: dict):
        chat_id = self.indexer.chat_id
        if chat_id is None or not self.query_id:
            self.error.emit("Relancez la recherche avant d'ajouter.")
            return

        def done(reply):
            if reply.get("@type") == "error":
                self._fail(reply)
            else:
                self.added.emit(result["title"])
        self.session.client.send({"@type": "sendInlineQueryResultMessage", "chat_id": chat_id,
                                  "query_id": self.query_id, "result_id": result["id"],
                                  "hide_via_bot": True}, done)
