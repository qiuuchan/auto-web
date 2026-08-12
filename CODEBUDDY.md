# CODEBUDDY.md

This file provides guidance to CodeBuddy Code when working with code in this repository.

## What this repository is

This is **not** an application codebase. It is a workspace for running **Midscene.ai** vision-driven browser automation via the `midscene-web` CLI. There is no `package.json`, no source files to compile, and no unit-test framework. The repository consists of:
- `.env` — AI model credentials used to drive the automation.
- `midscene_run/` — all runtime output (logs, HTML reports, screenshots).
- `chrome-debug-profile/` — the persistent Chrome **user-data-dir** that Midscene drives; logins and sessions persist here across runs.

The `midscene-web` binary comes from the `@midscene/cli` package (`npx @midscene/cli` or a global install). It is invoked as a **stateful, session-oriented driver**: you connect to a URL, then issue a loop of natural-language `act` / `take_screenshot` commands, and finally disconnect.

## Commands

### Model configuration
AI model settings live in `.env` (do not commit changes that leak the key):
- `MIDSCENE_MODEL_API_KEY` — provider API key.
- `MIDSCENE_MODEL_NAME` — model id (currently `qwen3.6-flash`).
- `MIDSCENE_MODEL_BASE_URL` — OpenAI-compatible endpoint (Aliyun MaaS here).
- `MIDSCENE_MODEL_FAMILY` — model family (currently `qwen3.5`).

### Automation workflow (the only "run" commands here)
```
midscene-web connect --url <url>     # open/attach a tab to the target URL
midscene-web act --prompt "<nl>"     # AI performs a UI action described in natural language
midscene-web take_screenshot         # capture current viewport
midscene-web disconnect              # close the session
```
`act` prompts are the core primitive — the vision LLM locates UI elements and operates them (tap, type, scroll, navigate). Prompts should name visible element labels/text and may include corrective steps (e.g. "Ctrl+A then retype") because the model sometimes mis-fills inputs (see repeated login-retry prompts in the logs).

### Inspecting results
- HTML run reports: `midscene_run/report/*.html` (one per session, with embedded screenshots).
- Screenshots: `midscene_run/report/screenshots/*.jpeg`.
- Per-module logs: `midscene_run/log/` (e.g. `cli-runner.log` records every CLI command; `agent-task-builder.log` records low-level action execution; `ai-*.log` records model calls).
- Current session pointer: `midscene_run/cli-report-session/midscene-web.json` (`reportPath` points to the latest HTML report).

There is no build, lint, or test command in this repository.

### Cleanup
`midscene_run/` accumulates logs, HTML reports, and screenshots on every run. To wipe that generated output (while preserving `chrome-debug-profile/` logins and `.env` creds):
```
powershell -NoProfile -ExecutionPolicy Bypass -File ./clean-midscene.ps1          # delete generated output
powershell -NoProfile -ExecutionPolicy Bypass -File ./clean-midscene.ps1 -WhatIf # preview, no changes
```
Scope is the `log/`, `report/`, and `cli-report-session/` subfolders of `midscene_run/` (plus stray files inside it). Edit the `$subFolders` list in `clean-midscene.ps1` to change what gets removed.

## Architecture / mental model

- **Driver loop**: `connect` → (`act` | `take_screenshot`)* → `disconnect`. State (open tab, scroll position, logged-in session) lives in Chrome, not in the repo.
- **Persistence via Chrome profile**: `chrome-debug-profile/` is the `--user-data-dir`. Because it persists, an authenticated session (e.g. Taobao/千牛, Douyin) survives between CLI invocations — destroying or sharing this folder drops saved logins.
- **AI interpretation layer**: every `act` is resolved by a vision model (Qwen via Aliyun MaaS) that reads the screenshot, locates the element by the prompt, and emits a low-level action. Logs under `agent-task-builder.log` show the resolved `bbox`/`locatedPixelBbox` coordinates, which is the ground truth for "did it click the right thing".
- **Output is the deliverable**: there is no source to edit. "Changes" to this repo are new runs, which manifest as new reports/screenshots/logs under `midscene_run/`. Treat `midscene_run/` as generated output.

## Notes / caution
- `.env` and the logs/reports can contain **live credentials and account data** (usernames, passwords appear in `cli-runner.log` `act` prompts; sessions in `chrome-debug-profile/`). Do not broaden `.gitignore` to expose these, and never paste report contents containing account info into shared contexts.
- The model adapter logs warn that `qwen3.5` ignores `reasoningEffort` — expected, not an error.
