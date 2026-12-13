"""Base SQLite (cahier §10). Utilisée uniquement depuis le thread principal."""
import json
import sqlite3
import time
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS tracks (
    track_id            INTEGER PRIMARY KEY AUTOINCREMENT,
    telegram_chat_id    INTEGER NOT NULL,
    telegram_message_id INTEGER NOT NULL,
    telegram_file_id    TEXT    NOT NULL DEFAULT '',   -- remote.unique_id (stable)
    file_name           TEXT    NOT NULL DEFAULT '',
    title               TEXT    NOT NULL,
    artist              TEXT    NOT NULL DEFAULT '',
    album               TEXT    NOT NULL DEFAULT '',
    duration            INTEGER NOT NULL DEFAULT 0,
    file_size           INTEGER NOT NULL DEFAULT 0,
    mime_type           TEXT    NOT NULL DEFAULT '',
    local_path          TEXT    NOT NULL DEFAULT '',
    cover_path          TEXT    NOT NULL DEFAULT '',
    favorite            INTEGER NOT NULL DEFAULT 0,
    UNIQUE (telegram_chat_id, telegram_message_id)
);
CREATE TABLE IF NOT EXISTS lyrics (
    lyrics_id   INTEGER PRIMARY KEY AUTOINCREMENT,
    track_id    INTEGER NOT NULL REFERENCES tracks(track_id) ON DELETE CASCADE,
    source      TEXT    NOT NULL,            -- user | lrclib | import | estimate
    lyrics_type TEXT    NOT NULL,            -- lrc | txt
    lyrics_path TEXT    NOT NULL,
    status      TEXT    NOT NULL DEFAULT 'auto',  -- auto | validated
    updated_at  REAL    NOT NULL,
    UNIQUE (track_id, source)
);
CREATE TABLE IF NOT EXISTS settings (setting_key TEXT PRIMARY KEY, setting_value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS playback (
    track_id       INTEGER PRIMARY KEY REFERENCES tracks(track_id) ON DELETE CASCADE,
    position       INTEGER NOT NULL DEFAULT 0,
    playback_state TEXT    NOT NULL DEFAULT 'paused'
);
CREATE TABLE IF NOT EXISTS cache (
    file_id         TEXT PRIMARY KEY,
    local_path      TEXT NOT NULL,
    download_status TEXT NOT NULL,           -- partial | complete
    last_accessed   REAL NOT NULL
);
"""

TRACK_FIELDS = ("telegram_file_id", "file_name", "title", "artist", "album",
                "duration", "file_size", "mime_type")


class Database:
    def __init__(self, path: Path | str):
        self.conn = sqlite3.connect(str(path))
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.conn.execute("PRAGMA journal_mode = WAL")
        self.conn.executescript(SCHEMA)
        self.conn.commit()

    def close(self):
        self.conn.commit()
        self.conn.close()

    # -- réglages ---------------------------------------------------------
    def get(self, key, default=None):
        row = self.conn.execute(
            "SELECT setting_value FROM settings WHERE setting_key=?", (key,)).fetchone()
        return default if row is None else json.loads(row[0])

    def set(self, key, value):
        with self.conn:
            self.conn.execute(
                "INSERT INTO settings VALUES (?,?) ON CONFLICT(setting_key) "
                "DO UPDATE SET setting_value=excluded.setting_value", (key, json.dumps(value)))

    # -- morceaux ---------------------------------------------------------
    def upsert_tracks(self, tracks: list[dict]) -> int:
        """Insère ou met à jour un lot. Renvoie le nombre de nouveaux morceaux."""
        before = self.count_tracks()
        columns = ("telegram_chat_id", "telegram_message_id") + TRACK_FIELDS
        updates = ",".join(f"{name}=excluded.{name}" for name in TRACK_FIELDS)
        sql = (f"INSERT INTO tracks ({','.join(columns)}) VALUES ({','.join('?' * len(columns))}) "
               f"ON CONFLICT(telegram_chat_id, telegram_message_id) DO UPDATE SET {updates}")
        with self.conn:
            self.conn.executemany(sql, [[t[c] for c in columns] for t in tracks])
        return self.count_tracks() - before

    def count_tracks(self, chat_id=None) -> int:
        if chat_id is None:
            return self.conn.execute("SELECT COUNT(*) FROM tracks").fetchone()[0]
        return self.conn.execute(
            "SELECT COUNT(*) FROM tracks WHERE telegram_chat_id=?", (chat_id,)).fetchone()[0]

    def track(self, track_id):
        row = self.conn.execute("SELECT * FROM tracks WHERE track_id=?", (track_id,)).fetchone()
        return dict(row) if row else None

    def tracks(self, chat_id=None, search="", favorites=False, limit=-1, offset=0) -> list[dict]:
        clauses, args = [], []
        if chat_id is not None:
            clauses.append("telegram_chat_id=?")
            args.append(chat_id)
        for word in search.split():
            escaped = word.replace("\\", "\\\\").replace("%", r"\%").replace("_", r"\_")
            clauses.append("(title || ' ' || artist || ' ' || album || ' ' || file_name) "
                           "LIKE ? ESCAPE '\\'")
            args.append(f"%{escaped}%")
        if favorites:
            clauses.append("favorite=1")
        where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
        rows = self.conn.execute(
            f"SELECT * FROM tracks {where} ORDER BY telegram_message_id DESC LIMIT ? OFFSET ?",
            (*args, limit, offset))
        return [dict(r) for r in rows]

    def update_track(self, track_id, **values):
        allowed = set(TRACK_FIELDS) | {"local_path", "cover_path", "favorite"}
        if not values or not set(values) <= allowed:
            raise ValueError("Colonnes inconnues")
        assignments = ",".join(f"{k}=?" for k in values)
        with self.conn:
            self.conn.execute(f"UPDATE tracks SET {assignments} WHERE track_id=?",
                              (*values.values(), track_id))

    def delete_messages(self, chat_id, message_ids):
        with self.conn:
            self.conn.executemany(
                "DELETE FROM tracks WHERE telegram_chat_id=? AND telegram_message_id=?",
                [(chat_id, m) for m in message_ids])

    # -- paroles ----------------------------------------------------------
    def save_lyrics(self, track_id, source, lyrics_type, path, status="auto"):
        with self.conn:
            self.conn.execute(
                "INSERT INTO lyrics (track_id, source, lyrics_type, lyrics_path, status, updated_at) "
                "VALUES (?,?,?,?,?,?) ON CONFLICT(track_id, source) DO UPDATE SET "
                "lyrics_type=excluded.lyrics_type, lyrics_path=excluded.lyrics_path, "
                "status=excluded.status, updated_at=excluded.updated_at",
                (track_id, source, lyrics_type, str(path), status, time.time()))

    def lyrics_for(self, track_id) -> list[dict]:
        """Par priorité : version utilisateur, import, synchronisées, simples."""
        rows = self.conn.execute(
            "SELECT * FROM lyrics WHERE track_id=? ORDER BY "
            "CASE source WHEN 'user' THEN 0 WHEN 'import' THEN 1 ELSE 2 END, "
            "CASE lyrics_type WHEN 'lrc' THEN 0 ELSE 1 END, updated_at DESC", (track_id,))
        return [dict(r) for r in rows]

    # -- reprise de lecture ------------------------------------------------
    def save_playback(self, track_id, position, state):
        with self.conn:
            self.conn.execute("DELETE FROM playback")
            self.conn.execute("INSERT INTO playback VALUES (?,?,?)",
                              (track_id, int(position), state))

    def last_playback(self):
        row = self.conn.execute("SELECT * FROM playback").fetchone()
        return dict(row) if row else None

    # -- cache audio -------------------------------------------------------
    def cache_put(self, file_id, path, status):
        with self.conn:
            self.conn.execute(
                "INSERT INTO cache VALUES (?,?,?,?) ON CONFLICT(file_id) DO UPDATE SET "
                "local_path=excluded.local_path, download_status=excluded.download_status, "
                "last_accessed=excluded.last_accessed", (file_id, str(path), status, time.time()))

    def cache_entries(self) -> list[dict]:
        return [dict(r) for r in
                self.conn.execute("SELECT * FROM cache ORDER BY last_accessed ASC")]

    def cache_remove(self, file_id):
        with self.conn:
            self.conn.execute("DELETE FROM cache WHERE file_id=?", (file_id,))
            self.conn.execute("UPDATE tracks SET local_path='' WHERE telegram_file_id=?", (file_id,))
