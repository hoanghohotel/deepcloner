# DeepCloner Universal Installer 1.5.3 — 简体中文指南

**安装器 1.5.3** 用于部署 **DeepCloner Agent Skill 1.5.3**。它不会安装 Codex/Claude/Gemini 程序，也不会注册原生插件市场。安装器本身无需 API Key 或联网。

## 要求

- Python 3.9+（推荐 3.11+）。
- 解压完整 ZIP，进入 `deepcloner` 目录。
- 对目标项目或用户目录具有写入权限。

## 快速开始

```bash
# 根据项目标记及 CLI 程序进行保守检测
python universal_installer.py detect --project .

# 预览操作，不写入文件
python universal_installer.py install --platform codex,claude,gemini,opencode --project . --dry-run

# 安装技能
python universal_installer.py install --platform codex,claude,gemini,opencode --project .

# 检查安装文件
python universal_installer.py doctor --platform codex,claude,gemini,opencode --project .
```

安装所有已定义目标：`python universal_installer.py install --platform all --project .`。自动检测并安装：`--platform detect`。如果检测失败，请明确填写平台名称。使用 `--scope user` 安装到当前用户的技能目录。

**升级：** `python universal_installer.py install --platform claude --project . --force`。`--force` 会替换旧的完整技能目录；请先备份手工修改的文件。默认情况下，安装器拒绝覆盖已有目录。

## 支持的目录

- Codex/Amp：`.agents/skills/deepcloner`
- Claude Code：`.claude/skills/deepcloner`
- Gemini CLI：`.gemini/skills/deepcloner`
- OpenCode：`.opencode/skills/deepcloner`
- Cursor：`.cursor/skills/deepcloner`
- GitHub Copilot：`.github/skills/deepcloner`
- Cline：`.cline/skills/deepcloner`
- Windsurf：`.windsurf/skills/deepcloner`
- Qoder：`.qoder/skills/deepcloner`
- Grok：`.grok/skills/deepcloner`（依赖产品版本，需检查是否识别）

`doctor` 仅检查文件，不能证明 AI 客户端实际加载了技能。安装后请重启会话并检查技能列表。有些客户端需要自然语言调用而不是 `/deepcloner` 命令；Codex 通常可以使用 `$deepcloner`。

## 故障排除

- **未检测到 agent：** 通过 `--platform` 手动选择。
- **已存在：** 先备份，再使用 `--force`。
- **没有权限：** 选择可写项目目录，不要无故提升为管理员。
- **插件 ZIP 无效：** 此安装器提供的是 Agent Skill，不是原生 marketplace plugin。

安装器完全离线运行，不读取密码、Cookies、网页证据或自动上传文件。i18n、Blueprint、Web AI Bridge 功能沿用 1.5.3。


1.5.3 升级时保留 `.deepcloner-backup-*` 备份。旧版 `install.py` 使用同一安全安装器，不再自动生成 Gemini 斜杠命令。删除备份前，请先移出技能发现目录。
