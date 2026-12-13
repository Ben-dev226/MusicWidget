import os

from PySide6.QtCore import Qt

from core.app import MusicWidgetApp
from lyrics import lrc
from music.metadata import extract
from tests.fakes import FakeClient, audio_message


def make_app(data):
    app = MusicWidgetApp(client_factory=FakeClient)
    app.db.set("auto_lyrics", False)
    app.db.upsert_tracks([extract(audio_message(1))])
    return app, app.db.tracks()[0]["track_id"]


def test_widgets_modes_opacity_and_shutdown(qapp, data):
    app, track_id = make_app(data)
    app.start()
    glass = app.widgets["glass"]
    app.player.play_track(track_id)
    assert glass.title.toolTip() == "Titre"
    glass.set_opacity(0.05)
    assert glass.opacity == 0.2
    app.set_widget_mode("glass", "normal")
    assert not glass.windowFlags() & Qt.WindowStaysOnTopHint
    app.toggle_passthrough()
    assert glass.windowFlags() & Qt.WindowTransparentForInput
    app.toggle_passthrough()
    app.open_library()
    assert app.library.model.rowCount() == 1
    app.db.set("close_behavior", "tray")
    app.request_close(glass)
    if app.tray.isSystemTrayAvailable():
        assert not glass.isVisible()
    app.shutdown()
    app.shutdown()                                    # sans effet la seconde fois
    assert os.path.exists(data / "musicwidget.db")


def test_editor_stamps_estimates_and_saves(qapp, data):
    app, track_id = make_app(data)
    app.open_editor(track_id)
    editor = app.editor
    editor.set_lines(lrc.parse("un\ndeux\ntrois"))
    editor.auto_estimate()
    times = [line.time for line in editor.lines()]
    assert None not in times and times == sorted(times)
    editor.table.selectRow(0)
    editor.shift(1)
    assert editor.time_at(0) == times[0] + 100
    editor.move_line(1)
    assert editor.lines()[0].text == "deux"
    assert editor.save()
    lines, source = app.store.load(track_id)
    assert source == "user" and lrc.is_synced(lines)
    editor.reject()
    app.shutdown()
