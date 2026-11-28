"""Windows desktop entry point for the local workbench."""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import threading
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import messagebox
from urllib.request import urlopen
import webbrowser

from werkzeug.serving import make_server

import app as webapp


def data_directory() -> Path:
    override = os.environ.get("HAIER_PLATFORM_DATA")
    if override:
        return Path(override).expanduser().resolve()
    local = os.environ.get("LOCALAPPDATA")
    if not local:
        raise RuntimeError("无法确定 Windows 用户数据目录。")
    return Path(local) / "YanjiWorkbench" / "data"


def identity(path: Path) -> str:
    return hashlib.sha256(os.path.normcase(str(path.resolve())).encode("utf-8")).hexdigest()


def backup_database(data: Path) -> None:
    source = data / "workspace.sqlite"
    if not source.exists():
        return
    backups = data / "backups"
    backups.mkdir(parents=True, exist_ok=True)
    target = backups / f"desktop-start-{datetime.now():%Y%m%d-%H%M%S-%f}.sqlite"
    with sqlite3.connect(source) as src, sqlite3.connect(target) as dst:
        src.backup(dst)


def existing_instance(url: str, marker: str) -> bool:
    try:
        with urlopen(url + "api/desktop-instance", timeout=1) as response:
            return json.load(response).get("instance") == marker
    except Exception:
        return False


def main() -> None:
    root = tk.Tk()
    root.title("研集 · 工业设计资料工作台")
    root.geometry("430x190")
    root.resizable(False, False)
    try:
        data = data_directory()
        marker = identity(data)
        port = int(os.environ.get("YANJI_DESKTOP_PORT", "8898"))
        if not 1 <= port <= 65535:
            raise ValueError("端口无效")
        url = f"http://127.0.0.1:{port}/"
        if existing_instance(url, marker):
            webbrowser.open(url)
            root.destroy()
            return
        # Claim the port before touching the data; a different service must never be mistaken for this installation.
        import socket
        with socket.socket() as probe:
            probe.settimeout(1)
            if probe.connect_ex(("127.0.0.1", port)) == 0:
                raise RuntimeError(f"本机端口 {port} 已被其他程序占用。请关闭占用端口的程序后重试。")
        data.mkdir(parents=True, exist_ok=True)
        backup_database(data)
        os.environ["HAIER_PLATFORM_DATA"] = str(data)
        os.environ["ENABLE_SUPPLY_V04"] = "1"
        flask_app = webapp.create_app()

        @flask_app.get("/api/desktop-instance")
        def desktop_instance():
            return {"instance": marker}

        server = make_server("127.0.0.1", port, flask_app, threaded=True)
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()

        def close() -> None:
            server.shutdown()
            flask_app.extensions["processor"].shutdown()
            root.destroy()

        root.protocol("WM_DELETE_WINDOW", close)
        tk.Label(root, text="研集工作台正在运行", font=("Microsoft YaHei UI", 15, "bold")).pack(pady=(20, 8))
        tk.Label(root, text="资料保存在本机。关闭此窗口将退出平台。", font=("Microsoft YaHei UI", 9)).pack()
        buttons = tk.Frame(root)
        buttons.pack(pady=20)
        tk.Button(buttons, text="打开平台", width=14, command=lambda: webbrowser.open(url)).pack(side="left", padx=8)
        tk.Button(buttons, text="退出平台", width=14, command=close).pack(side="left", padx=8)
        root.after(300, lambda: webbrowser.open(url))
        root.mainloop()
    except Exception as exc:
        messagebox.showerror("研集无法启动", f"{exc}\n\n请联系平台维护人员，并保留本机资料目录。", parent=root)
        root.destroy()


if __name__ == "__main__":
    main()
