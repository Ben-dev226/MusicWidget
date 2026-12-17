"""Feuilles de style (les couleurs variables sont peintes par interface.design)."""
from interface import design

ACCENT = design.DEFAULT_ACCENT
TEXT = design.TEXT
MUTED = design.MUTED
D = design

# Widgets flottants (le fond est peint par le code).
FLOATING = f"""
QWidget {{ color: {D.TEXT}; font-family: {D.FONT}; }}
QLabel {{ background: transparent; }}
QLineEdit {{ background: transparent; border: none; padding: 4px; selection-background-color: {ACCENT}; }}
QMenu {{ background: #121a3a; border: 1px solid {D.BORDER}; padding: 6px; }}
QMenu::item {{ padding: 7px 26px 7px 14px; border-radius: 6px; }}
QMenu::item:selected {{ background: #1f4f9c; }}
QMenu::item:disabled {{ color: {D.FAINT}; }}
QMenu::separator {{ height: 1px; background: {D.BORDER}; margin: 5px 8px; }}
QToolTip {{ background: #121a3a; color: {D.TEXT}; border: 1px solid {D.BORDER}; padding: 4px 8px; }}
"""

# Fenêtres classiques : bibliothèque, éditeur, connexion.
WINDOW = f"""
* {{ color: {D.TEXT}; font-family: {D.FONT}; font-size: 10pt; }}
#window, QDialog, QMessageBox {{ background: qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 #0e1636, stop:1 {D.BG}); }}
QLabel {{ background: transparent; }}
QLabel#muted {{ color: {D.MUTED}; }}
QLabel#h1 {{ font-size: 24pt; font-weight: 700; }}
QLabel#h2 {{ font-size: 13pt; font-weight: 600; }}
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox {{ background: {D.SURFACE_2}; border: 1px solid {D.BORDER};
    border-radius: 10px; padding: 7px 11px; selection-background-color: {ACCENT}; min-height: 20px; }}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus {{ border-color: {ACCENT}; }}
QLineEdit#search {{ border-radius: 18px; padding: 8px 16px; background: rgba(255,255,255,16); border: 1px solid rgba(255,255,255,30); }}
QComboBox::drop-down {{ border: none; width: 26px; }}
QComboBox QAbstractItemView {{ background: {D.SURFACE}; border: 1px solid {D.BORDER}; outline: 0;
    selection-background-color: #1f4f9c; padding: 4px; }}
QSpinBox::up-button, QSpinBox::down-button {{ width: 0; }}
QPushButton {{ background: rgba(255,255,255,18); border: 1px solid rgba(255,255,255,34);
    border-radius: 10px; padding: 8px 18px; font-weight: 500; }}
QPushButton:hover {{ background: rgba(255,255,255,34); }}
QPushButton:pressed {{ background: rgba(255,255,255,48); }}
QPushButton:disabled {{ color: {D.FAINT}; }}
QPushButton#primary, QPushButton:default {{ background: {ACCENT}; border: none; color: #04101f; font-weight: 700; }}
QPushButton#primary:hover, QPushButton:default:hover {{ background: #5ab3ff; }}
QPushButton#flat {{ background: transparent; border: none; color: {D.MUTED}; }}
QPushButton#flat:hover {{ background: rgba(255,255,255,20); color: {D.TEXT}; }}
QPushButton#nav {{ text-align: left; background: transparent; border: none; border-radius: 12px;
    padding: 11px 16px; font-weight: 600; color: {D.MUTED}; }}
QPushButton#nav:hover {{ background: rgba(255,255,255,18); color: {D.TEXT}; }}
QPushButton#nav:checked {{ background: rgba(47,155,255,52); color: white; }}
QScrollBar:vertical {{ background: transparent; width: 12px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: rgba(255,255,255,46); border-radius: 4px; min-height: 36px; margin: 0 2px; }}
QScrollBar::handle:vertical:hover {{ background: rgba(255,255,255,86); }}
QScrollBar:horizontal {{ background: transparent; height: 12px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: rgba(255,255,255,46); border-radius: 4px; min-width: 36px; margin: 2px 0; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QAbstractScrollArea {{ background: transparent; border: none; }}
QTableView, QListView, QListWidget, QTreeWidget, QTableWidget {{ background: transparent; border: none; outline: 0;
    alternate-background-color: rgba(255,255,255,6); selection-background-color: rgba(47,155,255,70); }}
QTableWidget {{ background: {D.SURFACE}; border: 1px solid {D.BORDER}; border-radius: 12px; gridline-color: rgba(255,255,255,14); }}
QTreeWidget::item {{ padding: 7px 8px; border-radius: 10px; margin: 1px 4px; color: {D.MUTED}; }}
QTreeWidget::item:hover {{ background: rgba(255,255,255,16); color: {D.TEXT}; }}
QTreeWidget::item:selected {{ background: rgba(47,155,255,60); color: white; }}
QTreeWidget::branch {{ background: transparent; }}
QListWidget::item {{ padding: 8px 10px; border-radius: 10px; margin: 1px 0; }}
QListWidget::item:hover {{ background: rgba(255,255,255,16); }}
QListWidget::item:selected {{ background: rgba(47,155,255,60); }}
QHeaderView {{ background: transparent; }}
QTableCornerButton::section {{ background: transparent; border: none; }}
QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {{ width: 0; }}
QHeaderView::section {{ background: transparent; border: none; border-bottom: 1px solid rgba(255,255,255,22);
    color: {D.FAINT}; padding: 8px 10px; font-size: 8.5pt; font-weight: 600; }}
QGroupBox {{ background: rgba(255,255,255,10); border: 1px solid rgba(255,255,255,24); border-radius: 18px;
    margin-top: 26px; padding: 22px 18px 14px 18px; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 14px; padding: 0 8px; color: {D.TEXT}; font-weight: 700; font-size: 11pt; }}
QSlider::groove:horizontal {{ height: 4px; background: rgba(255,255,255,46); border-radius: 2px; }}
QSlider::sub-page:horizontal {{ background: {ACCENT}; border-radius: 2px; }}
QSlider::handle:horizontal {{ background: white; width: 14px; margin: -5px 0; border-radius: 7px; }}
QFrame#sidebar {{ background: rgba(255,255,255,8); border-right: 1px solid rgba(255,255,255,20); }}
QFrame#nowbar {{ background: rgba(8,12,30,235); border-top: 1px solid rgba(255,255,255,26); }}
QToolTip {{ background: {D.SURFACE}; color: {D.TEXT}; border: 1px solid {D.BORDER}; padding: 4px 8px; }}
QMenu {{ background: {D.SURFACE}; border: 1px solid {D.BORDER}; padding: 6px; }}
QMenu::item {{ padding: 7px 26px 7px 14px; border-radius: 6px; }}
QMenu::item:selected {{ background: #1f4f9c; }}
QMenu::separator {{ height: 1px; background: {D.BORDER}; margin: 5px 8px; }}
QSplitter::handle {{ background: transparent; }}
"""
