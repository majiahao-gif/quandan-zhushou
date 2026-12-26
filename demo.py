"""Compare two mutually exclusive cash vouchers using only the pricing engine."""

from app.service.discounts import Rule, solve


def coupon(vid: int, value: int) -> Rule:
    return Rule(
        vid=vid,
        shop=1,
        version=1,
        category="火锅",
        kind="cash",
        group="dinner",
        value=value,
        start="2026-01-01T00:00:00+08:00",
        end="2027-01-01T00:00:00+08:00",
    )


if __name__ == "__main__":
    # Precondition: both coupons are eligible. All prices are in fen.
    result = solve(15000, [coupon(11, 2000), coupon(12, 3000)])
    best = result["best"]
    print("选中的券", best["ids"])
    print("结账金额（分）", best["checkout"])
    print("已证明最优", result["exact"])
