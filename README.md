# Auto-web

一个基于 **Midscene.ai** 的视觉驱动浏览器自动化工作区。用自然语言（中文）指令指挥 AI 看网页截图、操作浏览器，完成多电商平台后台的查账、看数据等重复工作。

> 这不是一个常规应用项目：仓库里没有业务源代码、没有 `package.json`、没有构建/测试流程。它本质上是一套“用 CLI 驱动浏览器”的自动化环境及其运行产物。

## 工作原理

`midscene-web`（来自 npm 包 `@midscene/web`）作为**有状态的会话驱动器**运行：先 `connect` 到某个网址，再用循环的自然语言 `act` / `take_screenshot` 指令操作页面，最后 `disconnect`。每一步由视觉大模型（当前为阿里云百炼的 Qwen）读取截图、定位界面元素并执行点击/输入/滚动等动作。

## 目录结构

| 路径 | 说明 |
|------|------|
| `.env` | AI 模型密钥与配置（当前用阿里云百炼 Qwen）。**含密钥，勿外传、勿提交。** |
| `midscene_run/` | 运行产物：`log/`（日志）、`report/`（HTML 报告 + 截图）、`cli-report-session/`（当前会话指针）。可清理。 |
| `chrome-debug-profile/` | 持久的 Chrome 用户数据目录。之前登录过的**抖音 / 淘宝千牛 / 抖店账号会话**保存在这里，重开浏览器无需重新登录。**删掉会掉登录。** |
| `clean-midscene.ps1` | 清理 `midscene_run/` 运行产物的脚本（不动上面的 profile 和 `.env`）。 |
| `CODEBUDDY.md` | 给 CodeBuddy Code 看的仓库说明（英文）。 |

## 环境配置

AI 模型设置在 `.env`：

- `MIDSCENE_MODEL_API_KEY` — 服务商 API Key
- `MIDSCENE_MODEL_NAME` — 模型名（当前 `qwen3.6-flash`）
- `MIDSCENE_MODEL_BASE_URL` — OpenAI 兼容接口地址（阿里云百炼）
- `MIDSCENE_MODEL_FAMILY` — 模型族（当前 `qwen3.5`）

## 使用方式

在仓库目录下通过 `npx` 调起（命令不在 PATH 中，需走 npx 缓存里的 `@midscene/web`）：

```bash
npx @midscene/web connect --url <网址>   # 连接目标网站
npx @midscene/web act --prompt "中文指令" # AI 按自然语言操作页面
npx @midscene/web take_screenshot        # 截取当前视口
npx @midscene/web disconnect              # 断开会话
```

`act` 的指令越具体越好（写明可见的按钮文字、标签，必要时给纠偏步骤，例如“先 Ctrl+A 全选再重输”——日志显示模型偶尔会填错输入框）。

查看结果：
- HTML 运行报告：`midscene_run/report/*.html`（每次会话一个，内嵌截图）
- 截图：`midscene_run/report/screenshots/*.jpeg`
- 模块日志：`midscene_run/log/`（`cli-runner.log` 记录每条 CLI 命令；`agent-task-builder.log` 记录底层动作执行；`ai-*.log` 记录模型调用）

## 清理运行产物

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File ./clean-midscene.ps1          # 删除生成产物
powershell -NoProfile -ExecutionPolicy Bypass -File ./clean-midscene.ps1 -WhatIf # 预览，无改动
```

脚本只删除 `midscene_run/` 下的 `log/`、`report/`、`cli-report-session/` 及其中的零散文件；**不会**碰 `chrome-debug-profile/`（保留登录）和 `.env`（保留凭证）。改脚本顶部的 `$subFolders` 可调整清理范围。

## 之前用这个环境做过的事

从 `midscene_run/log/cli-runner.log` 追溯，历史任务包括：
- 打开**抖音**（douyin.com）看“推荐”、点评论气泡、滚动看更多评论、截图；
- 登录**淘宝千牛**（work.taobao.com）进入店铺；
- 登录**抖店**（fxg.jinritemai.com）后台，进「财务 → 收支账单」，把日期改为 2026-08-08 查当天的收入 / 支出日汇总。

即一个面向电商多平台后台的自动查账 / 看数据工作流。

## 注意事项

- `.env` 以及 `midscene_run/` 的日志、报告里可能包含**真实账号与密码**（用户名/密码出现在 `cli-runner.log` 的 `act` 指令里；会话在 `chrome-debug-profile/`）。不要扩大忽略规则暴露这些内容，也不要把含账号信息的报告贴到公开场合。
- `ai-model-adapter.log` 提示 `qwen3.5` 会忽略 `reasoningEffort` 配置——这是预期行为，不是报错。
