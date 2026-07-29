# redis 常量
import random
# =========================== 键名 ===========================
# 注册验证码
REDIS_KEY_USER_CODE = "user:code"
# 用户信息
REDIS_KEY_USER_TOKEN = "user:token"
# 店铺缓存
REDIS_KEY_SHOP_CACHE = "shop:cache"
# 店铺类型缓存
REDIS_KEY_SHOP_TYPE_CACHE = "shop:type:cache"
# 店铺类型id缓存
REDIS_KEY_SHOP_TYPE_ID_CACHE = "shop:type:id:cache"

# =========================== 过期时间 ===========================
CACHE_TTL_RAND_MIN = 5 * 60            # 随机偏移下限
CACHE_TTL_RAND_MAX = 10 * 60           # 随机偏移上限
# 店铺类型缓存过期时间：30 分钟+随机 5-10 分钟（解决缓存雪崩问题）
CACHE_SHOP_TYPE_TTL= 60*30 
# 店铺类型空值缓存过期时间：5分钟（解决缓存穿透问题）
CACHE_NULL_SHOP_TYPE_CACHE_TTL= 60*5
# 店铺缓存过期时间：30 分钟+随机 5-10 分钟（解决缓存雪崩问题）
CACHE_SHOP_TTL= 60*30 
# 店铺空值缓存过期时间：5分钟（解决缓存穿透问题）
CACHE_NULL_SHOP_CACHE_TTL= 60*5

def get_random_ttl():
    """获取随机过期时间"""
    return random.randint(CACHE_TTL_RAND_MIN,CACHE_TTL_RAND_MAX)

def calc_shop_ttl() -> int:
    """计算店铺正式缓存最终过期时间"""
    return CACHE_SHOP_TTL + get_random_ttl()

def calc_shop_type_ttl() -> int:
    """计算店铺类型缓存最终过期时间"""
    return CACHE_SHOP_TYPE_TTL + get_random_ttl()
