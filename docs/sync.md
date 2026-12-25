# 持续同步使用指南

持续同步使用 SameProject v2 服务，支持按文件内容哈希（blob）去重增量传输、目录自动发现与一键接入。已有 `save`、`open`、`push` 和 v1 交接包仍可使用。

## Web 控制台与账密登录

部署服务时配置 `SAMEPROJECT_WEB_USER` 与 `SAMEPROJECT_WEB_PASSWORD` 后，直接用浏览器访问服务地址即可通过账密登录内置 Web 控制台：

- **文件浏览与阅读**：浏览项目文件树、渲染 Markdown（含相对路径内嵌图片）、预览图片/PDF/代码、下载文件。
- **在线管理**：新建或在线编辑 Markdown（保存即提交新版本并同步到各设备）、上传文件、重命名、安全删除。
- **历史快照与一键回滚**：查看每次同步的设备来源与变更摘要（新增/修改/重命名/删除），预览任意历史版本并一键恢复整项目或单个文件。
- **同步日志与设备令牌**：查看全站同步日志；可为每台设备手动签发、一键更换（立即吊销旧令牌）或吊销独立令牌。

客户端支持直接用账密登录自动保存设备令牌，无需再手动配置 `SAMEPROJECT_TOKEN` 环境变量：

~~~bash
python3 sameproject.py login --server https://sync.example.com --label "家里Mac"
~~~

## 绑定项目

### 方式一：目录模式（推荐，多文件/含图片项目）

用 `--all` 跟踪整个项目目录，或用 `--dir` 指定需要同步的子目录。后续新建的文件（Markdown、图片、HTML、脚本等）会自动纳入同步；默认跳过隐藏文件/目录（`.git`、`.DS_Store`、`.workbuddy*` 等）、`node_modules`、`Thumbs.db`、数据库与凭据，也支持在工作区根目录放 `.sameprojectignore` 或传 `--ignore` 排除自定义 glob。

~~~bash
python3 sameproject.py register --project demo --workspace ~/work/demo \
  --all --server https://sync.example.com
python3 sameproject.py sync --project demo
~~~

另一台设备（如公司 Windows PC）只需一条 `join` 命令即可绑定并拉取全部文件，无需重复输入文件路径：

~~~powershell
py -3 sameproject.py join --project demo --workspace D:\Work\Demo `
  --server https://sync.example.com
~~~

### 方式二：显式文件清单

只想同步固定几个文件时，可重复使用 `--file`：

~~~bash
python3 sameproject.py register --project demo --workspace ~/work/demo \
  --file notes/progress.md --server https://sync.example.com
python3 sameproject.py sync --project demo
~~~

`register` / `join` 只记录服务地址，令牌从实际启动客户端的进程读取，设置方法见[连接服务](agent-setup.md)。

初次绑定有现有文件时，内容相同可直接接续。同一个路径双方各有不同内容时，会先生成冲突报告。远端已有而本地缺少的选中文件会被导入。连续同步暂不传播删除或重命名。需要将旧版交接作为起点时，先用 `open` 恢复，再用 `register` 绑定持续同步。

## 日常使用

- `sync --project demo` 执行一次保存、增量上传、拉取和更新，适用于立即交接。仅传输改动过的文件内容块，未改动图片与资料自动复用缓存。
- `watch --project demo` 启动时同步，按文件元数据快路径监测变化，防抖同步并定时校对。正常结束会补一次同步。
- `run --project demo -- codex` 在本机项目目录启动前台 harness，开始前先同步，退出时保存。离线时可以继续使用已有文件，待发内容保留在 outbox。AGY 可以替换为已安装的 CLI 命令。
- WorkBuddy 桌面端可用外部 `watch`。第一次启动项目会话前先跑一次 `sync` 或 `join`；切换设备时可以再次手动同步，随后在 WorkBuddy 打开已绑定的项目目录。
- `status --project demo` 显示当前 head、模式、上次成功时间、待发数量和最近错误。
- `history --project demo` 查看项目历史快照与每次变更摘要；`restore --project demo --version <版本号> [--file <路径>]` 恢复整项目或单个文件。
- `trash --project demo` 查看本机 30 天安全回收站中的被删文件（过期自动清理，也可通过 `SAMEPROJECT_TRASH_DAYS` 调整天数）。
- `list` 列出本机已绑定的全部项目；`projects --server https://sync.example.com` 列出服务端已有项目。每个本地命令都可以用 `--state` 指定单独的本机状态目录，默认 `~/.sameproject`。
- `daemon install` / `daemon restart` / `daemon status` / `daemon uninstall` 管理本机零弹窗单进程后台守护（macOS `LaunchAgent` / Windows `pythonw.exe`）。

## OneDrive 伴生模式与 macOS 权限排障

对于已由 OneDrive / iCloud 同步的大目录，请使用 `--companion`（`register` / `join`）：SameProject 保持原目录严格只读，只在 `~/.sameproject/companions/<project>/` 中同步 `HANDOFF.md` 与自动扫描生成的 `WORKSPACE_INDEX.md`。

- **macOS `~/Library/CloudStorage/`（OneDrive）权限要求**：macOS TCC 默认不允许 `launchd` 后台 `python3` 进程读取 OneDrive（`CloudStorage`）目录；如果从受限 IDE/Agent 会话加载守护进程，可能触发 `PermissionError`。请按以下步骤处理：
  1. 在「**系统设置 → 隐私与安全性 → 完全磁盘访问权限**」中勾选/添加守护进程实际使用的 `python3`（可通过 `launchctl print gui/$(id -u)/com.sameproject.watch | grep program` 查看路径，例如 `/Library/Developer/CommandLineTools/usr/bin/python3` 或 Homebrew `python3`）。
  2. 在系统原生终端中执行 `python3 ~/.local/share/sameproject/sameproject.py daemon restart` 重新加载守护进程。
- **防空覆盖与乒乓熔断**：若源目录因权限不足或未挂载而不可读，客户端会显式报 `PermissionError` 并**拒绝用 0 文件空索引覆盖已有索引**；若跨端在 5 分钟内连续覆写 `WORKSPACE_INDEX.md` 超过 3 次，自动熔断索引刷新 15 分钟并写入 `status.warning`（不影响 `HANDOFF.md` 正常同步）。

退出码 `0` 表示成功，`3` 表示冲突，`4` 表示需要重试且本地改动仍在工作区或 outbox，`1` 表示配置、权限、校验或文件系统错误。`watch` 遇到冲突时退出并显示报告，暂时断网时继续定时重试。

## 冲突和中断

持续同步的冲突报告保存在本机状态目录 `~/.sameproject/projects/<project>/conflicts/` 下，含可用的 base、local、remote 文件和 diff，不弄乱项目父目录。普通合并可自动处理不同段落的编辑。同一处的不同编辑以及二进制（如图片）双方修改，需人工决定。

如果报告有 `remote_head`，先在工作区编辑冲突文件，再显式批准该次解决。列出报告中所有冲突文件，服务端 head 变化时先重新检查冲突。

~~~bash
python3 sameproject.py resolve --project demo --against <remote_head> \
  --file notes/progress.md
~~~

收到 `journal` 提示时先重试 `sync`，可以在断网时恢复工作区写入。若编辑器在写入期间造成冲突，先保留项目目录和日志中的副本；确认要保留的内容后，可把该日志整目录移到项目旁的独立备份目录，再运行 `sync` 重新对比。日志收尾后，原地更新实际替换的原文件会保留在旁边的 `.sameproject-merge.applied-…` 目录（自动保留最近 5 份，旧备份自动清理），编辑器若还持有旧文件也能找回写入内容。

SQLite、凭据、平台私有配置、原生会话和 `.git` 始终被拒绝。试点目录用独立副本，避免与 OneDrive 或 FNS 同时自动写入同一份文件。见[技术设计和迁移计划](continuous-sync.md)。
