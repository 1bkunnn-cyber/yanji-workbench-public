"""Loopback-only WSGI hosting shared by CLI and the Windows desktop launcher."""
from __future__ import annotations

import threading

from waitress import create_server, wasyncore


class LocalServer:
    def __init__(self, app, port: int):
        self._channels = {}
        self._server = create_server(app, host="127.0.0.1", port=port, threads=4, map=self._channels)
        self.port = int(self._server.effective_port)
        self._stop = threading.Event()
        self._finished = threading.Event()
        self._running = False

    def _close(self):
        self._server.task_dispatcher.shutdown()
        wasyncore.close_all(self._channels)
        self._finished.set()

    def serve_forever(self):
        self._running = True
        try:
            while not self._stop.is_set():
                wasyncore.loop(timeout=0.1, count=1, map=self._channels)
        finally:
            self._close()

    def shutdown(self):
        self._stop.set()
        if self._running:
            self._finished.wait()
        elif not self._finished.is_set():
            self._close()
