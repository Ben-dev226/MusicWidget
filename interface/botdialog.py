"""Recherche et ajout de titres via le bot inline configuré par l'utilisateur."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QLabel, QLineEdit, QListWidget, QListWidgetItem,
                               QPushButton, QVBoxLayout)

from interface import theme

DATA = Qt.UserRole


class BotDialog(QDialog):
    def __init__(self, app):
        super().__init__()
        self.app = app
        self.bot = app.botsearch
        self.setWindowTitle("Ajouter des titres via votre bot")
        self.setStyleSheet(theme.WINDOW)
        self.resize(560, 560)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 18)
        layout.setSpacing(10)
        self.heading = QLabel()
        self.heading.setObjectName("h2")
        layout.addWidget(self.heading)
        self.query = QLineEdit(placeholderText="Titre, artiste… puis Entrée")
        self.query.setObjectName("search")
        self.query.returnPressed.connect(self.search)
        layout.addWidget(self.query)
        self.list = QListWidget()
        self.list.itemDoubleClicked.connect(lambda _: self.add())
        layout.addWidget(self.list, 1)
        self.status = QLabel()
        self.status.setObjectName("muted")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        add = QPushButton("Ajouter au canal")
        add.setObjectName("primary")
        add.setAutoDefault(False)
        add.clicked.connect(lambda _=False: self.add())
        layout.addWidget(add)
        self.bot.results.connect(self.show_results)
        self.bot.error.connect(self.status.setText)
        self.bot.added.connect(lambda title: self.status.setText(f"« {title} » envoyé dans le "
                                                                 "canal ; il apparaîtra dans la "
                                                                 "bibliothèque dans un instant."))

    def open_dialog(self):
        self.heading.setText(f"Bot : @{self.bot.username}" if self.bot.username else "Aucun bot")
        self.status.setText("" if self.bot.username else
                            "Indiquez le nom du bot dans Réglages → Bot de recherche.")
        self.show()
        self.raise_()
        self.activateWindow()
        self.query.setFocus()

    def search(self):
        self.status.setText("Recherche…")
        self.list.clear()
        self.bot.search(self.query.text())

    def show_results(self, items):
        self.list.clear()
        for item in items:
            row = QListWidgetItem(f"{item['title']}\n{item['subtitle']}".strip())
            row.setData(DATA, item)
            self.list.addItem(row)
        self.status.setText("" if items else "Aucun résultat.")

    def add(self):
        item = self.list.currentItem()
        if item:
            self.status.setText("Envoi…")
            self.bot.add(item.data(DATA))
