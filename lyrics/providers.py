"""Sources de paroles en ligne (§5.1). Fonctions bloquantes : à lancer hors thread Qt."""
import json
import re
import urllib.error
import urllib.parse
import urllib.request

from core.version import APP_NAME, APP_VERSION
from music.metadata import clean_title

LRCLIB = "https://lrclib.net/api"
USER_AGENT = f"{APP_NAME}/{APP_VERSION} (lecteur personnel)"
TOLERANCE = 3     # secondes


class LyricsError(Exception):
    pass


def _get_json(url: str, headers=None):
    """Renvoie None sur 404."""
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, **(headers or {})})
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return None
        raise LyricsError(f"Serveur de paroles : erreur {error.code}") from error
    except (OSError, ValueError) as error:
        raise LyricsError(f"Serveur de paroles injoignable ({error})") from error


def primary_artist(artist: str) -> str:
    return re.split(r"\s*(?:,|;|&|\bfeat\.?|\bft\.?)\s+", artist, maxsplit=1,
                    flags=re.IGNORECASE)[0].strip()


def _usable(item) -> bool:
    return bool(item and (item.get("syncedLyrics") or item.get("plainLyrics")))


def choose(candidates: list[dict], duration: int) -> dict | None:
    """Synchronisées d'abord, puis durée la plus proche. Écarte les durées incompatibles."""
    scored = []
    for rank, item in enumerate(candidates):
        if not _usable(item):
            continue
        gap = abs((item.get("duration") or 0) - duration) if duration else 0
        if gap > TOLERANCE * 3:
            continue
        synced = bool(item.get("syncedLyrics")) and gap <= TOLERANCE
        scored.append((0 if synced else 1, gap, rank, item))
    if not scored:
        return None
    best = dict(min(scored)[3])
    # Des horodatages d'une autre version seraient décalés : on garde le texte seul.
    if duration and abs((best.get("duration") or 0) - duration) > TOLERANCE:
        best["syncedLyrics"] = None
    return best if _usable(best) else None


def search_lrclib(title: str, artist: str, duration: int, album: str = "",
                  get_json=_get_json) -> dict | None:
    """Renvoie {"synced": str|None, "plain": str|None, "album": str} ou None."""
    title, artist = clean_title(title), primary_artist(artist)
    if not title:
        return None
    found = None
    if artist and album and duration:
        exact = get_json(f"{LRCLIB}/get?" + urllib.parse.urlencode(
            {"track_name": title, "artist_name": artist, "album_name": album,
             "duration": duration}))
        if _usable(exact) and exact.get("syncedLyrics"):
            found = exact
    if found is None:
        params = {"track_name": title}
        if artist:
            params["artist_name"] = artist
        found = choose(get_json(f"{LRCLIB}/search?" + urllib.parse.urlencode(params)) or [],
                       duration)
    if found is None:
        query = f"{artist} {title}".strip()
        found = choose(get_json(f"{LRCLIB}/search?" + urllib.parse.urlencode({"q": query})) or [],
                       duration)
    if found is None:
        return None
    return {"synced": found.get("syncedLyrics"), "plain": found.get("plainLyrics"),
            "album": (found.get("albumName") or "").strip()}


def genius_page(title: str, artist: str, token: str, get_json=_get_json) -> str | None:
    """L'API Genius ne fournit pas le texte des paroles : on renvoie l'adresse de la page."""
    query = f"{primary_artist(artist)} {clean_title(title)}".strip()
    data = get_json("https://api.genius.com/search?" + urllib.parse.urlencode({"q": query}),
                    {"Authorization": f"Bearer {token}"})
    hits = (data or {}).get("response", {}).get("hits", [])
    return hits[0]["result"].get("url") if hits else None
