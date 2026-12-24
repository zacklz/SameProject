# Docker 同步服务

## 使用已构建镜像

[GitHub Container Registry 镜像](https://github.com/zacklz/sameproject/pkgs/container/sameproject)支持 AMD64 和 ARM64，同一个地址可用于两种架构。

~~~sh
docker pull ghcr.io/zacklz/sameproject:latest
~~~

保存 [compose.example.yaml](../compose.example.yaml) 后，在它所在的目录运行。令牌只需生成一次，后续更新时使用原有值。

~~~sh
export SAMEPROJECT_TOKEN="$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')"
docker compose -f compose.example.yaml up -d --wait
~~~

更新镜像时，先执行 `docker compose -f compose.example.yaml pull`，再执行相同的启动命令。

## 从源码构建

需要 Docker 和 Docker Compose。在仓库目录中使用 [compose.yaml](../compose.yaml) 构建并启动。

~~~sh
export SAMEPROJECT_TOKEN="$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')"
docker compose up -d --build --wait
~~~

两种方式都默认在服务器的 `127.0.0.1:8741` 提供服务，`/healthz` 可检查服务是否就绪。跨设备使用时，将服务接到私有 HTTPS 反向代理或加密隧道。使用同一服务的设备通过安全渠道共用令牌，客户端在环境变量 `SAMEPROJECT_TOKEN` 中读取它。当前一个令牌可以访问该实例中的所有项目。

## 两台设备之间交接

在保存端保留本地存储，添加 `--server` 后会上传同一份版本。两端都从 SameProject 仓库目录运行以下命令，或使用客户端脚本的实际路径。

~~~sh
python3 sameproject.py save --store ~/sameproject-store --project my-project \
  --workspace ~/my-project --note notes/progress.md --file materials/notes.md \
  --skill .agents/skills/project-review --server https://sync.example.com
~~~

在接手端，从同一服务取回资料到新的工作目录。

~~~sh
python3 sameproject.py open --server https://sync.example.com \
  --project my-project --into ~/project-resumed
~~~

要接回已有目录，将 `--into` 指向现有工作区并附加 `--merge --dry-run`。确认结果后移除 `--dry-run`。[合并与冲突规则](storage.md#恢复到现有目录)

上传中断后，按照命令提示用 `push` 重试已存在的本地版本。

~~~sh
python3 sameproject.py push --store ~/sameproject-store --server https://sync.example.com \
  --project my-project --version <版本号>
~~~

将 `<版本号>` 替换为保存时返回的值。使用本机测试服务时可将地址改为 `http://127.0.0.1:8741`。其他地址默认要求 HTTPS。明确使用受信局域网明文连接时，客户端可加 `--allow-http`，服务器的监听地址也需相应配置。

## 数据存放

持久卷在容器内挂载到 `/data`。详见[同步目录](storage.md)。

## 复用已有数据卷

更新已部署的实例时，先备份并记录现有数据卷的实际名称，再停止旧容器。在新 Compose 文件的 `volumes.sameproject-data` 下设置 `external: true` 和 `name: 实际数据卷名`，让新容器挂载原数据卷。在 `SAMEPROJECT_TOKEN` 中沿用原令牌值。客户端可以继续使用原本的 `--store` 路径。
