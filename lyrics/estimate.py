"""« Synchronisation automatique simulée » (§6.4) : estimation purement
mathématique d'après le texte et la durée. Aucune analyse du chant."""
import re

from lyrics.lrc import Line

_WORD = re.compile(r"\w+", re.UNICODE)
PAUSES = {".": 1.0, "!": 1.0, "?": 1.0, "…": 1.5, ",": 0.4, ";": 0.6, ":": 0.4}


def line_weight(text: str) -> float:
    """Poids relatif d'une ligne : mots, longueur, ponctuation. Ligne vide = pause."""
    text = text.strip()
    if not text:
        return 2.0
    words = len(_WORD.findall(text))
    letters = sum(c.isalnum() for c in text)
    punctuation = sum(PAUSES.get(c, 0.0) for c in text.replace("...", "…"))
    return 1.0 + words + letters / 8 + punctuation


def estimate(texts: list[str], duration_ms: int) -> list[Line]:
    if not texts:
        return []
    if duration_ms <= 0:
        raise ValueError("Durée du morceau inconnue")
    intro = min(int(duration_ms * 0.07), 15000)
    outro = min(int(duration_ms * 0.05), 10000)
    usable = duration_ms - intro - outro
    weights = [line_weight(t) for t in texts]
    total = sum(weights)
    lines, elapsed = [], 0.0
    for text, weight in zip(texts, weights):
        lines.append(Line(intro + int(usable * elapsed / total), text.strip()))
        elapsed += weight
    return lines
