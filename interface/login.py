"""Assistant de connexion : identifiants API, téléphone, code, 2FA, canal."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QLabel, QLineEdit, QListWidget, QListWidgetItem,
                               QPushButton, QStackedWidget, QVBoxLayout, QWidget)

from interface import theme


class LoginDialog(QDialog):
    def __init__(self, app):
        super().__init__()
        self.app = app
        self.session = app.session
        self.setWindowTitle("MusicWidget — Connexion Telegram")
        self.setStyleSheet(theme.WINDOW)
        self.resize(480, 400)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 20)
        layout.setSpacing(10)
        title = QLabel("Connexion Telegram")
        title.setObjectName("h1")
        title.setStyleSheet("font-size: 18pt;")
        layout.addWidget(title)
        self.stack = QStackedWidget()
        layout.addWidget(self.stack)
        self.error = QLabel()
        self.error.setStyleSheet("color:#ff8080;")
        self.error.setWordWrap(True)
        layout.addWidget(self.error)
        self.pages = {}

        intro = ('Créez vos identifiants sur <a style="color:#8cc8ff" '
                 'href="https://my.telegram.org">my.telegram.org</a> → « API development '
                 'tools », puis recopiez-les ici. Ils restent sur ce PC.')
        self.api_id, self.api_hash = self._page(
            "need_credentials", intro, [("api_id (chiffres)", False), ("api_hash", True)],
            self._submit_credentials)
        (self.phone,) = self._page("need_phone", "Numéro de téléphone (format international)",
                                   [("+33 6 12 34 56 78", False)],
                                   lambda: self.session.submit_phone(self.phone.text()))
        (self.code,) = self._page("need_code", "Code reçu dans Telegram (ou par SMS)",
                                  [("12345", False)],
                                  lambda: self.session.submit_code(self.code.text()))
        (self.password,) = self._page("need_password", "Mot de passe de vérification en deux "
                                      "étapes", [("Mot de passe", True)],
                                      lambda: self.session.submit_password(self.password.text()))
        self.hint = self.pages["need_password"].findChild(QLabel)
        back = QPushButton("Modifier api_id / api_hash")
        back.setObjectName("flat")
        back.setAutoDefault(False)
        back.clicked.connect(lambda _=False: self.session.reset_credentials())
        self.pages["need_phone"].layout().addWidget(back)

        channel_page = QWidget()
        inner = QVBoxLayout(channel_page)
        inner.addWidget(QLabel("Choisissez le canal qui contient votre musique"))
        self.channel_list = QListWidget()
        inner.addWidget(self.channel_list)
        choose = QPushButton("Utiliser ce canal")
        choose.setObjectName("primary")
        choose.clicked.connect(self._choose)
        self.channel_list.itemDoubleClicked.connect(lambda _: self._choose())
        inner.addWidget(choose)
        self.stack.addWidget(channel_page)
        self.pages["ready"] = channel_page

        waiting = QLabel("Connexion à Telegram…")
        waiting.setAlignment(Qt.AlignCenter)
        self.stack.addWidget(waiting)
        self.pages["waiting"] = waiting

        self.session.state_changed.connect(self.on_state)
        self.session.error.connect(self.error.setText)

    def _page(self, state, text, fields, submit):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 6, 0, 0)
        layout.setSpacing(12)
        label = QLabel(text)
        label.setWordWrap(True)
        label.setOpenExternalLinks(True)
        layout.addWidget(label)
        edits = []
        for placeholder, secret in fields:
            edit = QLineEdit(placeholderText=placeholder)
            if secret:
                edit.setEchoMode(QLineEdit.Password)
            edit.returnPressed.connect(submit)
            layout.addWidget(edit)
            edits.append(edit)
        ok = QPushButton("Continuer")
        ok.setObjectName("primary")
        ok.setCursor(Qt.PointingHandCursor)
        ok.setAutoDefault(False)
        ok.clicked.connect(lambda _=False: (self.error.clear(), submit()))
        layout.addWidget(ok)
        layout.addStretch()
        self.stack.addWidget(page)
        self.pages[state] = page
        return edits

    def _submit_credentials(self):
        api_id, api_hash = self.api_id.text().strip(), self.api_hash.text().strip()
        if not api_id.isdigit() or int(api_id) >= 2 ** 31 or len(api_hash) != 32:
            self.error.setText("api_id doit être un nombre et api_hash compter 32 caractères.")
            return
        self.session.set_credentials(int(api_id), api_hash)

    def on_state(self, state, detail=""):
        self.error.clear()
        self.stack.setCurrentWidget(self.pages.get(state, self.pages["waiting"]))
        if state == "need_password" and detail:
            self.hint.setText(f"Mot de passe de vérification en deux étapes (indice : {detail})")
        if state == "ready":
            self.password.clear()
            self.code.clear()
            self.channel_list.clear()
            self.session.load_channels(self._fill)

    def _fill(self, channels):
        self.channel_list.clear()
        for chat_id, title in channels.items():
            item = QListWidgetItem(title)
            item.setData(Qt.UserRole, chat_id)
            self.channel_list.addItem(item)
        if not channels:
            self.error.setText("Aucun canal trouvé sur ce compte.")

    def _choose(self):
        item = self.channel_list.currentItem()
        if item:
            self.app.select_channel(item.data(Qt.UserRole))
            self.accept()

    def open_current(self):
        self.on_state(self.session.state)
        self.show()
        self.raise_()
        self.activateWindow()
