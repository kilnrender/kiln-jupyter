"""Serve local datasets and in-memory arrays to the notebook's browser over 127.0.0.1.

Each dataset gets a random token in its URL, and only files inside the dataset are served,
so other web pages open in the browser can't guess their way to local files.
"""

import http.server
import pathlib
import re
import secrets
import threading
import urllib.parse

_datasets: dict = {}  # token -> dataset path, or a store with .name and .get(key)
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

    def _resolve(self):
        """The requested file's path, its bytes for an in-memory store, or None."""
        # /<token>/<dataset name>/<path inside the dataset>
        parts = urllib.parse.unquote(urllib.parse.urlsplit(self.path).path).split("/", 3)
        if len(parts) < 4:
            return None
        root = _datasets.get(parts[1])
        if root is None or parts[2] != root.name:
            return None
        if not isinstance(root, pathlib.Path):
            return root.get(parts[3])
        file = (root / parts[3]).resolve()
        return file if file.is_relative_to(root) and file.is_file() else None

    def _serve(self, body):
        source = self._resolve()
        if source is None:
            return self._head(404, 0)
        size = len(source) if isinstance(source, bytes) else source.stat().st_size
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
        if isinstance(source, bytes):
            self.wfile.write(source[start : end + 1])
            return
        with open(source, "rb") as f:
            f.seek(start)
            while length > 0:
                chunk = f.read(min(length, 1 << 20))
                if not chunk:
                    break
                self.wfile.write(chunk)
                length -= len(chunk)

    def log_message(self, *args):
        pass


def _register(dataset, token=None) -> str:
    global _server
    with _lock:
        if _server is None:
            _server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
            threading.Thread(target=_server.serve_forever, daemon=True).start()
        token = token or secrets.token_urlsafe(16)
        _datasets[token] = dataset
    return f"http://127.0.0.1:{_server.server_port}/{token}/{urllib.parse.quote(dataset.name)}"


def local_url(path) -> str:
    """URL under which the browser can read the local dataset at ``path``."""
    root = pathlib.Path(path).expanduser().resolve()
    if not root.exists():
        raise FileNotFoundError(f"No such dataset: {path}")
    return _register(root, next((t for t, p in _datasets.items() if p == root), None))


def store_url(store) -> str:
    """URL under which the browser can read an in-memory store; stop serving it with :func:`release`."""
    return _register(store)


def release(url) -> None:
    """Stop serving the in-memory store at ``url`` and let its memory go."""
    if not isinstance(url, str):
        return
    parts = urllib.parse.urlsplit(url).path.split("/")
    with _lock:
        if len(parts) > 1 and not isinstance(_datasets.get(parts[1]), (pathlib.Path, type(None))):
            del _datasets[parts[1]]
