import random

import pytest

from core import secrets
from database.db import Database
from lyrics import estimate, lrc, providers
from lyrics.store import LyricsStore
from music import metadata, output
from music.queue import PlayQueue
from tests.fakes import audio_message


def track(message_id, **values):
    return {**metadata.extract(audio_message(message_id)), **values}


# -- paroles -------------------------------------------------------------------
def test_lrc_parsing_multiple_stamps_offset_and_tags():
    lines = lrc.parse("﻿[ti:X]\n[offset:500]\n[00:10.00][00:30.5]Refrain\n[00:20]Couplet\n")
    assert [(l.time, l.text) for l in lines] == [
        (9500, "Refrain"), (19500, "Couplet"), (30000, "Refrain")]


def test_lrc_roundtrip_and_plain_text():
    lines = [lrc.Line(0, "un"), lrc.Line(61230, "deux")]
    assert lrc.parse(lrc.to_lrc(lines, "T", "A")) == lines
    plain = lrc.parse("\nun\n\ndeux\n\n")
    assert [l.text for l in plain] == ["un", "", "deux"]
    assert not lrc.is_synced(plain)


def test_time_format_and_current_line():
    assert lrc.format_time(59999) == "01:00.00"
    assert lrc.parse_time("01:02.5") == 62500
    assert lrc.parse_time("1:99") is None
    lines = [lrc.Line(1000, "a"), lrc.Line(2000, "b")]
    assert [lrc.current_index(lines, p) for p in (0, 1000, 1999, 9000)] == [-1, 0, 0, 1]


def test_estimate_is_monotonic_and_inside_track():
    result = estimate.estimate(["Une longue ligne, avec des mots.", "Court", "", "Fin"], 200000)
    times = [l.time for l in result]
    assert times == sorted(times) and times[0] > 0 and times[-1] < 200000
    assert times[1] - times[0] > times[2] - times[1]
    with pytest.raises(ValueError):
        estimate.estimate(["a"], 0)


def test_lrclib_prefers_synced_with_matching_duration():
    answers = [{"duration": 300, "syncedLyrics": "[00:01]autre version"},
               {"duration": 201, "plainLyrics": "p"},
               {"duration": 199, "syncedLyrics": "[00:01]bonne"}]
    found = providers.search_lrclib("Titre (Official Video)", "A feat. B", 200,
                                    get_json=lambda url, headers=None: answers)
    assert found["synced"] == "[00:01]bonne"


def test_lrclib_drops_timestamps_of_a_different_length_and_handles_nothing():
    other = [{"duration": 207, "syncedLyrics": "[00:01]x", "plainLyrics": "x"}]
    found = providers.search_lrclib("T", "A", 200, get_json=lambda u, h=None: other)
    assert found == {"synced": None, "plain": "x", "album": ""}
    assert providers.search_lrclib("T", "A", 200, get_json=lambda u, h=None: []) is None


def test_user_version_has_priority(data):
    db = Database(data / "db.sqlite")
    db.upsert_tracks([track(1)])
    track_id = db.tracks()[0]["track_id"]
    store = LyricsStore(db)
    store.save(track_id, "lrclib", [lrc.Line(1000, "en ligne")])
    store.save(track_id, "user", [lrc.Line(None, "ma version")])
    lines, source = store.load(track_id)
    assert source == "user" and lines[0].text == "ma version"


# -- métadonnées et base ---------------------------------------------------------
def test_metadata_falls_back_to_file_name():
    message = audio_message(1, title="", performer="",
                            file_name="03 - Daft_Punk - One More Time (Official Audio).mp3")
    result = metadata.extract(message)
    assert (result["artist"], result["title"]) == ("Daft Punk", "One More Time")


def test_non_audio_is_ignored():
    text = {"id": 1, "chat_id": 1, "content": {"@type": "messageText"}}
    pdf = {"id": 2, "chat_id": 1, "content": {"@type": "messageDocument", "document": {
        "file_name": "a.pdf", "mime_type": "application/pdf", "document": {"id": 1}}}}
    assert metadata.extract(text) is None and metadata.extract(pdf) is None


def test_upsert_keeps_user_data_and_search_escapes_wildcards(data):
    db = Database(data / "db.sqlite")
    assert db.upsert_tracks([track(1, title="100% pur")]) == 1
    track_id = db.tracks()[0]["track_id"]
    db.update_track(track_id, favorite=1, local_path="x")
    assert db.upsert_tracks([track(1, title="100% pur")]) == 0
    assert db.track(track_id)["favorite"] == 1 and db.track(track_id)["local_path"] == "x"
    assert db.tracks(search="100% artiste") and not db.tracks(search="1_0")


def test_secrets_roundtrip():
    assert secrets.unprotect(secrets.protect("clé é")) == "clé é"
    assert secrets.unprotect("") == ""


# -- file d'attente --------------------------------------------------------------
def test_queue_repeat_modes():
    queue = PlayQueue()
    queue.set([1, 2], 2)
    assert queue.next() is None
    queue.repeat = "all"
    assert queue.next() == 1
    queue.repeat = "one"
    assert queue.next(automatic=True) == 1 and queue.next() == 2


def test_queue_shuffle_keeps_current_and_allows_edit():
    queue = PlayQueue(random.Random(3))
    queue.set([1, 2, 3, 4, 5], 3)
    queue.set_shuffle(True)
    assert queue.current == 3 and sorted([3, *queue.upcoming()]) == [1, 2, 3, 4, 5]
    queue.add(9, next_up=True)
    assert queue.upcoming()[0] == 9
    queue.remove_upcoming(0)
    assert 9 not in queue.upcoming() and queue.current == 3
    queue.set_shuffle(False)
    assert queue.upcoming() == [4, 5]


# -- sortie audio ----------------------------------------------------------------
def test_output_follows_default_unless_chosen_device_is_plugged():
    class Device:
        def __init__(self, name):
            self.name = name

        def id(self):
            return self.name.encode()

    speakers, headset = Device("hp"), Device("casque")
    assert output.choose([speakers, headset], headset, "") is headset
    assert output.choose([speakers, headset], headset, "hp") is speakers
    assert output.choose([speakers], speakers, "casque") is speakers
