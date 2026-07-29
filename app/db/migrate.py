"""数据库自动迁移模块（零基础详细注释版）。

==========================================================
这个文件做什么？
==========================================================
项目里写好的 ORM 模型（比如 ``User``、``ShopType``）描述了"数据库应该长什么样"。
但真实的数据库（MySQL）里，表结构可能跟模型不一致 —— 比如：
    - 有人手动加了字段
    - 改了模型加了新字段，但忘了去数据库 ALTER TABLE
    - 新建一个表，但还没同步到数据库

这个模块的作用就是：**启动应用时，自动检查模型和数据库是否一致，
缺的列自动补上**，省去手工写 DDL 的麻烦。

==========================================================
用到的几个前置概念
==========================================================
1. ``Base.metadata``
   - SQLAlchemy 用来"记录所有模型"的登记表。
   - 你写 ``class User(Base): __tablename__ = "tb_user"`` 时，User 表会自动
     注册到 ``Base.metadata.tables`` 这个字典里。
   - 注意：**只有 import 过的模型才会被注册**。所以本模块顶部要 import
     ``app.models`` 来确保所有模型都被加载。

2. ``engine`` / ``AsyncConnection``
   - ``engine`` 是数据库连接引擎。本项目用的是异步引擎（aiomysql）。
   - ``async with engine.begin() as conn`` 拿到一个异步连接 ``conn``，这个
     连接是 ``AsyncConnection`` 类型，发 SQL 必须用 ``await``。

3. ``run_sync``
   - SQLAlchemy 异步引擎有一批"同步"工具（比如 ``inspect`` 反射、``create_all``
     同步版的建表）不能在 async 里直接调。
   - 解决方法是 ``await conn.run_sync(函数, 参数)``，
     SQLAlchemy 会把同步函数扔到 greenlet(微线程)里去跑。

4. ``inspect``
   - SQLAlchemy 提供的"反射器"，能查数据库里有哪些表、哪些列。
   - 拿到列名后跟模型列名对比，就能知道哪些字段缺失。

5. ``server_default``
   - 模型字段上的"数据库端默认值"。比如 ``server_default=text("0")`` 说明
     这个字段在数据库层面默认是 0，业务层不传也能存。

==========================================================
本模块的执行流程
==========================================================
auto_migrate() 启动时按下面顺序执行：

    1. 先 ``create_all``：模型里新增的表，让数据库建出来。
    2. 反射现有数据库里所有表的列名。
    3. 跟模型对比，缺哪些列就 ``ALTER TABLE ADD COLUMN``。
    4. 单条补列失败不影响其他表（异常已经被 try/except 隔离）。

==========================================================
安全边界
==========================================================
- 只做"加列"，不做"改/删"列，避免误删数据。
- 不破坏现有表结构。
"""

from __future__ import annotations

# ``from __future__ import annotations`` 让所有类型注解都按"字符串"形式处理，
# 即使注解里引用了还没 import 的类型也不会报错，运行时再解析。

# ---------------------------------------------------------------------------
# 依赖导入
# ---------------------------------------------------------------------------
# ``Column``：SQLAlchemy 中描述表字段的对象。模型里 ``mapped_column(...)`` 的
#             返回值其实就是 Column。
# ``inspect``：反射数据库结构用的工具（同步 API）。
# ``text``：把字符串包成 SQL 语句的对象，比如 ``text("SELECT 1")``。
from sqlalchemy import Column, inspect, text

from app.core.logger import logger
from app.db.init_db import Base, engine

# 关键一步：手动导入 ``app.models`` 以触发所有 ORM 模型类的 import。
# SQLAlchemy 2.x 的模型注册是"惰性"的 —— 某个模型类只要没被 import 过，
# 它就不会出现在 ``Base.metadata`` 里；元类 ``ModelBase`` 只在 import 时
# 才把表注册到 metadata。这行 import 就是兜底触发。
import app.models  # noqa: F401


# ===========================================================================
# 工具函数 1：反射数据库某张表已经存在的列名
# ===========================================================================
def _reflect_table_columns(sync_conn, table_name: str) -> set[str]:
    """查询 ``table_name`` 这张表现在数据库里有哪些列,返回列名的集合。

    参数说明：
        sync_conn : 同步数据库连接（不是 AsyncConnection！）
                    调用方必须用 ``await conn.run_sync(...)`` 把它包起来。
        table_name: 表名，比如 ``tb_user``。

    返回：
        ``{"id", "phone", "uuid", ...}`` 这种列名集合；表不存在则返回空集合。

    为什么要单独写一个函数？
        ``inspect`` 是同步 API，必须放在同步函数里跑，然后再由外层
        ``conn.run_sync`` 包一层调用 —— 这是 SQLAlchemy 异步引擎的固定套路。
    """
    # inspect(同步连接) 拿到一个 Inspector 对象，可以调用它查表、查列。
    inspector = inspect(sync_conn)

    # has_table 先判断表是否存在（防止反射时报"表不存在"异常）。
    if not inspector.has_table(table_name):
        # 表都还没建，返回空集合，告诉调用方"啥都没有，全是缺失"。
        return set()

    # get_columns 查这张表所有列，每一列是一个 dict，至少包含 "name" 字段。
    # 返回值类似：[{"name": "id", "type": ..., "nullable": False, ...}, ...]
    # 我们只关心列名，所以用集合推导式 {col["name"] for col in ...} 抽出来。
    return {col["name"] for col in inspector.get_columns(table_name)}


# ===========================================================================
# 工具函数 2：拼"增加一列"的 DDL 语句
# ===========================================================================
def _build_add_column_ddl(table_name: str, column: Column) -> str:
    """根据 SQLAlchemy 的 ``Column`` 对象，拼出 MySQL 能执行的 ALTER TABLE 语句。

    参数说明：
        table_name: 表名，比如 ``tb_user``。
        column    : SQLAlchemy 的列对象，从模型 ``table.columns`` 里可以拿到。

    返回：
        一条完整的 ALTER TABLE 字符串，比如：
            ALTER TABLE `tb_user` ADD COLUMN `nick_name` VARCHAR(32) NULL
                DEFAULT '' COMMENT '昵称，默认是用户id'

    为什么要手工拼字符串？
        SQLAlchemy 的 Column 不能直接当 SQL 字段定义用，需要按 MySQL 语法
        拼接。直接用 ``column.compile(dialect=...)`` 会输出带很多 SA 内部
        标记的字符串，不便直接执行；所以我们只编译"类型"部分，其余手工拼。
    """
    # 1) 编译列的"类型"部分：依据 MySQL 方言（dialect）输出，比如 VARCHAR(32)。
    #    注意是 ``column.type.compile(...)`` 而不是 ``column.compile(...)``，
    #    后者会输出整列定义（含表名前缀），前者只输出类型。
    col_type = column.type.compile(engine.dialect)

    # 2) 开始拼接 DDL 的各个片段。ADD COLUMN 是关键字，反引号 `` 列名防关键字冲突。
    parts = [f"ADD COLUMN `{column.name}` {col_type}"]

    # 3) 拼接 nullable / NOT NULL。
    #    ``nullable=True``  表示这列可以为空，对应 SQL 的 NULL。
    #    ``nullable=False`` 表示必填，对应 SQL 的 NOT NULL。
    if not column.nullable:
        parts.append("NOT NULL")
    else:
        parts.append("NULL")

    # 4) 拼接 server_default（数据库层默认值）。
    #    如果模型写了 ``server_default=text("0")``，这里就要拼成 ``DEFAULT 0``。
    server_default = column.server_default
    if server_default is not None:
        # server_default.arg 是 text() 包装的对象，访问 .text 拿到原始字符串；
        # 兼容老 SA 版本可能没 .text，所以用 hasattr 兜底直接 str(...)。
        default_text = (
            server_default.arg.text
            if hasattr(server_default.arg, "text")
            else str(server_default.arg)
        )
        parts.append(f"DEFAULT {default_text}")

    # 5) 拼接 COMMENT（MySQL 字段注释）。
    #    SQL 注释是字符串，要用单引号包起来；如果注释本身包含单引号，
    #    必须转义成两个单引号 ''（SQL 标准的转义方式）。
    if column.comment:
        safe_comment = column.comment.replace("'", "''")
        parts.append(f"COMMENT '{safe_comment}'")

    # 6) 最后用空格把片段拼起来，前面拼上表名，组成完整的 ALTER TABLE。
    #    MySQL 关键字和表名都可以用反引号 `` 包起来，避免和关键字冲突。
    return f"ALTER TABLE `{table_name}` " + " ".join(parts)


# ===========================================================================
# 主入口：自动迁移
# ===========================================================================
async def auto_migrate() -> None:
    """自动迁移入口（在 FastAPI 的 lifespan 启动时调用）。

    执行步骤：
        1. 触发 ``create_all`` 让数据库具备所有模型声明的表（新增表兜底）。
        2. 反射数据库现有列名。
        3. 比对模型，缺失列用 ``ALTER TABLE ADD COLUMN`` 补上。
        4. 单列失败不影响其他表（异常被 try/except 隔离）。

    调用方：
        app/__init__.py 的 lifespan 中，当 ``DatabaseConfig.auto_migrate``
        为 True 时会调用本函数。
    """
    logger.info("开始执行数据库自动迁移校验 ...")

    # ``Base.metadata.tables`` 是一个 dict，key 是表名、value 是 Table 对象。
    # .values() 拿到所有 Table 对象，list() 转成列表方便遍历。
    tables = list(Base.metadata.tables.values())

    # 如果模型一个都没有注册（极少见，开发期可能），直接结束。
    if not tables:
        logger.info("未发现任何 ORM 模型表，跳过迁移")
        return

    # ------------------------------------------------------------------
    # 步骤 1：用 ``create_all`` 兜底建表
    # ------------------------------------------------------------------
    # ``engine.begin()`` 开启一个事务，退出 with 时自动 commit；中间出错自动
    # rollback。``conn.run_sync`` 把同步建表操作扔到 greenlet 里跑。
    # ``create_all`` 是"幂等"的：表已存在就跳过，所以这一步不会破坏已有表。
    # 它的作用是补全"模型里新增了表但数据库还没建"的情况。
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    # ------------------------------------------------------------------
    # 步骤 2：逐表对比并补列
    # ------------------------------------------------------------------
    async with engine.begin() as conn:
        for table in tables:
            table_name = table.name

            # 2.1 反射这张表现有的列名集合。
            #     关键点：必须用 ``await conn.run_sync(同步函数, 参数)``，
            #     把同步 ``inspect`` 切到 greenlet 里跑，否则会触发
            #     ``MissingGreenlet`` 异常（同步 API 想偷偷发 SQL）。
            try:
                existing = await conn.run_sync(
                    _reflect_table_columns, table_name
                )
            except Exception as exc:  # noqa: BLE001
                # 反射失败（比如权限不足、数据库临时不可用）就跳过这张表，
                # 不要让一个表出错把整个迁移流程都崩了。
                logger.warning("反射表 %s 失败：%s", table_name, exc)
                continue

            # 2.2 对比模型列与数据库列，找出缺失项。
            #     list 推导式：遍历 table.columns（模型声明的列），
            #     过滤出"列名不在 existing 集合里"的列。
            missing = [col for col in table.columns if col.name not in existing]

            # 2.3 没有缺失：模型与数据库一致，跳过这张表。
            if not missing:
                logger.debug("表 %s 已与模型一致，无需迁移", table_name)
                continue

            # 2.4 有缺失：逐列执行 ALTER TABLE。
            for col in missing:
                # 2.4.1 拼出 ALTER TABLE ADD COLUMN ... DDL。
                ddl = _build_add_column_ddl(table_name, col)

                # 2.4.2 执行 DDL。
                #     ``conn.execute(text(ddl))`` 把字符串 SQL 包成表达式对象
                #     再执行。成功就记录日志，失败也只影响这一列（但不
                #     影响其他列，因为一条 ALTER 失败不会回滚之前成功的）。
                try:
                    await conn.execute(text(ddl))
                    logger.info(
                        "已为表 %s 自动补列：%s", table_name, col.name
                    )
                except Exception as exc:  # noqa: BLE001
                    # 失败：打印错误，包含完整 DDL，方便排查。
                    logger.error(
                        "为表 %s 补列 %s 失败：%s | DDL: %s",
                        table_name, col.name, exc, ddl,
                    )

    logger.info("数据库自动迁移校验完成")
