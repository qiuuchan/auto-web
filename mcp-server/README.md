# auto-web-mcp

MCP server (Python + FastMCP) that lets an **agent** drive your browsers through
**BrowserSkill (`bsk`)** — the same skill/extension you already use in Edge.
Because bsk can address **multiple connected browser instances**, the agent can
drive several browsers / tabs / web pages **concurrently** from one interface.

It also ships an **experimental** doubao-style external-browser spawner for
multi-account scenarios (separate browser process + CDP port).

> Browser control goes **only** through `bsk`. The server is a thin, concurrent
> wrapper that turns bsk commands into MCP tools.

## Requirements
- Python 3.12+ (tested 3.12.9)
- `fastmcp>=3.0` (tested 3.4.6)
- `bsk` 0.1.9 installed (the browser-skill CLI). It is **not** guaranteed to be
  on `PATH` when an MCP client launches this server — set `BSK_PATH` to the
  executable, or it will be found at `~/.local/bin/bsk(.exe)`.

## Install
```bash
pip install -r requirements.txt
```

## Run
```bash
# stdio (recommended for a local MCP client such as CodeBuddy/Claude)
python server.py

# streamable-http (remote agent)
python server.py --transport http --host 127.0.0.1 --port 8000
```

## Connect from an MCP client
stdio (`mcpServers` config):
```json
{
  "mcpServers": {
    "auto-web": {
      "command": "python",
      "args": ["D:/Auto-web/mcp-server/server.py"]
    }
  }
}
```
HTTP client points at `http://127.0.0.1:8000/mcp`.

Environment variables:
- `BSK_PATH` — path to the `bsk` executable (if not auto-discovered).
- `BROWSER_PATH` — path to the browser exe used by `launch_external_browser`.

## Tool reference

**Diagnostic**
- `list_browsers` — connected browser instances (can be more than one)
- `bsk_status` — daemon / extension connection status
- `doctor` — diagnostics + repair hints

**Sessions**
- `session_start(browser?)` — start a session; `browser` needed only when several are connected
- `session_stop(session_id)` / `session_stop_all()`
- `session_list()`

**Tabs**
- `tab_list(session_id, scope?)` — scope: `all`|`agent`|`user`
- `tab_create(session_id, url?)`
- `tab_borrow(session_id, tab_id)` / `tab_return(session_id, tab_id)` / `tab_close(session_id, tab_id)`

**Navigation / observation**
- `navigate(session_id, url?, wait_until?, timeout?)` — timeout e.g. `5m`/`30s`
- `wait_for_navigation(session_id, wait_until?, timeout?)`
- `snapshot(session_id, max_depth?, max_tokens?)` — returns `@eN` refs
- `observe(session_id, max_depth?, max_tokens?)`
- `reload(session_id, wait_until?, timeout?, hard?)`

**Interaction**
- `click(session_id, target?, button?, click_count?, timeout?)`
- `fill(session_id, target, value, timeout?)`
- `select(session_id, target, values[], timeout?)`
- `press(session_id, key, ref?, timeout?)`
- `screenshot(session_id, ref?, out?)`
- `request_help(session_id, prompt, title?, targets?, timeout="5m")` — blocks for human

**External browser (EXPERIMENTAL)**
- `launch_external_browser(account_id, browser_path?, url?)` → `{port, cdp_ws, user_data_dir}`
- `list_external_browsers()` / `get_external_browser(account_id)` / `close_external_browser(account_id)` / `close_all_external_browsers()`

All tools return `{"ok": bool, "exit_code", "stdout", "stderr", "data": <parsed json>}`.
Session-bound commands transparently **rebuild a reclaimed session** (bsk recycles
idle sessions after ~5 min) and report it in `note`.

## Driving multiple browsers (agent flow)
1. `list_browsers` → instance ids (you may have several Edge/Chrome windows).
2. `session_start(browser=<id>)` per instance → independent `session_id`s.
3. Per session: `navigate` → `snapshot` (grab `@eN` refs) → `click`/`fill`/`select`/`press`/`screenshot`.
4. `request_help` for captcha / login / OTP when needed.
5. `session_stop` / `session_stop_all` when done.

Because blocking bsk calls run on a thread pool, multiple sessions can be driven
**in parallel**.

## External browser (experimental) — read before use
- Mirrors doubao's `startExternalDebugBrowser`: spawns a real browser with
  `--remote-debugging-port` + `--remote-allow-origins=*`.
- Returns a CDP WebSocket URL for a midscene-style fallback. **bsk takeover of
  these browsers is NOT implemented** (no known extension dir; unverified), and
  the `@midscene/cli --cdp` fallback path is **untested**.
- Spawned browsers are recorded in `external-profiles/registry.json` (pid/port);
  the server reaps dead entries on startup. **Always call `close_external_browser`
  per account, or `close_all_external_browsers` to tear down everything, when finished.**

## Security warnings
- `--remote-allow-origins=*` lets **any** page on the host connect to and drive
  that browser via CDP. **Use only on localhost, never expose the port, and do
  not load your main/personal account profiles** into external browsers.
- `external-profiles/` contains live login/session state — **do not commit or
  share it** (a `.gitignore` is included).
- Follow browser-skill red lines: never use `evaluate`/`request_help` on
  banking/SSO pages to extract credentials.
- `request_help` defaults to a 5-minute block; many MCP clients time out sooner.
  Prefer a smaller `timeout` (e.g. `3m`).

## Verifying
```bash
python -m py_compile bsk_client.py external_browser.py server.py
fastmcp inspect server.py          # list/inspect tools
# or, with http transport running:
fastmcp list http://127.0.0.1:8000/mcp
```
