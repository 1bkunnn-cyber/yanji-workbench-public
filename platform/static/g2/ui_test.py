"""Run after npm run build, using the G2 Python environment and local Edge."""
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Thread
import time

import uvicorn

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from g2_admin import demo, demo_multi
from g2_api import create_app


def main(multi=False, suite=None):
    servers = []
    urls = []
    with TemporaryDirectory(prefix="g2-ui-") as temp:
        base = Path(temp)
        (demo_multi if multi else demo)(base)
        try:
            roles = ("studio", "enterprise", "enterprise2") if multi else ("studio", "enterprise")
            for role in roles:
                token = secrets.token_urlsafe(32)
                sock = socket.socket()
                sock.bind(("127.0.0.1", 0))
                urls.append(f"http://127.0.0.1:{sock.getsockname()[1]}/#token={token}")
                server = uvicorn.Server(uvicorn.Config(create_app(base / role, token), log_level="error"))
                thread = Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
                servers.append((server, thread, sock))
                thread.start()
                for _ in range(100):
                    if server.started:
                        break
                    time.sleep(.05)
                assert server.started
            env = dict(os.environ, G2_STUDIO=urls[0], G2_ENTERPRISE=urls[1],
                       G3_SECOND=urls[2] if multi else "")
            if not multi and env.get("YANJI_SOFFICE"):
                sys.path.insert(0, str(HERE.parents[1] / "tests"))
                from test_g3_office import sample
                env["G3_OFFICE_SAMPLE"] = str(sample(base).rename(base / "sample.docx"))
            subprocess.run(["node", suite or ("multi_test.mjs" if multi else "ui_test.mjs")], cwd=HERE,
                           check=True, timeout=180, env=env)
        finally:
            for server, thread, sock in servers:
                server.should_exit = True
                thread.join(8)
                sock.close()


if __name__ == "__main__":
    main()
    main(multi=True)
    main(suite="increment_test.mjs")
    from g3_model import blender_path
    if blender_path():
        main(suite="model_test.mjs")
