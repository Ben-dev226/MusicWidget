"""Point d'entrée de MusicWidget."""
import argparse
import logging
import sys

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication

from core import windows
from core.paths import data_dir
from core.version import APP_NAME, APP_VERSION

INSTANCE_NAME = "MusicWidget-instance"


def already_running() -> bool:
    socket = QLocalSocket()
    socket.connectToServer(INSTANCE_NAME)
    if socket.waitForConnected(500):
        socket.write(b"show")
        socket.waitForBytesWritten(500)
        return True
    return False


def main() -> int:
    parser = argparse.ArgumentParser(prog=APP_NAME)
    parser.add_argument("--tray", action="store_true", help="démarrer réduit")
    parser.add_argument("--smoke-test", action="store_true", help="autotest puis quitter")
    parser.add_argument("--smoke-log", help="fichier de compte rendu de l'autotest")
    args = parser.parse_args()

    if args.smoke_test:
        from core.smoke import run
        return run(args.smoke_log)

    logging.basicConfig(filename=data_dir() / "musicwidget.log", level=logging.WARNING,
                        format="%(asctime)s %(levelname)s %(message)s")
    sys.excepthook = lambda *info: logging.error("Erreur non gérée", exc_info=info)

    application = QApplication(sys.argv)
    application.setApplicationName(APP_NAME)
    application.setApplicationVersion(APP_VERSION)
    application.setQuitOnLastWindowClosed(False)
    if already_running():
        return 0
    windows.create_mutex()

    from core.app import MusicWidgetApp
    from interface import icons
    application.setWindowIcon(QIcon(icons.app_pixmap(256)))
    app = MusicWidgetApp()

    server = QLocalServer()
    QLocalServer.removeServer(INSTANCE_NAME)
    server.listen(INSTANCE_NAME)

    def on_second_instance():
        socket = server.nextPendingConnection()
        socket.disconnected.connect(socket.deleteLater)
        app.restore_windows()

    server.newConnection.connect(on_second_instance)
    # Arrêt / redémarrage de Windows : aucune boîte de dialogue, sauvegarde immédiate (§8.3).
    application.commitDataRequest.connect(
        lambda _: (app.shutdown(), application.quit()), Qt.DirectConnection)
    application.aboutToQuit.connect(app.shutdown)

    app.start(in_tray=args.tray)
    return application.exec()


if __name__ == "__main__":
    sys.exit(main())
