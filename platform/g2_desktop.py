"""Windows desktop host. Only the original Windows profile can open a workspace."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import tempfile
import threading
import time
from contextlib import contextmanager

from g2_admin import default_base, load_identity, protect


def package_path(name):
    if str(name).startswith(("//", "\\\\")):
        raise ValueError("请选择本机文件")
    path = Path(name).resolve(strict=True)
    if (str(path).startswith("\\\\") or path.suffix.lower() != ".yanji"
            or not path.is_file() or ":" in path.name):
        raise ValueError("请选择本机 .yanji 文件")
    return path


def register():
    """Claim an unused extension only after an explicit --register."""
    import winreg
    extension, prog = ".yanji", "Yanji.G2.Package"
    for hive, name in (
        (winreg.HKEY_CLASSES_ROOT, extension),
        (winreg.HKEY_CLASSES_ROOT, prog),
        (winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Explorer\FileExts\.yanji\UserChoice"),
    ):
        try:
            with winreg.OpenKey(hive, name):
                raise FileExistsError("已有关联，未更改配置")
        except FileNotFoundError:
            pass
    exe = Path(sys.executable)
    if getattr(sys, "frozen", False):
        args = [str(exe)]
    else:
        launcher = exe.with_name("pythonw.exe")
        args = [str(launcher if launcher.exists() else exe), str(Path(__file__).resolve())]
    command = subprocess.list2cmdline(args) + ' -- "%1"'
    for name, value in ((prog + r"\shell\open\command", command), (extension, prog)):
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, "Software\\Classes\\" + name) as key:
            winreg.SetValueEx(key, "", 0, winreg.REG_SZ, value)


class Instance:
    """A workspace file lock with a per-launch, DPAPI protected inbox."""

    def __init__(self, root, actor):
        self.root = root
        self.actor = actor
        self.marker = root / ".g2-owner"
        self.session = secrets.token_hex(16)
        self.primary = False

    def __enter__(self):
        import msvcrt
        self.handle = (self.root / ".g2-lock").open("a+b")
        self.handle.seek(0)
        try:
            msvcrt.locking(self.handle.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            self.handle.close()
            return self
        try:
            self.primary = True
            self.inbox = self.root / (".g2-" + self.session)
            self.inbox.mkdir()
            tmp = self.inbox / "owner"
            tmp.write_bytes(protect(json.dumps([self.actor, self.session]).encode()))
            tmp.replace(self.marker)
            return self
        except BaseException:
            self.handle.close()
            raise

    def __exit__(self, *_):
        if self.primary:
            try:
                self.marker.unlink(missing_ok=True)
                for msg in self.inbox.glob("*.msg"):
                    msg.unlink(missing_ok=True)
                self.inbox.rmdir()
            finally:
                self.handle.close()

    def send(self, package):
        import re
        deadline = time.monotonic() + 10
        while not self.marker.is_file():
            if time.monotonic() >= deadline:
                raise TimeoutError("等待工作区超时")
            time.sleep(.05)
        actor, session = json.loads(protect(self.marker.read_bytes(), True))
        if actor != self.actor or not re.fullmatch("[0-9a-f]{32}", session):
            raise PermissionError("工作区不匹配")
        inbox = self.root / (".g2-" + session)
        if inbox.resolve() != inbox:
            raise PermissionError("无效的工作区目录")
        message = [actor, session, str(package) if package else None]
        msg = inbox / (secrets.token_hex(16) + ".msg")
        tmp = msg.with_suffix(".tmp")
        try:
            tmp.write_bytes(protect(json.dumps(message).encode()))
            tmp.replace(msg)
            while msg.exists():
                if time.monotonic() >= deadline:
                    raise TimeoutError("未收到工作区响应")
                time.sleep(.05)
        finally:
            tmp.unlink(missing_ok=True)
            msg.unlink(missing_ok=True)

    def poll(self, pending):
        activated = False
        for msg in self.inbox.glob("*.msg"):
            try:
                if msg.is_symlink() or msg.stat().st_size > 256 * 1024:
                    continue
                actor, session, name = json.loads(protect(msg.read_bytes(), True))
                if actor != self.actor or session != self.session:
                    continue
                if name:
                    pending.put_nowait(package_path(name))
                activated = True
                msg.unlink()
            except (ValueError, OSError):
                continue
        return activated


@contextmanager
def serve(app):
    import uvicorn
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        # pythonw.exe and windowed builds do not have stdout/stderr streams.
        config = uvicorn.Config(app, log_config=None, proxy_headers=False, access_log=False,
                                log_level="error", ws="none", timeout_graceful_shutdown=5)
        server = uvicorn.Server(config)
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        try:
            deadline = time.monotonic() + 10
            while not server.started:
                if not thread.is_alive() or time.monotonic() > deadline:
                    raise RuntimeError("本机服务启动失败")
                time.sleep(.03)
            yield f"http://127.0.0.1:{sock.getsockname()[1]}"
        finally:
            server.should_exit = True
            thread.join(timeout=8)


def _close_guard(window, core, force):
    """Cancel FormClosing, then await the page without blocking its UI thread."""
    from System.Windows.Forms import Timer
    form = window.native
    timer = Timer()
    timer.Interval = 125
    pending = None
    started = 0
    key = None
    title = form.Text

    def finish(ok):
        timer.Stop()
        if force.is_set():
            return
        if ok:
            force.set()
            form.Close()
        else:
            form.webview.Enabled = True
            form.Text = title + " · 保存未完成，请检查后重试关闭"
            form.webview.Focus()

    def closing():
        nonlocal pending, started, key
        if force.is_set():
            return True
        if timer.Enabled:
            return False
        key = "__yanjiClose_" + secrets.token_hex(12)
        started = time.monotonic()
        form.Text = title + " · 正在保存"
        form.webview.Enabled = False
        try:
            pending = core.ExecuteScriptAsync(f"""
                (() => {{
                    const k = '{key}';
                    window[k] = 0;
                    Promise.resolve().then(() => typeof window.__yanjiFlush === 'function'
                        ? window.__yanjiFlush() : true)
                      .then(ok => window[k] = ok === true ? 1 : -1, () => window[k] = -1);
                    return 0;
                }})()
            """)
            timer.Start()
        except Exception:
            finish(False)
        return False

    def tick(*_):
        nonlocal pending
        if force.is_set() or time.monotonic() - started > 12:
            finish(False)
            return
        if not pending.IsCompleted:
            return
        try:
            state = pending.Result
            if state == "0":
                pending = core.ExecuteScriptAsync(f"window['{key}']")
            else:
                finish(state == "1")
        except Exception:
            finish(False)

    def lost(*_):
        force.set()
        timer.Stop()
        form.Hide()
        form.Close()

    timer.Tick += tick
    window.events.closing += closing
    core.ProcessFailed += lost


def secure_window(window, origin, url, force=None):
    """Load only a blank document until the WebView2 policies are installed."""
    force = force or threading.Event()
    def configure():
        import webview
        form = window.native
        if webview.renderer != "edgechromium":
            form.Close()
            return

        def navigate(_, args):
            if not str(args.Uri).startswith(origin + "/"):
                args.Cancel = True

        def block_popup(_, args):
            args.Handled = True

        def resource(sender, args):
            if not str(args.Request.Uri).startswith((origin + "/", "blob:" + origin + "/", "data:")):
                args.Response = sender.Environment.CreateWebResourceResponse(
                    None, 403, "Forbidden", "Content-Type: text/plain"
                )

        def setup(sender, args):
            try:
                if not args.IsSuccess:
                    form.Close()
                    return
                core = sender.CoreWebView2
                core.NewWindowRequested -= form.browser.on_new_window_request
                core.NewWindowRequested += block_popup
                core.NavigationStarting += navigate
                core.WebResourceRequested += resource
                core.Settings.AreHostObjectsAllowed = False
                core.Settings.IsPasswordAutosaveEnabled = False
                core.Settings.IsGeneralAutofillEnabled = False
                sender.AllowExternalDrop = False
                _close_guard(window, core, force)
                core.Navigate(url)
            except Exception:
                force.set()
                form.Close()
                raise

        form.webview.CoreWebView2InitializationCompleted += setup
    window.events.before_show += configure


def run(root, package=None):
    import webview
    from g2_api import create_app

    root = root.resolve(strict=True)
    identity = load_identity(root)
    with Instance(root, identity.actor) as instance:
        if not instance.primary:
            instance.send(package)
            return
        token = secrets.token_urlsafe(32)
        app = create_app(root, token, package)
        from g3_recovery import reconcile
        reconcile(app.state.service)
        app.state.service.desktop_backup = True
        webview.settings["ALLOW_DOWNLOADS"] = False
        webview.settings["ALLOW_FILE_URLS"] = False
        webview.settings["OPEN_EXTERNAL_LINKS_IN_BROWSER"] = False
        with serve(app) as origin, tempfile.TemporaryDirectory(prefix="yanji-", ignore_cleanup_errors=True) as profile:
            title = "研集 · " + ("任务准备与接收" if identity.role == "studio" else "企业标注")
            window = webview.create_window(title, html="<html></html>", width=1280, height=800,
                                           min_size=(640, 480))
            force = threading.Event()
            secure_window(window, origin, origin + "/#token=" + token, force)

            def watch():
                while not window.events.closed.wait(.25):
                    if force.is_set():
                        return
                    try:
                        identity.check(root)
                        if instance.poll(app.state.pending):
                            window.restore()
                            window.show()
                    except Exception:
                        force.set()
                        window.hide()
                        window.destroy()
                        return

            webview.start(watch, gui="edgechromium", storage_path=profile, private_mode=True)


def main():
    parser = argparse.ArgumentParser(description="研集 G2 离线标注")
    parser.add_argument("package", nargs="?")
    space = parser.add_mutually_exclusive_group()
    space.add_argument("--root", type=Path)
    space.add_argument("--studio", action="store_true")
    space.add_argument("--register", action="store_true")
    args = parser.parse_args()
    if args.register:
        if args.package:
            parser.error("注册关联不可同时打开文件")
        register()
        return
    root = args.root or (default_base() / ("studio" if args.studio else "enterprise"))
    run(root, package_path(args.package) if args.package else None)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, "无法启动或注册。请核对授权、文件关联和 WebView2 运行环境。", "研集", 16)
        raise SystemExit(1)
