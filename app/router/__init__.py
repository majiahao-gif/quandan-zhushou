from fastapi import APIRouter

from app.router import advice, blog, claim, follow, shop, shop_type, upload, user, voucher

app_router = APIRouter()
app_router.include_router(advice.router)
app_router.include_router(user.router, prefix="/user")
app_router.include_router(shop_type.router, prefix="/shop-type")
app_router.include_router(shop.router, prefix="/shop")
app_router.include_router(blog.router, prefix="/blog")
app_router.include_router(voucher.router, prefix="/voucher")
app_router.include_router(voucher.orders, prefix="/voucher-order")
app_router.include_router(claim.router, prefix="/claim")
app_router.include_router(follow.router, prefix="/follow")
app_router.include_router(upload.router)
