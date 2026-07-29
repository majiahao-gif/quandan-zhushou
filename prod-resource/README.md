# prod-resource — 生产编排(支持代码热更新)

## 核心设计

| 资源 | 宿主机路径 | 容器路径 | 更新方式 |
|---|---|---|---|
| **应用代码+配置** | `/opt/hmdp/service/app` | `/app/app:ro` | 直接覆盖整个 app/ |
| **日志** | `/opt/hmdp/service/logs` | `/app/logs` | 自动写盘,无需管 |
| **Python 依赖** | - | `/app/.venv` (镜像内置,只读) | 改 `pyproject.toml` 才重 build |

> 💡 **小版本更新:直接把 app/ 目录整个覆盖到 `/opt/hmdp/service/app/` 就行**,因为 config.toml 也在 app/ 里,不需要单独处理

## 完整文件结构(Ubuntu 上)

```
/opt/hmdp/
└── service/
    ├── app/                       # 整个应用代码(bind mount 进容器)
    │   ├── __init__.py
    │   ├── controller/
    │   ├── service/
    │   └── config/
    │       └── config.toml        # 配置文件(嵌在 app/ 里)
    └── logs/                      # 日志(容器写到这里)
```

## 首次部署

### 1. 创建部署目录

```bash
ssh pengfeisong@192.168.2.235

sudo mkdir -p /opt/hmdp/service/{app,logs}
sudo chown -R $USER:$USER /opt/hmdp
```

### 2. 传 app/ 到 Ubuntu

```powershell
# Windows PowerShell
scp -r C:\Users\宋鹏飞\Desktop\code\dianjing\dianping\app\* pengfeisong@192.168.2.235:/opt/hmdp/service/app/
```

### 3. 传 prod-resource/ 到 Ubuntu

```powershell
scp -r C:\Users\宋鹏飞\Desktop\code\dianjing\dianping\prod-resource pengfeisong@192.168.2.235:~/dianping/
```

> ⚠️ 注意:`context: ..` 让 Dockerfile 引用 prod-resource 的**上级目录**,所以 Ubuntu 上 prod-resource 必须放在项目根目录下。完整结构:
>
> ```
> ~/dianping/
> ├── app/
> ├── prod-resource/   ← 这俩都是必备
> └── (pyproject.toml 等其他项目文件)
> ```

### 4. 构建并启动

```bash
cd ~/dianping/prod-resource
docker compose build              # 首次构建,约 2-3 分钟
docker compose up -d              # 启动 API
docker compose logs -f dianping-api
```

### 5. 验证

```bash
docker compose ps
curl http://192.168.2.235:8081/docs
```

## 小版本更新(只改代码)

### Windows PowerShell:覆盖 app/ 到 Ubuntu

```powershell
scp -r C:\Users\宋鹏飞\Desktop\code\dianjing\dianping\app\* pengfeisong@192.168.2.235:/opt/hmdp/service/app/
```

### Ubuntu:重启 API

```bash
cd ~/dianping/prod-resource
docker compose restart dianping-api
docker compose logs -f dianping-api   # 看是否加载新代码
```

### ⚠️ 注意事项

1. **scp 会清掉目标目录里多余的文件**(用 `\*` 通配符)
2. 如果只想覆盖某个文件:
   ```bash
   # Ubuntu 上手动覆盖单个文件
   # 先 scp 到临时目录,再 cp
   ```
3. 配置文件改完**一定要 `restart`**,否则还在跑旧代码

## 依赖变更(大版本)

```bash
cd ~/dianping/prod-resource

# 1. 停止
docker compose down

# 2. 重新构建(把新 pyproject.toml + uv.lock 同步过来后再 build)
docker compose build

# 3. 启动
docker compose up -d
```

## 关键命令速查

| 操作 | 命令 |
|---|---|
| 启动 | `docker compose up -d` |
| 停止 | `docker compose stop` |
| 重启 API | `docker compose restart dianping-api` |
| 查看日志 | `docker compose logs -f dianping-api` |
| 查看实时日志 | `tail -f /opt/hmdp/service/logs/app.log` |
| 进入容器 | `docker exec -it dianping-api bash` |
| 重建镜像 | `docker compose build` |
| 删除容器 | `docker compose down` |

## 排查清单

| 问题 | 检查点 |
|---|---|
| API 启动失败 | `docker logs dianping-api --tail 50` |
| 数据库连不上 | 容器内 `ping dianping-mysql`,看网络通不通 |
| 代码改了没生效 | 1) 确认 `restart` 跑过 2) 容器内 `ls /app/app/` 是不是宿主机文件 |
| 配置文件没生效 | 同上,config.toml 也在 app/ 里 |
| 日志看不到 | 宿主 `ls /opt/hmdp/service/logs/` |
| bind mount 权限问题 | 容器内 `whoami` 和宿主机 `ls -la /opt/hmdp/service/app` 对比 |