"""Authentification (§3.1) et liste des canaux (§3.2)."""
import base64
import os
import platform

from PySide6.QtCore import QObject, Signal

from core import secrets
from core.paths import sub_dir
from core.version import APP_VERSION


class TelegramSession(QObject):
    # states: need_credentials, need_phone, need_code, need_password, ready, logged_out, closed
    state_changed = Signal(str, str)
    error = Signal(str)

    def __init__(self, client_factory, db, parent=None):
        super().__init__(parent)
        self.client_factory = client_factory
        self.db = db
        self.client = None
        self.state = "need_credentials"
        self.channels: dict[int, str] = {}
        self._chats: dict[int, dict] = {}

    @property
    def ready(self) -> bool:
        return self.state == "ready"

    def credentials(self) -> tuple[int, str]:
        api_id = self.db.get("api_id", 0)
        return api_id, secrets.unprotect(self.db.get("api_hash", ""))

    def set_credentials(self, api_id: int, api_hash: str):
        self.db.set("api_id", api_id)
        self.db.set("api_hash", secrets.protect(api_hash))
        if self.client is not None and self.state == "need_credentials":
            self._send_parameters()
        else:
            self.start()

    def start(self):
        api_id, api_hash = self.credentials()
        if not api_id or not api_hash:
            self._set_state("need_credentials")
            return
        if self.client is not None and not self.client.closed:
            return
        self.client = self.client_factory()
        self.client.update.connect(self.on_update)
        self.client.start()

    def _database_key(self) -> str:
        key = secrets.unprotect(self.db.get("tdlib_key", ""))
        if not key:
            key = base64.b64encode(os.urandom(32)).decode()
            self.db.set("tdlib_key", secrets.protect(key))
        return key

    def _send_parameters(self):
        api_id, api_hash = self.credentials()
        self.client.send({
            "@type": "setTdlibParameters",
            "database_directory": str(sub_dir("tdlib")),
            "files_directory": str(sub_dir("cache")),
            "database_encryption_key": self._database_key(),
            "use_file_database": True,
            "use_chat_info_database": True,
            "use_message_database": True,
            "use_secret_chats": False,
            "api_id": api_id,
            "api_hash": api_hash,
            "system_language_code": "fr",
            "device_model": "PC",
            "system_version": f"{platform.system()} {platform.release()}",
            "application_version": APP_VERSION,
        }, self._check)

    def _check(self, reply: dict):
        if reply.get("@type") == "error":
            self.error.emit(translate_error(reply.get("message", "")))

    def reset_credentials(self):
        """Revient à la saisie de api_id / api_hash (identifiants erronés)."""
        client, self.client = self.client, None
        if client:
            client.update.disconnect(self.on_update)
            client.close()
        self.db.set("api_hash", "")
        self._set_state("need_credentials")

    def submit_phone(self, phone: str):
        self.client.send({"@type": "setAuthenticationPhoneNumber",
                          "phone_number": phone.strip()}, self._check)

    def submit_code(self, code: str):
        self.client.send({"@type": "checkAuthenticationCode", "code": code.strip()}, self._check)

    def submit_password(self, password: str):
        self.client.send({"@type": "checkAuthenticationPassword", "password": password},
                         self._check)

    def log_out(self):
        if self.client:
            self.client.send({"@type": "logOut"}, self._check)

    def on_update(self, event: dict):
        kind = event.get("@type")
        if kind == "updateAuthorizationState":
            self._on_auth(event["authorization_state"])
        elif kind == "updateNewChat":
            chat = event["chat"]
            self._chats[chat["id"]] = chat
            chat_type = chat.get("type", {})
            if chat_type.get("@type") == "chatTypeSupergroup" and chat_type.get("is_channel"):
                self.channels[chat["id"]] = chat.get("title", str(chat["id"]))
        elif kind == "updateChatTitle" and event["chat_id"] in self.channels:
            self.channels[event["chat_id"]] = event["title"]

    def _on_auth(self, auth: dict):
        kind = auth["@type"]
        if kind == "authorizationStateWaitTdlibParameters":
            self._send_parameters()
        elif kind == "authorizationStateWaitPhoneNumber":
            self._set_state("need_phone")
        elif kind == "authorizationStateWaitCode":
            self._set_state("need_code")
        elif kind == "authorizationStateWaitPassword":
            self._set_state("need_password", auth.get("password_hint", ""))
        elif kind == "authorizationStateReady":
            self._set_state("ready")
        elif kind == "authorizationStateLoggingOut":
            self._set_state("logged_out")
        elif kind == "authorizationStateClosed":
            was_logged_out = self.state == "logged_out"
            self.client = None
            self.channels.clear()
            self._set_state("closed")
            if was_logged_out:
                self.start()
        elif kind in ("authorizationStateWaitEmailAddress", "authorizationStateWaitEmailCode",
                      "authorizationStateWaitRegistration",
                      "authorizationStateWaitPremiumPurchase"):
            self.error.emit("Telegram demande une étape non prise en charge (e-mail ou "
                            "inscription). Terminez-la dans l'application officielle.")

    def _set_state(self, state: str, detail: str = ""):
        self.state = state
        self.state_changed.emit(state, detail)

    def load_channels(self, done):
        """Charge toutes les listes de discussions puis appelle done(canaux)."""
        lists = [{"@type": "chatListMain"}, {"@type": "chatListArchive"}]

        def step(reply=None):
            if reply is not None and reply.get("@type") == "error":
                lists.pop(0)        # 404 = tout est chargé
            if not lists or not self.client:
                done(dict(sorted(self.channels.items(), key=lambda kv: kv[1].lower())))
                return
            self.client.send({"@type": "loadChats", "chat_list": lists[0], "limit": 100}, step)

        step()


def translate_error(message: str) -> str:
    known = {
        "PHONE_NUMBER_INVALID": "Numéro de téléphone invalide (format international : +33…).",
        "PHONE_CODE_INVALID": "Code incorrect.",
        "PHONE_CODE_EXPIRED": "Code expiré.",
        "PASSWORD_HASH_INVALID": "Mot de passe incorrect.",
        "API_ID_INVALID": "api_id / api_hash invalides.",
    }
    if message.startswith("Too Many Requests"):
        return "Trop de tentatives : Telegram demande de patienter. " + message
    return known.get(message, f"Erreur Telegram : {message}")
