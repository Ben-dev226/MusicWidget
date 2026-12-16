ACCENT = "#1b95ff"
TEXT = "#eef3ff"
MUTED = "#a8b4d8"

# Widgets flottants (fond peint par le code).
FLOATING = f"""
QWidget {{ color: {TEXT}; font-family: "Segoe UI Variable Text", "Segoe UI", sans-serif; }}
QToolButton {{ border: none; background: transparent; border-radius: 8px; padding: 5px; }}
QToolButton:hover {{ background: rgba(255,255,255,28); }}
QToolButton:checked {{ background: rgba(27,149,255,60); }}
QToolButton#round {{ background: rgba(255,255,255,18); border: 1px solid rgba(255,255,255,30); }}
QToolButton#play {{ background: rgba(27,149,255,45); border: 2px solid {ACCENT}; }}
QSlider::groove:horizontal {{ height: 5px; background: rgba(255,255,255,45); border-radius: 2px; }}
QSlider::sub-page:horizontal {{ background: {ACCENT}; border-radius: 2px; }}
QSlider::handle:horizontal {{ background: white; width: 14px; margin: -5px 0; border-radius: 7px; }}
QLineEdit {{ background: transparent; border: none; padding: 4px; selection-background-color: {ACCENT}; }}
QMenu {{ background: #132050; border: 1px solid #3a5ab0; padding: 4px; }}
QMenu::item {{ padding: 6px 24px; border-radius: 4px; }}
QMenu::item:selected {{ background: {ACCENT}; }}
QToolTip {{ background: #132050; color: {TEXT}; border: 1px solid #3a5ab0; }}
"""

# Fenêtres classiques (bibliothèque, éditeur, connexion).
WINDOW = f"""
QWidget {{ background: #0f1634; color: {TEXT}; font-family: "Segoe UI", sans-serif; font-size: 10pt; }}
QLineEdit, QComboBox {{ background: #18224a; border: 1px solid #31447f;
    border-radius: 6px; padding: 6px; }}
QPushButton {{ background: #1d2a5c; border: 1px solid #3a5ab0; border-radius: 6px; padding: 6px 14px; }}
QPushButton:hover {{ background: #27397a; }}
QPushButton:default {{ background: {ACCENT}; border-color: {ACCENT}; }}
QPushButton:disabled {{ color: #6b76a0; }}
QTableView, QListWidget, QTableWidget, QTreeWidget {{ background: #131b40; alternate-background-color: #16204a;
    border: 1px solid #31447f; selection-background-color: #1c5fae; }}
QTreeWidget::item {{ padding: 3px 0; }}
QHeaderView::section {{ background: #18224a; border: none; padding: 6px; }}
QTabWidget::pane {{ border: 1px solid #31447f; }}
QTabBar::tab {{ padding: 8px 18px; background: #131b40; }}
QTabBar::tab:selected {{ background: #27397a; }}
QGroupBox {{ border: 1px solid #31447f; border-radius: 8px; margin-top: 12px; padding-top: 10px; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 10px; }}
QLabel {{ background: transparent; }}
"""
