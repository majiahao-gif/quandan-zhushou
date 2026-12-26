"""Generate local demo configuration without replacing existing secrets."""

import base64
import secrets
from pathlib import Path

env = Path(__file__).with_name(".env")
keys = ["MYSQL_PASSWORD", "MYSQL_ROOT_PASSWORD", "VOUCHER_SECRET"]
try:
    with env.open("x", encoding="utf-8") as config:
        for key in keys:
            value = (
                base64.urlsafe_b64encode(secrets.token_bytes(32)).decode()
                if key == "FERNET_KEY"
                else secrets.token_hex(32)
            )
            print(f"{key}={value}", file=config)
except FileExistsError:
    print("Existing .env preserved.")
else:
    print("Created .env for local use. Keep it private.")
