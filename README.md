# 点评 (dianping) - FastAPI 项目

基于 FastAPI + SQLAlchemy + Redis 的高仿大众点评后端项目，实现了店铺、博客、优惠券、用户登录等核心业务接口，配套自动建表、字段补齐、Token 鉴权、缓存穿透防护等工程化能力。

## 一、技术栈

| 类别 | 技术 | 用途 |
|---|---|---|
| Web 框架 | FastAPI 0.139+ | 接口、路由、依赖注入、自动文档 |
| ASGI 服务 | Uvicorn | 启动 FastAPI |
| ORM | SQLAlchemy 2.0+ | 数据库操作（支持异步） |
| 数据库驱动 | aiomysql | 异步 MySQL 客户端 |
| 数据库迁移 | 自研 auto_migrate | 启动时自动比对并补齐缺失字段 |
| 数据校验 | Pydantic v2 | 请求/响应模型、配置类 |
| 配置管理 | pydantic-settings + toml | 读取 `config.toml` + 环境变量覆盖 |
| 缓存 | redis (asyncio) | Token、店铺详情、店铺类型、用户信息 |
| 鉴权 | python-jose + bcrypt | JWT 生成/解析、密码哈希 |
| 包管理 | uv | 依赖管理、虚拟环境 |

## 二、项目结构

```text
dianping/
├── app/
│   ├── __init__.py              # 应用入口：FastAPI 实例、中间件、异常处理、生命周期
│   ├── config/
│   │   ├── config.toml          # 当前配置（不同步 git）
│   │   ├── config.example.toml  # 配置示例
│   │   └── config.py            # pydantic-settings 配置类
│   ├── core/
│   │   ├── auth_middleware.py   # 鉴权 + Token 刷新中间件
│   │   ├── logger.py            # 日志
│   │   ├── mysql_const.py       # 数据库常量（页大小等）
│   │   └── redis_const.py       # Redis Key 常量、TTL
│   ├── db/
│   │   ├── init_db.py           # 异步引擎、Session、连接池
│   │   ├── init_redis.py        # Redis 连接池（含连接失败容错）
│   │   └── migrate.py           # auto_migrate：自动建表+字段补齐
│   ├── models/
│   │   └── mysql_model/         # ORM 模型与 Pydantic 返回模型
│   │       ├── table_base.py    # TableBase / TableModel 基类
│   │       ├── user.py          # 用户
│   │       ├── shop.py          # 店铺（带 ShopUpdateReq 请求模型）
│   │       ├── shop_type.py     # 店铺类型
│   │       ├── blog.py          # 博客
│   │       └── voucher.py       # 代金券
│   ├── router/                  # 路由层
│   │   ├── user.py
│   │   ├── shop.py
│   │   ├── shop_type.py
│   │   ├── blog.py
│   │   └── voucher.py
│   ├── controller/              # 业务逻辑层
│   │   └── (同上,一一对应)
│   ├── service/
│   │   ├── mysql_service/       # 数据库服务
│   │   │   ├── db_service_base.py
│   │   │   └── (user/shop/...)
│   │   └── redis_service/       # Redis 缓存服务
│   │       ├── shop_cache.py
│   │       ├── shop_type_cache.py
│   │       └── user_cache.py
│   ├── schemas/                 # Pydantic 请求/响应模型（部分）
│   └── util/
│       ├── redis_hash_cache.py  # Redis Hash 缓存工具（带空值哨兵）
│       ├── response.py          # 统一返回 Result
│       └── regex_patterns.py    # 手机号/邮箱等正则
├── pyproject.toml               # uv 项目配置 + 依赖
├── .gitignore                   # 忽略 .venv / __pycache__ / .env / config.local.toml 等
└── README.md                    # 本文档
```

## 三、环境要求

- Python >= 3.11
- [uv](https://github.com/astral-sh/uv) 包管理工具
- MySQL 8.0+
- Redis 7.0+

## 四、快速开始

### 4.1 安装依赖

```powershell
# 克隆项目
git clone <repo-url>
cd dianping

# 自动创建虚拟环境并安装依赖
uv sync
```

或者直接用一键启动脚本（推荐）：

```powershell
uv run python dev.py
```

`dev.py` 会自动完成以下检查与启动：

| 步骤 | 说明 |
|---|---|
| 1. 检查 OS | 识别 windows / linux / mac |
| 2. 检查 Python 版本 | 必须 ≥ 3.13 |
| 3. 检查 uv 命令 | `uv` 必须安装且在 PATH |
| 4. 检查 `.venv` | 不存在则执行 `uv sync` 安装依赖 |
| 5. 启动项目 | `uv run python run.py` |

> 如果 `run.py` 不存在或想直接用 uvicorn，命令是：
>
> ```powershell
> uv run uvicorn app:app --reload --host 0.0.0.0 --port 8081
> ```

### 4.2 配置

复制配置示例并按需修改：

```powershell
cp app/config/config.example.toml app/config/config.toml
```

编辑 `app/config/config.toml`：

```toml
[server]
host = "0.0.0.0"
port = 8081

[database]
url = "mysql+aiomysql://root:你的密码@127.0.0.1:3306/hmdp"
echo = false           # true 打印 SQL,生产建议关闭
pool_size = 50
max_overflow = 20
pool_timeout = 30
pool_recycle = 1800
pool_pre_ping = true
auto_migrate = true    # 启动时自动建表+补字段

[redis]
redis_url = "redis://127.0.0.1:6379/0"
redis_pwd = ""         # 无密码留空
pool_size = 20
retry_on_timeout = true
socket_keepalive = true
health_check_interval = 30
```

> 任何 `[database]`、`[redis]` 字段都支持环境变量覆盖，例如 `DATABASE_URL=...`、`AUTO_MIGRATE=false`。

### 4.3 启动

```powershell
uv run uvicorn app:app --reload --host 0.0.0.0 --port 8081
```

启动时自动完成：
1. 创建数据库连接池
2. 建表（如不存在）
3. 比对模型与数据库，补齐缺失列（`auto_migrate=True`）
4. 创建 Redis 连接池

### 4.4 访问文档

- Swagger UI: <http://127.0.0.1:8081/docs>
- ReDoc: <http://127.0.0.1:8081/redoc>
- OpenAPI JSON: <http://127.0.0.1:8081/openapi.json>

## 五、核心功能

### 5.1 自动建表 + 字段补齐 (`auto_migrate`)

位置：`app/db/migrate.py`

- 启动时扫描所有继承 `TableBase` 的 ORM 模型
- 通过 SQLAlchemy 反射比对数据库实际表结构
- 对**缺失字段**自动 `ALTER TABLE ... ADD COLUMN`
- 由 `config.toml` 中 `auto_migrate` 控制开关
- 异步引擎下使用 `conn.run_sync()` 规避 `MissingGreenlet` 错误

### 5.2 鉴权与 Token 刷新中间件

位置：`app/core/auth_middleware.py`

- `token_refresh_middleware`：解析请求头中的 Token，挂载 `request.state.user`
- `auth_required_middleware`：检查白名单和登录态，未登录返回 401
- 中间件顺序遵循 LIFO：**后注册先执行**
  - 注册顺序：`auth_required` → `token_refresh`
  - 执行顺序：`token_refresh` → `auth_required`（保证 user 先挂载再校验）

### 5.3 缓存穿透防护

位置：`app/util/redis_hash_cache.py` + `app/service/redis_service/shop_cache.py`

- 缓存空对象使用哨兵字段 `__null__=1` 写入 Redis Hash
- 读取时识别空值缓存：返回 `{"__null__": True}`
- 业务代码用 `shop_cache.get("__null__")` 判断"不存在" 走快速返回路径
- 默认 5 分钟过期，防止永久占位

### 5.4 延迟双删（DB + 缓存一致性）

位置：`app/controller/shop.py` → `updateShop`

- **第 1 次删缓存**：避免写 DB 期间读到旧缓存
- **DB 更新**：`session.begin()` 事务，失败自动回滚
- **第 2 次删缓存**：DB 提交后异步延迟 500ms 再删，覆盖并发残留

### 5.5 请求/响应统一封装

位置：`app/util/response.py`

所有接口返回：

```json
{
  "code": 1,
  "msg": "操作成功",
  "data": { ... }
}
```

错误时返回 4xx/5xx，业务码一致。

## 六、API 路由一览

### 6.1 用户 `/user`

| 方法 | 路径 | 说明 | 鉴权 |
|---|---|---|---|
| POST | `/user/code` | 发送验证码 | 否 |
| POST | `/user/login` | 登录 | 否 |
| GET | `/user/info/{user_id}` | 查询用户详情 | 否 |

### 6.2 店铺类型 `/shop-type`

| 方法 | 路径 | 说明 | 鉴权 |
|---|---|---|---|
| GET | `/shop-type/list` | 全部类型（带缓存） | 否 |

### 6.3 店铺 `/shop`

| 方法 | 路径 | 说明 | 鉴权 |
|---|---|---|---|
| GET | `/shop/{shop_id}` | 查详情（带缓存+防穿透） | 否 |
| GET | `/shop/of/type?typeId=&current=` | 按类型分页 | 否 |
| PUT | `/shop` | 更新店铺（延迟双删） | 是 |

### 6.4 博客 `/blog`

| 方法 | 路径 | 说明 | 鉴权 |
|---|---|---|---|
| GET | `/blog/hot` | 热门博客 | 否 |
| GET | `/blog/of/me?current=` | 我的博客 | 是 |

### 6.5 代金券 `/voucher`

| 方法 | 路径 | 说明 | 鉴权 |
|---|---|---|---|
| GET | `/voucher/list/{shop_id}` | 店铺优惠券列表 | 否 |

## 七、常用命令

```powershell
# 启动服务
uv run uvicorn app:app --reload --host 0.0.0.0 --port 8081

# 添加依赖
uv add <package>

# 查看已安装依赖
uv pip list

# 进入虚拟环境
uv shell
```

## 八、常见问题

**Q: 启动报 `MissingGreenlet: greenlet_spawn has not been called`？**
A: 在异步 SQLAlchemy 引擎中使用同步 `inspect()` 会触发。`auto_migrate` 已通过 `conn.run_sync()` 规避，业务代码注意 ORM 操作都用 `async with session.begin()`。

**Q: Redis 挂了应用还能启动吗？**
A: 可以。`init_redis.py` 已对连接异常做容错，Redis 不可用时仅记日志，缓存层自动降级到 DB。

**Q: 接口报 401 未登录？**
A: 多数情况是中间件顺序不对。本项目注册顺序固定为 `auth_required` → `token_refresh`，确保 token 在 401 校验前解析完毕。

**Q: PUT `/shop` 返回 422？**
A: 入参是 `ShopUpdateReq`（继承 `BaseModel`），字段都可省略，至少需传 `id`。`ShopModel` 仅用于返回。

**Q: 数据库字段变了怎么办？**
A: `auto_migrate=true` 时启动自动补齐；下线/重命名字段需要手动写 SQL。

## 九、参考

- FastAPI: <https://fastapi.tiangolo.com/zh/>
- SQLAlchemy 2.0: <https://docs.sqlalchemy.org/en/20/>
- pydantic v2: <https://docs.pydantic.dev/latest/>
- uv: <https://docs.astral.sh/uv/>