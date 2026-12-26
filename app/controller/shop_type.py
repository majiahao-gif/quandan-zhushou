from app.core.logger import logger
from app.models.mysql_model import ShopType, ShopTypeModel
from app.service.mysql_service.shop_type import shop_type_service
from app.service.redis_service.shop_type_cache import get_shop_type_cache, set_shop_type_cache
from app.util.response import Result
from redis.asyncio import Redis


class ShopTypeController:
    """店铺类型控制器。"""

    @staticmethod
    async def queryTypeList(redis: Redis):
        """查询店铺类型列表：按 sort 升序，返回 Pydantic 模型列表。"""
        # 从缓存获取数据
        shop_type_cache = await get_shop_type_cache(redis)
        # 缓存命中
        if shop_type_cache:
            logger.info("店铺类型缓存命中: %s", shop_type_cache)
            return Result.success(msg="查询成功", data=shop_type_cache)
        # 缓存未命中，查询数据库
        logger.info("开始查询店铺类型列表")
        # 链式构造: query() -> order_by -> 交给 execute_all 执行
        stmt = shop_type_service.query().order_by(ShopType.sort.asc())
        rows = await shop_type_service.execute_all(stmt)
        logger.info("店铺类型查询完成,共 %s 条", len(rows))
        # 判断是否有数据
        if not rows:
            return Result.error(msg="店铺类型列表为空")
        data = [ShopTypeModel.model_validate(row).model_dump(mode="json") for row in rows]
        # 缓存数据
        await set_shop_type_cache(redis, data)
        return Result.success(msg="查询成功", data=data)
