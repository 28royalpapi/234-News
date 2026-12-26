from __future__ import annotations

import os

from cryptography.fernet import Fernet, InvalidToken


def _fernet() -> Fernet:
    key = os.getenv("BROADCAST_SECRETS_KEY", "").strip()
    if not key:
        raise RuntimeError("BROADCAST_SECRETS_KEY is not configured; secret persistence is disabled")
    try:
        return Fernet(key.encode("ascii"))
    except (ValueError, UnicodeEncodeError) as exc:
        raise RuntimeError("BROADCAST_SECRETS_KEY must be a valid Fernet URL-safe 32-byte key") from exc


def encrypt_secret(value: str) -> str:
    if not value:
        raise ValueError("Cannot encrypt an empty broadcast secret")
    return _fernet().encrypt(value.encode("utf-8")).decode("ascii")


def decrypt_secret(value: str) -> str:
    try:
        return _fernet().decrypt(value.encode("ascii")).decode("utf-8")
    except (InvalidToken, UnicodeEncodeError, ValueError) as exc:
        raise RuntimeError("Stored broadcast secret could not be decrypted; check the configured encryption key") from exc


def secret_store_ready() -> bool:
    try:
        _fernet()
        return True
    except RuntimeError:
        return False
