# 安装技能和连接服务

每台运行 AI 工具的设备都需要 Python 3.9+、SameProject 客户端和 `sameproject` 技能。Docker 服务部署一次，各设备共用服务地址和令牌。

## 对你的 AI 工具说

> 请从 https://github.com/zacklz/sameproject 安装 SameProject。把整个公开仓库克隆到 `~/.local/share/sameproject`，将其中的 `.agents/skills/sameproject` 安装为当前工具支持的个人技能。若已经装过，先检查现有路径。运行 `python3 ~/.local/share/sameproject/sameproject.py --help` 检查客户端，并告诉我本工具能否加载这个技能。服务令牌由我配置到执行环境。

Codex 和 Antigravity 可以使用共用的个人技能目录 `~/.agents/skills/sameproject/`。项目级安装可用当前工作区的 `.agents/skills/sameproject/`。WorkBuddy 可以从「技能 → 添加技能 → 上传技能」导入本地技能包；同时让执行命令的工具能访问上面的客户端目录。新开会话或刷新技能列表后，检查是否识别到 `sameproject`。[Codex 技能文档](https://developers.openai.com/codex/skills) · [Antigravity 技能文档](https://antigravity.google/docs/skills/) · [WorkBuddy 技能文档](https://wb.tencentbuddy.com/docs/workbuddy/From-Beginner-to-Expert-Guide/Function-Description/Skills-Market)

## 把服务地址和令牌交给客户端

给 **实际运行 agent 或其终端命令的进程** 配置这两个环境变量。

| 变量 | 值 |
| --- | --- |
| `SAMEPROJECT_SERVER` | agent 能访问的服务地址，如 `https://sync.example.com`，直接填服务根地址 |
| `SAMEPROJECT_TOKEN` | 部署 Docker 服务时设置的同一串令牌，由客户端作为 Bearer Token 发送 |

地址可以直接告诉 agent。令牌通过启动环境或部署工具的私密变量注入，技能从环境使用它。令牌值留在配置环境里。

从 macOS 或 Linux 终端启动 Codex 或 Antigravity CLI 时，可在该终端运行下方命令，再从同一个终端启动工具。输入令牌时终端会隐藏字符。

~~~sh
export SAMEPROJECT_SERVER='https://sync.example.com'
printf 'SameProject token: '
IFS= read -r -s SAMEPROJECT_TOKEN
printf '\n'
export SAMEPROJECT_TOKEN
~~~

桌面应用、远程 agent 或 cc-connect 的后台进程有各自的启动环境。将变量放在实际运行命令的那一侧，并重新启动相关会话。Compose 默认绑定服务器自己的 `127.0.0.1`。从其他设备接入时填可访问的 HTTPS 或隧道地址。详见 [Docker 使用说明](docker.md)。

## 日常说法

> 用 SameProject 保存当前项目的进展。项目 ID 是 `my-project`，带上本轮交接笔记和我选中的项目资料，上传到已配置的服务，告诉我版本号。

> 用 SameProject 接手 `my-project`，从已配置的服务取最新交接。恢复到新目录，先告诉我上次进展、待办和可以加载的技能。

两端使用同一个项目 ID。接手时也可指定旧版本号。上传失败时，客户端把版本留在本地交接目录，可用 `push` 重试同一版本。


## 持续同步

需要自动保存时，先在每台设备为同一项目 ID 注册本机目录和文件清单，再运行 watcher。若从桌面应用启动 agent，将服务令牌放在实际运行同步命令的环境里。外部 watcher 可以独立运行，agent 直接读取同一项目目录。[持续同步使用指南](sync.md)
