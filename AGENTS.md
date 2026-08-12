# Agent Guidance for Auto-web

This file is written for AI coding agents that need to work in the `D:/Auto-web` workspace. Read this first — the repository is **not** a conventional application codebase. It is a collection of browser-automation runtimes, helper scripts, and runtime output.

## Project overview

`Auto-web` is a Windows workspace for vision-driven browser automation across Chinese e-commerce and AI-platform backends. It has three independent parts living side-by-side:

1. **Midscene automation workspace (root)**  
   Uses the `midscene-web` CLI from `@midscene/web` / `@midscene/cli` to drive a headless Puppeteer browser with natural-language (Chinese) prompts. The vision model (currently Aliyun Bailian Qwen, configured in `.env`) reads screenshots, locates UI elements, and performs clicks/typing/scrolling.  
   Typical workflows: open Douyin, log into Taobao 千牛, query 抖店 financial reports, take screenshots for verification.

2. **MCP server (`mcp-server/`)**  
   A Python [FastMCP](https://github.com/jlowin/fastmcp) server that exposes **BrowserSkill (`bsk`)** as MCP tools. It lets an agent drive one or more connected browsers concurrently, and includes an experimental CDP-based external-browser spawner for multi-account scenarios.

3. **AI multi-account manager (`doubao/`)**  
   An Electron 31 desktop app (open-source fork, MIT license) for managing multiple accounts on platforms such as 豆包, 通义千问, Dola, KIMI, oiioii, nano, lovart, 即梦, and custom URLs. It uses per-account Electron partitions, injects compatibility headers, suppresses WebAuthn/Passkey dialogs, and can spawn external Chrome/Edge instances for login assistance.

There is **no root `package.json`, no build system, and no test suite** for the workspace as a whole. Each sub-project has its own tooling.

## Repository layout

```text
D:/Auto-web
├── .env                              # AI model credentials (DO NOT COMMIT)
├── README.md                         # Chinese user-facing overview
├── CODEBUDDY.md                      # Existing English agent guidance
├── AGENTS.md                         # This file
├── clean-midscene.ps1                # Cleans generated Midscene output
├── serve_cors.py                     # Minimal CORS image server (currently broken on <3.7 Python)
├── chrome-debug-profile/             # Persistent Chrome user-data-dir for Midscene (keeps logins)
├── edge-debug-profile/               # Persistent Edge user-data-dir
├── midscene_run/                     # Generated output from Midscene runs
│   ├── log/                          # Per-module logs (cli-runner.log is the human audit trail)
│   ├── report/                       # HTML reports + embedded screenshots
│   ├── cli-report-session/           # Session pointer JSON
│   └── *.mjs                         # Ad-hoc CDP helper scripts
├── mcp-server/                       # Python FastMCP server
│   ├── server.py                     # MCP server entry point
│   ├── bsk_client.py                 # Synchronous wrapper around the bsk CLI
│   ├── external_browser.py           # Experimental external-browser spawner
│   ├── requirements.txt              # fastmcp>=3.0
│   └── external-profiles/            # Spawned browser profiles + registry.json
└── doubao/                           # Electron multi-account manager
    ├── package.json                  # Dev entry (Electron 31)
    └── resources/app-asar-extracted/
        ├── package.json              # App entry with electron-builder config
        ├── src/main.js               # Main process (4223 lines)
        ├── src/preload.js            # Preload script
        ├── renderer/                 # Renderer UI
        └── extensions/               # Built-in browser extensions
```

## Technology stack

| Area | Stack |
|------|-------|
| Midscene automation | `@midscene/web` / `@midscene/cli`, Puppeteer, headless Chrome, Aliyun Bailian Qwen |
| MCP server | Python 3.12+, `fastmcp>=3.0`, `anyio`, BrowserSkill (`bsk`) CLI |
| Account manager | Electron 31, Node.js 18+, electron-builder 25, native Node modules |
| Ad-hoc CDP scripts | Node.js ES modules (`*.mjs`) using raw Chrome DevTools Protocol WebSockets |
| Shell / cleanup | PowerShell 5+ / pwsh |

## Build and run commands

### Root workspace (Midscene)

No install or build is required. The `midscene-web` binary is invoked through `npx` from the npm cache.

```powershell
# Drive a browser session
npx @midscene/web connect --url <url>
npx @midscene/web act --prompt "中文自然语言指令"
npx @midscene/web take_screenshot
npx @midscene/web disconnect

# Clean generated output (keeps chrome-debug-profile/ and .env)
powershell -NoProfile -ExecutionPolicy Bypass -File ./clean-midscene.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File ./clean-midscene.ps1 -WhatIf  # preview only
```

### MCP server

```powershell
cd mcp-server
pip install -r requirements.txt          # installs fastmcp>=3.0
python server.py                         # stdio transport (default)
python server.py --transport http --host 127.0.0.1 --port 8000

# Verification
python -m py_compile bsk_client.py external_browser.py server.py
fastmcp inspect server.py                # list/inspect tools
```

Environment variables:
- `BSK_PATH` — path to the `bsk` executable if not on PATH / not in `~/.local/bin/`.
- `BROWSER_PATH` — browser executable used by `launch_external_browser`.

### AI account manager (`doubao/`)

```powershell
cd doubao
npm install
npm start                                # dev mode
npm run dev                              # debug logging enabled
npm run debug                            # debug logging + remote debugging port 9223
npm run pack                             # electron-builder --dir
npm run dist                             # electron-builder --win NSIS installer
```

Or run directly from the extracted app source:

```powershell
cd doubao/resources/app-asar-extracted
npm install
npx electron .
```

### CORS image server

`serve_cors.py` is a one-off Python HTTP server that serves files from `D:\test-video` with permissive CORS headers.  
**Note:** It references `socketserver.ThreadingHTTPServer`, which does not exist in Python <3.7. On the current environment it fails with `AttributeError`; if you need it, replace it with `socketserver.ThreadingMixIn + http.server.HTTPServer` or run under Python 3.7+.

## Code organization

### Midscene workspace

- State lives in Chrome (`chrome-debug-profile/`), not in source files.
- The only "source" artifacts are ad-hoc scripts under `midscene_run/`:
  - `cdp.mjs` — CDP WebSocket helpers + CLI screenshot capture for fixed `doubao-1/2/3` accounts.
  - `send.mjs` / `send_hi.mjs` — Send distinct or identical messages to multiple 豆包 accounts via CDP.
  - `inspect.mjs` — Inspect textarea / contenteditable / button elements on a 豆包 page.
- `midscene_run/log/cli-runner.log` is the authoritative audit trail of every CLI invocation and `act` prompt.

### MCP server (`mcp-server/`)

- `server.py` — FastMCP tool definitions. All blocking `bsk`/subprocess calls are offloaded to a thread pool via `anyio.to_thread.run_sync` so concurrent tool calls run in parallel.
- `bsk_client.py` — Synchronous wrapper around the `bsk` CLI. Every function returns a uniform dict: `{"ok", "exit_code", "stdout", "stderr", "data"}`. Durations must be passed in bsk format (`5m`, `30s`, `300000ms`).
- `external_browser.py` — Experimental per-account browser spawner with `--remote-debugging-port`. Persists spawned instances to `external-profiles/registry.json` and reaps dead entries on import.
- `_session_run` in `server.py` transparently rebuilds a bsk session if the daemon reclaimed it after ~5 minutes idle.

### AI account manager (`doubao/resources/app-asar-extracted/`)

- `src/main.js` — Main Electron process. Handles account storage, window/webview lifecycle, downloads, WebAuthn suppression, external-browser login assist, and per-platform injection scripts.
- `renderer/app.js` — Renderer UI logic (account list, tabs, resource capture, download library).
- `src/preload.js` / `src/*-preload.js` — Preload scripts exposing a controlled `electronAPI` to the renderer.
- Platform-specific content scripts injected into webviews: `doubao-creation-download.js`, `dola-electron-bridge.js`, `generic-video-capture.js`, `jimeng-image-download.js`, `webview-polyfill.js`, etc.

## Development conventions

- **No root build/test.** The root workspace is a runtime environment; changes manifest as new reports/screenshots/logs under `midscene_run/`.
- **Natural-language prompts in Chinese** for Midscene `act`. Prompts should name visible labels/text and may include corrective steps (e.g. "先 Ctrl+A 全选再重输") because the vision model occasionally mis-fills inputs.
- **PowerShell for cleanup.** The `clean-midscene.ps1` script is the supported way to wipe generated output. Edit `$subFolders` at the top of the script to change scope.
- **Thread safety in the MCP server.** Shared maps (`_session_browser`, `_browsers`) are protected with `threading.Lock` because tool calls run concurrently.
- **Electron compat headers.** The account manager forces a Chrome-like User-Agent, `Accept-Language`, and `sec-ch-ua*` headers, and disables WebAuthn/Passkey UI/features to keep Chinese AI platforms happy.
- **Encoding caution.** Some `doubao/` source files contain mixed or CRLF line endings, and some comments are garbled due to encoding issues. Use `Edit` with the exact bytes shown by `Read` when modifying them.

## Testing instructions

There is **no automated test suite** in any part of this repository. Verification is manual / operational:

- **Midscene:** Run the CLI loop (`connect → act → take_screenshot → disconnect`) and inspect `midscene_run/report/*.html` and `midscene_run/log/cli-runner.log`.
- **MCP server:**
  ```powershell
  python -m py_compile bsk_client.py external_browser.py server.py
  fastmcp inspect server.py
  python server.py --transport http --host 127.0.0.1 --port 8000
  fastmcp list http://127.0.0.1:8000/mcp
  ```
  Then exercise tools via an MCP client. `bsk` must be installed and reachable (`BSK_PATH` if needed).
- **AI account manager:** `npm start` and manually verify adding an account, opening a tab, resource capture, and download flow.

## Security considerations

The workspace handles live credentials and authenticated browser sessions. Treat the following as secret:

- `.env` — contains `MIDSCENE_MODEL_API_KEY` and model endpoint configuration. **Never commit or paste its contents.**
- `chrome-debug-profile/` and `edge-debug-profile/` — persistent browser profiles that hold logged-in sessions for 抖音, 淘宝千牛, 抖店, etc. Deleting them drops logins; sharing them leaks accounts.
- `midscene_run/log/` — logs, especially `cli-runner.log`, contain usernames, passwords, and other account details passed in `act` prompts. **Do not share logs publicly.**
- `mcp-server/external-profiles/` — live login/session state for spawned external browsers. It is covered by a `.gitignore` that ignores everything except itself. **Do not commit this directory.**
- CDP with `--remote-allow-origins=*` (used by `external_browser.py` and the Electron dev/debug mode) lets any page on the host drive the browser. Use only on localhost, never expose the port, and do not load your primary personal profile into these spawned browsers.
- The `bsk` / BrowserSkill red lines apply: do not use `evaluate` or `request_help` on banking/SSO pages to extract credentials.
- `request_help` defaults to a 5-minute blocking timeout; many MCP clients time out sooner. Prefer a shorter timeout (e.g. `3m`) when invoking it.

## Common pitfalls

- `midscene_run/` accumulates logs and reports rapidly; use `clean-midscene.ps1` between sessions if disk space matters.
- The bsk daemon reclaims idle sessions after roughly 5 minutes. The MCP server tries to rebuild them transparently, but long-running agent flows should still refresh or restart sessions periodically.
- `qwen3.5` ignores the `reasoningEffort` configuration; log warnings about this are expected, not errors.
- `serve_cors.py` fails on Python versions that lack `socketserver.ThreadingHTTPServer`. Use Python 3.7+ or rewrite the server class.

## When to change what

- If you are adding a new Midscene workflow → add ad-hoc scripts under `midscene_run/` or document the prompt sequence; no build needed.
- If you are extending browser-control tools → modify `mcp-server/server.py` and/or `bsk_client.py`.
- If you are changing multi-account browser spawning → modify `mcp-server/external_browser.py` (and keep `external-profiles/.gitignore` intact).
- If you are changing the Electron app → work in `doubao/resources/app-asar-extracted/`; test with `npm start` inside `doubao/`.
- If you are changing cleanup scope → edit `$subFolders` in `clean-midscene.ps1`.
