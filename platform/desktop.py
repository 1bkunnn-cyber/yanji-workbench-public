"""Windows desktop entry point for the local workbench."""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import sys
import threading
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox
from urllib.request import urlopen
import webbrowser

from local_server import LocalServer

import app as webapp


CANDIDATE = (Path(__file__).resolve().parent / "candidate.txt").is_file()
USER_FOLDER = "YanjiCandidate063" if CANDIDATE else "YanjiWorkbench"


def _config_file() -> Path | None:
    local = os.environ.get("LOCALAPPDATA")
    if not local:
        return None
    return Path(local) / USER_FOLDER / "config.json"


def load_saved_data_dir() -> Path | None:
    cfg = _config_file()
    if not cfg or not cfg.is_file():
        return None
    try:
        raw = json.loads(cfg.read_text(encoding="utf-8"))
        val = str(raw.get("data_dir") or "").strip()
        return Path(val).expanduser().resolve() if val else None
    except Exception:
        return None


def save_data_dir(target: Path) -> Path:
    resolved = target.expanduser().resolve()
    cfg = _config_file()
    if cfg:
        cfg.parent.mkdir(parents=True, exist_ok=True)
        cfg.write_text(json.dumps({"data_dir": str(resolved)}, ensure_ascii=False, indent=2), encoding="utf-8")
    return resolved


def data_directory() -> Path:
    override = os.environ.get("HAIER_PLATFORM_DATA")
    if override:
        return Path(override).expanduser().resolve()
    saved = load_saved_data_dir()
    if saved is not None:
        return saved
    local = os.environ.get("LOCALAPPDATA")
    if not local:
        raise RuntimeError("无法确定 Windows 用户数据目录。")
    return Path(local) / USER_FOLDER / "data"


def resolve_icon_path() -> Path | None:
    roots = []
    if getattr(sys, "_MEIPASS", None):
        roots.append(Path(sys._MEIPASS))
    roots.append(Path(__file__).resolve().parent)
    for root in roots:
        cand = root / "static" / "yanji.ico"
        if cand.is_file():
            return cand
    return None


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
    root.geometry("500x245")
    root.resizable(False, False)
    icon_path = resolve_icon_path()
    if icon_path:
        try:
            root.iconbitmap(str(icon_path))
        except Exception:
            pass
    try:
        # First-run friendly drive picker when no env override or saved config exists yet.
        if not os.environ.get("HAIER_PLATFORM_DATA") and load_saved_data_dir() is None:
            default_dir = data_directory()
            if not (default_dir / "workspace.sqlite").exists():
                choose_other = messagebox.askyesno(
                    "选择资料存放位置",
                    f"首次启动默认资料目录位于：\n{default_dir}\n\n为避免占用 C 盘空间，是否现在选择 D 盘或其他目录作为资料库？",
                    parent=root,
                )
                if choose_other:
                    picked = filedialog.askdirectory(title="选择研集资料存放目录（推荐 D 盘或数据盘）", parent=root)
                    if picked:
                        save_data_dir(Path(picked))

        data = data_directory()
        marker = identity(data)
        port = int(os.environ.get("YANJI_DESKTOP_PORT", "8895" if CANDIDATE else "8898"))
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

        server = LocalServer(flask_app, port)
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()

        def close() -> None:
            server.shutdown()
            flask_app.extensions["processor"].shutdown()
            root.destroy()

        def open_data_folder() -> None:
            try:
                os.startfile(str(data))  # type: ignore[attr-defined]
            except Exception:
                messagebox.showinfo("资料目录", str(data), parent=root)

        def change_data_dir() -> None:
            picked = filedialog.askdirectory(title="选择新的资料存放目录（推荐 D 盘或数据盘）", initialdir=str(data), parent=root)
            if not picked:
                return
            saved = save_data_dir(Path(picked))
            messagebox.showinfo(
                "已保存新资料目录",
                f"新资料目录已设置为：\n{saved}\n\n请点击“退出平台”后重新双击桌面图标启动，即会切换到新目录（原目录数据保持不动）。",
                parent=root,
            )

        root.protocol("WM_DELETE_WINDOW", close)
        tk.Label(root, text="研集工作台正在运行", font=("Microsoft YaHei UI", 15, "bold"), fg="#0f252d").pack(pady=(18, 6))
        tk.Label(root, text="资料保存在本机。关闭此窗口将退出平台。", font=("Microsoft YaHei UI", 9), fg="#526570").pack()
        tk.Label(root, text=f"当前资料目录：{data}", font=("Microsoft YaHei UI", 9), fg="#0b6e7c", wraplength=460).pack(pady=(10, 4))

        buttons = tk.Frame(root)
        buttons.pack(pady=(12, 6))
        tk.Button(buttons, text="打开平台", width=13, command=lambda: webbrowser.open(url)).pack(side="left", padx=6)
        tk.Button(buttons, text="更改资料目录", width=13, command=change_data_dir).pack(side="left", padx=6)
        tk.Button(buttons, text="打开目录", width=10, command=open_data_folder).pack(side="left", padx=6)
        tk.Button(buttons, text="退出平台", width=10, command=close).pack(side="left", padx=6)
        root.after(300, lambda: webbrowser.open(url))
        root.mainloop()
    except Exception as exc:
        messagebox.showerror("研集无法启动", f"{exc}\n\n请联系平台维护人员，并保留本机资料目录。", parent=root)
        root.destroy()


if __name__ == "__main__":
    main()
