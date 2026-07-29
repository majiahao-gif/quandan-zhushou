# 点评 (dianping) - FastAPI 项目

![Python](https://img.shields.io/badge/Python-3.11+-blue.svg)
![FastAPI](https://img.shields.io/badge/FastAPI-0.139+-green.svg)
![License](https://img.shields.io/badge/license-MIT-orange.svg)
![Status](https://img.shields.io/badge/status-Active-success.svg)

基于 FastAPI + SQLAlchemy + Redis 的高仿大众点评后端项目，实现了店铺、博客、优惠券、用户登录等核心业务接口。配套自动建表、字段补齐、Token 鉴权、缓存穿透防护等工程化能力，支持本地开发与容器化生产部署。

> 一句话总结：**仿大众点评后端，登录用验证码，店铺/博客/代金券几张表，自带自动建表+补列、鉴权、缓存一致性、容器化部署。**

---

## ✨ 核心特性

| 特性 | 说明 |
|---|---|
| 🛠️ **自动建表** | 启动时 `create_all` 幂等建表，缺失列自动 `ALTER TABLE` 补齐 |
| 🔐 **JWT 鉴权 + 自动续期** | 中间件组合，解析 Token 挂载用户，过期前自动续期 30min |
| 🛡️ **缓存穿透防护** | 空值哨兵 `__null__=1`，5 分钟过期，避免恶意请求打 DB |
| 🔄 **DB+缓存一致性** | 延迟双删策略，写前删→DB 提交→异步延迟 500ms 再删 |
| 🌐 **双环境自适应** | `run.py` 自动识别 Windows/Linux，分别走 dev/prod 模式 |
| 📦 **多阶段 Docker 构建** | builder + runtime，镜像 < 300MB；bind mount 实现代码热更新 |

---

## 📑 目录

- [技术栈](#-技术栈)
- [项目结构](#-项目结构)
- [环境要求](#-环境要求)
- [快速开始](#-快速开始)
- [核心功能](#-核心功能)
- [API 路由一览](#-api-路由一览)
- [部署指南](#-部署指南)
- [开发规范](#-开发规范)
- [开发路线图](#-开发路线图)
- [常见问题](#-常见问题)
- [参考](#-参考)
- [贡献](#-贡献)
- [协议](#-协议)

---

## 🚀 技术栈

| 类别 | 技术 | 版本 | 用途 |
|---|---|---|---|
| Web 框架 | FastAPI | 0.139+ | 接口、路由、依赖注入、自动文档 |
| ASGI 服务 | Uvicorn | - | 启动 FastAPI |
| ORM | SQLAlchemy | 2.0+ | 数据库操作（异步） |
| 数据库驱动 | aiomysql | - | 异步 MySQL 客户端 |
| 数据迁移 | 自研 `auto_migrate` | - | 启动时自动比对并补齐缺失字段 |
| 数据校验 | Pydantic | v2 | 请求/响应模型、配置类 |
| 配置管理 | pydantic-settings + toml | - | 读取 `config.toml` + 环境变量覆盖 |
| 缓存 | redis (asyncio) | - | Token、店铺详情、店铺类型、用户信息 |
| 消息队列 | RabbitMQ | 3+ | 异步任务（秒杀、通知） |
| 鉴权 | python-jose + bcrypt | - | JWT 生成/解析、密码哈希 |
| 包管理 | uv | - | 依赖管理、虚拟环境 |
| 容器化 | Docker + Compose | - | 开发/生产编排 |

---

## 📁 项目结构

```
dianping/
├── app/                          # 应用核心
│   ├── __init__.py              # FastAPI 实例、中间件、异常处理、生命周期
│   ├── config/                  # 配置管理
│   │   ├── config.toml          # 当前配置（不入 git）
│   │   ├── config.example.toml  # 配置示例
│   │   └── config.py            # pydantic-settings 配置类
│   ├── core/                    # 核心工具
│   │   ├── auth_middleware.py   # 鉴权 + Token 刷新
│   │   ├── logger.py            # 日志（TimedRotatingFileHandler）
│   │   ├── mysql_const.py       # 数据库常量
│   │   └── redis_const.py       # Redis Key 常量、TTL
│   ├── db/                      # 数据层
│   │   ├── init_db.py           # 异步引擎、Session
│   │   ├── init_redis.py        # Redis 连接池（容错）
│   │   └── migrate.py           # auto_migrate
│   ├── models/                  # 数据模型
│   │   └── mysql_model/         # ORM 模型 + Pydantic 返回模型
│   │       ├── table_base.py    # TableBase / TableModel 基类
│   │       ├── user.py
│   │       ├── shop.py
│   │       ├── shop_type.py
│   │       ├── blog.py
│   │       └── voucher.py
│   ├── router/                  # 路由层
│   ├── controller/              # 业务逻辑层
│   ├── service/                 # 数据访问层
│   │   ├── mysql_service/       # DB 服务
│   │   └── redis_service/       # Redis 缓存服务
│   ├── schemas/                 # Pydantic 请求/响应模型
│   └── util/                    # 工具类
│       ├── redis_hash_cache.py  # Hash 缓存（带空值哨兵）
│       ├── response.py          # 统一返回 Result
│       └── regex_patterns.py
├── dev-resource/                # 开发依赖编排（MySQL/Redis/RabbitMQ）
├── prod-resource/               # 生产编排（FastAPI 应用）
├── pyproject.toml               # uv 项目配置
├── dev.py                       # 一键启动脚本
├── run.py                       # 应用入口（dev/prod 自适应）
├── .env.example                 # 环境变量示例
└── README.md                    # 本文档
```

---

## 💻 环境要求

- **Python** >= 3.11
- **uv** 包管理工具（[安装](https://github.com/astral-sh/uv)）
- **MySQL** 8.0+
- **Redis** 7.0+
- **RabbitMQ** 3+（可选）
- **Docker** + **Docker Compose**（生产部署）

---

## 🚦 快速开始

### 1. 克隆项目

```bash
git clone https://github.com/your-name/dianping.git
cd dianping
```

### 2. 安装依赖

```bash
# 同步依赖（自动创建 .venv）
uv sync

# 或用一键启动脚本（推荐，自动检查环境）
uv run python dev.py
```

### 3. 启动依赖服务

**方式 A：本地安装**（MySQL/Redis/RabbitMQ 装在主机上）

**方式 B：Docker 启动**（推荐）

```bash
cd dev-resource
docker compose up -d
```

### 4. 配置应用

```bash
cp app/config/config.example.toml app/config/config.toml
```

编辑 `app/config/config.toml`：

```toml
[server]
host = "0.0.0.0"
port = 8081

[database]
url = "mysql+aiomysql://root:你的密码@127.0.0.1:3306/hmdp"
auto_migrate = true

[redis]
redis_url = "redis://127.0.0.1:6379/0"
redis_pwd = ""
```

### 5. 启动应用

```bash
# 开发模式（Windows 默认,带 reload）
uv run python run.py

# 或手动指定
uv run uvicorn app:app --reload --host 0.0.0.0 --port 8081
```

### 6. 访问文档

- **Swagger UI**: <http://127.0.0.1:8081/docs>
- **ReDoc**: <http://127.0.0.1:8081/redoc>
- **OpenAPI JSON**: <http://127.0.0.1:8081/openapi.json>

---

## 🔧 核心功能

### 1. 自动建表 + 字段补齐

文件：[app/db/migrate.py](file:///c:/Users/宋鹏飞/Desktop/code/dianjing/dianping/app/db/migrate.py)

- 启动时扫描所有继承 `TableBase` 的 ORM 模型
- 通过 SQLAlchemy 反射比对数据库实际表结构
- 对**缺失字段**自动 `ALTER TABLE ... ADD COLUMN`
- 由 `config.toml` 中 `auto_migrate` 控制开关
- 异步引擎下用 `conn.run_sync()` 规避 `MissingGreenlet`

### 2. 鉴权与 Token 刷新中间件

文件：[app/core/auth_middleware.py](file:///c:/Users/宋鹏飞/Desktop/code/dianjing/dianping/app/core/auth_middleware.py)

- `token_refresh_middleware`：解析请求头中的 Token，挂载 `request.state.user`，过期前自动续期
- `auth_required_middleware`：检查白名单和登录态，未登录返回 401
- 中间件顺序遵循 LIFO：**后注册先执行**
  - 注册顺序：`auth_required` → `token_refresh`
  - 执行顺序：`token_refresh` → `auth_required`

### 3. 缓存穿透防护

文件：[app/service/redis_service/shop_cache.py](file:///c:/Users/宋鹏飞/Desktop/code/dianjing/dianping/app/service/redis_service/shop_cache.py)

- 5 层防护链：无缓存→哨兵识别→JSON 容错→类型校验→降级到 DB
- 空对象用哨兵 `__null__` 写入 Redis，读取时识别返回
- 默认 5 分钟过期，防止永久占位

### 4. 延迟双删（DB + 缓存一致性）

文件：[app/controller/shop.py](file:///c:/Users/宋鹏飞/Desktop/code/dianjing/dianping/app/controller/shop.py) → `updateShop`

```python
# 第 1 次删缓存
await delete_shop_cache(shop_id, redis)
# DB 事务更新
async with session.begin():
    ...
# 第 2 次删缓存（异步延迟 500ms）
asyncio.create_task(_delayed_double_delete())
```

### 5. 双环境自适应

文件：[run.py](file:///c:/Users/宋鹏飞/Desktop/code/dianjing/dianping/run.py)

| 环境 | 触发条件 | 行为 |
|---|---|---|
| **dev** | Windows / `APP_ENV=dev` | reload=True, log_level=debug, 单进程 |
| **prod** | Linux/Mac / `APP_ENV=prod` | 多 worker, 优雅关闭, 访问日志写文件 |

### 6. 统一返回 Result

文件：[app/util/response.py](file:///c:/Users/宋鹏飞/Desktop/code/dianjing/dianping/app/util/response.py)

```json
{
  "code": 1,
  "success": true,
  "msg": "操作成功",
  "data": { ... }
}
```

---

## 📡 API 路由一览

### 用户 `/user`

| 方法 | 路径 | 说明 | 鉴权 |
|---|---|---|---|
| POST | `/user/code` | 发送验证码 | 否 |
| POST | `/user/login` | 登录 | 否 |
| GET | `/user/info/{user_id}` | 查询用户详情 | 否 |

### 店铺类型 `/shop-type`

| 方法 | 路径 | 说明 | 鉴权 |
|---|---|---|---|
| GET | `/shop-type/list` | 全部类型（带缓存） | 否 |

### 店铺 `/shop`

| 方法 | 路径 | 说明 | 鉴权 |
|---|---|---|---|
| GET | `/shop/{shop_id}` | 查详情（带缓存+防穿透） | 否 |
| GET | `/shop/of/type?typeId=&current=` | 按类型分页 | 否 |
| PUT | `/shop` | 更新店铺（延迟双删） | 是 |

### 博客 `/blog`

| 方法 | 路径 | 说明 | 鉴权 |
|---|---|---|---|
| GET | `/blog/hot` | 热门博客 | 否 |
| GET | `/blog/of/me?current=` | 我的博客 | 是 |

### 代金券 `/voucher`

| 方法 | 路径 | 说明 | 鉴权 |
|---|---|---|---|
| GET | `/voucher/list/{shop_id}` | 店铺优惠券列表 | 否 |

---

## 📦 部署指南

### 打包（Windows）

```powershell
$zip = "$PWD\dianping-deploy.zip"
Remove-Item $zip -ErrorAction SilentlyContinue
Compress-Archive -Path "app","prod-resource","pyproject.toml","uv.lock","run.py" -DestinationPath $zip -Force
```

### 上传（Windows → Linux）

```bash
scp dianping-deploy.zip user@your-server:~/
```

### 解压部署（Linux）

```bash
mkdir ~/dianping && cd ~/dianping
unzip -o ~/dianping-deploy.zip

# 创建挂载点
sudo mkdir -p /opt/hmdp/service/{app,logs}
sudo chown -R $USER:$USER /opt/hmdp

# 复制 app 到挂载点（bind mount 用）
cp -r app /opt/hmdp/service/

# 构建并启动
cd prod-resource
docker compose build
docker compose up -d
docker compose ps
```

### 三种部署场景

| 场景 | 操作 |
|---|---|
| **首次部署** | `docker compose build && up -d` |
| **小版本更新**（只改代码） | `scp app/\*` → `docker compose restart dianping-api` |
| **大版本更新**（依赖变更） | `docker compose down` → `build` → `up -d` |

### profiles 用法（解决容器名冲突）

`prod-resource/docker-compose.yml` 用 `profiles` 让依赖服务默认不启动：

```bash
# 当前服务器（dev 容器在跑）→ 只起 API
docker compose up -d

# 新服务器（干净环境）→ 起全部
docker compose --profile with-deps up -d
```

---

## 🛠️ 开发规范

### 三层架构

```
router/        # 路由：定义路径和入参
   ↓
controller/    # 业务编排：调用 service、组装返回
   ↓
service/       # 数据访问：mysql_service + redis_service
```

### 命名约定

| 类型 | 命名 | 示例 |
|---|---|---|
| ORM 模型类 | 大驼峰 | `Shop`、`Blog` |
| Pydantic 返回模型 | `<Model>Model` | `ShopModel`、`BlogModel` |
| Pydantic 请求模型 | `<Model>Req` | `ShopUpdateReq` |
| Service 单例 | `<model>_service` | `shop_service` |
| Controller 方法 | 业务名 | `queryShopById`、`updateShop` |
| Router 文件 | 与模型同名 | `shop.py` → `/shop` |

### 新增业务模块流程

1. `mysql_model/` 加 ORM + TableModel
2. `mysql_model/__init__.py` import 触发注册
3. `mysql_service/` 加 service 继承 `DBServiceBase`
4. `controller/` 加业务方法
5. `router/` 注册路由
6. `router/__init__.py` `include_router`
7. `auth_middleware.py` 决定是否加白名单

---

## 📝 开发路线图

### 短期（P0）

- [ ] pytest 单元测试覆盖核心接口
- [ ] Swagger 注释完善（业务说明 + 错误码）
- [ ] 业务异常类（区分业务错误 vs 系统错误）

### 中期（P1）

- [ ] pydantic-settings 配置分层（dev.toml/prod.toml）
- [ ] JSON 结构化日志（ELK/Loki）
- [ ] Alembic 做数据迁移（替代 auto_migrate 的局限性）

### 长期（P2）

- [ ] Redis Stream / RabbitMQ 异步任务
- [ ] Prometheus metrics + Grafana 监控
- [ ] CI/CD 流水线（GitHub Actions）
- [ ] Kubernetes 编排

---

## ❓ 常见问题

**Q: 启动报 `MissingGreenlet`？**
A: 异步 SQLAlchemy 调用同步 `inspect()` 触发。`auto_migrate` 已用 `conn.run_sync()` 规避，业务代码注意 ORM 操作都用 `async with session.begin()`。

**Q: Redis 挂了应用还能启动吗？**
A: 可以。`init_redis.py` 对连接异常做了容错，Redis 不可用时仅记日志，缓存层自动降级到 DB。

**Q: 接口报 401 未登录？**
A: 检查中间件注册顺序。本项目固定为 `auth_required` → `token_refresh`，确保 token 在 401 校验前解析完毕。

**Q: PUT `/shop` 返回 422？**
A: 入参 `ShopUpdateReq` 继承 `BaseModel`，字段都可省略，至少需传 `id`。`ShopModel` 仅用于返回。

**Q: 数据库字段变了怎么办？**
A: `auto_migrate=true` 时启动自动补齐；下线/重命名字段需要手动写 SQL。

**Q: 容器启动报 `permission denied` 访问 `/docker-entrypoint-initdb.d/`？**
A: Docker 卷挂载权限问题。`chmod 777` 或在 compose 中注释掉 `init` 挂载。

**Q: 容器启动报 `depends_on undefined service`？**
A: profiles 排除 service 后 Compose 找不到该 service。去掉 `depends_on` 或不用 profiles。

---

## 📚 参考

- [FastAPI 中文文档](https://fastapi.tiangolo.com/zh/)
- [SQLAlchemy 2.0 文档](https://docs.sqlalchemy.org/en/20/)
- [Pydantic v2 文档](https://docs.pydantic.dev/latest/)
- [uv 使用文档](https://docs.astral.sh/uv/)
- [Docker Compose 文档](https://docs.docker.com/compose/)

---

## 🤝 贡献

欢迎提交 Issue 和 Pull Request！

1. Fork 本仓库
2. 创建你的特性分支 (`git checkout -b feature/AmazingFeature`)
3. 提交你的改动 (`git commit -m 'Add some AmazingFeature'`)
4. 推送到分支 (`git push origin feature/AmazingFeature`)
5. 开启一个 Pull Request

---

## 📄 协议

本项目基于 MIT 协议开源。详见 [LICENSE](LICENSE) 文件。

---

## 🙏 致谢

- [FastAPI](https://github.com/tiangolo/fastapi) - 现代化的 Python Web 框架
- [SQLAlchemy](https://github.com/sqlalchemy/sqlalchemy) - Python ORM 标杆
- [Redis](https://github.com/redis/redis) - 高性能缓存
- [uv](https://github.com/astral-sh/uv) - 极速 Python 包管理器

---

<div align="center">

**⭐ 如果这个项目对你有帮助,请给一个 Star!**

Made with ❤️ by [your-name](https://github.com/your-name)

</div>
