# SameProject

**简体中文** · [English](README_EN.md)

是否为 Codex 额度耗尽，转战 Antigravity 或 WorkBuddy 后，又得重新讲一遍前因后果、让新的 AI 再读一遍项目目录而苦恼？

SameProject 把你选中的项目资料、上次进展、待办和可移植技能一起交接。换个 AI 工具，打开项目就能从上次停下的地方继续。

## 核心功能

- **保存进展**。选定交接笔记、项目资料和 Markdown 技能，打包成一个可回看的版本。
- **打开项目**。校验文件内容后，在新工作区还原资料和记忆。接手的工具可以加载还原到 `.agents/skills/` 的技能。
- **打开历史版本**。按版本号恢复较早的交接，方便回看当时的资料和决策。

已验证从 Antigravity（AGY）保存，到 Codex 在另一工作目录恢复并使用项目资料、记忆和 Markdown 技能。

## Docker Compose 示例

镜像发布到 GitHub Container Registry，支持 AMD64 和 ARM64。

~~~sh
docker pull ghcr.io/zacklz/sameproject:latest
~~~

下载 [compose.example.yaml](compose.example.yaml)，或把下方配置保存为同名文件。Compose 会自动拉取适合当前服务器架构的镜像。

~~~yaml
services:
  sameproject:
    image: ghcr.io/zacklz/sameproject:latest
    restart: unless-stopped
    environment:
      SAMEPROJECT_TOKEN: "${SAMEPROJECT_TOKEN:?Set SAMEPROJECT_TOKEN to a secure random token}"
    ports:
      - "127.0.0.1:8741:8741"
    volumes:
      - sameproject-data:/data
    cap_drop:
      - ALL
    security_opt:
      - no-new-privileges:true

volumes:
  sameproject-data:
~~~

在配置文件所在目录设置令牌并启动。

~~~sh
export SAMEPROJECT_TOKEN="$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')"
docker compose -f compose.example.yaml up -d --wait
~~~

默认监听服务器本机的 `127.0.0.1:8741`。跨设备访问和从源码构建的步骤见 [Docker 使用说明](docs/docker.md)。

## 快速上手

安装到 Codex、Antigravity 或 WorkBuddy 并连接同步服务，见[技能安装与使用](docs/agent-setup.md)。

需要 Python 3.9 或更新版本。在仓库目录中运行。示例假设 `~/my-project` 内已有 `notes/progress.md`、`materials/notes.md` 和 `.agents/skills/project-review/SKILL.md`，请按实际路径替换。

~~~sh
python3 sameproject.py save --store ~/sameproject-store --project my-project \
  --workspace ~/my-project --note notes/progress.md \
  --file materials/notes.md --skill .agents/skills/project-review
python3 sameproject.py open --store ~/sameproject-store --project my-project \
  --into ~/project-resumed
~~~

在新目录 `~/project-resumed` 启动接手的 AI 工具，让它读取 `notes/progress.md` 并加载项目技能。需要打开旧版本时，为 `open` 加上 `--version 版本号`。

### 持续同步

用相同项目 ID 将两台设备各自的项目目录绑定到服务，挑选需要同步的文件。运行 `sync` 立即交接，或运行 `watch` 自动保存、拉取和重试。项目笔记继续保存在原目录。[安装、绑定和使用](docs/sync.md)

### 接回已有项目目录

```bash
python3 sameproject.py open --store ~/sameproject-store --project my-project \
  --into ~/existing-project --merge --dry-run
```

确认预览后去掉 `--dry-run`。有冲突时退出码为 `3`，并在项目目录旁保存双方文件与冲突报告。命令中断时，用同一项目重跑即可继续未完成的合并。[合并规则与恢复方式](docs/storage.md#恢复到现有目录)


## 同机与跨设备

- **同机交接（已实现）**。用本地目录保存交接，按需恢复到新工作区。
- **跨设备同步**。在 NAS 或服务器上运行 Docker 服务。客户端上传和取回交接，容器使用持久卷保存项目版本。查看 [Docker 使用说明](docs/docker.md)和[同步目录](docs/storage.md)。

当前支持 `SKILL.md` 和 `references/` 中的 Markdown。原生插件、脚本、hooks 和账户授权由接手工具配置。

[工作流技能](.agents/skills/sameproject/SKILL.md) · [设计说明（English）](docs/design.md)

运行本地测试：`python3 -m unittest discover -s tests -v`。
