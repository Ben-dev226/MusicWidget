"""Base SQLite (cahier §10). Utilisée uniquement depuis le thread principal."""
import json
import sqlite3
import time
from pathlib import Path

from database.text import fold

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
CREATE TABLE IF NOT EXISTS playlists (
    playlist_id INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL UNIQUE COLLATE NOCASE,
    created_at  REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS playlist_items (
    playlist_id INTEGER NOT NULL REFERENCES playlists(playlist_id) ON DELETE CASCADE,
    track_id    INTEGER NOT NULL REFERENCES tracks(track_id) ON DELETE CASCADE,
    position    INTEGER NOT NULL,
    PRIMARY KEY (playlist_id, track_id)
);
"""

# Colonnes ajoutées après la 1.0 : (nom, définition). Migration sans perte de données.
ADDED_COLUMNS = (
    ("search", "TEXT NOT NULL DEFAULT ''"),
    ("last_played", "REAL NOT NULL DEFAULT 0"),
    ("play_count", "INTEGER NOT NULL DEFAULT 0"),
    ("cover_remote_id", "TEXT NOT NULL DEFAULT ''"),
)

INDEXES = (
    "CREATE INDEX IF NOT EXISTS tracks_file ON tracks(telegram_file_id)",
    "CREATE INDEX IF NOT EXISTS tracks_artist ON tracks(artist)",
    "CREATE INDEX IF NOT EXISTS tracks_album ON tracks(album)",
    "CREATE INDEX IF NOT EXISTS tracks_played ON tracks(last_played)",
    "CREATE INDEX IF NOT EXISTS lyrics_track ON lyrics(track_id)",
    "CREATE INDEX IF NOT EXISTS items_track ON playlist_items(track_id)",
)

TRACK_FIELDS = ("telegram_file_id", "file_name", "title", "artist", "album",
                "duration", "file_size", "mime_type", "cover_remote_id")
SEARCH_SOURCES = ("title", "artist", "album", "file_name")
CHUNK = 500


def search_text(row) -> str:
    return fold(" ".join(row[name] for name in SEARCH_SOURCES))


def like(word: str) -> str:
    escaped = fold(word).replace("\\", "\\\\").replace("%", r"\%").replace("_", r"\_")
    return f"%{escaped}%"


class Database:
    def __init__(self, path: Path | str):
        self.conn = sqlite3.connect(str(path))
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.conn.execute("PRAGMA journal_mode = WAL")
        self.conn.execute("PRAGMA synchronous = NORMAL")     # sûr en WAL, bien moins d'écritures disque
        self.conn.create_function("fold_search", 4, lambda *parts: fold(" ".join(parts)))
        self.conn.executescript(SCHEMA)
        self._migrate()
        self.conn.commit()

    def _migrate(self):
        existing = {r["name"] for r in self.conn.execute("PRAGMA table_info(tracks)")}
        for name, definition in ADDED_COLUMNS:
            if name not in existing:
                self.conn.execute(f"ALTER TABLE tracks ADD COLUMN {name} {definition}")
        for statement in INDEXES:
            self.conn.execute(statement)
        rows = self.conn.execute(
            "SELECT track_id, title, artist, album, file_name FROM tracks WHERE search=''").fetchall()
        if rows:
            self.conn.executemany("UPDATE tracks SET search=? WHERE track_id=?",
                                  [(search_text(r), r["track_id"]) for r in rows])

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
        # L'album peut venir des tags du fichier : un nouvel envoi ne l'efface pas.
        updates = ",".join(
            "album=CASE WHEN excluded.album='' THEN tracks.album ELSE excluded.album END"
            if name == "album" else
            "cover_remote_id=CASE WHEN excluded.cover_remote_id='' THEN tracks.cover_remote_id "
            "ELSE excluded.cover_remote_id END" if name == "cover_remote_id" else
            f"{name}=excluded.{name}" for name in TRACK_FIELDS)
        sql = (f"INSERT INTO tracks ({','.join(columns)}) VALUES ({','.join('?' * len(columns))}) "
               f"ON CONFLICT(telegram_chat_id, telegram_message_id) DO UPDATE SET {updates}")
        rows = [[t[c] for c in columns] for t in tracks]
        with self.conn:
            self.conn.executemany(sql, rows)
            # Le texte de recherche est recalculé après fusion (l'album conservé compte).
            self.conn.executemany(
                "UPDATE tracks SET search=fold_search(title, artist, album, file_name) "
                "WHERE telegram_chat_id=? AND telegram_message_id=?",
                [(t["telegram_chat_id"], t["telegram_message_id"]) for t in tracks])
        return self.count_tracks() - before

    def count_tracks(self, chat_id=None, **filters) -> int:
        where, args, _, source = self._query(chat_id=chat_id, **filters)
        return self.conn.execute(f"SELECT COUNT(*) FROM {source} {where}", args).fetchone()[0]

    def summary(self, **filters) -> tuple[int, int]:
        """(nombre de titres, durée totale en secondes) pour une sélection."""
        where, args, _, source = self._query(**filters)
        row = self.conn.execute(
            f"SELECT COUNT(*), COALESCE(SUM(t.duration), 0) FROM {source} {where}", args).fetchone()
        return row[0], row[1]

    def track(self, track_id):
        row = self.conn.execute("SELECT * FROM tracks WHERE track_id=?", (track_id,)).fetchone()
        return dict(row) if row else None

    def _query(self, chat_id=None, search="", favorites=False, album=None, artist=None,
               playlist_id=None, recent=False):
        """(WHERE, arguments, ORDER BY, source). album/artist "" = « inconnu »."""
        clauses, args = [], []
        source, order = "tracks t", "t.telegram_message_id DESC"
        if playlist_id is not None:
            source = "tracks t JOIN playlist_items p ON p.track_id = t.track_id"
            clauses.append("p.playlist_id=?")
            args.append(playlist_id)
            order = "p.position"
        if chat_id is not None:
            clauses.append("t.telegram_chat_id=?")
            args.append(chat_id)
        for word in search.split():
            clauses.append("t.search LIKE ? ESCAPE '\\'")
            args.append(like(word))
        if favorites:
            clauses.append("t.favorite=1")
        if album is not None:
            clauses.append("t.album=?")
            args.append(album)
        if artist is not None:
            clauses.append("t.artist=?")
            args.append(artist)
        if recent:
            clauses.append("t.last_played>0")
            order = "t.last_played DESC"
        return ("WHERE " + " AND ".join(clauses)) if clauses else "", args, order, source

    def tracks(self, limit=-1, offset=0, **filters) -> list[dict]:
        where, args, order, source = self._query(**filters)
        rows = self.conn.execute(
            f"SELECT t.* FROM {source} {where} ORDER BY {order} LIMIT ? OFFSET ?",
            (*args, limit, offset))
        return [dict(r) for r in rows]

    def track_ids(self, limit=-1, **filters) -> list[int]:
        """Identifiants seuls : bien plus léger que tracks() pour construire une file."""
        where, args, order, source = self._query(**filters)
        return [r[0] for r in self.conn.execute(
            f"SELECT t.track_id FROM {source} {where} ORDER BY {order} LIMIT ?", (*args, limit))]

    def existing_ids(self, ids: list[int]) -> "set[int]":
        found = set()
        for start in range(0, len(ids), CHUNK):
            part = ids[start:start + CHUNK]
            marks = ",".join("?" * len(part))
            found.update(r[0] for r in self.conn.execute(
                f"SELECT track_id FROM tracks WHERE track_id IN ({marks})", part))
        return found

    def update_track(self, track_id, **values):
        allowed = set(TRACK_FIELDS) | {"local_path", "cover_path", "favorite"}
        if not values or not set(values) <= allowed:
            raise ValueError("Colonnes inconnues")
        assignments = ",".join(f"{k}=?" for k in values)
        with self.conn:
            self.conn.execute(f"UPDATE tracks SET {assignments} WHERE track_id=?",
                              (*values.values(), track_id))
            if set(values) & set(SEARCH_SOURCES):
                row = self.conn.execute(
                    "SELECT title, artist, album, file_name FROM tracks WHERE track_id=?",
                    (track_id,)).fetchone()
                self.conn.execute("UPDATE tracks SET search=? WHERE track_id=?",
                                  (search_text(row), track_id))

    def mark_played(self, track_id):
        with self.conn:
            self.conn.execute("UPDATE tracks SET last_played=?, play_count=play_count+1 "
                              "WHERE track_id=?", (time.time(), track_id))

    def delete_messages(self, chat_id, message_ids):
        with self.conn:
            self.conn.executemany(
                "DELETE FROM tracks WHERE telegram_chat_id=? AND telegram_message_id=?",
                [(chat_id, m) for m in message_ids])

    def albums(self, chat_id=None) -> list[dict]:
        """Albums avec nombre de titres ; "" regroupe les morceaux sans album."""
        where, args = ("WHERE telegram_chat_id=?", [chat_id]) if chat_id is not None else ("", [])
        rows = self.conn.execute(
            f"SELECT album, COUNT(*) AS n, MAX(artist) AS artist, MAX(cover_path) AS cover "
            f"FROM tracks {where} GROUP BY album "
            "ORDER BY album='' , album COLLATE NOCASE", args)
        return [dict(r) for r in rows]

    def artists(self, chat_id=None) -> list[dict]:
        where, args = ("WHERE telegram_chat_id=?", [chat_id]) if chat_id is not None else ("", [])
        rows = self.conn.execute(
            f"SELECT artist, COUNT(*) AS n, MAX(cover_path) AS cover FROM tracks {where} "
            "GROUP BY artist "
            "ORDER BY artist='' , artist COLLATE NOCASE", args)
        return [dict(r) for r in rows]

    # -- playlists --------------------------------------------------------
    def create_playlist(self, name: str) -> int | None:
        """None si le nom est vide ou déjà pris."""
        name = name.strip()
        if not name:
            return None
        try:
            with self.conn:
                return self.conn.execute("INSERT INTO playlists (name, created_at) VALUES (?,?)",
                                         (name, time.time())).lastrowid
        except sqlite3.IntegrityError:
            return None

    def rename_playlist(self, playlist_id, name: str) -> bool:
        name = name.strip()
        if not name:
            return False
        try:
            with self.conn:
                self.conn.execute("UPDATE playlists SET name=? WHERE playlist_id=?",
                                  (name, playlist_id))
            return True
        except sqlite3.IntegrityError:
            return False

    def delete_playlist(self, playlist_id):
        with self.conn:
            self.conn.execute("DELETE FROM playlists WHERE playlist_id=?", (playlist_id,))

    def playlists(self) -> list[dict]:
        rows = self.conn.execute(
            "SELECT l.playlist_id, l.name, COUNT(i.track_id) AS n, MAX(t.cover_path) AS cover "
            "FROM playlists l LEFT JOIN playlist_items i USING (playlist_id) "
            "LEFT JOIN tracks t ON t.track_id = i.track_id GROUP BY l.playlist_id "
            "ORDER BY l.name COLLATE NOCASE")
        return [dict(r) for r in rows]

    def add_to_playlist(self, playlist_id, track_ids) -> int:
        """Un morceau n'apparaît qu'une fois par playlist. Renvoie le nombre d'ajouts."""
        added = 0
        with self.conn:
            position = self.conn.execute(
                "SELECT COALESCE(MAX(position), 0) FROM playlist_items WHERE playlist_id=?",
                (playlist_id,)).fetchone()[0]
            for track_id in track_ids:
                position += 1
                added += self.conn.execute(
                    "INSERT OR IGNORE INTO playlist_items VALUES (?,?,?)",
                    (playlist_id, track_id, position)).rowcount
        return added

    def remove_from_playlist(self, playlist_id, track_ids):
        with self.conn:
            self.conn.executemany(
                "DELETE FROM playlist_items WHERE playlist_id=? AND track_id=?",
                [(playlist_id, t) for t in track_ids])

    def move_in_playlist(self, playlist_id, track_id, direction: int):
        """direction -1 : monter, +1 : descendre (échange avec le voisin)."""
        ordered = [r[0] for r in self.conn.execute(
            "SELECT track_id FROM playlist_items WHERE playlist_id=? ORDER BY position",
            (playlist_id,))]
        if track_id not in ordered:
            return
        index, other = ordered.index(track_id), ordered.index(track_id) + direction
        if not 0 <= other < len(ordered):
            return
        ordered[index], ordered[other] = ordered[other], ordered[index]
        with self.conn:
            self.conn.executemany(
                "UPDATE playlist_items SET position=? WHERE playlist_id=? AND track_id=?",
                [(n, playlist_id, t) for n, t in enumerate(ordered, start=1)])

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
