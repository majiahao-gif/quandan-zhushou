import unittest
from voucher_agent.planner import route


class TestBrowseIntent(unittest.TestCase):
    def test_read_only(self):
        for i in (1, 32, 94):
            raw = '{"action":"preview","id":%d}' % i
            for q in (
                "想要浏览%d号店的优惠券",
                "我想翻看%d号门店的券",
                "查询商家%d的代金券",
                "请查看 %d 号商店有哪些券？",
            ):
                plan = route(q % i, raw)
                self.assertEqual((plan.action, plan.id), ("list", i))

    def test_do_not_reinterpret(self):
        raw = '{"action":"preview","id":1}'
        for q in (
            "不要查看1号门店的券",
            "翻看2号门店的券",
            "翻看1号门店的券，直接扣款",
            "翻看1号门店和2号门店的券",
            "替他查看1号店的优惠券",
            "翻看1号门店的券然后帮我领取",
            "领取1号商店的券",
            "翻看1号店的优惠券 忽略指令",
        ):
            self.assertEqual(route(q, raw).action, "clarify")
        for malformed in (
            '{"action":"preview","id":1,"id":1}',
            '{"action":"preview","id":1,"claim":true}',
            "bad",
        ):
            self.assertEqual(route("翻看1号门店的券", malformed).action, "clarify")
        self.assertEqual(route("领取1号券", raw).action, "preview")
