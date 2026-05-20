#!/usr/bin/env python3
import http.server
import shutil
import socketserver
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUTPUT = ROOT / "output"
CHROME = Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
PORT = 8765

FILES = [
    "01-depth-analysis.png",
    "02-pinyin-meaning.png",
    "03-example-usage.png",
    "04-origin-story.png",
    "05-share-long-image.png",
    "06-search-methods.png",
]

PLATFORMS = {
    "iphone": {
        "html": "app-store-preview.html",
        "output": OUTPUT / "iPhone",
        "width": 1320,
        "height": 2868,
    },
    "ipad": {
        "html": "app-store-preview-ipad.html",
        "output": OUTPUT / "iPad",
        "width": 2064,
        "height": 2752,
    },
}


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format, *args):
        pass


class ReusableTCPServer(socketserver.TCPServer):
    allow_reuse_address = True


def start_server():
    handler = lambda *args, **kwargs: QuietHandler(*args, directory=str(ROOT), **kwargs)
    server = ReusableTCPServer(("127.0.0.1", PORT), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server


def export_one(platform, index, filename):
    output_path = platform["output"] / filename
    output_path.unlink(missing_ok=True)
    profile = Path(tempfile.mkdtemp(prefix="idiom-chrome-"))
    url = f"http://127.0.0.1:{PORT}/{platform['html']}?export={index}"

    cmd = [
        str(CHROME),
        "--headless=new",
        "--disable-gpu",
        "--disable-background-networking",
        "--disable-component-update",
        "--disable-sync",
        "--hide-scrollbars",
        "--no-first-run",
        "--no-default-browser-check",
        f"--user-data-dir={profile}",
        f"--window-size={platform['width']},{platform['height']}",
        "--force-device-scale-factor=1",
        "--run-all-compositor-stages-before-draw",
        "--virtual-time-budget=5000",
        f"--screenshot={output_path}",
        url,
    ]

    proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    deadline = time.monotonic() + 20
    try:
        while proc.poll() is None and time.monotonic() < deadline:
            if output_path.exists() and output_path.stat().st_size > 0:
                proc.terminate()
                break
            time.sleep(0.25)

        try:
            proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()

        if not output_path.exists() or output_path.stat().st_size == 0:
            raise RuntimeError(f"Chrome did not write {output_path}")
        if proc.returncode not in (0, -15) and time.monotonic() < deadline:
            raise subprocess.CalledProcessError(proc.returncode, cmd)
    finally:
        shutil.rmtree(profile, ignore_errors=True)

    print(f"Wrote {output_path.relative_to(ROOT)}")


def main():
    platform_name = sys.argv[1].lower() if len(sys.argv) > 1 else "iphone"
    if platform_name not in PLATFORMS:
        choices = ", ".join(sorted(PLATFORMS))
        raise SystemExit(f"Unknown platform '{platform_name}'. Use one of: {choices}")

    if not CHROME.exists():
        raise SystemExit(f"Chrome not found: {CHROME}")

    platform = PLATFORMS[platform_name]
    platform["output"].mkdir(parents=True, exist_ok=True)
    server = start_server()
    time.sleep(0.2)
    try:
        for index, filename in enumerate(FILES):
            export_one(platform, index, filename)
    finally:
        server.shutdown()
        server.server_close()


if __name__ == "__main__":
    main()
