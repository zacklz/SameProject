# OnwardDesk

**简体中文** · [English](README_EN.md)

切换 AI 工具，也能从上次停下的地方继续。

在 Antigravity（AGY）里做完一轮产品策划，用 OnwardDesk 保存项目文件、已定结论、待办和所需技能。换到 Codex，打开恢复出的工作区，就能接着做。

## 核心功能

- **保存进展**。选定交接笔记、项目资料和 Markdown 技能，打包成一个可回看的版本。
- **打开项目**。校验文件内容后，在新工作区还原资料和记忆。接手的工具可以加载还原到 `.agents/skills/` 的技能。
- **打开历史版本**。按版本号恢复较早的交接，方便回看当时的资料和决策。

## 已跑通的交接

同机试点从 AGY 保存了 7 个文件，在另一目录中由 Codex 接手。Codex 读出了表格中的 12 次点击和 40 人样本，算出 30% 的点击率，找回交接笔记里的待定问题，并引用恢复出的 PRD 规则给出下一步建议。产品资料和记忆使用演示数据。

## 快速上手

需要 Python 3.9 或更新版本。在仓库目录中运行。示例假设 `~/campaign` 内已有 `notes/progress.md`、`materials/brief.md` 和 `.agents/skills/product-review/SKILL.md`，请按实际路径替换。

~~~sh
python3 onwarddesk.py save --store ~/onwarddesk-store --project campaign \
  --workspace ~/campaign --note notes/progress.md \
  --file materials/brief.md --skill .agents/skills/product-review
python3 onwarddesk.py open --store ~/onwarddesk-store --project campaign \
  --into ~/campaign-resumed
~~~

在新目录 `~/campaign-resumed` 启动接手的 AI 工具，让它读取 `notes/progress.md` 并加载项目技能。需要打开旧版本时，为 `open` 加上 `--version 版本号`。

## 版本范围

当前版本使用本地目录保存交接。技能包支持 `SKILL.md` 和 `references/` 中的 Markdown。各工具的原生插件、脚本、hooks 和账户授权由目标工具配置。跨设备私有服务在规划中。

[工作流技能](.agents/skills/onwarddesk/SKILL.md) · [设计说明（English）](docs/design.md)

运行本地测试：`python3 -m unittest discover -s tests -v`。
