"""Lecture et écriture des formats LRC et TXT (§5.3). Temps en millisecondes."""
import re
from dataclasses import dataclass

_TIME = re.compile(r"\[(\d{1,3}):(\d{1,2})(?:[.:](\d{1,3}))?\]")
_OFFSET = re.compile(r"^\[offset:\s*([+-]?\d+)\s*\]", re.IGNORECASE)
_TAG = re.compile(r"^\[[a-zA-Z#]+:[^\]]*\]\s*$")
_WORD_TIME = re.compile(r"<\d{1,3}:\d{1,2}(?:[.:]\d{1,3})?>")


@dataclass
class Line:
    time: int | None
    text: str


def parse(content: str) -> list[Line]:
    """Accepte LRC (plusieurs horodatages par ligne, [offset]) et texte simple."""
    content = content.lstrip("﻿")
    timed, plain, offset = [], [], 0
    for raw in content.splitlines():
        stripped = raw.strip()
        match = _OFFSET.match(stripped)
        if match:
            offset = int(match.group(1))
            continue
        if _TAG.match(stripped):
            continue
        times = []
        while (stamp := _TIME.match(stripped)):
            minutes, seconds, fraction = stamp.groups()
            millis = int((fraction or "0").ljust(3, "0"))
            times.append(int(minutes) * 60000 + int(seconds) * 1000 + millis)
            stripped = stripped[stamp.end():].lstrip()
        text = _WORD_TIME.sub("", stripped).strip()
        if times:
            timed.extend(Line(t, text) for t in times)
        else:
            plain.append(Line(None, text))
    if timed:
        # Un offset positif fait apparaître les paroles plus tôt.
        return sorted((Line(max(0, l.time - offset), l.text) for l in timed),
                      key=lambda l: l.time)
    while plain and not plain[0].text:
        plain.pop(0)
    while plain and not plain[-1].text:
        plain.pop()
    return plain


def is_synced(lines: list[Line]) -> bool:
    return any(line.time is not None for line in lines)


def format_time(millis: int) -> str:
    centis = round(millis / 10)
    minutes, centis = divmod(centis, 6000)
    return f"{minutes:02d}:{centis // 100:02d}.{centis % 100:02d}"


def parse_time(text: str) -> int | None:
    match = re.fullmatch(r"\s*\[?(\d{1,3}):([0-5]?\d)(?:[.,](\d{1,3}))?\]?\s*", text or "")
    if not match:
        return None
    minutes, seconds, fraction = match.groups()
    return int(minutes) * 60000 + int(seconds) * 1000 + int((fraction or "0").ljust(3, "0"))


def to_lrc(lines: list[Line], title="", artist="") -> str:
    header = [f"[{tag}:{value}]" for tag, value in (("ti", title), ("ar", artist)) if value]
    body = [f"[{format_time(l.time)}]{l.text}"
            for l in sorted((l for l in lines if l.time is not None), key=lambda l: l.time)]
    return "\n".join(header + body) + "\n"


def to_txt(lines: list[Line]) -> str:
    return "\n".join(l.text for l in lines) + "\n"


def current_index(lines: list[Line], position: int) -> int:
    """Indice de la dernière ligne commencée, -1 avant la première."""
    low, high = 0, len(lines)
    while low < high:
        middle = (low + high) // 2
        if (lines[middle].time or 0) <= position:
            low = middle + 1
        else:
            high = middle
    return low - 1
