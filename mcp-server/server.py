"""auto-web-mcp — MCP server exposing BrowserSkill (bsk) and an experimental
doubao-style external-browser spawner to an agent.

Run:
    python server.py                         # stdio
    python server.py --transport http --host 127.0.0.1 --port 8000   # streamable-http

All blocking `bsk`/browser subprocess calls are offloaded to a thread pool via
`anyio.to_thread.run_sync` so concurrent tool calls can truly run in parallel
(see plan §10.2). Session-idle rebuild is handled in `_session_run`.
"""

import argparse
import threading

import anyio
from fastmcp import FastMCP

import bsk_client as bsk
import external_browser as ext

mcp = FastMCP("auto-web-mcp")

# Maps active session_id -> browser id it was started against, so a tool can
# transparently rebuild a session that the bsk daemon reclaimed after 5m idle.
_session_browser: dict[str, str | None] = {}
_slock = threading.Lock()

_UNKNOWN_HINTS = ("unknown session", "no active session", "session not found", "expired")


async def _run(fn, *a, **k):
    return await anyio.to_thread.run_sync(fn, *a, **k)


def _extract_session_id(data):
    if isinstance(data, str):
        return data.strip() or None
    if isinstance(data, dict):
        for key in ("session_id", "id", "sessionId", "session"):
            if key in data and data[key]:
                return str(data[key])
        for v in data.values():
            if isinstance(v, str):
                return v
    return None


async def _session_run(fn, session_id, *a, **k):
    """Run a session-bound bsk command; if the session was reclaimed (idle),
    rebuild it once under the same browser and retry transparently."""
    res = await _run(fn, session_id, *a, **k)
    if res.get("ok"):
        return res
    text = (res.get("stderr", "") + res.get("stdout", "")).lower()
    if any(h in text for h in _UNKNOWN_HINTS):
        with _slock:
            browser = _session_browser.get(str(session_id))
        # Rebuild whether the session was started with an explicit browser or
        # the single-browser default (browser is None) — key presence is what
        # matters, so default-browser sessions are also recovered.
        if str(session_id) in _session_browser:
            new = await _run(bsk.session_start, browser)
            new_id = _extract_session_id(new.get("data")) if new.get("ok") else None
            if new_id:
                with _slock:
                    # Drop the reclaimed id so a stale entry (and a harmless
                    # error if someone stops the old id) doesn't linger.
                    _session_browser.pop(str(session_id), None)
                    _session_browser[new_id] = browser
                res2 = await _run(fn, new_id, *a, **k)
                res2["note"] = f"session idle-rebuilt: {session_id} -> {new_id}"
                return res2
    return res


# ---------------------------------------------------------------------------
# Diagnostic
# ---------------------------------------------------------------------------
@mcp.tool()
async def list_browsers() -> dict:
    """List browser instances currently connected to bsk (may be multiple)."""
    return await _run(bsk.list_browsers)


@mcp.tool()
async def bsk_status() -> dict:
    """Show bsk daemon / extension connection status."""
    return await _run(bsk.bsk_status)


@mcp.tool()
async def doctor() -> dict:
    """Run bsk diagnostics and repair hints."""
    return await _run(bsk.doctor)


# ---------------------------------------------------------------------------
# Sessions
# ---------------------------------------------------------------------------
@mcp.tool()
async def session_start(browser: str | None = None) -> dict:
    """Start a new bsk session. `browser` is required only when multiple
    browsers are connected to bsk."""
    res = await _run(bsk.session_start, browser)
    if res.get("ok"):
        sid = _extract_session_id(res.get("data"))
        if sid:
            with _slock:
                _session_browser[sid] = browser
    return res


@mcp.tool()
async def session_stop(session_id: str) -> dict:
    """Stop a single bsk session."""
    with _slock:
        _session_browser.pop(str(session_id), None)
    return await _run(bsk.session_stop, session_id)


@mcp.tool()
async def session_stop_all() -> dict:
    """Stop every active bsk session."""
    with _slock:
        _session_browser.clear()
    return await _run(bsk.session_stop_all)


@mcp.tool()
async def session_list() -> dict:
    """List active bsk sessions."""
    return await _run(bsk.session_list)


# ---------------------------------------------------------------------------
# Tabs
# ---------------------------------------------------------------------------
@mcp.tool()
async def tab_list(session_id: str, scope: str | None = None) -> dict:
    """List tabs visible to a session (scope: all|agent|user)."""
    return await _session_run(bsk.tab_list, session_id, scope)


@mcp.tool()
async def tab_create(session_id: str, url: str | None = None) -> dict:
    """Open a new tab inside the session's Agent Window."""
    return await _session_run(bsk.tab_create, session_id, url)


@mcp.tool()
async def tab_borrow(session_id: str, tab_id: str) -> dict:
    """Borrow a user tab into the session's Agent Window."""
    return await _session_run(bsk.tab_borrow, session_id, tab_id)


@mcp.tool()
async def tab_return(session_id: str, tab_id: str) -> dict:
    """Return a previously borrowed tab to its origin window."""
    return await _session_run(bsk.tab_return, session_id, tab_id)


@mcp.tool()
async def tab_close(session_id: str, tab_id: str) -> dict:
    """Close a tab in the session's Agent Window."""
    return await _session_run(bsk.tab_close, session_id, tab_id)


# ---------------------------------------------------------------------------
# Navigation / observation
# ---------------------------------------------------------------------------
@mcp.tool()
async def navigate(session_id: str, url: str | None = None, wait_until: str | None = None, timeout: str | None = None) -> dict:
    """Navigate the session's active tab to a URL. timeout like '5m'/'30s'."""
    return await _session_run(bsk.navigate, session_id, url, wait_until, timeout)


@mcp.tool()
async def wait_for_navigation(session_id: str, wait_until: str | None = None, timeout: str | None = None) -> dict:
    """Block until a page-lifecycle event (load/domcontentloaded/networkidle/commit)."""
    return await _session_run(bsk.wait_for_navigation, session_id, wait_until, timeout)


@mcp.tool()
async def snapshot(session_id: str, max_depth: int | None = None, max_tokens: int | None = None) -> dict:
    """Produce an aria-snapshot with @eN refs for the active tab."""
    return await _session_run(bsk.snapshot, session_id, max_depth, max_tokens)


@mcp.tool()
async def observe(session_id: str, max_depth: int | None = None, max_tokens: int | None = None) -> dict:
    """Produce a semantic VOM observation with perception probes."""
    return await _session_run(bsk.observe, session_id, max_depth, max_tokens)


@mcp.tool()
async def reload(session_id: str, wait_until: str | None = None, timeout: str | None = None, hard: bool = False) -> dict:
    """Reload the current tab. hard=True bypasses HTTP cache."""
    return await _session_run(bsk.reload, session_id, wait_until, timeout, hard)


# ---------------------------------------------------------------------------
# Interaction
# ---------------------------------------------------------------------------
@mcp.tool()
async def click(session_id: str, target: str | None = None, button: str | None = None, click_count: int | None = None, timeout: str | None = None) -> dict:
    """Click a snapshot ref (@e3) or CSS selector."""
    return await _session_run(bsk.click, session_id, target, button, click_count, None, timeout)


@mcp.tool()
async def fill(session_id: str, target: str, value: str, timeout: str | None = None) -> dict:
    """Fill an input/textarea/contenteditable."""
    return await _session_run(bsk.fill, session_id, target, value, None, timeout)


@mcp.tool()
async def select(session_id: str, target: str, values: list[str], timeout: str | None = None) -> dict:
    """Set <select> option(s) by value attribute (repeatable)."""
    return await _session_run(bsk.select, session_id, target, values, None, timeout)


@mcp.tool()
async def press(session_id: str, key: str, ref: str | None = None, timeout: str | None = None) -> dict:
    """Dispatch a keyboard key combo (e.g. 'Enter', 'Control+a')."""
    return await _session_run(bsk.press, session_id, key, ref, None, timeout)


@mcp.tool()
async def screenshot(session_id: str, ref: str | None = None, out: str | None = None) -> dict:
    """Capture a PNG of the active tab, or of an @eN ref element if given."""
    return await _session_run(bsk.screenshot, session_id, ref, out)


@mcp.tool()
async def request_help(session_id: str, prompt: str, title: str | None = None, targets: list[str] | None = None, timeout: str = "5m") -> dict:
    """Ask the human to complete an in-page step (captcha/login/confirm).
    Blocks until done or timeout. NOTE: MCP clients may time out before bsk's
    5m default — prefer a smaller timeout (e.g. '3m')."""
    return await _session_run(bsk.request_help, session_id, prompt, title, targets, timeout)


# ---------------------------------------------------------------------------
# External browser (experimental, doubao-style)
# ---------------------------------------------------------------------------
@mcp.tool()
async def launch_external_browser(account_id: str, browser_path: str | None = None, url: str | None = None) -> dict:
    """Spawn a separate browser process for `account_id` with a CDP port.
    EXPERIMENTAL. Returns {port, cdp_ws, user_data_dir}. No bsk takeover."""
    return await _run(ext.launch, account_id, browser_path, url)


@mcp.tool()
async def list_external_browsers() -> list:
    """List spawned external browsers (from persisted registry)."""
    return await _run(ext.list_browsers)


@mcp.tool()
async def get_external_browser(account_id: str) -> dict | None:
    """Get status of one external browser by account_id."""
    return await _run(ext.get, account_id)


@mcp.tool()
async def close_external_browser(account_id: str) -> dict:
    """Terminate an external browser and remove it from the registry."""
    return await _run(ext.close, account_id)


@mcp.tool()
async def close_all_external_browsers() -> dict:
    """Terminate EVERY spawned external browser and clear the registry."""
    return await _run(ext.close_all)


def main():
    ap = argparse.ArgumentParser(description="auto-web-mcp server")
    ap.add_argument("--transport", choices=["stdio", "http", "sse"], default="stdio")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8000)
    args = ap.parse_args()
    if args.transport == "stdio":
        mcp.run(transport="stdio")
    else:
        mcp.run(transport=args.transport, host=args.host, port=args.port)


if __name__ == "__main__":
    main()
