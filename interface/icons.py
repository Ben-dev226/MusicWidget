"""Icônes vectorielles dessinées en SVG (aucune dépendance à une police)."""
from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QLinearGradient, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

_STROKE = 'fill="none" stroke="{c}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"'
_PATHS = {
    "play": '<path fill="{c}" d="M7 4.5 20 12 7 19.5z"/>',
    "pause": '<path fill="{c}" d="M6 4h4v16H6zM14 4h4v16h-4z"/>',
    "previous": '<path fill="{c}" d="M5 5h2.5v14H5zM20 5v14L9 12z"/>',
    "next": '<path fill="{c}" d="M16.500 5H19v14h-2.500zM4 5l11 7-11 7z"/>',
    "shuffle": f'<path {_STROKE} d="M3 7h3c5 0 7 10 12 10h3M3 17h3c2 0 3.500-1.500 4.500-3M14 10c1-1.500 2.300-3 4-3h3M18.500 4.500 21 7l-2.500 2.500M18.500 14.500 21 17l-2.500 2.500"/>',
    "repeat": f'<path {_STROKE} d="M4 12V10a3 3 0 0 1 3-3h13M17 4l3 3-3 3M20 12v2a3 3 0 0 1-3 3H4M7 20l-3-3 3-3"/>',
    "repeat_one": f'<path {_STROKE} d="M4 12V10a3 3 0 0 1 3-3h13M17 4l3 3-3 3M20 12v2a3 3 0 0 1-3 3H4M7 20l-3-3 3-3M11 10.500l1.500-.8v4.800"/>',
    "heart": f'<path {_STROKE} d="M12 20S4 15 4 9.500C4 7 6 5 8.500 5c1.500 0 2.800.8 3.500 2 .7-1.200 2-2 3.500-2C18 5 20 7 20 9.500 20 15 12 20 12 20z"/>',
    "heart_full": '<path fill="{c}" d="M12 20S4 15 4 9.500C4 7 6 5 8.500 5c1.500 0 2.800.8 3.500 2 .7-1.200 2-2 3.500-2C18 5 20 7 20 9.500 20 15 12 20 12 20z"/>',
    "gear": f'<g {_STROKE}><circle cx="12" cy="12" r="3"/><path d="M10.500 3h3l.5 2.500 1.700.7 2.100-1.400 2.100 2.100-1.400 2.100.7 1.700 2.500.5v3l-2.500.5-.7 1.700 1.400 2.100-2.100 2.100-2.100-1.400-1.700.7-.5 2.500h-3l-.5-2.500-1.700-.7-2.100 1.400-2.100-2.100 1.400-2.100-.7-1.700L2.300 13.500v-3l2.500-.5.7-1.700-1.400-2.100 2.100-2.100 2.100 1.400 1.700-.7z"/></g>',
    "pin": f'<path {_STROKE} d="M9 3h6l-1 6 3 3v2H7v-2l3-3zM12 14v7"/>',
    "more": '<g fill="{c}"><circle cx="12" cy="5" r="2"/><circle cx="12" cy="12" r="2"/><circle cx="12" cy="19" r="2"/></g>',
    "search": f'<g {_STROKE}><circle cx="10.500" cy="10.500" r="6.500"/><path d="M15.500 15.500 21 21"/></g>',
    "bars": '<path fill="{c}" d="M4 11h3v9H4zM9 6h3v14H9zM14 3h3v17h-3zM19 9h3v11h-3z"/>',
    "note": '<path fill="{c}" d="M9 5.500 20 3v13.200a3.200 3.200 0 1 1-2-3V7.500l-7 1.600v9.100a3.200 3.200 0 1 1-2-3z"/>',
    "minimize": f'<path {_STROKE} d="M5 12h14"/>',
    "maximize": f'<rect {_STROKE} x="5" y="5" width="14" height="14" rx="2"/>',
    "close": f'<path {_STROKE} d="M6 6l12 12M18 6 6 18"/>',
}


def pixmap(name: str, color: str = "#e8f0ff", size: int = 24) -> QPixmap:
    body = _PATHS[name].replace("{c}", color)
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">{body}</svg>'
    image = QPixmap(size * 2, size * 2)
    image.fill(Qt.transparent)
    painter = QPainter(image)
    QSvgRenderer(QByteArray(svg.encode())).render(painter)
    painter.end()
    image.setDevicePixelRatio(2)
    return image


def icon(name: str, color: str = "#e8f0ff") -> QIcon:
    return QIcon(pixmap(name, color, 32))


def app_pixmap(size: int = 256) -> QPixmap:
    image = QPixmap(size, size)
    image.fill(Qt.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.Antialiasing)
    gradient = QLinearGradient(0, 0, size, size)
    gradient.setColorAt(0, QColor("#b06cff"))
    gradient.setColorAt(1, QColor("#0a8cff"))
    painter.setPen(Qt.NoPen)
    painter.setBrush(gradient)
    painter.drawEllipse(QRectF(0, 0, size, size))
    note = pixmap("note", "#ffffff", 64)
    painter.drawPixmap(QRectF(size * .2, size * .2, size * .6, size * .6), note,
                       QRectF(note.rect()))
    painter.end()
    return image
