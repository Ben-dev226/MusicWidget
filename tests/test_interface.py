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


def test_library_navigation_playlists_and_play_all(qapp, data):
    app, first = make_app(data)
    app.db.upsert_tracks([extract(audio_message(i, title=f"T{i}", performer="Zoé"))
                          for i in (2, 3)])
    ids = app.db.track_ids()
    app.db.update_track(ids[0], album="Album A")
    playlist = app.db.create_playlist("Soirée")
    app.db.add_to_playlist(playlist, [ids[1], ids[0]])
    library = app.library
    library.open_tab("library")
    top = [library.tree.topLevelItem(i).text(0) for i in range(library.tree.topLevelItemCount())]
    assert top == ["Tous les titres", "Favoris", "Récemment lus", "Albums", "Artistes",
                   "Playlists"]
    assert library.model.rowCount() == 3
    playlists = library.tree.topLevelItem(5)
    assert playlists.isExpanded() and playlists.child(0).text(0) == "Soirée   (2)"
    library.tree.setCurrentItem(playlists.child(0))
    assert [t["track_id"] for t in library.model.rows] == [ids[1], ids[0]]
    library.refresh_library()                              # la sélection est conservée
    assert library.model.filters["playlist_id"] == playlist
    library.play_all(shuffle=True)
    assert app.player.queue.shuffle and app.player.track["track_id"] in (ids[0], ids[1])
    assert sorted(app.player.queue.play_order()) == sorted([ids[1], ids[0]])
    library.search.setText("zoe")
    library.refresh()
    assert library.model.rowCount() == 2
    app.shutdown()


def test_hidden_widget_does_no_position_work_and_shortcuts_exist(qapp, data):
    app, _ = make_app(data)
    glass = app.widgets["glass"]
    glass.hide()
    glass.elapsed.setText("00:00")
    glass.on_position(5000, 10000)
    assert glass.elapsed.text() == "00:00"
    glass.show()
    app.player.seek(8000)
    app.set_volume(40)
    assert glass.volume.value() == 40
    app.shutdown()
