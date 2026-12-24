# 同步目录

SameProject 按项目保存交接。每次保存生成一个独立版本，包含你选定的资料、一个 Markdown 交接笔记和所需的 Markdown 技能。

容器内的 `/data` 由 Compose 数据卷持久保存。

~~~text
/data/
└── projects/
    └── my-project/
        ├── <较早版本>.zip
        └── <当前版本>.zip
~~~

每份 ZIP 的内部结构如下。本地 `--store` 使用相同结构，直接以 `<项目>/<版本>/` 目录存放。

~~~text
<版本>/
├── manifest.json
└── workspace/
    ├── materials/
    │   └── notes.md
    ├── notes/
    │   └── progress.md
    └── .agents/
        └── skills/
            └── project-review/
                ├── SKILL.md
                └── references/
                    └── checklist.md
~~~

- `manifest.json` 记录项目、版本、交接笔记相对路径，以及各文件的类型和校验值。
- `workspace/` 内保留选中文件的相对路径。资料和记忆可以按原项目的习惯命名。`materials/` 和 `notes/` 是示例。
- `.agents/skills/` 是技能入口。恢复完成后，`workspace/` 里的内容直接出现在目标项目目录，接手工具可从那里加载技能。
- 一个版本包含当次选中的全部文件。当前服务以版本为单位保存，大小上限为 100 MiB。省略版本号时，按合法的 UTC 版本时间戳取最新一份。客户端和服务端拒绝无效日期和超前超过 5 分钟的版本。5 分钟用于容纳轻微设备时钟偏差。

备份时保留整个 Docker 数据卷。镜像装的是程序，数据卷保存你的交接内容。

恢复时使用工作目录旁的操作系统文件锁。崩溃后内核会释放持锁状态，后续重试可复用该锁文件。升级时如遇旧版锁目录，先确认旧进程已退出，再按错误信息移动该标记并重试。
