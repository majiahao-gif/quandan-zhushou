# dianping 项目学习笔记


## 0. 项目一句话

FastAPI + SQLAlchemy(异步) + Redis(异步) 仿大众点评后端，登录用验证码，店铺/博客/代金券几张表，自带**自动建表+补列**和**鉴权+缓存一致性**。

## 1. 启动流程（lifespan）

文件 [app/__init__.py](file:///c:/Users/宋鹏飞/Desktop/code/dianjing/dianping/app/__init__.py)

```
启动 ──► create_tables()        建表（create_all，幂等）
     ──► auto_migrate()         反射 + 补缺失列（auto_migrate=True 才执行）
     ──► get_redis()            建 Redis 连接池
     ──► yield ◄─── 请求从这里进
关闭 ──► close_redis()
     ──► shotdown_tables()
```

`lifespan` 是 FastAPI 应用启动/关闭时跑的钩子，比老的 `on_event` 新。

## 2. 配置（toml + 环境变量）

文件 [app/config/config.py](file:///c:/Users/宋鹏飞/Desktop/code/dianjing/dianping/app/config/config.py)

- 用 `toml.load()` 读 `app/config/config.toml`，再喂给 pydantic 模型校验
- 字段都支持环境变量覆盖：`auto_migrate`、`database_url` 等
- 启动时把 `_Config` 拆成 `ServerConfig` / `DatabaseConfig` / `RedisConfig` 三个全局变量

## 3. 三层架构

```
router/      路由层：定义路径和入参
   ↓
controller/  业务层：处理逻辑、调 service、组装返回
   ↓
service/     数据层：mysql_service (DB) + redis_service (Cache)
```

`schemas/` 是请求体（如 `LoginForm`），`models/mysql_model/` 是 ORM 模型和 Pydantic 返回模型。

### 各文件对应表
| 文件 | 表 |
|---|---|
| [user.py](file:///c:/Users/宋鹏飞/Desktop/code/dianjing/dianping/app/models/mysql_model/user.py) | tb_user |
| [shop.py](file:///c:/Users/宋鹏飞/Desktop/code/dianjing/dianping/app/models/mysql_model/shop.py) | tb_shop |
| [shop_type.py](file:///c:/Users/宋鹏飞/Desktop/code/dianjing/dianping/app/models/mysql_model/shop_type.py) | tb_shop_type |
| [blog.py](file:///c:/Users/宋鹏飞/Desktop/code/dianjing/dianping/app/models/mysql_model/blog.py) | tb_blog |
| [voucher.py](file:///c:/Users/宋鹏飞/Desktop/code/dianjing/dianping/app/models/mysql_model/voucher.py) | tb_voucher |

## 4. ORM 模型基类

文件 [app/models/mysql_model/table_base.py](file:///c:/Users/宋鹏飞/Desktop/code/dianjing/dianping/app/models/mysql_model/table_base.py)

```python
class TableBase(Base):       # SQLAlchemy 基类
    __abstract__ = True       # 不会真的建表，只供继承
    uuid / create_time / update_time / is_deleted

class TableModel(BaseModel):  # Pydantic 基类
    from_attributes=True      # 允许从 ORM 对象构造
    update_time / is_deleted 用 exclude=True 在 dump 时不输出
```

> **易错点**：`ShopUpdateReq` 这种**请求模型**要继承 `BaseModel`，不能用 `TableModel`，否则前端 PUT 时 `update_time` 缺失会 422。

## 5. 异步 SQLAlchemy 三件套

文件 [app/db/init_db.py](file:///c:/Users/宋鹏飞/Desktop/code/dianjing/dianping/app/db/init_db.py)

```python
engine = create_async_engine(url, ...)            # 异步引擎
async_session = async_sessionmaker(engine, ...)   # 会话工厂
@asynccontextmanager
async def get_session():                          # with 形式获取会话
    async with async_session() as session:
        try:
            yield session
            await session.commit()
        except:
            await session.rollback()
```

`async with get_session() as session:` 用完自动 commit / rollback / close。

### ⚠️ MissingGreenlet 大坑
在异步引擎里，**`inspect()`、`create_all()` 等同步 API 不能直接 await**。
必须用 `conn.run_sync(同步函数)` 包一层扔进 greenlet。

```python
async with engine.begin() as conn:
    await conn.run_sync(Base.metadata.create_all)        # 同步建表
    existing = await conn.run_sync(_reflect_columns, name)  # 同步反射
```

## 6. 自动迁移 auto_migrate

文件 [app/db/migrate.py](file:///c:/Users/宋鹏飞/Desktop/code/dianjing/dianping/app/db/migrate.py)

```python
async def auto_migrate():
    # 1. 先 create_all（兜底建新表）
    # 2. 反射每张表的列名
    # 3. 缺啥补啥：ALTER TABLE xxx ADD COLUMN yyy ...
```

关键点：
- 顶部必须 `import app.models` 触发所有 ORM 类的注册（SA 2.x 是惰性注册）
- 只做"加列"，不做"改/删"，避免误删数据
- 单列失败 try/except 隔离，不影响其他表
- `auto_migrate` 开关在 `config.toml` 里

## 7. DBServiceBase 通用 CRUD

文件 [app/service/mysql_service/db_service_base.py](file:///c:/Users/宋鹏飞/Desktop/code/dianjing/dianping/app/service/mysql_service/db_service_base.py)

| 方法 | 用法 |
|---|---|
| `query()` | 返回 `select(self.model)`，可链式 `.where().order_by()` |
| `execute_all(stmt)` | 直接拿到 ORM 行列表 |
| `get_model_by_info(**kwargs)` | 按字段等值查，返回 `(rows, total)` |
| `add_model(**kwargs)` | 新增 |
| `update_model(obj)` | 用 `session.merge()` 增量更新，带事务 |

每个 model 一个 service：user_service / shop_service / ...

## 8. 鉴权中间件（LIFO 顺序）

文件 [app/core/auth_middleware.py](file:///c:/Users/宋鹏飞/Desktop/code/dianjing/dianping/app/core/auth_middleware.py) + [app/__init__.py](file:///c:/Users/宋鹏飞/Desktop/code/dianjing/dianping/app/__init__.py)

FastAPI/Starlette 中间件是**后注册先执行**（洋葱模型）：

```python
app.middleware("http")(auth_required_middleware)     # 先注册 → 内层 → 后跑
app.middleware("http")(token_refresh_middleware)     # 后注册 → 外层 → 先跑
```

请求顺序：
```
token_refresh  →  解析 Authorization，挂 user 到 request.state.user，顺便续期 30min
        ↓
auth_required  →  检查 PUBLIC_PATHS / _SKIP_PATHS，没挂 user 就 401
        ↓
路由处理
```

### 三个白名单
- `_SKIP_PATHS`：登录、发验证码，前后缀匹配
- `PUBLIC_PATHS`：公开接口（如 `/blog/hot`），无 token 也能进
- 加新公开接口：`PUBLIC_PATHS.add("/shop/list")`

> ⚠️ 用 `startswith` 匹配，所以别写 `/api` 前缀，前端用 `/api/xxx` 或 `/xxx` 都能命中。

## 9. Redis 缓存层

文件 [app/util/redis_hash_cache.py](file:///c:/Users/宋鹏飞/Desktop/code/dianjing/dianping/app/util/redis_hash_cache.py)

工具函数：
- `set_hash_object(redis, key, dict, ex=...)`：dict → Redis Hash，过期时间可选
- `get_hash_object(redis, key)`：Hash → dict
- 空字典写入时自动加哨兵 `__null__=1`，读出时返回 `{"__null__": True}`（防穿透）

```python
# 缓存店铺详情
await set_hash_object(redis, "shop:cache:1", data, ex=1800)

# 缓存空值（防穿透）
await set_hash_object(redis, "shop:cache:99999", {}, ex=300)
```

### Redis 连接容错
[init_redis.py](file:///c:/Users/宋鹏飞/Desktop/code/dianjing/dianping/app/db/init_redis.py)：Redis 挂了 `get_redis()` 返回 `None`，业务层需自行降级到 DB。

## 10. 缓存与 DB 一致性（延迟双删）

文件 [controller/shop.py](file:///c:/Users/宋鹏飞/Desktop/code/dianjing/dianping/app/controller/shop.py) → `updateShop`

```python
# 1) 第一次删缓存
await delete_shop_cache(shop_id, redis)
# 2) DB 事务更新
async with session.begin():
    ...
# 3) 异步延迟 500ms 再删一次
asyncio.create_task(_delayed_double_delete())
```

为什么不能"原子事务"？
- MySQL 事务能回滚，Redis 不能
- 所以只能"近似一致"：写前删、写后延迟删

## 11. 防缓存穿透

[controller/shop.py](file:///c:/Users/宋鹏飞/Desktop/code/dianjing/dianping/app/controller/shop.py) → `queryShopById`

```python
cache = await get_shop_cache(shop_id, redis)
if cache is not None and "__null__" not in cache:   # 真实缓存
    return cache
if cache and cache.get("__null__") is True:         # 空值缓存
    return Result.error(msg="店铺不存在")
# 没缓存：查 DB，DB 没有就写空值缓存（5分钟过期）
```

## 12. 统一返回 Result

文件 [app/util/response.py](file:///c:/Users/宋鹏飞/Desktop/code/dianjing/dianping/app/util/response.py)

```python
Result.success(msg, data)  # {code:0, success:True, msg, data}
Result.error(msg, status_code)  # {code:1, success:False, errorMsg} + HTTP 状态码
```

## 13. 常用坑速查

| 坑 | 解法 |
|---|---|
| `TypeError: BigInteger() takes no arguments` | 用 `from sqlalchemy.dialects.mysql import BIGINT, DOUBLE` |
| `MissingGreenlet` | 同步 API 包 `conn.run_sync()` |
| `Event loop is closed` (Redis 挂) | `init_redis.py` 已加 try/except |
| `tb_shop_type` 没自动补列 | 模型类没 import，加到 `mysql_model/__init__.py` |
| `update_time` 缺失 422 | 入参模型继承 `BaseModel`，别继承 `TableModel` |
| 路由 `/user/code` 没找到 | `router/__init__.py` 没 `include_router` |
| 401 未登录被拦 | 中间件顺序：`auth_required` 先注册、`token_refresh` 后注册 |
| `if id == ...` 警告 | 别用 `id` 当变量名，覆盖内建函数 |

## 14. 调试套路

1. 启动失败 → 看 `logger.exception(...)` 的堆栈，定位到具体文件
2. 接口 422 → 看请求体字段是否齐全（继承 TableModel 的入参最容易踩）
3. 接口 500 → 看 `server_exception_handler` 里打的异常
4. 接口 401 → 检查白名单 + Authorization 头
5. DB 没建字段 → 确认 `auto_migrate=true` + 模型被 import
6. Redis 缓存过期/不对 → 直接 `redis-cli KEYS "*"` 看实际值

## 15. 一键启动

```powershell
uv run python dev.py    # 自动检查 OS / Python / uv / .venv，然后启动
```

或手动：
```powershell
uv sync
uv run uvicorn app:app --reload --host 0.0.0.0 --port 8081
```

Swagger UI: <http://127.0.0.1:8081/docs>

## 16. 接下来想加东西时的参考

- **新表**：在 `mysql_model/` 加 ORM + TableModel + Service + Controller + Router，最后 `mysql_model/__init__.py` 加一行 import
- **新接口**：在对应 controller 加方法，在对应 router 注册路由
- **新公开接口**：`auth_middleware.py` 里 `PUBLIC_PATHS.add(...)`
- **新缓存 key**：在 `redis_const.py` 加常量，封装到对应 service
- **新配置**：`config.py` 加 pydantic 字段 + `config.toml` 加值

---

## 17. 双环境启动（自适应）

文件 [run.py](file:///c:/Users/宋鹏飞/Desktop/code/dianjing/dianping/run.py)

```python
def detect_env():
    explicit = os.getenv("APP_ENV", "").lower()
    if explicit in ("dev", "prod"):
        return explicit
    return "dev" if platform.system() == "Windows" else "prod"
```

| 环境 | 触发 | 行为 |
|---|---|---|
| **dev**（Windows 默认） | `uv run python dev.py` 或 `uv run python run.py` | reload=True + log_level=debug + 单进程 |
| **prod**（Linux 默认） | `python run.py`（容器内）| 多 worker + 优雅关闭 + 访问日志写文件 |

### run.py 守护进程要点

```python
# 不要直接 uvicorn.run(),用 Server 自己控制
server = uvicorn.Server(config)
handle_signals(server)    # 注册 SIGTERM 优雅关闭
server.run()
```

容器里的三层优雅关闭保障：
1. `uvicorn.Server.should_exit = True`（应用层）
2. `signal.signal(SIGTERM, ...)`（Python 层）
3. `stop_grace_period: 30s` + `stop_signal: SIGTERM`（Docker 层）

---

## 18. 环境变量覆盖配置

文件 [app/config/config.py](file:///c:/Users/宋鹏飞/Desktop/code/dianjing/dianping/app/config/config.py)

支持的环境变量：

| 变量 | 覆盖 |
|---|---|
| `AUTO_MIGRATE` | 是否自动建表+补列 |
| `DATABASE_URL` | 数据库连接 URL |
| `REDIS_URL` | Redis 连接 URL |
| `REDIS_PWD` | Redis 密码 |
| `APP_ENV` | dev / prod 强制指定 |
| `WEB_WORKERS` | uvicorn worker 数 |
| `WEB_TIMEOUT` | keep-alive 超时 |
| `WEB_LOG_LEVEL` | 日志级别 |

### 双环境配置策略

```toml
# config.toml — Windows 本地开发用（连 Ubuntu 虚机 IP）
[database]
url = "mysql+aiomysql://root:123456@192.168.2.235:3306/hmdp"
```

```yaml
# docker-compose.yml — 容器内用（连容器名）
environment:
  DATABASE_URL: "mysql+aiomysql://root:123456@dianping-mysql:3306/hmdp"
```

---

## 19. Docker 部署三件套

```
dev-resource/      # 开发依赖（mysql/redis/rabbitmq）
prod-resource/     # 生产编排（FastAPI 应用）
dev.py             # Windows 一键启动脚本
```

### prod-resource Dockerfile（多阶段构建）

```dockerfile
FROM python:3.11-slim AS builder
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /usr/local/bin/
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-install-project --no-dev
COPY app ./app
COPY run.py ./

FROM python:3.11-slim AS runtime
COPY --from=builder /app/.venv /app/.venv
COPY --from=builder /app/app /app/app
COPY --from=builder /app/run.py /app/run.py
```

### 清华镜像源（解决拉包超时）

```dockerfile
ENV UV_INDEX_URL=https://pypi.tuna.tsinghua.edu.cn/simple
ENV PIP_INDEX_URL=https://pypi.tuna.tsinghua.edu.cn/simple
```

### prod-resource compose（bind mount 热更新）

```yaml
services:
  dianping-api:
    volumes:
      - /opt/hmdp/service/app:/app/app:ro      # 代码热更新
      - /opt/hmdp/service/logs:/app/logs       # 日志持久化
    command: ["python", "run.py"]
    stop_grace_period: 30s
    stop_signal: SIGTERM
```

### 三种部署场景

| 场景 | 操作 |
|---|---|
| **首次部署** | `docker compose build && up -d` |
| **小版本更新**（只改代码） | `scp app/\*` → `restart dianping-api` |
| **大版本更新**（依赖变更） | `docker compose down` → `build` → `up -d` |

---

## 20. profiles 解决容器名冲突

**问题**：dev-resource 创建的 `dianping-mysql` 和 prod-resource 启动时冲突。

**解法**：

```yaml
# prod-resource/docker-compose.yml
mysql:
  profiles: ["with-deps"]    # 默认不启动
  container_name: dianping-mysql
```

```bash
# 当前服务器（dev 在跑）→ 只起 API
docker compose up -d

# 新服务器（干净环境）→ 起全部
docker compose --profile with-deps up -d
```

---

## 21. 部署实战流程

### Windows 打包

```powershell
$zip = 'C:\Users\宋鹏飞\Desktop\code\dianjing\dianping-deploy.zip'
Remove-Item $zip -ErrorAction SilentlyContinue
Compress-Archive -Path 'dianping\app','dianping\prod-resource','dianping\pyproject.toml','dianping\uv.lock','dianping\run.py' -DestinationPath $zip -Force
```

### Windows → Ubuntu

```powershell
scp C:\Users\宋鹏飞\Desktop\code\dianjing\dianping-deploy.zip pengfeisong@192.168.2.235:~/
```

### Ubuntu 解压部署

```bash
mkdir ~/dianping && cd ~/dianping
unzip -o ~/dianping-deploy.zip
sudo mkdir -p /opt/hmdp/service/{app,logs}
sudo chown -R $USER:$USER /opt/hmdp
cp -r app /opt/hmdp/service/

cd ~/dianping/prod-resource
docker compose build              # 清华镜像源,约 2-3 分钟
docker compose up -d
docker compose ps
```

---

## 22. 缓存层健壮性实战

文件 [app/service/redis_service/shop_cache.py](file:///c:/Users/宋鹏飞/Desktop/code/dianjing/dianping/app/service/redis_service/shop_cache.py)

### 5 层防护链

```python
raw = await redis.get(key)
  ↓
raw is None?           ──→ return None（无缓存,查 DB）
  ↓ No
raw == NULL_SENTINEL?  ──→ return [NULL_SENTINEL]（空值哨兵）
  ↓ No
json.loads(raw) 成功?  ──→ 失败:告警 + return None（脏数据降级）
  ↓ Yes
isinstance(result, list)? ──→ 失败:告警 + return None（类型错误）
  ↓ Yes
return result
```

### 常量提取

```python
NULL_SENTINEL = "__null__"  # Redis 存的字面量,读取时识别
```

### 容易踩的坑

| 错误 | 原因 | 修复 |
|---|---|---|
| `Invalid input of type: 'list'` | `redis.set` 不能存 list | 用 `json.dumps` 转字符串 |
| `Expecting value: line 1 column 1` | 脏数据不是合法 JSON | try/except + 降级 |
| 缓存字典写不进去 | `set_hash_object` 拒绝空字典 | 加哨兵 `__null__` 字段 |

---

## 23. 容器内部署踩过的坑

| 坑 | 原因 | 解决 |
|---|---|---|
| `TypeError: BigInteger() takes no arguments` | 标准 BigInteger 不支持 unsigned | 用 `from sqlalchemy.dialects.mysql import BIGINT` |
| `MissingGreenlet` | 异步引擎调用同步 inspect | `await conn.run_sync(同步函数)` |
| `RuntimeError: Event loop is closed` | Redis 挂了连接异常 | `init_redis.py` 加 try/except 容错 |
| `Permission denied` 访问 init 目录 | Docker 卷挂载权限 | chmod 777 或注释掉 |
| 构建超时 128s | pypi 拉包慢 | 用清华镜像源 |
| `depends_on undefined service` | profiles 排除 service 后引用失败 | 去掉 depends_on 或不用 profiles |
| 容器名冲突 | dev 和 prod 都叫 dianping-mysql | profiles + external: true |