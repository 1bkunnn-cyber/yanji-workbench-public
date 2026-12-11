"""Exercise the frozen Windows runtime in a NEW isolated directory; source Python is only the test driver."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from delivery_validation import validate_delivery


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--exe", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--version", default="0.6.2")
    parser.add_argument("--pdf", type=Path)
    parser.add_argument("--port", type=int, default=8899)
    args = parser.parse_args()
    root = args.output.resolve()
    assert not root.exists(), "Output must be a new disposable directory"
    assert args.exe.is_file() and 1024 <= args.port <= 65535
    with socket.socket() as probe:
        assert probe.connect_ex(("127.0.0.1", args.port)) != 0, "Port already occupied"
    root.mkdir(parents=True)
    data = root / "data"
    if args.pdf:
        pdf = args.pdf.read_bytes()
    else:
        import pymupdf
        doc = pymupdf.open()
        for n in range(22):
            page = doc.new_page()
            page.insert_text((40, 70), f"Synthetic offline installation fixture, page {n+1}. Not business evidence.")
        pdf = doc.tobytes()
        doc.close()
    env = os.environ.copy()
    env.update(HAIER_PLATFORM_DATA=str(data), YANJI_DESKTOP_PORT=str(args.port))
    windows = Path(os.environ["SYSTEMROOT"])
    env["PATH"] = os.pathsep.join(map(str, [windows / "System32", windows, windows / "System32/WindowsPowerShell/v1.0"]))
    startup = subprocess.STARTUPINFO()
    startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    startup.wShowWindow = 0
    process = subprocess.Popen([str(args.exe.resolve())], env=env, startupinfo=startup)
    base = f"http://127.0.0.1:{args.port}"
    token = ""
    report = {"passed": False, "expected_version": args.version, "kind": "frozen-runtime-smoke", "data": str(data)}

    def request(path, body=None, content_type="application/json"):
        headers = {"X-Workspace-Token": token}
        if body is not None:
            headers["Content-Type"] = content_type
            if isinstance(body, dict):
                body = json.dumps(body).encode("utf-8")
        with urlopen(Request(base + path, data=body, headers=headers), timeout=90) as response:
            return response.read()

    def api(path, body=None):
        return json.loads(request(path, body))

    try:
        for _ in range(120):
            try:
                health = api("/api/health")
                break
            except OSError:
                assert process.poll() is None, "Frozen runtime exited during startup"
                time.sleep(0.25)
        else:
            raise AssertionError("Frozen runtime did not start")
        assert health["version"] == args.version
        marker = hashlib.sha256(os.path.normcase(str(data.resolve())).encode()).hexdigest()
        assert api("/api/desktop-instance")["instance"] == marker
        state = api("/api/state")
        assert not state["packages"]
        token = state["csrf_token"]
        pid = api("/api/packages", {"name": "Isolated installation check"})["package"]["id"]
        boundary = "yanji-installed-check-boundary"
        body = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"files\"; filename=\"fixture.pdf\"\r\nContent-Type: application/pdf\r\n\r\n".encode() + pdf + f"\r\n--{boundary}--\r\n".encode())
        aid = json.loads(request(f"/api/packages/{pid}/files", body, f"multipart/form-data; boundary={boundary}"))["assets"][0]["id"]
        for _ in range(180):
            detail = api(f"/api/assets/{aid}")
            if len(detail["pages"]) == 22:
                break
            time.sleep(1)
        assert len(detail["pages"]) == 22
        assert hashlib.sha256(request(f"/api/assets/{aid}/original")).digest() == hashlib.sha256(pdf).digest()
        preview = api(f"/api/v04/packages/{pid}/export-preview", {"scope": "all", "originals": True, "dependency_mode": "include"})
        built = api(f"/api/v04/packages/{pid}/export", {"preview_id": preview["preview_id"], "snapshot_revision": preview["snapshot_revision"]})
        archive = root / "delivery.zip"
        archive.write_bytes(request(built["download_url"]))
        result = validate_delivery(archive)
        assert result["valid"], result
        assert built["manifest_summary"]["platform_version"] == args.version
        report.update(passed=True, pages=22, validation=result, executable_sha256=hashlib.sha256(args.exe.read_bytes()).hexdigest())
    finally:
        (root / "installed-smoke.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        if process.poll() is None:
            process.terminate()
            process.wait(timeout=15)
    print(json.dumps(report, ensure_ascii=False))


if __name__ == "__main__":
    main()
