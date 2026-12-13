"""Lecture progressive : petit serveur HTTP local qui sert le fichier en cours
de téléchargement. Il n'écoute que sur 127.0.0.1 et exige un jeton aléatoire.

Le fichier est rouvert à chaque bloc : sous Windows, garder un descripteur
ouvert empêcherait TDLib de renommer le fichier à la fin du téléchargement.
"""
import secrets
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

CHUNK = 64 * 1024
STALL_TIMEOUT = 60.0


class StreamState:
    """État partagé entre le thread Qt (écriture) et le serveur (lecture)."""

    def __init__(self, size: int, mime: str):
        self.lock = threading.Lock()
        self.size = size
        self.mime = mime or "audio/mpeg"
        self.path = ""
        self.available = 0          # octets contigus depuis le début
        self.failed = False

    def update(self, path: str, available: int):
        with self.lock:
            self.path = path
            self.available = max(0, min(available, self.size))

    def snapshot(self):
        with self.lock:
            return self.path, self.available, self.failed

    def fail(self):
        with self.lock:
            self.failed = True


def parse_range(header: str, size: int):
    """Renvoie (début, fin incluse), None si plage absente, ou False si invalide."""
    if not header or not header.startswith("bytes="):
        return None
    start_text, _, end_text = header[6:].split(",")[0].partition("-")
    try:
        if not start_text:
            start, end = max(0, size - int(end_text)), size - 1
        else:
            start = int(start_text)
            end = min(int(end_text), size - 1) if end_text else size - 1
    except ValueError:
        return False
    return (start, end) if 0 <= start <= end else False


class _Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def do_HEAD(self):
        self._serve(body=False)

    def do_GET(self):
        self._serve(body=True)

    def _serve(self, body: bool):
        state = self.server.streams.get(self.path.lstrip("/"))
        if state is None:
            self.send_error(404)
            return
        wanted = parse_range(self.headers.get("Range", ""), state.size)
        if wanted is False:
            self.send_response(416)
            self.send_header("Content-Range", f"bytes */{state.size}")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        start, end = wanted or (0, state.size - 1)
        self.send_response(206 if wanted else 200)
        self.send_header("Content-Type", state.mime)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(end - start + 1))
        if wanted:
            self.send_header("Content-Range", f"bytes {start}-{end}/{state.size}")
        self.end_headers()
        if not body:
            return
        position = start
        last_progress = time.monotonic()
        try:
            while position <= end:
                path, available, failed = state.snapshot()
                if failed or self.server.stopping:
                    break
                if available > position and path:
                    try:
                        with open(path, "rb") as handle:
                            handle.seek(position)
                            data = handle.read(min(CHUNK, available - position, end - position + 1))
                    except OSError:
                        data = b""        # renommage en cours : on réessaie
                    if data:
                        self.wfile.write(data)
                        position += len(data)
                        last_progress = time.monotonic()
                        continue
                if time.monotonic() - last_progress > STALL_TIMEOUT:
                    break
                time.sleep(0.1)
        except (BrokenPipeError, ConnectionError):
            return
        if position <= end:
            self.close_connection = True


class StreamServer:
    def __init__(self):
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        self.httpd.daemon_threads = True
        self.httpd.streams = {}
        self.httpd.stopping = False
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    def register(self, state: StreamState) -> str:
        token = secrets.token_urlsafe(16)
        self.httpd.streams = {token: state}      # un seul flux actif à la fois
        return f"http://127.0.0.1:{self.httpd.server_address[1]}/{token}"

    def close(self):
        self.httpd.stopping = True
        self.httpd.shutdown()
        self.httpd.server_close()
