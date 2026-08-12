"""Doubao-style external browser spawner (OPTIONAL / EXPERIMENTAL).

Spawns a real, separate browser process per account_id with a CDP debugging
port, mirroring doubao's `startExternalDebugBrowser` (main.js L755-774). Each
spawn is recorded in `<PROFILES_DIR>/registry.json` (pid / port / user_data_dir)
so the registry survives MCP-server restarts and can be probed/reaped on load.

NOTE (per plan §7): we intentionally do NOT pass `--load-extension` — there is no
known browser-skill extension unpacked directory on this machine, and bsk
takeover of an externally-spawned browser is unverified. v1 only returns the CDP
WebSocket URL for a midscene-style fallback (itself unverified).
"""

import json
import os
import socket
import subprocess
import threading
import time
import urllib.request

_HERE = os.path.dirname(os.path.abspath(__file__))
PROFILES_DIR = os.path.join(_HERE, "external-profiles")
REGISTRY_PATH = os.path.join(PROFILES_DIR, "registry.json")

_lock = threading.Lock()
_browsers: dict[str, dict] = {}


def _ensure_dirs():
    os.makedirs(PROFILES_DIR, exist_ok=True)


def _save_registry():
    _ensure_dirs()
    tmp = REGISTRY_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(_browsers, f, indent=2)
    os.replace(tmp, REGISTRY_PATH)


def _probe(port: int, timeout_ms: int = 12000) -> str | None:
    """Poll http://127.0.0.1:<port>/json/version; return webSocketDebuggerUrl if up."""
    deadline = time.time() + timeout_ms / 1000.0
    url = f"http://127.0.0.1:{port}/json/version"
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=1.5) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                return data.get("webSocketDebuggerUrl")
        except Exception:
            time.sleep(0.3)
    return None


def _free_port() -> int:
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def _detect_browser() -> str | None:
    env = os.environ.get("BROWSER_PATH")
    if env and os.path.isfile(env):
        return env
    found = None
    for name in ("msedge", "chrome", "chromium", "google-chrome"):
        found = shutil_which(name)
        if found:
            return found
    # Common Windows install locations
    prog = os.environ.get("ProgramFiles", "C:\\Program Files")
    progx86 = os.environ.get("ProgramFiles(x86)", "C:\\Program Files (x86)")
    candidates = [
        os.path.join(prog, "Microsoft", "Edge", "Application", "msedge.exe"),
        os.path.join(progx86, "Microsoft", "Edge", "Application", "msedge.exe"),
        os.path.join(prog, "Google", "Chrome", "Application", "chrome.exe"),
        os.path.join(progx86, "Google", "Chrome", "Application", "chrome.exe"),
    ]
    for c in candidates:
        if os.path.isfile(c):
            return c
    return None


def shutil_which(name):
    import shutil

    return shutil.which(name)


def _kill(pid: int):
    if os.name == "nt":
        subprocess.run(
            ["taskkill", "/PID", str(pid), "/T", "/F"],
            capture_output=True,
            text=True,
        )
    else:
        import signal

        try:
            os.kill(pid, signal.SIGTERM)
        except ProcessLookupError:
            pass


def _load_registry():
    """Load persisted registry and drop any entry whose CDP port is no longer alive."""
    global _browsers
    _ensure_dirs()
    if not os.path.isfile(REGISTRY_PATH):
        _browsers = {}
        return
    try:
        with open(REGISTRY_PATH, "r", encoding="utf-8") as f:
            _browsers = json.load(f) or {}
    except Exception:
        _browsers = {}
    for account_id in list(_browsers.keys()):
        rec = _browsers[account_id]
        try:
            if _probe(rec["port"], timeout_ms=1500) is None:
                _browsers.pop(account_id, None)
        except Exception:
            _browsers.pop(account_id, None)
    _save_registry()


# Load registry at import time (after function defs so they are available).
_load_registry()


def launch(account_id: str, browser_path: str | None = None, url: str | None = None) -> dict:
    """Spawn (or reuse) an external browser for `account_id`.

    Returns {"ok", "account_id", "port", "cdp_ws", "user_data_dir", "error?"}.
    """
    account_id = str(account_id)
    with _lock:
        existing = _browsers.get(account_id)
        if existing:
            ws = _probe(existing["port"], timeout_ms=2000)
            if ws:
                return {
                    "ok": True,
                    "account_id": account_id,
                    "port": existing["port"],
                    "cdp_ws": ws,
                    "user_data_dir": existing["user_data_dir"],
                    "reused": True,
                }
            # stale registration
            _browsers.pop(account_id, None)

        browser = browser_path or _detect_browser()
        if not browser or not os.path.isfile(browser):
            return {
                "ok": False,
                "account_id": account_id,
                "error": "browser executable not found; set BROWSER_PATH or install Edge/Chrome",
            }

        port = _free_port()
        user_data_dir = os.path.join(PROFILES_DIR, account_id)
        os.makedirs(user_data_dir, exist_ok=True)
        args = [
            browser,
            f"--remote-debugging-port={port}",
            "--remote-allow-origins=*",
            f"--user-data-dir={user_data_dir}",
            "--no-first-run",
            "--no-default-browser-check",
            "--disable-popup-blocking",
            "--lang=zh-CN",
            url or "about:blank",
        ]
        try:
            proc = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception as e:
            return {"ok": False, "account_id": account_id, "error": f"spawn failed: {e}"}

        ws = _probe(port, timeout_ms=12000)
        if not ws:
            _kill(proc.pid)
            return {
                "ok": False,
                "account_id": account_id,
                "error": "browser started but CDP endpoint did not come up",
            }
        rec = {
            "account_id": account_id,
            "pid": proc.pid,
            "port": port,
            "user_data_dir": user_data_dir,
            "browser_path": browser,
            "started_at": time.time(),
        }
        _browsers[account_id] = rec
        _save_registry()
        return {
            "ok": True,
            "account_id": account_id,
            "port": port,
            "cdp_ws": ws,
            "user_data_dir": user_data_dir,
            "reused": False,
        }


def list_browsers() -> list:
    with _lock:
        return [
            {
                "account_id": r["account_id"],
                "pid": r.get("pid"),
                "port": r["port"],
                "user_data_dir": r["user_data_dir"],
                "alive": _probe(r["port"], timeout_ms=1500) is not None,
            }
            for r in _browsers.values()
        ]


def get(account_id: str) -> dict | None:
    account_id = str(account_id)
    with _lock:
        rec = _browsers.get(account_id)
        if not rec:
            return None
        return {
            "account_id": rec["account_id"],
            "pid": rec.get("pid"),
            "port": rec["port"],
            "user_data_dir": rec["user_data_dir"],
            "alive": _probe(rec["port"], timeout_ms=1500) is not None,
        }


def close(account_id: str) -> dict:
    account_id = str(account_id)
    with _lock:
        rec = _browsers.get(account_id)
        if not rec:
            return {"ok": False, "account_id": account_id, "error": "not found"}
        pid = rec.get("pid")
        if pid:
            _kill(pid)
        _browsers.pop(account_id, None)
        _save_registry()
        return {"ok": True, "account_id": account_id}


def close_all() -> dict:
    with _lock:
        ids = list(_browsers.keys())
    results = {}
    for aid in ids:
        results[aid] = close(aid)
    return {"ok": True, "closed": results}
