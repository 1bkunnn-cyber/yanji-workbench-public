"""Opt-in Windows WebView2 N01. Run with the G2 venv after npm run build."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time

from g3_benchmark import ROOT, seed, version

DEST = ROOT.parent / "验收产物/G4-desktop"
PROBE = """
(() => {
  const item = document.querySelector('.recent button:not(:disabled)')
  if (item && item.querySelector('b').textContent === 'N01 synthetic' && !window.__opened) {
    window.__opened = true
    item.click()
  }
  const input = document.querySelector('aside.right textarea[placeholder="这里做了什么？为什么这样处理？"]')
  if (!input || input.disabled || input.readOnly || !input.offsetWidth || !window.__yanjiFlush) return null
  input.focus()
  return document.activeElement === input ? navigator.userAgent : null
})()
"""


def child(root, started, action):
    import webview
    from g2_desktop import run

    original = webview.start
    result = {}

    def inspect():
        window = webview.windows[0]
        try:
            if not window.events.loaded.wait(30) or webview.renderer != "edgechromium":
                raise RuntimeError("WebView2 unavailable")
            for _ in range(600):
                agent = window.evaluate_js(PROBE)
                if agent:
                    if action == "write":
                        window.evaluate_js("""(() => {
                            const input = document.activeElement
                            input.value = 'G4 synthetic draft'
                            input.dispatchEvent(new Event('input', { bubbles: true }))
                        })()""")
                    if action == "read" and window.evaluate_js("document.activeElement.value") != "G4 synthetic draft":
                        raise RuntimeError("Draft was not restored after immediate close")
                    result.update(cold_ms=round((time.perf_counter_ns() - started) / 1e6, 2),
                                  renderer=webview.renderer, agent=agent)
                    break
                time.sleep(.05)
        finally:
            window.destroy()

    def instrument(watch, **options):
        def observe():
            threading.Thread(target=watch, daemon=True).start()
            inspect()
        original(observe, **options)

    webview.start = instrument
    run(root)
    if not result or (root / ".g2-owner").exists():
        raise RuntimeError("Desktop did not become editable or shut down cleanly")
    print(json.dumps(result))


def launch(root, action):
    proc = subprocess.run([sys.executable, "-B", __file__, root / "enterprise",
                           str(time.perf_counter_ns()), action], capture_output=True, timeout=65)
    if proc.returncode:
        print(proc.stderr.decode(errors="replace")[-1800:])
        raise SystemExit(1)
    return json.loads(proc.stdout.splitlines()[-1])


def draft_roundtrip():
    from g2_admin import demo
    from test_g2_flow import Side
    with tempfile.TemporaryDirectory(dir=DEST) as temp:
        root = Path(temp)
        demo(root)
        side = Side(root / "enterprise")
        side.post("projects", 201, label="N01 synthetic", nature="synthetic", mode="open",
                  category="测试", background="Synthetic", instruction="N01", questions=[])
        launch(root, "write")
        launch(root, "read")


def time_recovery(root):
    from g2_backup import restore
    from g2_commands import Service
    from g3_recovery import daily

    times = {}
    for label in ("daily", "recheck"):
        service = Service(root / "enterprise")
        start = time.perf_counter()
        daily(service)
        times[label] = round(time.perf_counter() - start, 3)
    archive, = (root / "enterprise-daily").iterdir()
    start = time.perf_counter()
    status = restore(root / "enterprise", archive, root / "isolated")
    times["restore"] = round(time.perf_counter() - start, 3)
    if not status["locked"] or status["reconciliation_required"]:
        raise RuntimeError("Restored state differs from synthetic source")
    return times


def main():
    DEST.mkdir(parents=True, exist_ok=True)
    report = DEST / time.strftime("desktop-%Y%m%d-%H%M%S.json")
    results = dict(build=version(), segments=10000, files=1000, size=1 << 30, runs=[], passed=False)
    with tempfile.TemporaryDirectory(dir=DEST) as temp:
        root = Path(temp)
        seed(root)
        results["seconds"] = time_recovery(root)
        print(results["seconds"], flush=True)
        for _ in range(10):
            row = launch(root, "focus")
            results["runs"].append(row)
            print(row, flush=True)
            report.write_text(json.dumps(results, indent=2), encoding="utf8")
        draft_roundtrip()
        results["small_draft_roundtrip"] = True
        results["max_ms"] = max(r["cold_ms"] for r in results["runs"])
        results["unchanged"] = results["build"] == version()
        results["passed"] = results["unchanged"] and results["max_ms"] <= 10000
        report.write_text(json.dumps(results, indent=2), encoding="utf8")
        if not results["passed"]:
            raise SystemExit(1)


if __name__ == "__main__":
    if len(sys.argv) == 4:
        workspace = Path(sys.argv[1]).resolve(strict=True)
        if workspace.parent.parent != DEST.resolve() or workspace.name != "enterprise":
            raise ValueError("Synthetic fixture required")
        child(workspace, int(sys.argv[2]), sys.argv[3])
    else:
        main()
