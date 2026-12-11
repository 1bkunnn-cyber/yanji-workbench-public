import hashlib
import threading
from urllib.request import Request, urlopen

from flask import Flask, send_file

from local_server import LocalServer


def test_file_bytes_ranges_parallel_downloads_and_shutdown(tmp_path):
    from concurrent.futures import ThreadPoolExecutor

    content = bytes(range(256)) * 8192
    path = tmp_path / "binary.zip"
    path.write_bytes(content)
    app = Flask(__name__)

    @app.get("/file")
    def file():
        return send_file(path, as_attachment=True, conditional=True)

    server = LocalServer(app, 0)
    worker = threading.Thread(target=server.serve_forever)
    worker.start()
    url = f"http://127.0.0.1:{server.port}/file"

    def download(_):
        with urlopen(url, timeout=10) as response:
            assert int(response.headers["Content-Length"]) == len(content)
            return hashlib.sha256(response.read()).digest()

    try:
        with ThreadPoolExecutor(max_workers=4) as pool:
            assert list(pool.map(download, range(8))) == [hashlib.sha256(content).digest()] * 8
        with urlopen(Request(url, headers={"Range": "bytes=32768-49151"}), timeout=10) as response:
            assert response.status == 206
            assert response.read() == content[32768:49152]
    finally:
        server.shutdown()
        worker.join(timeout=10)
    assert not worker.is_alive()
    replacement = LocalServer(app, server.port)
    replacement.shutdown()
