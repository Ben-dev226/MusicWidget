"""Vérifie que la vraie bibliothèque TDLib accepte nos paramètres (sans compte)."""
import time

from database.db import Database
from telegram.client import TdClient
from telegram.session import TelegramSession


def test_real_tdlib_reaches_phone_step_and_closes(qapp, data):
    session = TelegramSession(TdClient, Database(data / "db.sqlite"))
    errors = []
    session.error.connect(errors.append)
    session.set_credentials(12345, "0123456789abcdef0123456789abcdef")
    deadline = time.monotonic() + 30
    while session.state != "need_phone" and time.monotonic() < deadline:
        qapp.processEvents()
        time.sleep(0.02)
    client = session.client
    assert session.state == "need_phone" and not errors
    client.close()
    assert client.closed
