import asyncio

from app.core.logger import logger
from app.models.mysql_model.shop import Shop, ShopModel, ShopUpdateReq
from app.service.mysql_service.shop import shop_service
from app.util.response import Result
from app.core.mysql_const import DEFAULT_PAGE_SIZE
from app.service.redis_service.shop_cache import (
    delete_shop_cache,
    get_shop_cache, 
    set_shop_type_cache, 
    get_shop_type_cache,
    set_shop_type_null_cache,
    set_shop_cache, 
    set_null_shop_cache
    )
from redis.asyncio import Redis

class ShopController:
    """店铺控制器。"""
    @staticmethod
    async def updateShop(shop: ShopUpdateReq, redis: Redis):
        """更新店铺信息（延迟双删，确保 DB 与缓存最终一致）。"""
        shop_id = shop.id
        if not shop_id:
            return Result.error(msg="店铺ID不能为空")

        logger.info("更新店铺信息（延迟双删）: shop_id=%s", shop_id)

        # 第 1 次删：避免写 DB 期间读到旧缓存
        try:
            await delete_shop_cache(shop_id, redis)
        except Exception as e:
            logger.warning("第一次删缓存失败: shop_id=%s err=%s", shop_id, e)

        # DB 更新（事务：失败自动回滚）
        try:
            shop_obj = Shop(**shop.model_dump())
            await shop_service.update_model(shop_obj)
            logger.info("数据库更新成功: shop_id=%s", shop_id)
        except Exception as e:
            logger.error("数据库更新失败: shop_id=%s err=%s", shop_id, e)
            return Result.error(msg="更新失败")

        # 第 2 次删：DB 提交后再删一次，覆盖并发读写的残留
        # 用 asyncio.create_task 异步执行，主流程立即返回
        async def _delayed_double_delete():
            await asyncio.sleep(0.5)  # 延迟 500ms，等并发请求落地
            try:
                await delete_shop_cache(shop_id, redis)
                logger.info("延迟双删成功: shop_id=%s", shop_id)
            except Exception as e:
                logger.warning("延迟双删失败: shop_id=%s err=%s", shop_id, e)
        # 启动异步任务，主流程立即返回
        asyncio.create_task(_delayed_double_delete())
        return Result.success(msg="更新成功")

    @staticmethod
    async def queryShopByType(type_id: int, current: int = 1, redis: Redis = None):
        """根据店铺类型分页查询店铺列表。
        - 按 type_id 过滤
        - 分页返回 ShopModel 格式的数据
        """
        logger.info("查询店铺列表: type_id=%s, current=%s", type_id, current)
        # 从缓存获取数据
        shop_type_cache = await get_shop_type_cache(type_id, redis)

        # 缓存命中：字符串缓存里没有 __null__ 字段
        if shop_type_cache and "__null__" not in shop_type_cache:
            logger.info("店铺类型缓存命中: %s", shop_type_cache)
            return Result.success(msg="查询成功", data=shop_type_cache)

        # 缓存命中：字符串缓存里有 __null__ 字段(防止穿透查询)
        if shop_type_cache and "__null__" in shop_type_cache:
            logger.info("店铺类型缓存命中: %s - 缓存穿透防护", shop_type_cache)
            return Result.error(msg="店铺类型列表不存在")
        
        # 缓存未命中，查询数据库
        # 构造查询：按 type_id 过滤
        stmt = (
            shop_service.query()
            .where(Shop.type_id == type_id)
            .limit(DEFAULT_PAGE_SIZE)
            .offset((current - 1) * DEFAULT_PAGE_SIZE)
        )
        rows = await shop_service.execute_all(stmt)
        logger.info("店铺查询完成,共 %s 条", len(rows))
        
        # 数据库查询不存在 → 直接返回空列表
        if not rows:
            # 写入空字符串缓存，防止穿透查询
            await set_shop_type_null_cache(type_id, redis)
            # 数据库查询不存在 → 直接返回空列表
            logger.info("店铺查询不存在: type_id=%s", type_id)
            return Result.error(msg="店铺类型列表不存在")
        
        # 用 ShopModel 转换，自动排除 update_time/is_deleted，datetime 转字符串
        data = [ShopModel.model_validate(row).model_dump(mode="json") for row in rows]
        # 缓存店铺列表（30 分钟+随机 5-10 分钟过期）
        await set_shop_type_cache(type_id, data, redis)
        return Result.success(msg="查询成功", data=data)

    @staticmethod
    async def queryShopById(shop_id: int, redis: Redis):
        """根据商铺 ID 查询详情（防缓存穿透）。

        缓存穿透防护：
        - 没缓存 → 查 DB，DB 也没有 → 写入空值缓存（5 分钟过期）
        - 有空值缓存 → 直接返回"不存在",不再打 DB
        - 有真实缓存 → 直接返回
        """
        # 从缓存获取数据
        shop_cache = await get_shop_cache(shop_id, redis)

        # 命中真实缓存：字典里没有 __null__ 字段
        if shop_cache is not None and "__null__" not in shop_cache:
            logger.info("店铺缓存命中: shop_id=%s", shop_id)
            return Result.success(msg="查询成功", data=shop_cache)

        # 命中空值缓存（防穿透）
        if shop_cache is not None and shop_cache.get("__null__") is True:
            logger.info("店铺空值缓存命中: shop_id=%s", shop_id)
            return Result.error(msg="店铺不存在")

        # 缓存未命中（shop_cache is None），查询数据库
        logger.info("查询店铺详情: shop_id=%s", shop_id)
        rows, _ = await shop_service.get_model_by_info(id=shop_id)

        # 数据库查询不存在 → 写入空值缓存防穿透
        if not rows:
            logger.info("店铺不存在: shop_id=%s", shop_id)
            await set_null_shop_cache(shop_id, {}, redis)
            return Result.error(msg="店铺不存在")

        # 数据库查询存在 → 缓存店铺详情（30 + 随机 5-10 分钟过期）
        shop = rows[0]
        data = ShopModel.model_validate(shop).model_dump(mode="json")
        await set_shop_cache(shop_id, data, redis)
        logger.info("店铺详情: %s", data)
        return Result.success(msg="查询成功", data=data)
