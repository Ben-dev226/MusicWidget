import urllib.error
import urllib.request

import pytest

from database.db import Database
from music.metadata import extract
from music.stream import StreamServer, StreamState, parse_range
from telegram.downloader import Downloader
from telegram.indexer import Indexer
from telegram.session import TelegramSession
from tests.fakes import FakeClient, FakeSession, audio_message


def page(ids, next_from):
    return {"@type": "foundChatMessages", "next_from_message_id": next_from,
            "messages": [audio_message(i) for i in ids]}


def make_indexer(data):
    db = Database(data / "db.sqlite")
    db.set("channel_id", -100)
    session = FakeSession()
    return db, session, Indexer(session, db)


def answer_search(indexer, session, payload):
    request = session.client.reply(payload)
    indexer._next_page()          # sans attendre la temporisation
    return request


def test_indexing_resumes_from_saved_cursor(qapp, data):
    db, session, indexer = make_indexer(data)
    indexer.sync()
    session.client.reply({"@type": "chat"})
    session.client.reply(page([30, 20], next_from=20))
    indexer.stop()                                    # coupure

    indexer = Indexer(session, db)
    session.client.requests.clear()
    indexer.sync()
    session.client.reply({"@type": "chat"})
    newer = answer_search(indexer, session, page([40, 30], next_from=30))
    assert newer["from_message_id"] == 0              # nouveautés d'abord
    older = answer_search(indexer, session, page([10], next_from=0))
    assert older["from_message_id"] == 20             # puis reprise de l'historique
    assert db.count_tracks() == 4
    assert db.get("done:-100:searchMessagesFilterAudio") is True
    assert db.get("newest:-100:searchMessagesFilterAudio") == 40


def test_empty_filter_is_checked_again_later(qapp, data):
    db, session, indexer = make_indexer(data)
    indexer.sync()
    session.client.reply({"@type": "chat"})
    answer_search(indexer, session, page([], 0))
    answer_search(indexer, session, page([], 0))
    assert not indexer.running
    session.client.requests.clear()
    indexer.sync()
    session.client.reply({"@type": "chat"})
    assert session.client.requests[0][0]["@type"] == "searchChatMessages"


def test_live_updates_add_and_delete(qapp, data):
    db, _, indexer = make_indexer(data)
    indexer.on_update({"@type": "updateNewMessage", "message": audio_message(7)})
    indexer.on_update({"@type": "updateNewMessage", "message": audio_message(8, chat_id=5)})
    assert db.count_tracks() == 1
    indexer.on_update({"@type": "updateDeleteMessages", "chat_id": -100, "message_ids": [7],
                       "is_permanent": False, "from_cache": True})
    assert db.count_tracks() == 1                     # simple éviction du cache TDLib
    indexer.on_update({"@type": "updateDeleteMessages", "chat_id": -100, "message_ids": [7],
                       "is_permanent": True, "from_cache": False})
    assert db.count_tracks() == 0


def test_login_requests_match_tdlib_schema(qapp, data):
    db = Database(data / "db.sqlite")
    session = TelegramSession(FakeClient, db)
    session.set_credentials(12345, "0" * 32)
    client = session.client
    for state in ("WaitTdlibParameters", "WaitPhoneNumber", "WaitCode", "WaitPassword", "Ready"):
        client.update.emit({"@type": "updateAuthorizationState",
                            "authorization_state": {"@type": "authorizationState" + state}})
    session.submit_phone("+33600000000")
    session.submit_code("12345")
    session.submit_password("x")
    session.log_out()
    assert session.ready and client.requests[0][0]["api_id"] == 12345
    assert db.get("api_hash") != "0" * 32
    session.load_channels(lambda channels: None)


def test_hybrid_download_streams_then_caches(qapp, data):
    db = Database(data / "db.sqlite")
    size = 1_000_000
    message = audio_message(1, size=size)
    db.upsert_tracks([extract(message)])
    track = db.tracks()[0]
    session, server = FakeSession(), StreamServer()
    downloader = Downloader(session, db, server)
    sources = []
    downloader.playable.connect(lambda _, source: sources.append(source))
    partial = data / "partial.bin"
    content = bytes(range(256)) * 3907
    partial.write_bytes(content[:600_000])

    downloader.request(track)
    session.client.reply(message)                                   # getMessage

    def file(prefix, done):
        return {"id": 1, "size": size, "local": {
            "path": str(partial), "downloaded_prefix_size": prefix, "downloaded_size": prefix,
            "download_offset": 0, "is_downloading_completed": done}}

    downloader.on_update({"@type": "updateFile", "file": file(100_000, False)})
    assert not sources
    downloader.on_update({"@type": "updateFile", "file": file(600_000, False)})
    assert sources[0].startswith("http://127.0.0.1:")
    request = urllib.request.Request(sources[0], headers={"Range": "bytes=10-99"})
    with urllib.request.urlopen(request, timeout=5) as response:
        assert response.status == 206 and response.read() == content[10:100]

    partial.write_bytes(content[:size])
    downloader.on_update({"@type": "updateFile", "file": file(size, True)})
    with urllib.request.urlopen(sources[0], timeout=5) as response:
        assert response.read() == content[:size]
    saved = db.track(track["track_id"])
    assert saved["local_path"] == str(partial)
    assert db.cache_entries()[0]["download_status"] == "complete"

    # Lecture suivante : aucune requête Telegram, même hors connexion.
    session.ready = False
    session.client.requests.clear()
    downloader.request(saved)
    assert sources[-1] == str(partial) and not session.client.requests
    assert downloader.clear_cache(0) == 1 and not partial.exists()
    assert db.track(track["track_id"])["local_path"] == ""
    server.close()


def test_stream_rejects_unknown_token_and_bad_range(data):
    server = StreamServer()
    url = server.register(StreamState(100, "audio/mpeg"))
    with pytest.raises(urllib.error.HTTPError) as error:
        urllib.request.urlopen(url + "x", timeout=5)
    assert error.value.code == 404
    assert parse_range("bytes=500-", 100) is False
    assert parse_range("bytes=-10", 100) == (90, 99)
    server.close()
