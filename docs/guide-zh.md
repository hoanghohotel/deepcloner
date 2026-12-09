# DeepCloner v1.3.0 — 详细使用指南（简体中文）

## 1. 产品用途与限制
DeepCloner 是适用于 Codex、Claude Code、Gemini CLI、Cursor、GitHub Copilot 和 Grok Build 的 Agent Skill。它基于真实证据帮助分析与重建网站，包括路由、弹窗、CSS、字体、图标、媒体、移动布局和视觉对比。**不能保证 100% 还原**，也不会绕过 CAPTCHA、WAF、登录、速率限制或网站访问规则。能在浏览器中打开网页，不代表获准自动采集。仅使用获得授权的网页内容和资源。

## 2. 环境要求
- Python 3.10 及以上（推荐 3.11+）、Node.js 20 及以上。
- 浏览器自动化：在合适的 Node 项目中运行 `npm install playwright` 和 `npx playwright install chromium`。
- 图片对比：`python -m pip install Pillow`。
- Browser Companion 需要桌面版 Chrome 或 Edge。
- 交互式登录需要可见图形桌面，纯无头云环境不会自动弹出本机窗口。

## 3. 安装与升级
解压 ZIP，在含 `install.py` 的根目录打开终端：

```bash
python install.py --platform all --project /path/to/project
python install.py --platform all --project /path/to/project --force
```

第二条会覆盖已安装的 DeepCloner Skill 文件；如果曾手动修改，请先备份。单独安装可指定 `--platform cursor`、`copilot`、`grok`、`claude`、`gemini` 或 `codex`。安装器复制 `SKILL.md`、脚本、参考资料、三语文档及扩展程序；Gemini 还会安装 `.gemini/commands/deepcloner.toml`。

在支持的 Agent 中使用 `/deepcloner https://example.com`；Codex 通常使用 `$deepcloner https://example.com`。不同版本对斜杠命令的支持可能不同，如果未出现，请重启 Agent 或明确要求使用 `deepcloner` Skill。

## 4. 选择构建模式
- **Foundation（默认）**：分析具有代表性的页面类型、布局、设计变量、字体和组件，建立可扩展基础，不代表完整复制网站。
- **Selective**：仅处理指定路由，如 `--mode=selective --routes=/home,/projects`。
- **Full**：在许可范围和预算内尽可能检查所有可访问路由及交互状态；无法查看的内容必须标为 BLOCKED。
- **Extend**：在已有基础上开发新功能，明确区分原站实际观察内容与自主扩展内容。

可通过 `--max-pages=25 --depth=2` 指定采集预算；这些属于 Skill 的指令参数，并非每个 Agent 都支持的独立 CLI 参数。

## 5. 选择检查方式
- **Auto**：在允许自动检查的公开页面使用 Playwright。
- **Interactive**：用户在独立浏览器中自行登录，只自动执行允许的检查。
- **Assisted**：用户在普通 Chrome/Edge 中手动打开页面或弹窗，通过扩展逐一采集。
- **Offline**：利用用户合法导出的 JSON、HAR、截图等证据，无需自动访问目标站点。

示例（Agent 指令）：

```text
/deepcloner https://example.com --mode=foundation --inspect=assisted
/deepcloner https://example.com --mode=selective --routes=/dashboard,/projects --inspect=interactive
/deepcloner https://example.com --mode=full --inspect=auto
```

`--inspect` 是 Skill 级约定，不保证所有 Agent 终端都直接解析。

## 6. 初始访问状态检查

```bash
node scripts/access_assess.mjs https://example.com --out docs/deepcloner/access-report.json
```

脚本只使用 Chromium 访问目标页面一次，可能给出 `ACCESSIBLE_PUBLICLY`、`LOGIN_REQUIRED_OR_REDIRECT`、`MANUAL_REVIEW_REQUIRED`、`BLOCKED_OR_RESTRICTED` 或 `NAVIGATION_FAILED`。这是启发式判断，不代表许可、已登录或完整采集；不会尝试绕过挑战。

## 7. 交互式登录

```bash
node scripts/browser_session.mjs https://example.com --auth interactive
node scripts/browser_session.mjs https://example.com --auth resume
```

浏览器使用仓库之外的独立配置目录（通常是 `~/.deepcloner/profiles/<hostname>/chromium`）。用户直接在浏览器里输入密码、完成 SSO/MFA，并在终端按 Enter。脚本**不会自动验证是否登录成功**，也不会自动扫描完整仪表盘。配置目录可能包含有效 Cookie，应保护权限，不要提交 Git 或发送给他人，不再使用时删除。

## 8. 安装 Browser Companion 扩展（Chrome/Edge）
1. 打开 `chrome://extensions` 或 `edge://extensions`。
2. 开启**开发者模式**，点击 **Load unpacked／加载已解压的扩展程序**。
3. 选择包含 `manifest.json` 的 `extension/` 文件夹（来自 ZIP 或已安装 Skill）。
4. 通过常规浏览器打开授权网站，按需登录并进入目标路由。
5. 检查弹窗时请**先手动打开弹窗**。
6. 点击 DeepCloner Companion 图标。默认仅采集可见元素的几何位置、计算样式、字体描述和资源 URL 元数据，**不采集可见文字，也不截图**。
7. 如确有必要且获授权，可选择 **Include visible text** 或 **Capture visible screenshot**；这些内容可能包含私人信息。点击 **Inspect current tab**。
8. 检查预览摘要，点击 **Export reviewed evidence** 并确认。文件将保存在 `Downloads/deepcloner-evidence/`。
9. 将 JSON/PNG 发送给 AI 之前必须检查并脱敏。对每个所需路由、弹窗状态和视口重复操作。

扩展不会自动爬取链接、登录或向服务器上传，也不会完整导出 CSS/JS 源码。资源 URL 已移除查询字符串，但路径、可见文字与截图仍可能暴露敏感内容，因此必须人工审核。

## 9. 离线证据与 HAR

```bash
python scripts/import_evidence.py ./capture.json --out docs/deepcloner/import-summary.json
python scripts/import_evidence.py ./sanitized.har --out docs/deepcloner/har-summary.json
```

以上命令仅创建**元数据摘要**，不复制 Cookie、Authorization Header、请求正文或完整 HAR。原始 HAR 仍可能含敏感信息，需在开发者工具中选择 sanitized 导出并进一步检查。只有截图时，应使用 Foundation，并将无法确认的 CSS、字体或 JS 细节标记为 UNKNOWN/INFERRED。

## 10. 截图、视觉对比与证据验证

```bash
node scripts/capture.mjs https://example.com --out docs/deepcloner/captures --viewport 1440x900
python scripts/visual_diff.py reference.png local.png --out docs/deepcloner/diffs
python scripts/plan.py https://example.com --mode foundation --out docs/deepcloner/run
python scripts/verify.py --run-dir docs/deepcloner/run --mode foundation
```

`capture.mjs` 仅执行有限的单页被动采集，**不会**自动打开弹窗或遍历全部路由。`visual_diff.py` 对尺寸相同的图像作精确像素比较，输出 `diff.png`、`overlay.png`、`metrics.json`；结果不能单独证明视觉一致。`verify.py` 验证已申报的证据文件与状态，**不会独立评估图像正确性**，仍需进行交互、响应式和代码质量测试。

## 11. 常见问题
- 找不到 `playwright`：安装 npm 依赖并安装 Chromium 浏览器二进制文件。
- 无法弹出登录窗口：改在有桌面的电脑上运行，或选择 Assisted/Offline。
- CAPTCHA/WAF/403：停止自动化，申请正式权限或在允许范围内手动采集；不要使用旋转代理、指纹伪装或验证码破解。
- 漏掉弹窗：先手动打开，再分别采集；无法观察的状态标记 BLOCKED。
- 扩展无法加载：必须选择直接含有 `manifest.json` 的目录；浏览器内部页面可能限制运行。
- Diff 过大：优先核对字体、视口、数据和滚动位置，再调整 CSS。
- 已安装旧版：备份后使用 `--force`。
- 登录过期：由用户重新登录，不自动填写密码或 MFA。

## 12. 交付验收与隐私
在 `docs/deepcloner/` 保存路由清单、状态清单、授权资源来源、reference/local/diff 图片、阻塞项及测试报告。仅有截图不意味着 VERIFIED。Full 模式必须检查导航、弹窗、响应式、交互行为与支持的浏览器。浏览器配置、未清洗的 HAR 或含私人信息的图片不要提交 Git，也不要未经检查直接上传 AI 云服务。


## v1.4.0 — Chrome、Brave、Edge 与 Firefox 扩展

**构建：** 在 `deepcloner` 目录运行 `python browser-extension/build.py --out dist/extensions`，生成四套解压目录及 ZIP 文件。

**Chrome：** 打开 `chrome://extensions`，开启开发者模式，选择 **加载已解压的扩展程序**，选择 `dist/extensions/chrome`。**Brave：** 在 `brave://extensions` 选择 `brave` 目录。**Edge：** 在 `edge://extensions` 选择 `edge` 目录。**Firefox：** 打开 `about:debugging#/runtime/this-firefox`，选择 **临时载入附加组件**，选择 `dist/extensions/firefox/manifest.json`。Firefox ZIP 未签名，长期安装发布需 Mozilla 签名。

**操作流程：**（1）打开有权访问的网站并手动登录。（2）进入指定页面或打开弹窗。（3）点击扩展图标并选择 Foundation/Selective/Full。（4）如有必要，手动启用文本或截图，默认关闭。（5）点击 **Capture current state** 并命名。（6）对其他弹窗与状态重复采集。（7）点击 **Review & export**，审阅记录，确认后下载 JSON。（8）分享给 AI 前再次检查 JSON 并删除隐私信息，最后点击 **Clear all** 清除本地记录。

**限制：** 不会自动爬取、下载原始 CSS/JS、自动打开弹窗、绕过 CAPTCHA/WAF 或上传至第三方。虽然删除 URL 查询参数，截图、正文、路径中仍可能包含敏感信息。最多保存 20 条、8 MiB，本功能尚未完成所有真实浏览器版本的端到端验证。


## v1.5.0 — 蓝图与免费网页 AI

手动审查并清理导出的 JSON 后，运行以下命令。蓝图仅记录页面、状态快照和候选功能，**不能证明原站点后端的真实结构**。用户可手动上传文件并将提示词复制到 ChatGPT／Claude／Gemini 网页版，无需 API 密钥。生成结果需要验证和人工审核。

```bash
python scripts/blueprint.py reviewed-capture.json --out my-blueprint
python scripts/web_ai_bridge.py my-blueprint/blueprint.json --out ai-tasks
python scripts/validate_ai_output.py --blueprint my-blueprint/blueprint.json --result ai-response.json
```

See `CHANGELOG.md` and `references/blueprints.md`.

## v1.5.1 — 多语言输出（必须使用国际化，禁止硬编码文案）

生成的网站及移动应用必须使用 i18n 资源目录，不能在组件中硬编码中文、英语、越南语或其他界面文字。网站观察到的语言仅是证据；默认语言、源语言、目标语言由项目负责人确认。缺少的翻译不得编造。

```bash
python scripts/i18n_catalog.py reviewed-capture.json --out my-i18n --source-locale vi --target-locales en,zh-CN --reviewed-text
python scripts/check_i18n.py --dir my-i18n/locales --source-locale vi
```

仅在审查证据的隐私与使用权限后使用 `--reviewed-text`。未翻译的值为 `null`，检查将失败，直到人工确认翻译。详见 `references/i18n.md`（复数、回退、RTL、SEO、API、移动应用）。

## v1.6.0 — 多设备智能分析与可配置国际化层

DeepCloner v1.6.0 独立评估各浏览器与设备配置文件，绝不假设缩放桌面窗口即可还原移动端界面：

- **设备配置管理 (`scripts/device_profiles.py`)**：支持 `desktop-chromium`、`desktop-firefox`、`desktop-webkit`、`iphone`、`android-phone`、`ipad-portrait`、`ipad-landscape`、`android-tablet`，支持合并人工审查的真机证据，并严格区分 `emulated` 与 `physical`（`captureSource`）。
- **自适应 UI 检测 (`scripts/adaptive_ui.py`)**：识别 `RESPONSIVE_WEB_DESIGN`、`ADAPTIVE_DESIGN`、`DYNAMIC_SERVING`、`MOBILE_URLS`、`DEVICE_SPECIFIC_SPA`、`HYBRID` 或 `UNKNOWN`，并输出全部 7 个 JSON 工件（`device-profiles.json`、`device-feature-matrix.json`、`route-variants.json`、`layout-strategy.json`、`responsive-breakpoints.json`、`interaction-states.json`、`cross-device-quality.json`）。
- **跨设备视觉 QA (`scripts/cross_device_visual_qa.py`)**：仅当 `browserProfile`、`viewport`、`locale`、`theme` 和 `interactionState` 完全匹配时才执行像素对比；支持 `ignoreRegions` 遮罩、`maxDiffRatio` / `maxMeanDiff` 阈值，并明确输出 `functionalE2ERequired: true` 与 `visualPassIsNotFunctionalPass: true`。
- **可配置 i18n 脚手架 (`scripts/i18n_scaffold.py`) 与 Free-first 边界 (`scripts/edition_boundaries.py`)**：为任意配置的 `sourceLocale`、`defaultLocale`、`targetLocales`（如 `fr`、`ja`、`ar`）生成 `src/i18n/` 运行时与 `src/locales/<locale>.json`，支持 RTL、复数规则、`Intl` 格式化、`hreflang`、校验消息及长译文膨胀检测。

```bash
python scripts/device_profiles.py --locale fr --theme dark --out out/device-profiles.json
python scripts/adaptive_ui.py snapshots.json --out out/multi-device
python scripts/i18n_scaffold.py --out my-app --source-locale fr --default-locale fr --target-locales ja,ar
```


## v2.0.0 — 统一内核、本地 MCP 服务器与深度 JS AST 分析

DeepCloner v2.0.0 引入本地优先的 SQLite 内核 (`.deepcloner/core.sqlite`)、原子化 17 阶段证据门禁、SHA-256 内容寻址存储、统一 CLI (`scripts/deepcloner_cli.py`)、支持并发及 `notifications/cancelled` 子进程终止的 `stdio` JSON-RPC 2.0 MCP 服务器 (`scripts/mcp_server.py`)、`hot-cold` 工具按需发现 (`discover_tools`)、锁定 `@babel/parser@8.1.5` 的零执行 JS AST 引擎 (`scripts/js_ast_engine.py`)、防 DNS 重绑定与 Playwright SSRF 隔离、`rea-agents@7.0.0` 可选集成、多浏览器独立基准门禁 (`benchmark/independent_benchmark.py --mode release`) 及实测 Token 预算优化。

```bash
# 一并安装 Skill 与项目级 MCP 配置
python universal_installer.py install --platform claude,codex,cursor,gemini --project . --mcp
python universal_installer.py mcp-doctor --platform claude,codex,cursor,gemini --project .

# 统一 CLI 与 Token 优化基准测试
python scripts/deepcloner_cli.py mcp-doctor --profile hot-cold
python benchmark/run_token_benchmark.py
python benchmark/independent_benchmark.py --mode release
```

另请参阅 [MCP_TOOLS.md](../MCP_TOOLS.md)、[ARCHITECTURE.md](../ARCHITECTURE.md)、[MIGRATION_GUIDE.md](../MIGRATION_GUIDE.md)、[SECURITY_REPORT.md](../SECURITY_REPORT.md) 与 [AUDIT_REMEDIATION.md](../AUDIT_REMEDIATION.md)。
