# dev-resource — 开发依赖编排

把 Redis、MySQL、RabbitMQ 三个服务用 Docker Compose 拉起来，统一在 `dianping-net` 网络下。

## 文件

| 文件 | 说明 |
|---|---|
| `docker-compose.yml` | 三服务编排（Redis / MySQL / RabbitMQ） |

## 快速启动

```powershell
# 1. 启动
cd dev-resource
docker compose up -d

# 2. 查看状态
docker compose ps
# 三个服务都应该是 healthy 状态（启动后等 10~30 秒）

# 3. 查看日志
docker compose logs -f mysql
docker compose logs -f redis
docker compose logs -f rabbitmq

# 4. 停止（保留数据）
docker compose stop

# 5. 停止并删除容器（保留数据卷）
docker compose down

# 6. 停止并删除容器 + 数据卷（彻底清空）
docker compose down -v
```

## 服务端口

| 服务 | 端口 | 访问方式 |
|---|---|---|
| MySQL | 3306 | `mysql -h 127.0.0.1 -uroot -p123456` 或 Navicat |
| Redis | 6379 | `redis-cli -h 127.0.0.1 -a 123456` |
| RabbitMQ AMQP | 5672 | 应用连接用 |
| RabbitMQ 管理界面 | 15672 | 浏览器访问 <http://localhost:15672>（admin/123456）|

## 网络拓扑

三个容器都在 `dianping-net` 网络下，可以通过**容器名**互相访问：

```
mysql:3306     → 主机名 dianping-mysql
redis:6379     → 主机名 dianping-redis
rabbitmq:5672  → 主机名 dianping-rabbitmq
```

**容器内**应用连接示例：
```
mysql://root:123456@dianping-mysql:3306/hmdp
redis://:123456@dianping-redis:6379/0
amqp://admin:123456@dianping-rabbitmq:5672/
```

**宿主机**（你自己的电脑）连接用 `127.0.0.1` 或 `localhost`。

## 和项目 config.toml 对应

`app/config/config.toml` 默认配置：

```toml
[database]
url = "mysql+aiomysql://root:123456@127.0.0.1:3306/hmdp"

[redis]
redis_url = "redis://192.168.10.37:6379/0"   # ⚠️ 需要改成 127.0.0.1
redis_pwd = "123456"
```

如果你的 config.toml 还是 `192.168.10.37`，**启动前改成 `127.0.0.1`**，否则连不上本机容器。

## 注意事项

1. **首次启动 MySQL 较慢**：因为要初始化数据目录，等 healthcheck 通过后再连
2. **数据持久化**：数据在 `mysql_data` / `redis_data` / `rabbitmq_data` 卷里，`docker compose down` 不会丢
3. **端口冲突**：如果本机已有 MySQL/Redis，修改 `docker-compose.yml` 的 `ports` 段，例如 `"3307:3306"`
4. **修改密码**：同步修改三个地方：compose 文件 / config.toml / 应用代码里的硬编码