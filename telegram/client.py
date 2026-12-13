"""Client TDLib : requêtes JSON asynchrones avec réponses sur le thread Qt."""
import itertools
import json
import threading

import tdjson
from PySide6.QtCore import QObject, Qt, Signal


class TdClient(QObject):
    update = Signal(dict)
    _incoming = Signal(dict)

    def __init__(self, parent=None):
        super().__init__(parent)
        tdjson.td_execute(json.dumps(
            {"@type": "setLogVerbosityLevel", "new_verbosity_level": 1}).encode())
        self.client_id = tdjson.td_create_client_id()
        self._callbacks = {}
        self._counter = itertools.count(1)
        self._running = False
        self._thread = None
        self.closed = False
        self._incoming.connect(self._dispatch, Qt.QueuedConnection)

    def start(self):
        self._running = True
        self._thread = threading.Thread(target=self._receive_loop, name="tdlib", daemon=True)
        self._thread.start()
        # TDLib ne démarre qu'après la première requête.
        self.send({"@type": "getOption", "name": "version"})

    def send(self, request: dict, callback=None):
        """callback(réponse) ; une erreur a réponse["@type"] == "error"."""
        request = dict(request)
        if callback is not None:
            extra = next(self._counter)
            request["@extra"] = extra
            self._callbacks[extra] = callback
        tdjson.td_send(self.client_id, json.dumps(request).encode())

    def _receive_loop(self):
        while self._running:
            raw = tdjson.td_receive(0.5)
            if not raw:
                continue
            event = json.loads(raw)
            if event.get("@client_id") != self.client_id:
                continue
            self._incoming.emit(event)
            if (event.get("@type") == "updateAuthorizationState"
                    and event["authorization_state"]["@type"] == "authorizationStateClosed"):
                break

    def _dispatch(self, event: dict):
        extra = event.get("@extra")
        if extra is not None:
            callback = self._callbacks.pop(extra, None)
            if callback:
                callback(event)
            return
        if (event.get("@type") == "updateAuthorizationState"
                and event["authorization_state"]["@type"] == "authorizationStateClosed"):
            self.closed = True
        self.update.emit(event)

    def close(self, timeout_ms=5000):
        """Ferme proprement TDLib (cahier §8.1) en attendant authorizationStateClosed."""
        if not self._running:
            return
        self.send({"@type": "close"})
        if self._thread:
            self._thread.join(timeout_ms / 1000)
        self._running = False
        self.closed = True
