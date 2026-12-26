# 初始化数据库模型
from .user import User, UserModel
from .shop import Shop, ShopModel, ShopUpdateReq
from .shop_type import ShopType, ShopTypeModel
from .blog import Blog, BlogModel
from .voucher import Voucher, VoucherModel
from .table_base import TableBase, TableModel
from .social import Follow, BlogLike
from .flash import Sale, FlashOrder
