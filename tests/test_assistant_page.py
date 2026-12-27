"""Check the public page and its asset contract without a running database."""

import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from app import app
from app.core.auth_middleware import public_read


class AssistantPageTests(unittest.TestCase):
    def setUp(self):
        # No lifespan in this unit test. Startup would connect to MySQL and Redis.
        self.client = TestClient(app)
        self.addCleanup(self.client.close)

    def test_public_bundle(self):
        with patch.dict("os.environ", {"VOUCHER_LAB": "0"}):
            response = self.client.get("/assistant")
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("本机测试接收端", response.text)
        self.assertIn("/assistant/assets/app.css", response.text)
        self.assertIn("/assistant/assets/app.js", response.text)
        for name, mime in (
            ("app.css", "text/css"),
            ("app.js", "text/javascript"),
            ("ui.js", "text/javascript"),
        ):
            with self.subTest(name=name):
                url = f"/assistant/assets/{name}"
                self.assertTrue(public_read(url))
                asset = self.client.get(url)
                self.assertEqual(asset.status_code, 200)
                self.assertTrue(asset.headers["content-type"].startswith(mime))
                self.assertGreater(len(asset.content), 0)
                if name == "app.js":
                    self.assertIn("./ui.js", asset.text)

    def test_demo_hint_is_opt_in(self):
        with patch.dict("os.environ", {"VOUCHER_LAB": "1"}):
            page = self.client.get("/assistant")
        self.assertIn("本机测试接收端", page.text)

    def test_public_page_does_not_open_the_wallet(self):
        self.assertFalse(public_read("/claim/mine"))
        self.assertEqual(self.client.get("/claim/mine").status_code, 401)
