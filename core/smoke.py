"""Autotest de l'exécutable compilé (lancé par GitHub Actions)."""
import json
import os
import struct
import tempfile
import time
import traceback
import wave


def run(log_path: str | None) -> int:
    messages = []

    def log(text):
        messages.append(text)
        if log_path:
            with open(log_path, "w", encoding="utf-8") as handle:
                handle.write("\n".join(messages) + "\n")
        elif sys.stdout:
            print(text, flush=True)

    import sys
    previous = os.environ.get("MUSICWIDGET_DATA")
    try:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            os.environ["MUSICWIDGET_DATA"] = folder
            _checks(folder, log)
        log("OK")
        return 0
    except Exception:
        log(traceback.format_exc())
        return 1
    finally:
        if previous is None:
            os.environ.pop("MUSICWIDGET_DATA", None)
        else:
            os.environ["MUSICWIDGET_DATA"] = previous


def _checks(folder, log):
    import tdjson
    from PySide6.QtCore import QUrl
    from PySide6.QtMultimedia import QMediaPlayer
    from PySide6.QtWidgets import QApplication

    version = json.loads(tdjson.td_execute(
        json.dumps({"@type": "getOption", "name": "version"}).encode()))
    log(f"TDLib {version['value']}")

    application = QApplication.instance() or QApplication([])
    application.setQuitOnLastWindowClosed(False)

    from core import secrets
    from core.app import MusicWidgetApp
    from music.stream import StreamState

    assert secrets.unprotect(secrets.protect("essai é")) == "essai é"
    log("Chiffrement des secrets")

    app = MusicWidgetApp()
    app.db.set("auto_lyrics", False)
    for widget in app.widgets.values():
        widget.show()
    application.processEvents()
    log("Interfaces")

    # Lecture via le serveur local : vérifie le moteur multimédia embarqué.
    path = os.path.join(folder, "bip.wav")
    with wave.open(path, "wb") as sound:
        sound.setnchannels(1)
        sound.setsampwidth(2)
        sound.setframerate(8000)
        sound.writeframes(struct.pack("<h", 0) * 16000)
    size = os.path.getsize(path)
    state = StreamState(size, "audio/wav")
    state.update(path, size)
    player = QMediaPlayer()
    player.setSource(QUrl(app.server.register(state)))
    deadline = time.monotonic() + 15
    while player.duration() <= 0 and time.monotonic() < deadline:
        application.processEvents()
        time.sleep(0.05)
    assert player.duration() > 0, f"multimédia : {player.errorString()}"
    log(f"Lecture HTTP locale ({player.duration()} ms)")
    player.setSource(QUrl())
    app.shutdown()
