import sqlite3
import time

import pytest

from core.sleep import SleepTimer
from database.db import Database
from music.metadata import extract
from music.player import Player
from music.queue import PlayQueue
from music.stream import StreamServer
from telegram.covers import CoverFetcher
from telegram.downloader import Downloader
from tests.fakes import FakeSession, audio_message


def add_tracks(db, count, **values):
    rows = []
    for number in range(1, count + 1):
        row = extract(audio_message(number, title=f"Titre {number}", performer="Artiste",
                                    size=100))
        row.update(values)
        rows.append(row)
    db.upsert_tracks(rows)
    return db.track_ids()


# -- base de données ----------------------------------------------------------------
OLD_SCHEMA = """
CREATE TABLE tracks (track_id INTEGER PRIMARY KEY AUTOINCREMENT, telegram_chat_id INTEGER NOT NULL,
 telegram_message_id INTEGER NOT NULL, telegram_file_id TEXT NOT NULL DEFAULT '',
 file_name TEXT NOT NULL DEFAULT '', title TEXT NOT NULL, artist TEXT NOT NULL DEFAULT '',
 album TEXT NOT NULL DEFAULT '', duration INTEGER NOT NULL DEFAULT 0,
 file_size INTEGER NOT NULL DEFAULT 0, mime_type TEXT NOT NULL DEFAULT '',
 local_path TEXT NOT NULL DEFAULT '', cover_path TEXT NOT NULL DEFAULT '',
 favorite INTEGER NOT NULL DEFAULT 0, UNIQUE (telegram_chat_id, telegram_message_id));
"""


def test_migration_from_1_0_keeps_data_and_enables_accent_search(data):
    path = data / "old.db"
    old = sqlite3.connect(path)
    old.executescript(OLD_SCHEMA)
    old.execute("INSERT INTO tracks (telegram_chat_id, telegram_message_id, title, artist, "
                "favorite) VALUES (1, 1, 'Dans la nuit', 'L''Impératrice', 1)")
    old.commit()
    old.close()
    db = Database(path)
    db.close()
    db = Database(path)                       # une seconde ouverture ne casse rien
    [track] = db.tracks(search="imperatrice nuit")
    assert track["favorite"] == 1 and track["play_count"] == 0
    assert db.tracks(search="IMPÉRATRICE")


def test_search_filters_recent_and_groups(data):
    db = Database(data / "db.sqlite")
    ids = add_tracks(db, 4)
    db.update_track(ids[0], album="Album A", artist="Zoé")
    db.update_track(ids[1], album="Album A")
    assert [t["track_id"] for t in db.tracks(album="Album A")] == [ids[0], ids[1]]
    assert len(db.tracks(album="")) == 2 and db.tracks(artist="Zoé")[0]["track_id"] == ids[0]
    assert db.tracks(search="zoe") and db.tracks(search="zoé titre 4") and not db.tracks(search="zoe titre 9")
    assert {a["album"]: a["n"] for a in db.albums()} == {"Album A": 2, "": 2}
    assert db.albums()[-1]["album"] == ""     # « sans album » en dernier
    assert db.count_tracks(search="titre") == 4
    db.mark_played(ids[2])
    time.sleep(0.01)
    db.mark_played(ids[3])
    assert [t["track_id"] for t in db.tracks(recent=True)] == [ids[3], ids[2]]
    assert db.track_ids(limit=2) == db.track_ids()[:2]
    assert db.existing_ids(ids + [9999]) == set(ids)


def test_reindexing_does_not_erase_album_found_later(data):
    db = Database(data / "db.sqlite")
    [first, *_] = add_tracks(db, 1)
    db.update_track(first, album="Trouvé")
    add_tracks(db, 1, title="Nouveau titre")
    saved = db.track(first)
    assert saved["album"] == "Trouvé" and saved["title"] == "Nouveau titre"
    assert db.tracks(search="trouve") and db.tracks(search="nouveau")


def test_playlists_order_duplicates_and_cascade(data):
    db = Database(data / "db.sqlite")
    ids = add_tracks(db, 3)
    playlist = db.create_playlist(" Soirée ")
    assert db.create_playlist("soirée") is None and db.create_playlist("  ") is None
    assert db.add_to_playlist(playlist, [ids[2], ids[0], ids[2]]) == 2
    assert [t["track_id"] for t in db.tracks(playlist_id=playlist)] == [ids[2], ids[0]]
    db.move_in_playlist(playlist, ids[0], -1)
    db.move_in_playlist(playlist, ids[0], -1)             # déjà en tête : sans effet
    assert db.track_ids(playlist_id=playlist) == [ids[0], ids[2]]
    assert db.playlists() == [{"playlist_id": playlist, "name": "Soirée", "n": 2}]
    db.remove_from_playlist(playlist, [ids[0]])
    db.delete_messages(-100, [1])                          # le message disparaît du canal
    assert db.track_ids(playlist_id=playlist) == []
    assert db.rename_playlist(playlist, "Autre") and not db.rename_playlist(playlist, " ")
    db.delete_playlist(playlist)
    assert db.playlists() == []


# -- file d'attente -------------------------------------------------------------------
def test_queue_peek_reorder_jump_restore():
    queue = PlayQueue()
    queue.set([1, 2, 3, 4], 1)
    assert queue.peek_next() == 2
    queue.reorder_upcoming([2, 0, 1])
    assert queue.upcoming() == [4, 2, 3]
    queue.reorder_upcoming([0, 0, 1])                      # invalide : ignoré
    assert queue.upcoming() == [4, 2, 3]
    assert queue.jump(1) == 2 and queue.upcoming() == [3] and queue.peek_next() == 3
    queue.repeat = "one"
    assert queue.peek_next() is None
    queue.repeat = "all"
    queue.jump(0)
    assert queue.peek_next() == 1
    other = PlayQueue()
    other.restore(queue.play_order(), 3)
    assert other.current == 3 and other.play_order() == [1, 4, 2, 3]


# -- préchargement ----------------------------------------------------------------------
def make_downloader(data):
    db = Database(data / "db.sqlite")
    ids = add_tracks(db, 3)
    session, server = FakeSession(), StreamServer()
    return db, ids, session, server, Downloader(session, db, server)


def file_update(file_id, path, done):
    return {"id": file_id, "size": 100, "local": {"path": str(path), "is_downloading_completed": done,
            "downloaded_size": 100 if done else 10, "downloaded_prefix_size": 0 if not done else 100}}


def test_prefetch_downloads_next_track_quietly_then_plays_instantly(qapp, data):
    db, ids, session, server, downloader = make_downloader(data)
    track = db.track(ids[0])
    done = []
    downloader.completed.connect(done.append)
    played = []
    downloader.playable.connect(lambda _, source: played.append(source))

    downloader.prefetch(track)
    request = session.client.reply(audio_message(track["telegram_message_id"]))
    assert request["@type"] == "getMessage"
    file_id = track["telegram_message_id"]               # fake : id fichier = id message
    request, _ = session.client.requests[0]
    assert request["@type"] == "downloadFile" and request["priority"] == 1
    session.client.requests.clear()
    audio = data / "next.mp3"
    audio.write_bytes(b"x" * 100)
    downloader.on_update({"@type": "updateFile", "file": file_update(file_id, audio, False)})
    assert not done
    downloader.on_update({"@type": "updateFile", "file": file_update(file_id, audio, True)})
    assert done == [ids[0]] and db.track(ids[0])["local_path"] == str(audio) and not played
    downloader.request(db.track(ids[0]))                  # lecture : fichier local, zéro requête
    assert played == [str(audio)] and not session.client.requests
    server.close()


def test_prefetch_is_cancelled_for_other_track_and_can_be_disabled(qapp, data):
    db, ids, session, server, downloader = make_downloader(data)
    first, second = db.track(ids[0]), db.track(ids[1])
    downloader.prefetch(first)
    session.client.reply(audio_message(first["telegram_message_id"]))
    session.client.requests.clear()
    downloader.request(second)                             # l'utilisateur change de morceau
    kinds = [r[0]["@type"] for r in session.client.requests]
    assert "cancelDownloadFile" in kinds and downloader.ahead is None
    session.client.requests.clear()
    db.set("prefetch", False)
    downloader.prefetch(db.track(ids[2]))
    assert not session.client.requests
    server.close()


def test_cache_progress_written_once_per_download(qapp, data):
    db, ids, session, server, downloader = make_downloader(data)
    track = db.track(ids[0])
    downloader.request(track)
    session.client.reply(audio_message(track["telegram_message_id"]))
    audio = data / "a.mp3"
    audio.write_bytes(b"x" * 100)
    calls = []
    original = db.cache_put
    db.cache_put = lambda *a: (calls.append(a[2]), original(*a))
    for _ in range(5):
        downloader.on_update({"@type": "updateFile",
                              "file": file_update(track["telegram_message_id"], audio, False)})
    assert calls == ["partial"]
    server.close()


def test_player_prefetches_next_when_current_is_cached(qapp, data):
    db, ids, session, server, downloader = make_downloader(data)
    audio = data / "cur.mp3"
    audio.write_bytes(b"x" * 100)
    db.update_track(ids[0], local_path=str(audio))
    player = Player(db, downloader)
    player.play_track(ids[0], ids)
    request, _ = session.client.requests[0]
    assert request["@type"] == "getMessage" and request["message_id"] == 2
    player.stop()
    server.close()


def test_queue_and_position_survive_restart(qapp, data):
    db, ids, session, server, downloader = make_downloader(data)
    player = Player(db, downloader)
    player.play_track(ids[2], ids)
    player.queue.add(ids[0], next_up=True)
    player.queue_changed.emit()
    player._seek_to = 42000
    player.save_state()
    player.stop()
    db.delete_messages(-100, [3])                          # un morceau a disparu entre-temps
    again = Player(db, downloader)
    again.restore()
    assert again.track["track_id"] == ids[2] and again.position == 42000
    assert again.queue.play_order() == [i for i in player.queue.play_order() if i != ids[0]]
    assert not session.client.requests or session.client.requests[-1][0]["@type"] != "downloadFile"
    server.close()


# -- pochettes ---------------------------------------------------------------------------
def test_cover_fetcher_downloads_visible_rows_once(qapp, data):
    db = Database(data / "db.sqlite")
    [track_id] = add_tracks(db, 1, cover_remote_id="AAAA-remote")
    session = FakeSession()
    fetcher = CoverFetcher(session, db)
    arrived = []
    fetcher.fetched.connect(arrived.append)
    track = db.track(track_id)
    fetcher.want(track)
    fetcher.want(track)                                    # déjà demandé : ignoré
    assert len(session.client.requests) == 1
    request = session.client.reply({"@type": "file", "id": 7})
    assert request["@type"] == "getRemoteFile"
    assert request["file_type"] == {"@type": "fileTypeThumbnail"}
    image = data / "thumb.jpg"
    image.write_bytes(b"jpegdata")
    request = session.client.reply({"@type": "file", "id": 7, "local": {"path": str(image)}})
    assert request["@type"] == "downloadFile" and request["synchronous"] is True
    assert arrived == [track_id] and db.track(track_id)["cover_path"].endswith(".img")
    fetcher.want(db.track(track_id))                       # a une pochette : rien à faire
    assert not session.client.requests


def test_cover_fetcher_survives_errors(qapp, data):
    db = Database(data / "db.sqlite")
    ids = add_tracks(db, 3, cover_remote_id="x")
    session = FakeSession()
    fetcher = CoverFetcher(session, db)
    for track_id in ids:
        fetcher.want(db.track(track_id))
    assert fetcher.running == 3
    for _ in range(3):
        session.client.reply({"@type": "error", "code": 400, "message": "nope"})
    assert fetcher.running == 0 and not fetcher.pending


# -- minuteur --------------------------------------------------------------------------
def test_sleep_timer_modes(qapp, data):
    db, ids, session, server, downloader = make_downloader(data)
    player = Player(db, downloader)
    sleep = SleepTimer(player)
    sleep.at_end_of_track()
    assert player.stop_after_track and sleep.text() == "Arrêt à la fin du morceau"
    player.stopped_after_track.emit()
    assert not sleep.active and not player.stop_after_track
    sleep.start(30)
    assert sleep.active and sleep.text() == "Arrêt dans 30 min"
    sleep._fire()
    assert not sleep.active and sleep.text() == ""
    server.close()


def test_playback_rate_is_clamped_and_saved(qapp, data):
    db, ids, session, server, downloader = make_downloader(data)
    player = Player(db, downloader)
    player.set_rate(5)
    assert player.rate == 2.0
    assert Player(db, downloader).media.playbackRate() == 2.0
    server.close()


@pytest.mark.parametrize("count", [30000])
def test_large_library_stays_fast(data, count):
    db = Database(data / "db.sqlite")
    rows = [extract(audio_message(n, title=f"Chanson numéro {n}", performer=f"Artiste {n % 500}"))
            for n in range(1, count + 1)]
    db.upsert_tracks(rows)
    start = time.perf_counter()
    assert db.tracks(search="numero 2999", limit=500)
    assert len(db.track_ids()) == count
    assert len(db.artists()) == 500
    assert time.perf_counter() - start < 1.0
