"""Normalisation pour la recherche : « Imperatrice » doit trouver « L'Impératrice »."""
import unicodedata


def fold(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text or "")
    return "".join(c for c in decomposed if not unicodedata.combining(c)).casefold()
