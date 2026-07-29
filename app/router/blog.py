from fastapi import APIRouter, Request

from app.controller.blog import BlogController


router = APIRouter(tags=["博客"])


@router.get("/hot")
async def queryHotBlog(current: int = 1):
    """分页查询热门博客，按 liked 降序。

    :param current: 当前页码,从 1 开始,默认 1
    """
    return await BlogController.queryHotBlog(current)


@router.get("/of/me")
async def queryMyBlog(request: Request, current: int = 1):
    """查询当前登录用户自己的博客列表（分页）。

    对应 Java: @GetMapping("/of/me")
    :param request: 请求对象，从中获取当前登录用户信息
    :param current: 当前页码,从 1 开始,默认 1
    """
    return await BlogController.queryMyBlog(request, current)
