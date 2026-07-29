from fastapi import Request
from sqlalchemy import select

from app.core.logger import logger
from app.db.init_db import get_session
from app.models.mysql_model.blog import Blog, BlogModel
from app.models.mysql_model.user import User
from app.service.mysql_service.blog import blog_service
from app.util.response import Result
from app.core.mysql_const import DEFAULT_PAGE_SIZE


class BlogController:
    """博客控制器。"""

    @staticmethod
    async def queryHotBlog(current: int = 1):
        """分页查询热门博客，按 liked 降序，附带作者昵称和头像。"""
        logger.info("开始查询热门博客: current=%s", current)

        # 1) 链式构造查询:query() -> order_by -> limit/offset -> execute_all
        stmt = (
            blog_service.query()
            .order_by(Blog.liked.desc())
            .limit(DEFAULT_PAGE_SIZE)
            .offset((current - 1) * DEFAULT_PAGE_SIZE)
        )
        rows = await blog_service.execute_all(stmt)
        logger.info("热门博客查询完成,共 %s 条", len(rows))

        if not rows:
            return Result.success(msg="查询成功", data=[])

        # 2) 批量查作者信息,避免 N+1
        user_ids = {blog.user_id for blog in rows}
        async with get_session() as session:
            user_stmt = select(User).where(User.id.in_(user_ids))
            user_result = await session.execute(user_stmt)
            user_map = {u.id: u for u in user_result.scalars().all()}
        logger.info("关联用户查询完成,共 %s 位作者", len(user_map))

        # 3) 拼接响应:Blog 字段 + 作者 name/icon
        data = []
        for blog in rows:
            user = user_map.get(blog.user_id)
            data.append({
                "id": blog.id,
                "shop_id": blog.shop_id,
                "user_id": blog.user_id,
                "name": user.nick_name if user else "",
                "icon": user.icon if user else "",
                "title": blog.title,
                "images": blog.images,
                "content": blog.content,
                "liked": blog.liked,
                "comments": blog.comments,
                "create_time": blog.create_time.isoformat() if blog.create_time else None,
            })

        return Result.success(msg="查询成功", data=data)

    @staticmethod
    async def queryMyBlog(request: Request, current: int = 1):
        """查询当前登录用户自己的博客列表（分页）。

        对应 Java: @GetMapping("/of/me")
        - 从 token_refresh_middleware 挂载的用户信息中获取 user_id
        - 按创建时间降序排列，返回 BlogModel 格式的数据
        """
        # 从中间件挂载的用户信息中获取当前登录用户的 ID
        user = getattr(request.state, "user", None)
        if not user:
            return Result.error(msg="未登录", status_code=401)

        user_id = user["id"]
        logger.info("查询我的博客: user_id=%s, current=%s", user_id, current)

        # 构建查询：按 user_id 过滤，按 create_time 降序排列
        stmt = (
            blog_service.query()
            .where(Blog.user_id == user_id)
            .order_by(Blog.create_time.desc())
            .limit(DEFAULT_PAGE_SIZE)
            .offset((current - 1) * DEFAULT_PAGE_SIZE)
        )
        rows = await blog_service.execute_all(stmt)
        logger.info("我的博客查询完成,共 %s 条", len(rows))

        if not rows:
            return Result.success(msg="查询成功", data=[])

        # 用 BlogModel 转换每一行，自动排除 update_time/is_deleted，datetime 转字符串
        data = [BlogModel.model_validate(row).model_dump(mode="json") for row in rows]
        return Result.success(msg="查询成功", data=data)
