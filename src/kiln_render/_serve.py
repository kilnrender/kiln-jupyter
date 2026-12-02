"""Serve local datasets to the notebook's browser over 127.0.0.1.

Each dataset gets a random token in its URL, and only files inside the dataset are served,
so other web pages open in the browser can't guess their way to local files.
"""

import http.server
import pathlib
import re
import secrets
import threading
import urllib.parse

_datasets: dict = {}  # token -> dataset path
_server = None
_lock = threading.Lock()


class _Handler(http.server.BaseHTTPRequestHandler):
    def do_OPTIONS(self):
        self._head(204, 0)

    def do_HEAD(self):
        self._serve(body=False)

    def do_GET(self):
        self._serve(body=True)

    def _head(self, status, length, extra=()):
        self.send_response(status)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "*")
        self.send_header("Access-Control-Expose-Headers", "Content-Range, Content-Length")
        self.send_header("Content-Length", str(length))
        for name, value in extra:
            self.send_header(name, value)
        self.end_headers()

    def _file(self):
        # /<token>/<dataset name>/<path inside the dataset>
        parts = urllib.parse.unquote(urllib.parse.urlsplit(self.path).path).split("/", 3)
        if len(parts) < 4:
            return None
        root = _datasets.get(parts[1])
        if root is None or parts[2] != root.name:
            return None
        file = (root / parts[3]).resolve()
        return file if file.is_relative_to(root) and file.is_file() else None

    def _serve(self, body):
        file = self._file()
        if file is None:
            return self._head(404, 0)
        size = file.stat().st_size
        start, end, status, extra = 0, size - 1, 200, []
        match = re.fullmatch(r"bytes=(\d*)-(\d*)", self.headers.get("Range", ""))
        if match and (match[1] or match[2]):
            if match[1]:
                start, end = int(match[1]), min(int(match[2] or size - 1), size - 1)
            else:
                start = max(0, size - int(match[2]))
            if start > end:
                return self._head(416, 0, [("Content-Range", f"bytes */{size}")])
            status, extra = 206, [("Content-Range", f"bytes {start}-{end}/{size}")]
        length = end - start + 1
        self._head(status, length, [("Content-Type", "application/octet-stream"), *extra])
        if not body:
            return
        with open(file, "rb") as f:
            f.seek(start)
            while length > 0:
                chunk = f.read(min(length, 1 << 20))
                if not chunk:
                    break
                self.wfile.write(chunk)
                length -= len(chunk)

    def log_message(self, *args):
        pass


def local_url(path) -> str:
    """URL under which the browser can read the local dataset at ``path``."""
    global _server
    root = pathlib.Path(path).expanduser().resolve()
    if not root.exists():
        raise FileNotFoundError(f"No such dataset: {path}")
    with _lock:
        if _server is None:
            _server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
            threading.Thread(target=_server.serve_forever, daemon=True).start()
        token = next((t for t, p in _datasets.items() if p == root), None) or secrets.token_urlsafe(16)
        _datasets[token] = root
    return f"http://127.0.0.1:{_server.server_port}/{token}/{urllib.parse.quote(root.name)}"
