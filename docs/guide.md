# SameProject 小白使用指南：跨设备、跨 AI 工具无缝接力

> 一句话理解：**SameProject = 你的私人项目云盘（带 Web 控制台）+ 跨 AI 工具接力棒**。  
> 无论你在家里用 Mac + Antigravity，还是在公司用 Windows + WorkBuddy，或是临时切换 Codex / Claude Code，都不用再把项目背景和文件重新讲一遍。

---

## 一、整个系统是怎么跑起来的？（1 分钟看懂架构）

```mermaid
flowchart LR
  Mac["家里 Mac\n(Antigravity / Codex)\n1 个静默后台守护进程"] <-- "增量同步 + 内容去重\n(HTTPS)" --> NAS["NAS 私有服务 (Docker)\nSQLite 索引 + Blob 仓库\n历史快照 + 同步日志"]
  PC["公司 Windows PC\n(WorkBuddy / Codex)\n1 个静默后台守护进程 (零弹窗)"] <-- "增量同步 + 内容去重\n(HTTPS)" --> NAS
  Browser["手机 / 电脑浏览器\nWeb 控制台\n阅读 · 编辑 · 分组 · 快照回滚"] <--> NAS
```

- **服务端（NAS 上的 Docker 容器）**：24 小时在线，只存你自己的私有数据；同时提供**网页控制台**，打开网址就能用账号密码登录，在线看文档、管理项目、回滚历史版本。
- **客户端（每台电脑上的轻量 Python 工具）**：不用自己每次手动同步。装好**零弹窗后台守护**后，每台电脑只在后台静默跑 **1 个进程**，自动照看这台电脑上绑定的所有项目。
- **AI 技能（`sameproject` Skill）**：装给你的 AI 工具后，你只需说自然语言（例如“帮我做好交接”或“接手这个项目继续做”），AI 就会自动读写交接笔记并触发同步。

---

## 二、网页控制台能做什么？

直接用浏览器打开你的 SameProject 网址，用账号密码登录即可：

1. **按大项目分组 & 一眼看懂项目**：
   - 左侧「项目列表」支持按**大项目分组**（如 `狼人杀产品工作`、`测试试点`、`个人工具`），每个分组和文件夹都支持**展开/收起**。
   - 每个项目清晰显示**中文名称**和等宽 **`ID: xxx` 徽章**（点一下 ID 即可复制发给 AI），点项目旁的 `✎` 按钮可随时修改所属大项目、中文名和一句话简介。
2. **文件阅读与在线管理**：
   - 直接在线渲染 Markdown（含相对路径图片）、预览图片/PDF、高亮查看代码/JSON。
   - 支持直接在网页上新建文档、编辑保存、上传文件、重命名、安全删除——保存后几秒内自动同步到所有电脑。
3. **历史快照（防误删时光机）**：
   - 每一次同步和网页修改都会自动生成一个**不可变历史快照**。随时可以预览任意历史版本，一键把**整个项目**或**单个文件**恢复到当时的状态。
4. **同步日志**：
   - 清楚记录每次变动来自哪台设备（支持给设备起好记的名字，如“家里 MacMini”“公司 PC”），以及新增、修改、重命名、删除了哪些文件。
5. **设备与令牌 + 账号设置**：
   - 随时**修改登录密码**、切换**浅色 / 深色 / 跟随系统**主题。
   - 需要单独令牌时，可在此一键**生成、更换或吊销**每台设备的独立令牌。
   - 最下方提供**“小白一键接入”提示词卡片**：直接点「复制提示词」发给 AI 工具，完全不用背命令。

---

## 三、日常跨设备 / 跨 AI 接力怎么用？（最常用场景）

### 场景 1：新电脑首次接入（不用敲命令）
1. 登录你的 SameProject 网页控制台 → 切到 **「设备与令牌」** 页签。
2. 找到 **① 首次在这台电脑安装并接入 SameProject**，点「复制提示词」。
3. 把这段话直接发给你正在用的 AI 工具（WorkBuddy / Antigravity / Codex / Claude Code 等），按它的提示完成登录与静默守护安装即可。

### 场景 2：下班前 / 切换 AI 工具前（交出接力棒）
直接对当前 AI 说（或复制控制台里的提示词 ③）：
> 「我准备换一台电脑（或换一个 AI 工具）继续这个项目。请把本轮确认的结论、完成的工作、关键文件路径和下一步待办写进交接笔记，并用 SameProject 同步上传。」

### 场景 3：换到另一台电脑 / 另一个 AI 后（接过接力棒）
直接对新的 AI 说（或复制控制台里的提示词 ②）：
> 「请用 SameProject 拉取当前项目最新内容，阅读交接笔记，用几句话告诉我上次做到哪里、定过哪些结论以及下一步待办，确认后我们接着做。」

---

## 四、两种同步模式怎么选？（特别适合已有 OneDrive 的情况）

| 模式 | 适用场景 | 同步方式 | 会不会和 OneDrive 打架？ |
| --- | --- | --- | --- |
| **完整目录模式**（`--all` / `--dir`） | 文档、笔记、PRD、配图、轻量代码（非 OneDrive 托管，或中小项目） | 双向同步整个目录，内容去重 + 并行传输，增量同步 < 1 秒 | 请勿与 OneDrive 同步同一个目录 |
| **OneDrive 伴生模式**（`--companion`） | **已经由 OneDrive / iCloud 同步的大项目**（如上 GB 的数据分析、素材库） | **绝不往 OneDrive 写入任何文件，也不重复同步大文件**；只在本机独立伴生目录同步交接笔记（`HANDOFF.md`）+ 自动只读扫描的目录清单（`WORKSPACE_INDEX.md`） | **零冲突、不重复干活，完美互补** |

### 伴生模式怎么绑定？
```bash
# 第 1 台电脑（绑定已有 OneDrive 目录）
python3 ~/.local/share/sameproject/sameproject.py register \
  --project data-analysis \
  --workspace "/你的/OneDrive/01_数据分析" \
  --companion --server https://你的域名
python3 ~/.local/share/sameproject/sameproject.py sync --project data-analysis

# 第 2 台电脑（一键加入，指向这台电脑上的 OneDrive 目录）
python3 ~/.local/share/sameproject/sameproject.py join \
  --project data-analysis \
  --workspace "C:\Users\你\OneDrive\01_数据分析" \
  --companion --server https://你的域名
```
绑好后，OneDrive 继续安心同步你的大表格和原始数据，SameProject 在独立的 `~/.sameproject/companions/data-analysis/` 里同步 `HANDOFF.md`（进展与决策）和 `WORKSPACE_INDEX.md`（整个 OneDrive 目录的最新文件清单），两台电脑的 AI 都能第一时间掌握全局！

---

## 五、什么是“零弹窗单进程多项目”后台守护？

- **以前**：每同步一个项目，就要开一个命令行窗口跑 `watch --project xxx`，电脑容易弹黑框、挂着一堆窗口。
- **现在**：无论你绑定了 2 个还是 20 个项目，只需安装 **1 个系统级静默后台守护**：
  ```bash
  # 安装并立即启动（开机自启、零弹窗）
  python3 ~/.local/share/sameproject/sameproject.py daemon install

  # 查看运行状态与最近日志
  python3 ~/.local/share/sameproject/sameproject.py daemon status

  # 如需停用并卸载开机自启
  python3 ~/.local/share/sameproject/sameproject.py daemon uninstall
  ```
- **实现原理**：
  - **macOS**：注册系统原生 `LaunchAgent`（`~/Library/LaunchAgents/com.sameproject.watch.plist`），后台静默运行，异常自动拉起。
  - **Windows**：使用 `pythonw.exe`（无窗口解释器）+ `CREATE_NO_WINDOW` 启动，并写入当前用户自启注册表（无需管理员权限），**彻底零黑框弹窗**。
  - **动态发现**：以后新增任何同步项目，守护进程会自动发现并接管，无需重启。
  - **故障隔离**：单个项目网络波动或产生冲突，不会影响其他项目继续同步。

---

## 六、防误删与冲突保护机制（放心用，丢不了文件）

1. **本地 30 天回收站**：当另一台设备或网页端删除/覆盖了某个文件时，本机不会直接永久抹除，而是先把旧文件移入 `~/.sameproject/projects/<项目ID>/trash/YYYY-MM-DD/`，默认保留 **30 天**后自动清理（可用 `sameproject.py trash --project <项目ID>` 查看）。
2. **服务端永久不可变快照**：网页端「历史快照」保留每一次版本记录，误删或改坏都能随时一键恢复整项目或单文件。
3. **智能三方合并 + 零覆盖冲突保护**：
   - 两台电脑同时改同一个文档的**不同段落** → 自动三方合并，无缝融合。
   - 两台电脑同时改**同一行**（或一端删了另一端改了） → 绝不静默覆盖！自动把双方版本与差异报告存到 `~/.sameproject/projects/<项目ID>/conflicts/`，等你确认后通过 `resolve` 提交。
