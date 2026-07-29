"""ORM 模型包。

显式导入 ``mysql_model`` 子包以触发其中所有模型类的注册,
这样 SQLAlchemy ``Base.metadata`` 才会包含这些表。
"""

from app.models import mysql_model  # noqa: F401
