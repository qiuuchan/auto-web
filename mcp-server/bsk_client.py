"""Synchronous wrapper around the BrowserSkill (`bsk`) CLI.

Every function returns a dict of the shape:
    {"ok": bool, "exit_code": int, "stdout": str, "stderr": str, "data": <parsed json or None>}

`--json` is appended automatically so callers get machine-readable `data` when the
command supports it. Durations (timeouts) must be passed in bsk's own format
(`5m`, `300s`, `300000ms`) — never a bare integer — and are converted to a
subprocess timeout (bsk timeout + 15s margin) internally.
"""

import json
import os
import re
import shutil
import subprocess

__all__ = [
    "resolve_bsk",
    "run",
    "parse_duration",
    "list_browsers",
    "bsk_status",
    "doctor",
    "session_start",
    "session_stop",
    "session_stop_all",
    "session_list",
    "tab_list",
    "tab_create",
    "tab_borrow",
    "tab_return",
    "tab_close",
    "navigate",
    "wait_for_navigation",
    "snapshot",
    "observe",
    "reload",
    "click",
    "fill",
    "select",
    "press",
    "screenshot",
    "request_help",
]


def resolve_bsk() -> str:
    """Locate the bsk executable.

    Order: $BSK_PATH -> PATH lookup -> ~/.local/bin/bsk(.exe).
    bsk is NOT guaranteed to be on PATH when the server is launched by an MCP
    client, so this explicit resolution is required.
    """
    env = os.environ.get("BSK_PATH")
    if env and os.path.isfile(env):
        return env
    found = shutil.which("bsk")
    if found:
        return found
    home = os.path.expanduser("~")
    for cand in (
        os.path.join(home, ".local", "bin", "bsk.exe"),
        os.path.join(home, ".local", "bin", "bsk"),
    ):
        if os.path.isfile(cand):
            return cand
    raise FileNotFoundError(
        "bsk executable not found. Set BSK_PATH or put bsk on PATH."
    )


def parse_duration(s):
    """Parse a bsk-style duration ('5m', '300s', '300000ms', or bare seconds) -> int seconds."""
    if s is None:
        return None
    s = str(s).strip()
    if s == "":
        return None
    try:
        return int(s)
    except ValueError:
        pass
    m = re.match(r"^(\d+(?:\.\d+)?)\s*([a-zA-Z]+)$", s)
    if not m:
        raise ValueError(f"invalid duration: {s!r}")
    val = float(m.group(1))
    unit = m.group(2).lower()
    factors = {"ms": 0.001, "s": 1, "m": 60, "h": 3600}
    if unit not in factors:
        raise ValueError(f"unknown duration unit: {unit!r}")
    return int(val * factors[unit])


def _opt(args, flag, value):
    if value is not None and value != "":
        args.extend([flag, str(value)])


def _opts(args, flag, values):
    if values:
        for v in values:
            if v is not None and v != "":
                args.extend([flag, str(v)])


def run(args, *, timeout: int = 120, json_out: bool = True) -> dict:
    """Execute `bsk <args>` and return a uniform result dict."""
    try:
        bsk = resolve_bsk()
    except FileNotFoundError as e:
        return {"ok": False, "exit_code": -1, "error": str(e), "stdout": "", "stderr": ""}
    cmd = [bsk, *args]
    if json_out:
        cmd.append("--json")
    try:
        # Capture bytes (not text=True): bsk output is UTF-8 and the locale
        # default (GBK on this Windows) would raise UnicodeDecodeError in a
        # background reader thread.
        proc = subprocess.run(cmd, capture_output=True, timeout=timeout)
    except subprocess.TimeoutExpired as e:
        out = (e.stdout or b"").decode("utf-8", errors="replace")
        err = (e.stderr or b"").decode("utf-8", errors="replace")
        return {
            "ok": False,
            "exit_code": -2,
            "error": f"bsk timed out after {timeout}s",
            "stdout": out,
            "stderr": err,
        }
    stdout = proc.stdout.decode("utf-8", errors="replace")
    stderr = proc.stderr.decode("utf-8", errors="replace")
    data = None
    if json_out and stdout and stdout.strip():
        try:
            data = json.loads(stdout)
        except json.JSONDecodeError:
            data = None
    return {
        "ok": proc.returncode == 0,
        "exit_code": proc.returncode,
        "stdout": stdout,
        "stderr": stderr,
        "data": data,
    }


def _sp_timeout(timeout, default: int = 120) -> int:
    if timeout:
        return parse_duration(timeout) + 15
    return default


# ---------------------------------------------------------------------------
# Diagnostic
# ---------------------------------------------------------------------------
def list_browsers():
    return run(["browsers"])


def bsk_status():
    return run(["status"])


def doctor():
    return run(["doctor"])


# ---------------------------------------------------------------------------
# Sessions
# ---------------------------------------------------------------------------
def session_start(browser=None):
    args = ["session", "start"]
    _opt(args, "--browser", browser)
    return run(args)


def session_stop(session_id):
    return run(["session", "stop", str(session_id)])


def session_stop_all():
    return run(["session", "stop", "--all"])


def session_list():
    return run(["session", "list"])


# ---------------------------------------------------------------------------
# Tabs
# ---------------------------------------------------------------------------
def tab_list(session_id, scope=None):
    args = ["tab", "list", "--session", str(session_id)]
    _opt(args, "--scope", scope)
    return run(args)


def tab_create(session_id, url=None):
    args = ["tab", "create", "--session", str(session_id)]
    _opt(args, "--url", url)
    return run(args)


def tab_borrow(session_id, tab_id):
    return run(["tab", "borrow", "--session", str(session_id), str(tab_id)])


def tab_return(session_id, tab_id):
    return run(["tab", "return", "--session", str(session_id), str(tab_id)])


def tab_close(session_id, tab_id):
    return run(["tab", "close", "--session", str(session_id), str(tab_id)])


# ---------------------------------------------------------------------------
# Navigation / observation
# ---------------------------------------------------------------------------
def navigate(session_id, url=None, wait_until=None, timeout=None):
    args = ["navigate"]
    if url:
        args.append(str(url))
    args.extend(["--session", str(session_id)])
    _opt(args, "--wait-until", wait_until)
    _opt(args, "--timeout", timeout)
    return run(args, timeout=_sp_timeout(timeout))


def wait_for_navigation(session_id, wait_until=None, timeout=None):
    args = ["wait-for-navigation", "--session", str(session_id)]
    _opt(args, "--wait-until", wait_until)
    _opt(args, "--timeout", timeout)
    return run(args, timeout=_sp_timeout(timeout))


def snapshot(session_id, max_depth=None, max_tokens=None):
    args = ["snapshot", "--session", str(session_id)]
    _opt(args, "--max-depth", max_depth)
    _opt(args, "--max-tokens", max_tokens)
    return run(args)


def observe(session_id, max_depth=None, max_tokens=None):
    args = ["observe", "--session", str(session_id)]
    _opt(args, "--max-depth", max_depth)
    _opt(args, "--max-tokens", max_tokens)
    return run(args)


def reload(session_id, wait_until=None, timeout=None, hard=False):
    args = ["reload", "--session", str(session_id)]
    _opt(args, "--wait-until", wait_until)
    _opt(args, "--timeout", timeout)
    if hard:
        args.append("--hard")
    return run(args, timeout=_sp_timeout(timeout))


# ---------------------------------------------------------------------------
# Interaction
# ---------------------------------------------------------------------------
def click(session_id, target=None, button=None, click_count=None, tab_id=None, timeout=None):
    args = ["click"]
    if target:
        args.append(str(target))
    args.extend(["--session", str(session_id)])
    _opt(args, "--tab-id", tab_id)
    _opt(args, "--button", button)
    _opt(args, "--click-count", click_count)
    _opt(args, "--timeout", timeout)
    return run(args, timeout=_sp_timeout(timeout))


def fill(session_id, target, value, tab_id=None, timeout=None):
    args = ["fill"]
    if target:
        args.append(str(target))
    args.extend(["--value", str(value), "--session", str(session_id)])
    _opt(args, "--tab-id", tab_id)
    _opt(args, "--timeout", timeout)
    return run(args, timeout=_sp_timeout(timeout))


def select(session_id, target, values, tab_id=None, timeout=None):
    args = ["select"]
    if target:
        args.append(str(target))
    args.extend(["--session", str(session_id)])
    _opts(args, "--value", values)
    _opt(args, "--tab-id", tab_id)
    _opt(args, "--timeout", timeout)
    return run(args, timeout=_sp_timeout(timeout))


def press(session_id, key, ref=None, tab_id=None, timeout=None):
    args = ["press", str(key), "--session", str(session_id)]
    _opt(args, "--ref", ref)
    _opt(args, "--tab-id", tab_id)
    _opt(args, "--timeout", timeout)
    return run(args, timeout=_sp_timeout(timeout))


def screenshot(session_id, ref=None, out=None, tab_id=None):
    args = ["screenshot", "--session", str(session_id)]
    _opt(args, "--tab-id", tab_id)
    _opt(args, "--ref", ref)
    _opt(args, "--out", out)
    return run(args)


def request_help(session_id, prompt, title=None, targets=None, timeout="5m", tab_id=None):
    args = ["request-help", "--session", str(session_id), "--prompt", str(prompt)]
    _opt(args, "--title", title)
    _opts(args, "--target", targets)
    _opt(args, "--tab-id", tab_id)
    _opt(args, "--timeout", timeout)
    return run(args, timeout=_sp_timeout(timeout, default=315))
