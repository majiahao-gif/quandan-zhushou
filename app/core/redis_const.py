# redis 常量

# =========================== 键名 ===========================
# 注册验证码
REDIS_KEY_USER_CODE = "user:code"
# 用户信息
REDIS_KEY_USER_TOKEN = "user:token"
# 店铺缓存
REDIS_KEY_SHOP_CACHE = "shop:cache"
# 店铺类型缓存
REDIS_KEY_SHOP_TYPE_CACHE = "shop:type:cache"


# =========================== 过期时间 ===========================
# 店铺缓存过期时间：30 分钟
CACHE_SHOP_TTL= 60*30
# 店铺空值缓存过期时间：5分钟
CACHE_NULL_SHOP_CACHE_TTL= 60*5
