from sqlalchemy import select

from app.db.init_db import get_session


class DBServiceBase:
    """数据库通用服务基类。"""

    def __init__(self, model, model_schema=None):
        self.model = model
        self.model_schema = model_schema
        self.session = get_session

    def query(self):
        """构造一个可继续链式调用（如 .where / .order_by / .all）的查询对象。

        返回的是 ``select(self.model)``，调用方可以继续追加条件后再交给
        ``execute`` 或 ``execute_all`` 执行。
        """
        return select(self.model)

    async def execute(self, stmt):
        """执行一条 SQL 语句,返回 ``Result`` (调用方自己 ``.scalars()``)。"""
        async with self.session() as session:
            result = await session.execute(stmt)
            return result

    async def execute_all(self, stmt):
        """执行查询并直接返回 ORM 行列表（最常用的快捷方法）。"""
        async with self.session() as session:
            result = await session.execute(stmt)
            return result.scalars().all()

    async def get_model_by_info(self, **kwargs):
        """
        根据字段查询模型。
        :param kwargs: 查询条件
        :return: 查询结果列表, 总数
        """
        async with self.session() as session:
            stmt = select(self.model)

            for key, value in kwargs.items():
                if hasattr(self.model, key):
                    stmt = stmt.where(getattr(self.model, key) == value)

            result = await session.execute(stmt)
            rows = result.scalars().all()
            return rows, len(rows)

    async def add_model(self, **kwargs):
        """
        新增模型。
        :param kwargs: 新增字段
        :return: 新增后的模型对象
        """
        async with self.session() as session:
            model = self.model(**kwargs)
            session.add(model)
            await session.flush()
            await session.refresh(model)
            return model

    async def update_model(self, model_obj):
        """
        根据传入的 ORM 对象更新数据库记录（自动忽略未变更字段）。
        事务保证：commit 成功才会返回值，失败自动回滚。
        :param model_obj: ORM 模型实例（必须带主键 id）
        :return: 更新后的 ORM 对象
        """
        async with self.session() as session:
            async with session.begin():
                model_obj = await session.merge(model_obj)
                await session.flush()
                await session.refresh(model_obj)
            return model_obj
