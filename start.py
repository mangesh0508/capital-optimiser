"""Set up whatever is missing, then open the dashboard:  python start.py

First run: about 5 minutes and an internet connection. Later runs start in seconds.
  --rebuild      recalculate everything from the saved downloads (do this after changing config.yaml)
  --refresh      download the market data again, then recalculate everything
  --build-only   prepare everything but do not start the server
  --port 8001    use another port        --no-browser   do not open a browser window

Uses only Python's standard library, because it runs before anything is installed.
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
NAME = "Capital optimiser API"


def stop(message):
    sys.exit(f"\n{message}")


def run(what, *command):
    print(f"\n--- {what}", flush=True)
    if subprocess.run([str(c) for c in command], cwd=ROOT).returncode:
        stop(f"Stopped: '{what}' failed. The reason is in the lines above; fix it and run start.py again.")


# ---------- Python packages ----------
def venv_python(root=ROOT):
    return root / (".venv/Scripts/python.exe" if os.name == "nt" else ".venv/bin/python")


def fingerprint(path):
    return hashlib.sha256(path.read_text(encoding="utf-8").encode()).hexdigest()      # same for LF and CRLF files


def packages_current(root=ROOT):
    stamp = root / ".venv/installed.txt"
    return venv_python(root).exists() and stamp.exists() and stamp.read_text() == fingerprint(root / "requirements.txt")


def install_packages():
    if packages_current():
        return
    if not venv_python().exists():
        run("Create the Python environment", sys.executable, "-m", "venv", ROOT / ".venv")
    run("Install Python packages", venv_python(), "-m", "pip", "install", "-q", "--disable-pip-version-check", "-r", "requirements.txt")
    (ROOT / ".venv/installed.txt").write_text(fingerprint(ROOT / "requirements.txt"))


# ---------- data and calculations ----------
def data_complete():
    code = "import sys; sys.path.insert(0, 'src'); from warehouse import is_complete; sys.exit(0 if is_complete() else 1)"
    return subprocess.run([venv_python(), "-c", code], cwd=ROOT, stderr=subprocess.DEVNULL).returncode == 0


def build_data(refresh):
    run("Market data and the simulated bank", venv_python(), "run_data.py", *(["--refresh"] if refresh else []))
    run("Valuation, capital and the optimiser", venv_python(), "run_calc.py")
    run("The same calculations at 13 dates", venv_python(), "run_history.py")


# ---------- web pages ----------
def pages_current(root=ROOT):
    built = root / "web/dist/index.html"
    if not built.exists():
        return False
    sources = [p for p in (root / "web/src").rglob("*") if p.is_file()] + [root / "web/index.html", root / "web/package-lock.json"]
    return max(p.stat().st_mtime for p in sources) <= built.stat().st_mtime


def node_ok(version):
    """Vite 8 needs Node 20.19 or later in version 20, or 22.12 and up."""
    found = re.match(r"v(\d+)\.(\d+)", version)
    if not found:
        return False
    major, minor = map(int, found.groups())
    return (major == 20 and minor >= 19) or (major == 22 and minor >= 12) or major > 22


def build_pages():
    if pages_current():
        return
    node, npm = shutil.which("node"), shutil.which("npm")
    version = subprocess.run([node, "-v"], capture_output=True, text=True).stdout.strip() if node else ""
    if not npm or not node_ok(version):
        stop(f"The web pages need Node.js 22.12 or later ({f'found {version}' if version else 'not found'}). Install it from https://nodejs.org, then run start.py again.")
    lock, installed = ROOT / "web/package-lock.json", ROOT / "web/node_modules/.package-lock.json"
    if not installed.exists() or installed.stat().st_mtime < lock.stat().st_mtime:
        run("Install web packages", npm, "--prefix", "web", "ci", "--include=dev", "--no-audit", "--no-fund")
    run("Build the web pages", npm, "--prefix", "web", "run", "build")


# ---------- the server ----------
def who_is_on(port):
    """'ours', 'other' or None (free)."""
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/openapi.json", timeout=3) as r:
            return "ours" if json.load(r)["info"]["title"] == NAME else "other"
    except urllib.error.HTTPError:
        return "other"
    except urllib.error.URLError as e:
        return None if isinstance(e.reason, ConnectionRefusedError) else "other"
    except (OSError, ValueError, KeyError, TypeError):
        return "other"


def open_when_ready(port):
    for _ in range(60):
        if who_is_on(port) == "ours":
            webbrowser.open(f"http://localhost:{port}")
            return
        time.sleep(0.5)


def serve(port, browser):
    print(f"\nDashboard: http://localhost:{port}    Press Ctrl+C to stop.", flush=True)
    if browser:
        threading.Thread(target=open_when_ready, args=(port,), daemon=True).start()
    server = subprocess.Popen([str(venv_python()), "run_api.py", "--port", str(port)], cwd=ROOT)
    try:
        sys.exit(server.wait())
    except KeyboardInterrupt:
        server.wait()


def main():
    ask = argparse.ArgumentParser(description="Set up whatever is missing, then open the dashboard.")
    ask.add_argument("--rebuild", action="store_true", help="recalculate everything (after changing config.yaml)")
    ask.add_argument("--refresh", action="store_true", help="download the market data again, then recalculate")
    ask.add_argument("--build-only", action="store_true", help="prepare everything but do not start the server")
    ask.add_argument("--port", type=int, default=8000)
    ask.add_argument("--no-browser", action="store_true")
    a = ask.parse_args()
    if sys.version_info < (3, 12):
        stop(f"This project needs Python 3.12 or later; this is {sys.version.split()[0]}.")

    holder = None if a.build_only else who_is_on(a.port)
    if holder == "other":
        stop(f"Another program is using port {a.port}. Try: python start.py --port {a.port + 1}")
    if holder == "ours" and not (a.rebuild or a.refresh):
        print(f"The dashboard is already running: http://localhost:{a.port}")
        if not a.no_browser:
            webbrowser.open(f"http://localhost:{a.port}")
        return
    if holder == "ours":
        stop("The dashboard is running and holds the data file open. Stop it (Ctrl+C in its window), then try again.")

    install_packages()
    if a.rebuild or a.refresh or not data_complete():
        build_data(a.refresh)
    elif (ROOT / "config.yaml").stat().st_mtime > (ROOT / "data/warehouse.duckdb").stat().st_mtime:
        print("\nNote: config.yaml changed after the last calculation. Use --rebuild to apply it.")
    build_pages()
    if a.build_only:
        print("\nReady. Start the dashboard with: python start.py")
    else:
        serve(a.port, not a.no_browser)


if __name__ == "__main__":
    main()
