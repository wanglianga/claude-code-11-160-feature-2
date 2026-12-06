"""本地多账号认证：PBKDF2 口令哈希 + 随机 token 存库（不依赖外部服务）。"""
from __future__ import annotations

import hashlib
import hmac
import secrets

PBKDF2_ROUNDS = 120_000


def hash_password(password: str, salt: str | None = None) -> tuple[str, str]:
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt.encode("utf-8"), PBKDF2_ROUNDS
    )
    return salt, digest.hex()


def verify_password(password: str, salt: str, expected_hash: str) -> bool:
    _, digest = hash_password(password, salt)
    return hmac.compare_digest(digest, expected_hash)


def new_token() -> str:
    return secrets.token_urlsafe(32)
