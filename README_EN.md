<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/sameproject-icon-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="docs/assets/sameproject-icon-light.svg">
  <img src="docs/assets/sameproject-icon.svg" width="72" height="72" alt="SameProject">
</picture>

# SameProject

**Continuously sync the same project across any number of devices, AI harnesses, and your private server.**

[![Docker Multi-Arch](https://img.shields.io/badge/Docker-amd64%20%7C%20arm64-2496ED?style=flat-square&logo=docker&logoColor=white)](https://github.com/zacklz/SameProject/pkgs/container/sameproject)
[![Python 3.9+](https://img.shields.io/badge/Python-3.9%2B-3776AB?style=flat-square&logo=python&logoColor=white)](#3-minute-quick-start)
[![Zero Client Deps](https://img.shields.io/badge/Client-Zero%20Dependencies-10B981?style=flat-square)](#3-minute-quick-start)
[![Self-Hosted](https://img.shields.io/badge/Self--Hosted-NAS%20%2F%20Docker-6366F1?style=flat-square)](#step-1-deploy-the-private-sync-server-docker)

[Features](#key-features) · [Architecture](#architecture) · [Quick Start](#3-minute-quick-start) · [CLI Reference](#cli-quick-reference) · [简体中文](README.md)

</div>

---

> **Why SameProject?**
>
> When you run out of credits in **Codex** and switch to **Claude Code, Antigravity, WorkBuddy, or Cursor** — or move across your **office Windows PC, home Mac, laptop, and Linux servers** — every machine stays synced through your private server (3+ nodes in star topology). Open the same workspace anywhere and pick up right where you left off.

## Key Features

| Feature | What It Does |
| --- | --- |
| **Multi-Device Star Sync (3+ Parties)** | Sync **2, 3, or any number of computers + your private server**. Each machine gets its own device token and local path mapping; edits on any device propagate to all others automatically with offline queue replay. |
| **One-Command Multi-Harness Sync** | Run `sameproject.py harness sync` once in any AI tool to detect every installed harness on the machine (Antigravity, Claude Code, Codex, Cursor, WorkBuddy, CodeBuddy, ZCode, OpenCode, Windsurf, etc.) and sync the skill plus an auto-updated `LOCAL_STATE.md` project index — without touching `AGENTS.md` / `CLAUDE.md`. |
| **Streaming Large-File Sync** | Full-directory tracking (`--all` / `--dir` + `.sameprojectignore`) with content-addressed deduplication and 8 MiB resumable uploads, supporting up to **2 GiB per file** and **20 GiB per project**. |
| **Built-In Private Web Console** | Username/password login & password management, per-device token issuance/rotation/revocation, grouped projects, **Project Overview + collapsible nested file tree**, **default sandboxed H5/HTML & Markdown preview with Preview/Source toggle**, hash subpage routing, immutable snapshot restore, and live sync logs. |
| **NAS Hot/Cold Split + Readable Mirror** | Keep lightweight SQLite metadata on SSD (`/data`) while storing deduplicated blobs (`SAMEPROJECT_STORAGE`) and an automatically materialized human-readable plain-file mirror (`SAMEPROJECT_MIRROR`) on HDD for direct SMB / file-manager browsing. |
| **Silent Zero-Popup Background Daemon** | One background watcher serves all bound projects on the machine. Windows supports registry-free `daemon start` (no console window, no AV startup alerts); macOS supports native `LaunchAgent` / `.app` TCC permissions. |
| **30-Day Trash & Three-Way Merge** | Overwritten or remotely deleted files are moved into a **30-day local trash**; disjoint concurrent edits auto-merge cleanly, and conflicts preserve both sides plus a structured report. |

## Architecture

```mermaid
flowchart LR
    subgraph D1["Device A · Office Windows"]
        H1["WorkBuddy · Codex · Claude · Cursor"]
        W1["Local Workspace + Silent Watcher"]
        H1 <--> W1
    end

    subgraph D2["Device B · Home macOS"]
        H2["Antigravity · Claude · Codex · Cursor"]
        W2["Local Workspace + Silent Watcher"]
        H2 <--> W2
    end

    subgraph D3["Device C · Laptop / Linux / More…"]
        H3["Any AI Harness"]
        W3["Local Workspace + Silent Watcher"]
        H3 <--> W3
    end

    subgraph Server["Self-Hosted Docker Server (NAS / Cloud)"]
        API["SameProject Server<br/>Optimistic Locking + Chunked Sync API + Web Console"]
        SSD["SSD Volume /data<br/>SQLite Index & Event Logs"]
        HDD["HDD Volume /projects<br/>.sameproject-store Blobs<br/>+ Readable Plain-File Mirror"]
        API --- SSD
        API --- HDD
    end

    W1 <-->|"HTTPS · Incremental Sync"| API
    W2 <-->|"HTTPS · Incremental Sync"| API
    W3 <-->|"HTTPS · Incremental Sync"| API
    Web["Browser Web Console (Any Device)<br/>Docs & H5 Preview · Snapshots · Tokens"] <--> API
```

---

## 3-Minute Quick Start

### Step 1: Deploy the Private Sync Server (Docker)

Multi-arch images (`linux/amd64`, `linux/arm64`) are published on GitHub Container Registry.

#### Minimal Setup (Copy, set two passwords, and run)

Save as `docker-compose.yaml`:

```yaml
services:
  sameproject:
    image: ghcr.io/zacklz/sameproject:latest
    container_name: SameProject
    restart: unless-stopped
    ports:
      - "127.0.0.1:8741:8741"   # Localhost-only (best behind HTTPS reverse proxy); use "8741:8741" for LAN
    environment:
      SAMEPROJECT_TOKEN: "replace-with-a-random-secret"     # Required: master sync secret (32+ random chars)
      SAMEPROJECT_WEB_USER: "admin"                         # Web console username
      SAMEPROJECT_WEB_PASSWORD: "replace-with-a-password"   # Web console password (changeable in UI)
    volumes:
      - ./data:/data            # Persistent storage for database, snapshots, and config
```

```bash
docker compose up -d
```

<details>
<summary><strong>Advanced: NAS Hot/Cold Split (SSD Index + HDD Readable Mirror) & Config Reference</strong></summary>

```yaml
services:
  sameproject:
    image: ghcr.io/zacklz/sameproject:latest
    container_name: SameProject
    restart: unless-stopped
    ports:
      - "127.0.0.1:8741:8741"
    environment:
      SAMEPROJECT_TOKEN: "replace-with-a-random-secret"
      SAMEPROJECT_WEB_USER: "admin"
      SAMEPROJECT_WEB_PASSWORD: "replace-with-a-password"
      SAMEPROJECT_STORAGE: "/projects/.sameproject-store"   # Deduplicated blob warehouse on HDD
      SAMEPROJECT_MIRROR: "/projects"                       # Auto-materialized readable plain-file mirror
    volumes:
      - ./data:/data                        # SSD: lightweight SQLite metadata & logs only
      - /volume1/your-hdd-projects:/projects # HDD: project files & snapshots
    cap_drop:
      - ALL
    security_opt:
      - no-new-privileges:true
```

See [compose.example.yaml](compose.example.yaml) for a fully commented template.

</details>

### Step 2: Sync All Installed Harnesses & Bind a Project

The client requires only **Python 3.9+** with zero external dependencies.

```bash
# 1. Clone client
git clone https://github.com/zacklz/SameProject.git ~/.local/share/sameproject

# 2. Sync skill & local project index across every installed AI harness on this machine
python3 ~/.local/share/sameproject/sameproject.py harness sync

# 3. Sign in once (issues and stores a per-device token locally)
python3 ~/.local/share/sameproject/sameproject.py login --server https://your-domain --label "MacMini"

# 4. Join an existing remote project (or use `register --all` for a new one)
python3 ~/.local/share/sameproject/sameproject.py join \
  --project my-project \
  --workspace ~/Projects/my-project \
  --server https://your-domain
```

### Step 3: Start the Silent Background Daemon

```bash
# Windows (registry-free, zero popup)
python ~/.local/share/sameproject/sameproject.py daemon start

# macOS / boot autostart
python3 ~/.local/share/sameproject/sameproject.py daemon install

# Check status & recent sync logs
python3 ~/.local/share/sameproject/sameproject.py daemon status
```

---

## CLI Quick Reference

| Task | Command |
| --- | --- |
| Sync skill to all local AI harnesses | `sameproject.py harness sync` / `harness status` |
| Sign in / out | `sameproject.py login --server <URL> --label "<Name>"` / `logout` |
| List remote / local projects | `sameproject.py projects --server <URL>` / `list` |
| Register / join a workspace | `register --project <ID> --workspace <DIR> --all --server <URL>` / `join` |
| Sync now / inspect status | `sameproject.py sync --project <ID>` / `status --project <ID>` |
| Snapshots & restore | `sameproject.py history --project <ID>` / `restore --project <ID> --version <VER>` |
| Inspect 30-day local trash | `sameproject.py trash --project <ID>` |
| Background watcher | `sameproject.py daemon start \| stop \| install \| restart \| status` |

Continuous sync defaults to 2 GiB per file and 20 GiB per project. Set `SAMEPROJECT_MAX_FILE_BYTES` on both ends for a custom cap. Upgrade the server and all receiving clients before publishing large files. Legacy servers without a capability endpoint retain the 1 GiB ceiling. ZIP handoff bundles retain their 100 MiB limit.

Files over 8 MiB upload in SHA-256 checked chunks. The next sync resumes at the persisted offset. Downloads use HTTP Range and restart if the server ignores the range. Only verified, complete blobs are published. New uploads reclaim abandoned partial uploads for the same project after seven days.

When a local file exceeds the per-file limit, the client preserves it and its last synced version while other files keep syncing. Check `status --project <ID>` for `partial`, paths and sizes in `oversized`, and remote changes in `deferred_pull`. Once the file fits, syncing resumes with normal conflict checks.

---

## Documentation & Tests

- [Architecture & Design](docs/design.md) · [Portable Workflow Skill](.agents/skills/sameproject/SKILL.md)
- Chinese Guides: [Beginner Guide](docs/guide.md) · [Docker](docs/docker.md) · [Continuous Sync](docs/sync.md) · [Agent Setup](docs/agent-setup.md) · [Storage](docs/storage.md)

```bash
python3 -m unittest discover -s tests -v
```
