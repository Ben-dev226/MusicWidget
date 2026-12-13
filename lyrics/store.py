"""Stockage local des paroles (§5.2). La version corrigée par l'utilisateur prime."""
from pathlib import Path

from core.paths import sub_dir
from lyrics import lrc


class LyricsStore:
    def __init__(self, db, root: Path | None = None):
        self.db = db
        self.root = root or sub_dir("lyrics")

    def save(self, track_id: int, source: str, lines: list[lrc.Line]) -> str:
        synced = lrc.is_synced(lines)
        kind = "lrc" if synced else "txt"
        folder = self.root / str(track_id)
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"{source}.{kind}"
        track = self.db.track(track_id) or {}
        content = (lrc.to_lrc(lines, track.get("title", ""), track.get("artist", ""))
                   if synced else lrc.to_txt(lines))
        temporary = path.with_suffix(".tmp")
        temporary.write_text(content, encoding="utf-8")
        temporary.replace(path)
        other = folder / f"{source}.{'txt' if synced else 'lrc'}"
        other.unlink(missing_ok=True)
        status = "validated" if source == "user" else "auto"
        self.db.save_lyrics(track_id, source, kind, path, status)
        return str(path)

    def load(self, track_id: int) -> tuple[list[lrc.Line], str]:
        """(lignes, source) de la version prioritaire, ou ([], "")."""
        for row in self.db.lyrics_for(track_id):
            try:
                content = Path(row["lyrics_path"]).read_text(encoding="utf-8")
            except OSError:
                continue
            return lrc.parse(content), row["source"]
        return [], ""

    @staticmethod
    def read_file(path: str) -> list[lrc.Line]:
        data = Path(path).read_bytes()
        for encoding in ("utf-8-sig", "cp1252"):
            try:
                return lrc.parse(data.decode(encoding))
            except UnicodeDecodeError:
                continue
        return lrc.parse(data.decode("latin-1"))
