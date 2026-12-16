"""Extraction des métadonnées d'une publication Telegram (cahier §3.3)."""
import re
from pathlib import Path

AUDIO_EXTENSIONS = {".mp3", ".m4a", ".aac", ".flac", ".ogg", ".opus", ".wav", ".wma"}
_NOISE = re.compile(
    r"\s*[\(\[][^\)\]]*\b(official|officiel|video|vidéo|clip|audio|lyrics?|paroles|hd|hq|4k|"
    r"visualizer|remaster(ed)?|\d{3}\s?kbps)\b[^\)\]]*[\)\]]", re.IGNORECASE)


def clean_title(text: str) -> str:
    return _NOISE.sub("", text).strip(" -_") or text.strip()


def from_file_name(name: str) -> tuple[str, str]:
    """« 03 - Artiste - Titre.mp3 » → (artiste, titre)."""
    stem = Path(name).stem.replace("_", " ")
    stem = re.sub(r"^\s*\d{1,3}\s*[.\-)]\s+", "", stem)
    parts = re.split(r"\s+[-–—]\s+", stem, maxsplit=1)
    if len(parts) == 2:
        return parts[0].strip(), clean_title(parts[1])
    return "", clean_title(stem)


def extract(message: dict) -> dict | None:
    """Transforme un message TDLib en ligne « tracks », ou None s'il n'est pas audio."""
    content = message.get("content") or {}
    kind = content.get("@type")
    if kind == "messageAudio":
        info = content["audio"]
        file = info["audio"]
    elif kind == "messageDocument":
        info = content["document"]
        file = info["document"]
        if not (info.get("mime_type", "").startswith("audio/")
                or Path(info.get("file_name", "")).suffix.lower() in AUDIO_EXTENSIONS):
            return None
    else:
        return None

    file_name = info.get("file_name", "")
    name_artist, name_title = from_file_name(file_name) if file_name else ("", "")
    title = (info.get("title") or "").strip()
    artist = (info.get("performer") or "").strip()
    if not title:
        caption = (content.get("caption") or {}).get("text", "").strip()
        title = name_title or (caption.splitlines()[0][:120] if caption else "Sans titre")
        artist = artist or name_artist
    return {
        "telegram_chat_id": message["chat_id"],
        "telegram_message_id": message["id"],
        "telegram_file_id": file.get("remote", {}).get("unique_id", ""),
        "file_name": file_name,
        "title": title,
        "artist": artist or name_artist,
        "album": "",
        "duration": int(info.get("duration", 0)),
        "file_size": int(file.get("size") or file.get("expected_size") or 0),
        "mime_type": info.get("mime_type", ""),
        "cover_remote_id": ((thumbnail_file(message) or {}).get("remote") or {}).get("id", ""),
    }


def message_file(message: dict) -> dict | None:
    content = message.get("content") or {}
    if content.get("@type") == "messageAudio":
        return content["audio"]["audio"]
    if content.get("@type") == "messageDocument":
        return content["document"]["document"]
    return None


def thumbnail_file(message: dict) -> dict | None:
    content = message.get("content") or {}
    if content.get("@type") == "messageAudio":
        thumb = content["audio"].get("album_cover_thumbnail")
    else:
        thumb = (content.get("document") or {}).get("thumbnail")
    return thumb.get("file") if thumb else None


def read_tags(path: str) -> dict:
    """Album et pochette depuis les tags du fichier téléchargé."""
    result = {"album": "", "cover": None}
    try:
        import mutagen
        audio = mutagen.File(path)
        if audio is None:
            return result
        tags = audio.tags or {}
        for key in ("TALB", "\xa9alb", "album", "ALBUM"):
            try:
                value = tags.get(key)
            except ValueError:
                continue
            if value:
                result["album"] = str(value.text[0] if hasattr(value, "text") else value[0])
                break
        pictures = getattr(audio, "pictures", None)
        if pictures:                                            # FLAC
            result["cover"] = pictures[0].data
        elif hasattr(tags, "getall") and tags.getall("APIC"):   # MP3
            result["cover"] = tags.getall("APIC")[0].data
        else:
            try:
                covers = tags.get("covr")                       # MP4
            except ValueError:
                covers = None
            if covers:
                result["cover"] = bytes(covers[0])
    except Exception:  # un fichier aux tags abîmés ne doit jamais bloquer la lecture
        pass
    return result
