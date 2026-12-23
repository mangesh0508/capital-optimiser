"""start.py does only what is missing, and never treats a half-finished build as done."""
import http.server
import os
import sys
import threading
from pathlib import Path

import duckdb
import pytest

ROOT = Path(__file__).parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
import start  # noqa: E402
from warehouse import HISTORY_TABLES, is_complete  # noqa: E402


def test_a_half_finished_build_is_not_complete(tmp_path):
    db = tmp_path / "w.duckdb"
    assert not is_complete(db)
    needed = ["trades", "optimiser_frontier"] + [f"history_{t}" for t in HISTORY_TABLES]
    for i, name in enumerate(needed):
        with duckdb.connect(str(db)) as con:
            con.execute(f"CREATE TABLE {name} (x INT)")
        assert is_complete(db) == (i == len(needed) - 1), name
    assert is_complete()                                            # the real one


def test_packages_are_installed_again_only_when_the_list_changes(tmp_path):
    python = start.venv_python(tmp_path)
    python.parent.mkdir(parents=True)
    python.touch()
    wanted = tmp_path / "requirements.txt"
    wanted.write_text("a==1\n")
    assert not start.packages_current(tmp_path)
    (tmp_path / ".venv/installed.txt").write_text(start.fingerprint(wanted))
    assert start.packages_current(tmp_path)
    wanted.write_text("a==2\n")
    assert not start.packages_current(tmp_path)


def test_pages_are_rebuilt_when_a_source_file_is_newer(tmp_path):
    for name in ("web/src/App.tsx", "web/index.html", "web/package-lock.json", "web/dist/index.html"):
        p = tmp_path / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.touch()
        os.utime(p, (1000, 1000))
    assert start.pages_current(tmp_path)
    os.utime(tmp_path / "web/src/App.tsx", (2000, 2000))
    assert not start.pages_current(tmp_path)
    (tmp_path / "web/dist/index.html").unlink()
    assert not start.pages_current(tmp_path)


@pytest.mark.parametrize("version, ok", [("v26.13.1", True), ("v22.12.0", True), ("v22.11.0", False), ("v21.7.0", False),
                                         ("v20.19.0", True), ("v18.20.0", False), ("", False)])
def test_node_versions(version, ok):
    assert start.node_ok(version) == ok


def test_a_port_held_by_another_program_is_noticed():
    server = http.server.HTTPServer(("127.0.0.1", 0), http.server.BaseHTTPRequestHandler)      # answers every request with an error
    port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        assert start.who_is_on(port) == "other"
    finally:
        server.shutdown()
        server.server_close()
    assert start.who_is_on(port) is None
