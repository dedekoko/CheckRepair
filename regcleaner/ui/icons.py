"""Coloured (multi-tone) SVG icons, defined once and shared by every page.

Each icon is a small inline SVG so the program ships no image files and the
icons stay crisp at any DPI.
"""

from __future__ import annotations

from functools import lru_cache

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

_SVG = {
    "scan": '<circle cx="10" cy="10" r="6.5" fill="#CCE4F7" stroke="#0078D4" stroke-width="2.2"/>'
            '<path d="M15 15l6 6" stroke="#005A9E" stroke-width="3" stroke-linecap="round"/>'
            '<path d="M7 9.5a3 3 0 0 1 3-3" stroke="#fff" stroke-width="1.6" fill="none" stroke-linecap="round"/>',
    "package": '<path d="M12 2l9 5v10l-9 5-9-5V7z" fill="#FFC283"/>'
               '<path d="M12 12l9-5v10l-9 5z" fill="#F7630C"/><path d="M12 12L3 7l9-5 9 5z" fill="#FFD9B0"/>'
               '<path d="M7.5 4.5l9 5" stroke="#CA5010" stroke-width="1.5"/>',
    "rocket": '<path d="M12 2c4 2 6 6 5 11l-2 3H9l-2-3C6 8 8 4 12 2z" fill="#E6E6E6" stroke="#8A8A8A" stroke-width=".8"/>'
              '<circle cx="12" cy="9" r="2.2" fill="#0078D4"/><path d="M7 13l-3 4 4-1zM17 13l3 4-4-1z" fill="#E81123"/>'
              '<path d="M10 17h4l-1 4h-2z" fill="#FF8C00"/>',
    "link": '<rect x="2" y="8" width="11" height="8" rx="4" fill="none" stroke="#00B7C3" stroke-width="2.4"/>'
            '<rect x="11" y="8" width="11" height="8" rx="4" fill="none" stroke="#038387" stroke-width="2.4"/>',
    "document": '<path d="M5 2h9l5 5v15H5z" fill="#E8DAFF"/><path d="M14 2v5h5" fill="#B4A0FF"/>'
                '<path d="M8 12h8M8 15h8M8 18h5" stroke="#8764B8" stroke-width="1.6" stroke-linecap="round"/>',
    "puzzle": '<path d="M4 7h4a2 2 0 1 1 4 0h4v4a2 2 0 1 1 0 4v5H4z" fill="#10893E"/>'
              '<path d="M4 7h4a2 2 0 1 1 4 0h4v4H4z" fill="#6CCB5F"/>',
    "folder": '<path d="M2 6a2 2 0 0 1 2-2h5l2 2h9a2 2 0 0 1 2 2v1H2z" fill="#E8A500"/>'
              '<path d="M2 9h20v9a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2z" fill="#FFCE3D"/>',
    "eraser": '<path d="M14 3l7 7-9 9H7l-4-4z" fill="#FF8BCB"/><path d="M3 15l5-5 7 7-2 2H7z" fill="#E3008C"/>'
              '<path d="M12 21h9" stroke="#8A8A8A" stroke-width="1.6" stroke-linecap="round"/>',
    "key": '<circle cx="8" cy="12" r="5" fill="#FFB900" stroke="#CA5010" stroke-width="1.5"/>'
           '<circle cx="8" cy="12" r="1.8" fill="#fff"/><path d="M13 12h9v3M18 12v3" stroke="#CA5010" stroke-width="2.2"/>',
    "shield": '<path d="M12 2l8 3v6c0 5-3.5 9-8 11-4.5-2-8-6-8-11V5z" fill="#6CCB5F"/>'
              '<path d="M12 2l8 3v6c0 5-3.5 9-8 11z" fill="#10893E"/>'
              '<path d="M8 12l3 3 5-6" stroke="#fff" stroke-width="2" fill="none" stroke-linecap="round"/>',
    "settings": '<path d="M12 1.5l2 2.6 3.2-.6.6 3.2 2.7 1.9-1.6 2.9 1.6 2.9-2.7 1.9-.6 3.2-3.2-.6-2 2.6-2-2.6-3.2.6-.6-3.2-2.7-1.9L4.6 12 3 9.1l2.7-1.9.6-3.2 3.2.6z" fill="#69797E"/>'
                '<circle cx="12" cy="12" r="3.6" fill="#0078D4" stroke="#fff" stroke-width="1.2"/>',
    "info": '<circle cx="12" cy="12" r="10" fill="#0078D4"/><circle cx="12" cy="7.5" r="1.4" fill="#fff"/>'
            '<path d="M12 11v6.5" stroke="#FFB900" stroke-width="2.4" stroke-linecap="round"/>',
    "wrench": '<path d="M20 6a5 5 0 0 1-7 5l-7 7a2 2 0 0 1-3-3l7-7a5 5 0 0 1 5-7l-3 3 1 3 3 1z" fill="#0078D4"/>'
              '<circle cx="5" cy="19" r="1" fill="#fff"/>',
    "restore": '<path d="M4 12a8 8 0 1 0 2.5-5.8" fill="none" stroke="#10893E" stroke-width="2.4" stroke-linecap="round"/>'
               '<path d="M3 3v6h6z" fill="#F7630C"/><path d="M12 8v4l3 2" stroke="#0078D4" stroke-width="2" fill="none" stroke-linecap="round"/>',
    "admin": '<path d="M12 2l8 3v6c0 5-3.5 9-8 11-4.5-2-8-6-8-11V5z" fill="#0078D4"/>'
             '<path d="M12 2v20c-4.5-2-8-6-8-11V5z" fill="#FFB900"/>',
    "check_all": '<rect x="3" y="3" width="18" height="18" rx="4" fill="#10893E"/>'
                 '<path d="M7 12l3.5 3.5L17 9" stroke="#fff" stroke-width="2.4" fill="none" stroke-linecap="round"/>',
    "check_none": '<rect x="3" y="3" width="18" height="18" rx="4" fill="none" stroke="#E81123" stroke-width="2.2"/>'
                  '<path d="M8 8l8 8M16 8l-8 8" stroke="#E81123" stroke-width="2" stroke-linecap="round"/>',
    "open_folder": '<path d="M2 6a2 2 0 0 1 2-2h5l2 2h7a2 2 0 0 1 2 2v2H2z" fill="#E8A500"/>'
                   '<path d="M2 10h20l-3 10H4a2 2 0 0 1-2-2z" fill="#FFCE3D"/><path d="M12 13v5M9.5 15.5L12 13l2.5 2.5" stroke="#0078D4" stroke-width="1.8" fill="none" stroke-linecap="round"/>',
    "warning": '<path d="M12 2l10 18H2z" fill="#FFB900"/><path d="M12 9v5" stroke="#1F1F1F" stroke-width="2.2" stroke-linecap="round"/>'
               '<circle cx="12" cy="17" r="1.3" fill="#1F1F1F"/>',
    "app": '<rect x="2" y="2" width="20" height="20" rx="5" fill="#0078D4"/>'
           '<path d="M7 7h6a3 3 0 0 1 0 6H7zM7 13v4M11 13l4 4" stroke="#fff" stroke-width="2.2" fill="none" stroke-linecap="round"/>'
           '<circle cx="18" cy="18" r="3.5" fill="#6CCB5F" stroke="#fff" stroke-width="1.2"/>',
}


def _svg_bytes(name: str) -> QByteArray:
    body = _SVG.get(name, _SVG["info"])
    return QByteArray(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">{body}</svg>'.encode())


@lru_cache(maxsize=None)
def pixmap(name: str, size: int = 20) -> QPixmap:
    """Render icon ``name`` to a transparent pixmap of ``size`` × ``size``."""
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    QSvgRenderer(_svg_bytes(name)).render(p, QRectF(0, 0, size, size))
    p.end()
    return pm


@lru_cache(maxsize=None)
def icon(name: str) -> QIcon:
    """Multi-resolution ``QIcon`` for buttons, list items and the window."""
    ic = QIcon()
    for s in (16, 20, 24, 32, 48, 256):
        ic.addPixmap(pixmap(name, s))
    return ic
