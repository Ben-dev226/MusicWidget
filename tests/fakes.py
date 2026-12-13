"""Faux client TDLib : enregistre les requêtes et les valide contre le schéma officiel."""
from pathlib import Path

from PySide6.QtCore import QObject, Signal

SCHEMA = {}
for line in (Path(__file__).parent / "td_schema.tl").read_text(encoding="utf-8").splitlines():
    if line and not line.startswith("//"):
        name, *fields = line.rstrip(";").split(" = ")[0].split()
        SCHEMA[name] = [f.split(":")[0] for f in fields]


def validate(value):
    if isinstance(value, dict):
        kind = value.get("@type")
        assert kind in SCHEMA, f"requête TDLib inconnue : {kind}"
        unknown = set(value) - set(SCHEMA[kind]) - {"@type", "@extra"}
        assert not unknown, f"{kind} : champs inconnus {unknown}"
        for child in value.values():
            validate(child)
    elif isinstance(value, list):
        for child in value:
            validate(child)


class FakeClient(QObject):
    update = Signal(dict)

    def __init__(self):
        super().__init__()
        self.requests = []
        self.closed = False

    def start(self):
        pass

    def send(self, request, callback=None):
        validate(request)
        self.requests.append((request, callback))

    def reply(self, payload):
        """Répond à la plus ancienne requête en attente."""
        request, callback = self.requests.pop(0)
        if callback:
            callback(payload)
        return request

    def close(self):
        self.closed = True


class FakeSession:
    def __init__(self):
        self.client = FakeClient()
        self.ready = True

    def load_channels(self, done):
        done({})


def audio_message(message_id, chat_id=-100, title="Titre", performer="Artiste",
                  file_name="a.mp3", size=1000, mime="audio/mpeg", unique=None):
    return {"@type": "message", "id": message_id, "chat_id": chat_id, "content": {
        "@type": "messageAudio", "audio": {
            "duration": 200, "title": title, "performer": performer, "file_name": file_name,
            "mime_type": mime,
            "audio": {"id": message_id, "size": size, "remote": {
                "unique_id": unique or f"u{message_id}"}, "local": {}}}}}
