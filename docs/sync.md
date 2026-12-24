# 持续同步使用指南

持续同步使用 SameProject v2 服务。已有 `save`、`open`、`push` 和 v1 交接包仍可使用。第一批建议只选明确要跨设备接力的 Markdown 项目文件。

## 绑定项目

在两台设备安装客户端后，分别运行 `register`。两边使用相同的项目 ID 和相对文件路径，`--workspace` 指向各自现有项目目录。多选文件时重复 `--file`。

~~~bash
python3 sameproject.py register --project demo --workspace ~/work/demo \
  --file notes/progress.md --server https://sync.example.com
python3 sameproject.py sync --project demo
~~~

Windows 可以用 `py -3 sameproject.py`，并将工作区改为例如 `D:\Work\Demo`。项目 ID 按每个项目独立设置。不同设备或 harness 的显示名称由各自保留。`register` 只记录服务地址，令牌从实际启动客户端的进程读取，设置方法见[连接服务](agent-setup.md)。

初次绑定有现有文件时，内容相同可直接接续。同一个路径双方各有不同内容时，会先生成冲突报告。远端已有而本地缺少的选中文件会被导入。连续同步暂不传播删除或重命名。需要将旧版交接作为起点时，先用 `open` 恢复，再用 `register` 选择需要持续同步的文件。

## 日常使用

- `sync --project demo` 执行一次保存、上传、拉取和更新，适用于立即交接。
- `watch --project demo` 启动时同步，文件变化后防抖同步，并定时校对。正常结束会补一次同步。
- `run --project demo -- codex` 在本机项目目录启动前台 harness，开始前先同步，退出时保存。离线时可以继续使用已有文件，待发内容保留在 outbox。AGY 可以替换为已安装的 CLI 命令。
- WorkBuddy 桌面端可用外部 `watch`。第一次启动项目会话前先跑一次 `sync`；切换设备时可以再次手动同步，随后在 WorkBuddy 打开已绑定的项目目录。
- `status --project demo` 显示当前 head、上次成功时间、待发数量和最近错误。每个命令都可以用 `--state` 指定单独的本机状态目录，默认 `~/.sameproject`。

退出码 `0` 表示成功，`3` 表示冲突，`4` 表示需要重试且本地改动仍在工作区或 outbox，`1` 表示配置、权限、校验或文件系统错误。`watch` 遇到冲突时退出并显示报告，暂时断网时继续定时重试。

## 冲突和中断

冲突报告保存在项目目录旁，含可用的 base、local、remote 文件和 diff。普通合并可自动处理不同段落的编辑。同一处的不同编辑以及二进制双方修改，需人工决定。

如果报告有 `remote_head`，先在工作区编辑冲突文件，再显式批准该次解决。列出报告中所有冲突文件，服务端 head 变化时先重新检查冲突。

~~~bash
python3 sameproject.py resolve --project demo --against <remote_head> \
  --file notes/progress.md
~~~

收到 `journal` 提示时先重试 `sync`，可以在断网时恢复工作区写入。若编辑器在写入期间造成冲突，先保留项目目录和日志中的副本；确认要保留的内容后，可把该日志整目录移到项目旁的独立备份目录，再运行 `sync` 重新对比。日志收尾后，原地更新实际替换的原文件保存在旁边的 `.sameproject-merge.applied-…` 目录，编辑器若还持有旧文件也能找回写入内容。当前版本不自动清理历史或这些备份。

同步路径只来自显式文件清单。SQLite、凭据、平台私有配置、原生会话和 `.git` 会被拒绝。试点目录用独立副本，避免与 OneDrive 或 FNS 同时自动写入同一份文件。见[技术设计和迁移计划](continuous-sync.md)。
