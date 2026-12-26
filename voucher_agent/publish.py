"""Publish an existing, active, free tb_voucher once. Run as a local operator."""

import argparse
import asyncio
from sqlalchemy import text
from app.db import create_tables, engine


async def publish(vid, stock, hours):
    if min(vid, stock, hours) < 1 or stock > 1000000 or hours > 8760:
        raise ValueError("invalid voucher id, stock or duration")
    try:
        await create_tables()
        async with engine.begin() as db:
            row = await db.execute(
                text(
                    """
                INSERT INTO tb_claim_campaign(voucher_id,stock,starts_at,ends_at)
                SELECT id,:stock,UTC_TIMESTAMP(),TIMESTAMPADD(HOUR,:hours,UTC_TIMESTAMP())
                  FROM tb_voucher
                 WHERE id=:vid AND shop_id IS NOT NULL AND type=1 AND status=1
                   AND is_deleted=0 AND pay_value=0
            """
                ),
                dict(vid=vid, stock=stock, hours=hours),
            )
            if row.rowcount != 1:
                raise ValueError("未找到符合条件的免费活动券")
        print("已发布", vid, "库存", stock, "有效小时数", hours)
    finally:
        await engine.dispose()


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ["vid", "stock", "hours"]:
        cli.add_argument(name, type=int)
    asyncio.run(publish(**vars(cli.parse_args())))
