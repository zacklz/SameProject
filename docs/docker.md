# Docker 同步服务

## 构建与启动

需要 Docker 和 Docker Compose。在仓库目录中执行。

~~~sh
export ONWARDDESK_TOKEN="$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')"
docker compose up -d --build --wait
~~~

Compose 默认在服务器的 `127.0.0.1:8741` 提供服务。跨设备使用时，将服务接到私有 HTTPS 反向代理或加密隧道。使用同一服务的设备通过安全渠道共用令牌，客户端在环境变量 `ONWARDDESK_TOKEN` 中读取它。当前一个令牌可以访问该实例中的所有项目。

`/healthz` 可检查服务是否就绪。可在 [GitHub Actions 构建](https://github.com/zacklz/onwarddesk/actions/workflows/docker.yml)下载架构对应的镜像包，然后用 `docker load -i onwarddesk-linux-amd64.tar.gz` 导入。导入后的镜像标签为 `onwarddesk:local`，可使用 `docker compose up -d --no-build --wait` 启动。

## 两台设备之间交接

在保存端保留本地存储，添加 `--server` 后会上传同一份版本。两端都从 OnwardDesk 仓库目录运行以下命令，或使用客户端脚本的实际路径。

~~~sh
python3 onwarddesk.py save --store ~/onwarddesk-store --project my-project \
  --workspace ~/my-project --note notes/progress.md --file materials/notes.md \
  --skill .agents/skills/project-review --server https://sync.example.com
~~~

在接手端，从同一服务取回资料到新的工作目录。

~~~sh
python3 onwarddesk.py open --server https://sync.example.com \
  --project my-project --into ~/project-resumed
~~~

上传中断后，按照命令提示用 `push` 重试已存在的本地版本。

~~~sh
python3 onwarddesk.py push --store ~/onwarddesk-store --server https://sync.example.com \
  --project my-project --version <版本号>
~~~

将 `<版本号>` 替换为保存时返回的值。使用本机测试服务时可将地址改为 `http://127.0.0.1:8741`。其他地址默认要求 HTTPS。明确使用受信局域网明文连接时，客户端可加 `--allow-http`，服务器的监听地址也需相应配置。

## 数据存放

持久卷在容器内挂载到 `/data`。详见[同步目录](storage.md)。
