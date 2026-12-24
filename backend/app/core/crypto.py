"""Keyed HMAC-SHA256 helpers so email/phone/OTP hashes resist dictionary guessing."""

from __future__ import annotations

import hashlib
import hmac
import os

from app.core.config import JWT_SECRET


def _get_hmac_key() -> bytes:
    raw = os.getenv("HMAC_SUBJECT_KEY") or str(JWT_SECRET)
    return raw.encode("utf-8")


def keyed_hash(value: str, purpose: str = "subject") -> str:
    """
    Compute a domain-separated HMAC-SHA256 hex digest for a subject identifier
    or OTP token so plain rainbow/dictionary attacks cannot reverse it.
    """
    normalized = f"{purpose}:{str(value).strip().lower()}".encode("utf-8")
    return hmac.new(_get_hmac_key(), normalized, hashlib.sha256).hexdigest()
