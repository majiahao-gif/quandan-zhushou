# FastAPI 项目依赖安装说明

本文档记录使用 `uv` 安装 FastAPI、SQLAlchemy、Redis 以及 FastAPI 项目常用依赖的命令和用途说明。

## 1. 使用 uv 安装核心依赖

在项目根目录执行：

```powershell
uv add fastapi sqlalchemy redis
```

如果还需要启动 FastAPI 服务，通常需要同时安装 `uvicorn`：

```powershell
uv add fastapi uvicorn sqlalchemy redis
```

## 2. FastAPI 项目常用依赖安装命令

推荐一次性安装常用 Web API 项目依赖：

```powershell
uv add fastapi uvicorn sqlalchemy redis pydantic pydantic-settings python-dotenv alembic aiomysql python-multipart passlib bcrypt python-jose httpx
```

如果使用 PostgreSQL，可以把 `pymysql` 替换为：

```powershell
uv add psycopg[binary]
```

如果使用异步 MySQL，可以安装：

```powershell
uv add asyncmy
```

如果使用异步 PostgreSQL，可以安装：

```powershell
uv add asyncpg
```

## 3. 常用依赖说明

| 依赖 | 作用 | 常见用途 |
| --- | --- | --- |
| `fastapi` | Web API 框架 | 编写接口、路由、中间件、依赖注入 |
| `uvicorn` | ASGI 服务 | 启动 FastAPI 项目 |
| `sqlalchemy` | ORM 框架 | 操作 MySQL、PostgreSQL 等关系型数据库 |
| `redis` | Redis 客户端 | 缓存、验证码、分布式锁、限流、队列 |
| `pydantic` | 数据校验 | 请求参数、响应模型、数据结构校验 |
| `pydantic-settings` | 配置管理 | 读取环境变量和配置文件 |
| `python-dotenv` | 环境变量加载 | 加载 `.env` 配置 |
| `alembic` | 数据库迁移 | 管理表结构变更 |
| `pymysql` | MySQL 驱动 | SQLAlchemy 连接 MySQL |
| `psycopg[binary]` | PostgreSQL 驱动 | SQLAlchemy 连接 PostgreSQL |
| `python-multipart` | 表单上传支持 | 文件上传、表单提交 |
| `passlib` | 密码加密 | 用户密码哈希 |
| `bcrypt` | 加密算法 | 配合 `passlib` 处理密码 |
| `python-jose` | JWT 处理 | 登录鉴权、Token 生成与解析 |
| `httpx` | HTTP 客户端 | 请求第三方接口 |

## 4. 常用启动命令

开发环境启动：

```powershell
uv run uvicorn main:app --reload
```

指定 IP 和端口启动：

```powershell
uv run uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

如果入口文件在 `app/main.py`，启动命令通常是：

```powershell
uv run uvicorn app.main:app --reload
```

## 5. FastAPI 常见 API 写法

### 5.1 创建应用

```python
from fastapi import FastAPI

app = FastAPI(title="Toutiao API")
```

### 5.2 编写 GET 接口

```python
@app.get("/health")
def health_check():
    return {"status": "ok"}
```

### 5.3 编写 POST 接口

```python
from pydantic import BaseModel

class UserCreate(BaseModel):
    username: str
    password: str

@app.post("/users")
def create_user(user: UserCreate):
    return {"username": user.username}
```

### 5.4 路由分组

```python
from fastapi import APIRouter

router = APIRouter(prefix="/api/users", tags=["用户"])

@router.get("/")
def list_users():
    return []

app.include_router(router)
```

### 5.5 依赖注入

```python
from fastapi import Depends

def get_current_user():
    return {"id": 1, "username": "admin"}

@app.get("/me")
def get_me(user=Depends(get_current_user)):
    return user
```

## 6. SQLAlchemy 常见用法

### 6.1 创建数据库连接

```python
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

DATABASE_URL = "mysql+pymysql://root:password@localhost:3306/toutiao"

engine = create_engine(DATABASE_URL, echo=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
```

### 6.2 FastAPI 中获取数据库 Session

```python
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
```

### 6.3 在接口中使用数据库

```python
from fastapi import Depends
from sqlalchemy.orm import Session

@app.get("/items")
def list_items(db: Session = Depends(get_db)):
    return []
```

## 7. Redis 常见用法

### 7.1 创建 Redis 客户端

```python
import redis

redis_client = redis.Redis(
    host="localhost",
    port=6379,
    db=0,
    decode_responses=True,
)
```

### 7.2 写入和读取缓存

```python
redis_client.set("name", "toutiao", ex=60)
name = redis_client.get("name")
```

### 7.3 常见使用场景

- 登录验证码缓存
- 用户 Token 黑名单
- 热门文章缓存
- 接口限流
- 分布式锁
- 简单任务队列

## 8. 推荐项目结构

```text
toutiao/
├── app/
│   ├── main.py
│   ├── api/
│   │   └── routes.py
│   ├── core/
│   │   └── config.py
│   ├── db/
│   │   └── session.py
│   ├── models/
│   ├── schemas/
│   └── services/
├── .env
├── pyproject.toml
└── README.md
```

## 9. 常用开发命令

初始化 uv 项目：

```powershell
uv init
```

添加依赖：

```powershell
uv add 包名
```

删除依赖：

```powershell
uv remove 包名
```

运行 Python 文件：

```powershell
uv run python main.py
```

启动 FastAPI：

```powershell
uv run uvicorn app.main:app --reload
```

查看已安装依赖：

```powershell
uv pip list
```
