from fastapi import APIRouter

from app.router.user import router as user_router
from app.router.shop_type import router as shop_type_router
from app.router.shop import router as shop_router
from app.router.blog import router as blog_router
from app.router.voucher import router as voucher_router

app_router = APIRouter()
app_router.include_router(user_router, prefix="/user")
app_router.include_router(shop_type_router, prefix="/shop-type")
app_router.include_router(shop_router, prefix="/shop")
app_router.include_router(blog_router, prefix="/blog")
app_router.include_router(voucher_router, prefix="/voucher")

__all__ = ["app_router"]
