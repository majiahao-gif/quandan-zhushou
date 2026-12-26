from contextlib import asynccontextmanager

from sqlalchemy import MetaData
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    close_all_sessions,
    create_async_engine,
)
from sqlalchemy.orm import declarative_base

from app.config.config import DatabaseConfig
from app.core.logger import logger

# 异步引擎
engine = create_async_engine(
    DatabaseConfig.url,
    echo=DatabaseConfig.echo,  # 打印 SQL 语句，用于调试
    pool_size=DatabaseConfig.pool_size,  # 连接池大小
    max_overflow=DatabaseConfig.max_overflow,  # 允许的最大溢出连接数
    pool_timeout=DatabaseConfig.pool_timeout,  # 等待连接的最大时间（秒）
    pool_recycle=DatabaseConfig.pool_recycle,  # 连接的最大存活时间（秒）
    pool_pre_ping=DatabaseConfig.pool_pre_ping,  # 获取连接前检验连接存活性
)

# 异步会话工厂
async_session = async_sessionmaker(
    engine,  # 异步引擎
    class_=AsyncSession,  # 异步会话类
    expire_on_commit=False,  # 禁用会话过期，保持会话持续性
    autoflush=False,  # 禁用自动刷新，避免未提交事务影响会话状态
)


# 异步会话上下文管理器
@asynccontextmanager
async def get_session():
    async with async_session() as session:
        try:
            yield session
            await session.commit()
        except Exception as e:
            await session.rollback()
            raise e
        finally:
            await session.close()


# 声明性基类
Base = declarative_base(metadata=MetaData())


async def create_tables():
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
            logger.info("数据库表创建完成")
    except Exception:
        logger.exception("数据库表创建失败")
        raise


async def shotdown_tables():
    """关闭所有连接并释放引擎"""
    # 1. 先关掉还在使用的会话
    await close_all_sessions()
    # 2. 再关掉引擎（连接池）
    await engine.dispose()
    logger.info("数据库连接池已释放")
