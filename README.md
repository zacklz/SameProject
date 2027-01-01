<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/sameproject-icon-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="docs/assets/sameproject-icon-light.svg">
  <img src="docs/assets/sameproject-icon.svg" width="72" height="72" alt="SameProject">
</picture>

# SameProject

**在任意数量设备与多个 AI 工具之间，通过私有服务端实现三方及以上持续同步。**

[![Docker Multi-Arch](https://img.shields.io/badge/Docker-amd64%20%7C%20arm64-2496ED?style=flat-square&logo=docker&logoColor=white)](https://github.com/zacklz/SameProject/pkgs/container/sameproject)
[![Python 3.9+](https://img.shields.io/badge/Python-3.9%2B-3776AB?style=flat-square&logo=python&logoColor=white)](#3-分钟快速开始)
[![Zero Client Deps](https://img.shields.io/badge/Client-Zero%20Dependencies-10B981?style=flat-square)](#3-分钟快速开始)
[![Self-Hosted](https://img.shields.io/badge/Self--Hosted-NAS%20%2F%20Docker-6366F1?style=flat-square)](#步骤-1部署私有同步服务docker)

[核心能力](#核心能力) · [架构一览](#架构一览) · [3 分钟快速开始](#3-分钟快速开始) · [命令速查](#常用命令速查) · [文档导航](#文档导航) · [English](README_EN.md)

</div>

---

> **为什么需要 SameProject？**
>
> 当你在 **Codex** 额度用完切到 **Claude Code / Antigravity / WorkBuddy / Cursor**，或者在**公司电脑、家里 Mac、随身笔记本、Linux 开发机**等多台设备之间来回切换时，不用手动拷贝资料、也不用再把前因后果讲一遍——所有设备通过你的私有服务端实时星型同步，打开同一个项目即可原地接力。

## 核心能力

| 能力 | 说明 |
| --- | --- |
| **多端多方实时星型同步** | 原生支持 **两台及以上任意数量设备 + 私有服务端（三方及以上同步）**；每台设备独立令牌与本地路径映射，任意一台设备修改后自动经服务端分发到其余全部在线设备，离线编辑联网自动补传。 |
| **一条命令打通单机所有 AI 工具** | 在任意一个工具内运行 `sameproject.py harness sync`，自动扫描本机已装的全部 Harness（Antigravity、Claude Code、Codex、Cursor、WorkBuddy、CodeBuddy、ZCode、OpenCode、Windsurf 等），同步技能与本机项目索引 `LOCAL_STATE.md`，不改写主规则文件。 |
| **大文件全目录流式同步** | 支持整目录自动追踪（`--all` / `--dir` + `.sameprojectignore`）、内容块去重并行传输，8 MiB 分块续传，单文件最高 **2 GiB**、单项目最高 **20 GiB**。 |
| **自带私有 Web 控制台** | 账密登录与密码修改、设备令牌签发/轮换/吊销、按大项目分组折叠、**项目概览页 + 默认折叠多级目录树**、Markdown 与 **H5 页面默认沙箱预览 / 原文一键切换**、Hash 子页面路由、历史快照回滚与全站同步日志。 |
| **NAS 冷热分离 + 明文镜像** | 面向 NAS / 私有服务器设计：固态盘仅放轻量 SQLite 索引（`/data`），机械盘存放去重快照仓（`SAMEPROJECT_STORAGE`）并自动增量展开人类可读的明文目录（`SAMEPROJECT_MIRROR`），SMB / 文件管理器直接浏览。 |
| **零弹窗后台静默守护** | 单进程同时守护本机全部已绑定项目。Windows 支持 `daemon start` **零注册表写入**（不弹窗、不触发杀软拦截），macOS 支持原生 `LaunchAgent` / `.app` 权限授权。 |
| **防误删与三方合并** | 远端删除或覆盖本地旧文件时自动移入 **30 天本地回收站**；并发修改不同段落自动三方合并，发生冲突时保留双方副本与冲突报告，绝不静默丢稿。 |

## 架构一览

```mermaid
flowchart LR
    subgraph D1["设备 A · 公司 Windows"]
        H1["WorkBuddy · Codex · Claude · Cursor"]
        W1["本地工作区 + 静默守护"]
        H1 <--> W1
    end

    subgraph D2["设备 B · 家里 macOS"]
        H2["Antigravity · Claude · Codex · Cursor"]
        W2["本地工作区 + 静默守护"]
        H2 <--> W2
    end

    subgraph D3["设备 C · 笔记本 / Linux / 更多设备…"]
        H3["任意 AI Harness"]
        W3["本地工作区 + 静默守护"]
        H3 <--> W3
    end

    subgraph NAS["私有 Docker 服务端 (NAS / 云服务器)"]
        API["SameProject Server<br/>多端乐观锁 + 增量内容块 API + Web 控制台"]
        SSD["固态卷 /data<br/>轻量 SQLite 索引 & 日志"]
        HDD["机械卷 /projects<br/>.sameproject-store 去重仓<br/>+ 自动展开可读明文目录"]
        API --- SSD
        API --- HDD
    end

    W1 <-->|"HTTPS · 增量同步"| API
    W2 <-->|"HTTPS · 增量同步"| API
    W3 <-->|"HTTPS · 增量同步"| API
    Web["任意设备浏览器 (Web 控制台)<br/>文档/H5 预览 · 快照回滚 · 令牌管理"] <--> API
```

---

## 3 分钟快速开始

### 步骤 1：部署私有同步服务（Docker）

镜像已发布至 GitHub Container Registry，原生支持 `linux/amd64` 与 `linux/arm64`（无需手动编译）。

#### 极简启动（复制改两行密码即可运行）

新建一个 `docker-compose.yaml` 文件：

```yaml
services:
  sameproject:
    image: ghcr.io/zacklz/sameproject:latest
    container_name: SameProject
    restart: unless-stopped
    ports:
      - "127.0.0.1:8741:8741"   # 默认仅本机访问（配反代更安全）；局域网直连可改成 "8741:8741"
    environment:
      SAMEPROJECT_TOKEN: "改成一串随机密钥"      # 必选：设备同步主密钥（建议 32 位以上随机字符）
      SAMEPROJECT_WEB_USER: "admin"              # Web 控制台用户名（支持中文）
      SAMEPROJECT_WEB_PASSWORD: "改成你的密码"   # Web 控制台密码（登录后可在网页里随时修改）
    volumes:
      - ./data:/data            # 数据目录：保存项目文件、历史快照与配置
```

在同目录执行启动：

```bash
docker compose up -d
```

启动后访问 `http://127.0.0.1:8741` 即可打开 Web 控制台。跨设备外网同步只需在 NAS / 服务器的 Lucky、Nginx 或 Caddy 里反代到 `127.0.0.1:8741`（详见 [Docker 部署指南](docs/docker.md)）。

<details>
<summary><strong>进阶配置：NAS 冷热分离（固态放索引 + 机械盘放可读明文项目）与配置项详解</strong></summary>

如果你的 NAS 同时有**固态盘（跑容器）**和**机械盘（存重要资料）**，强烈建议开启冷热分离——固态盘只留几百 KB 的轻量索引，所有项目文件和去重快照都落在机械盘，且自动展开成人类可读的明文文件夹（绿联/群晖文件管理器或 SMB 直接可看）：

```yaml
services:
  sameproject:
    image: ghcr.io/zacklz/sameproject:latest
    container_name: SameProject
    restart: unless-stopped
    ports:
      - "127.0.0.1:8741:8741"
    environment:
      SAMEPROJECT_TOKEN: "改成一串随机密钥"
      SAMEPROJECT_WEB_USER: "admin"
      SAMEPROJECT_WEB_PASSWORD: "改成你的密码"
      # 下面两行开启「冷热分离 + 明文可读镜像」
      SAMEPROJECT_STORAGE: "/projects/.sameproject-store"   # 去重历史快照仓（机械盘隐藏目录）
      SAMEPROJECT_MIRROR: "/projects"                       # 自动展开最新明文目录（文件管理器直接可见）
    volumes:
      - ./data:/data                            # 固态盘：仅存放轻量 SQLite 索引与日志
      - /volume1/备份中心/AI项目同步:/projects   # 机械盘：改为你 NAS 上的实际存储路径
    # 可选安全加固：剥离多余 Linux 权限（不影响任何功能）
    cap_drop:
      - ALL
    security_opt:
      - no-new-privileges:true
```

#### 配置项白话说明

| 配置项 | 是否必填 | 作用说明 |
| --- | --- | --- |
| `SAMEPROJECT_TOKEN` | 必填 | 服务端主同步密钥；平时客户端可以直接用 Web 账密 `login` 自动签发独立设备令牌，无需每台电脑手动抄主密钥。 |
| `SAMEPROJECT_WEB_USER` / `PASSWORD` | 推荐 | 开启 Web 控制台账密登录（支持中文用户名）；首次启动生效，之后在网页里修改密码会持久化到数据库。不填则退回单 Token 登录。 |
| `SAMEPROJECT_STORAGE` | 可选 | 指定去重文件块和快照的存放路径；不填默认和索引一起放在 `/data` 下。 |
| `SAMEPROJECT_MIRROR` | 可选 | 指定明文镜像根目录；每次同步自动在 `<目录>/<项目ID>/` 增量展开最新可读文件（不占额外空间时自动用 CoW 硬/重链）。 |
| `./data:/data` | 必填 | 持久化目录，存放 SQLite 数据库、设备令牌、操作日志和（未分卷时的）项目数据。 |

完整注释模板见 [compose.example.yaml](compose.example.yaml)。

</details>

---

### 步骤 2：在每台设备的任意一个 AI 工具中接入（支持 2 台及以上任意多设备）

客户端为**纯 Python 3.9+ 标准库实现（零第三方依赖）**。

#### 方式 A：小白一键话术（直接复制发给你的 AI 工具）

登录 Web 控制台 → 点击顶栏 **「设备与令牌」** → 直接复制内置的 **「小白一键接入」** 提示词，发给任意一个正在使用的 AI 工具（WorkBuddy / Codex / Antigravity / Claude Code / Cursor），AI 会自动完成下载、全机 Harness 同步、项目绑定和静默守护配置。

#### 方式 B：命令行直接执行

```bash
# 1. 下载客户端到固定目录
git clone https://github.com/zacklz/SameProject.git ~/.local/share/sameproject

# 2. 一条命令将技能与本机项目索引同步到本机全部已装 AI 工具
python3 ~/.local/share/sameproject/sameproject.py harness sync

# 3. 账密登录（自动签发并保存本机设备令牌，无需配置环境变量）
python3 ~/.local/share/sameproject/sameproject.py login --server https://your-domain --label "MacMini"

# 4. 绑定并全目录同步项目（已有远端项目用 join，新建项目用 register --all）
python3 ~/.local/share/sameproject/sameproject.py join \
  --project my-project \
  --workspace ~/Projects/my-project \
  --server https://your-domain
```

---

### 步骤 3：开启零弹窗静默后台守护

一个守护进程自动监控本机**所有已绑定项目**，新增项目自动热发现：

```bash
# Windows 推荐（零注册表写入、不弹窗、不触发电脑管家/杀软开机拦截）
python ~/.local/share/sameproject/sameproject.py daemon start

# macOS / 需要开机自启时
python3 ~/.local/share/sameproject/sameproject.py daemon install

# 查看守护进程与最近同步日志
python3 ~/.local/share/sameproject/sameproject.py daemon status
```

---

## 常用命令速查

| 场景 | 命令 |
| --- | --- |
| 同步技能到本机全部已装 AI 工具 | `sameproject.py harness sync`（检查覆盖：`harness status`） |
| 账密登录 / 登出 | `sameproject.py login --server <URL> --label "<设备名>"` / `logout` |
| 查看远端 / 本地已绑项目 | `sameproject.py projects --server <URL>` / `sameproject.py list` |
| 绑定本地项目（全目录 / 子目录） | `sameproject.py register --project <ID> --workspace <目录> --all --server <URL>` |
| 另一台 / 更多设备一键接入 | `sameproject.py join --project <ID> --workspace <目录> --server <URL>` |
| 手动触发一次同步 / 查状态 | `sameproject.py sync --project <ID>` / `status --project <ID>` |
| 查看历史快照 / 回滚版本 | `sameproject.py history --project <ID>` / `restore --project <ID> --version <VER>` |
| 查看 30 天本地回收站 | `sameproject.py trash --project <ID>` |
| 启停后台静默同步 | `sameproject.py daemon start` / `stop` / `install` / `restart` / `status` |

连续同步默认每文件 2 GiB，每项目 20 GiB。服务端和客户端均可用 `SAMEPROJECT_MAX_FILE_BYTES` 限制单文件字节数。请先升级服务端，再升级写入大文件的客户端和接收设备。旧服务端未声明能力时，新客户端继续按 1 GiB 处理超限文件。旧版 ZIP 交接包的 100 MiB 限制不变。

超过 8 MiB 的文件按块上传，每块校验 SHA-256。意外中断后，下次同步从服务端已写入的位置继续。下载端通过 HTTP Range 续传，不支持范围请求时从头接收。校验完整文件后才发布，传输中的文件不进入项目版本。服务端在有新上传时回收同项目超过 7 天未写入的残片。

若本地文件超过单文件上限，客户端会保留原文件和上次同步的版本，其他文件继续同步。用 `status --project <ID>` 查看 `partial` 状态、`oversized` 路径与字节数，以及 `deferred_pull` 中暂缓拉取的远端变更。文件缩小到上限以内后自动重新合并。两端都修改过时仍需处理冲突。

<details>
<summary><strong>高级功能：离线本地打包交接 & OneDrive 轻量伴生模式</strong></summary>

#### 1. 无服务端离线打包交接（同机 / U 盘目录）
```bash
python3 sameproject.py save --store ~/sameproject-store --project my-project \
  --workspace ~/my-project --note HANDOFF.md --file docs/spec.md --skill .agents/skills/my-skill

python3 sameproject.py open --store ~/sameproject-store --project my-project \
  --into ~/project-resumed
```
合并进已有目录时，先加 `--merge --dry-run` 预览，确认后去掉 `--dry-run`（遇冲突返回退出码 `3` 并保留双方文件）。

#### 2. OneDrive / 网盘轻量伴生模式（`--companion`）
如果某个网盘目录只希望同步交接笔记和文件索引而不上传大文件，注册或接入时加上 `--companion`：SameProject 对原目录保持严格只读，仅在独立伴生工作区同步 `HANDOFF.md` 与自动维护的 `WORKSPACE_INDEX.md`。

</details>

---

## 文档导航

- 📘 **[小白使用指南（推荐先看）](docs/guide.md)** — 从零部署、跨设备接力与日常避坑全流程
- 🐳 **[Docker 与反向代理部署](docs/docker.md)** — NAS 挂载、HTTPS 反代、冷热分离与源码构建
- 🔄 **[持续同步与冲突合并机制](docs/sync.md)** — 三方合并规则、增量块传输与回收站策略
- 🤖 **[AI 工具技能接入说明](docs/agent-setup.md)** · **[便携工作流技能](.agents/skills/sameproject/SKILL.md)**
- 🧱 **[存储结构说明](docs/storage.md)** · **[架构设计文档（English）](docs/design.md)**

---

## 开发与测试

```bash
python3 -m unittest discover -s tests -v
```

CI 会在每次推送时自动在 **Linux amd64 / Linux arm64 / Windows** 三平台执行完整单元测试与容器重启恢复验证。
