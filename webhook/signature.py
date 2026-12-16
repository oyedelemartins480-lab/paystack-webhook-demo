"""Is this really from Paystack?

Paystack has two schemes, and integrations may see both headers for a while:

  Paystack-Signature     t=1760270400,v1=whk_3f9a:9d1b…     current
                         HMAC-SHA512 of "<t>.<raw body>", keyed with the webhook
                         signing secret (whsec_…). The time stops old requests
                         being replayed.
  X-Paystack-Signature   9d1b…                              deprecated
                         HMAC-SHA512 of the raw body, keyed with the API secret key.
"""
from __future__ import annotations

import hashlib
import hmac
import time

TOLERANCE = 300  # seconds, in either direction


def _hmac(key: str, message: bytes) -> str:
    return hmac.new(key.encode(), message, hashlib.sha512).hexdigest()


def _same(a: str, b: str) -> bool:
    # Takes the same time wherever the first difference is, so an attacker can't
    # work a signature out letter by letter from response times.
    return hmac.compare_digest(a.encode(), b.encode())


def sign(body: bytes, secret: str, timestamp: int, key_id: str = "whk_demo") -> str:
    return f"t={timestamp},v1={key_id}:{_hmac(secret, f'{timestamp}.'.encode() + body)}"


def sign_legacy(body: bytes, secret_key: str) -> str:
    return _hmac(secret_key, body)


def is_genuine(body: bytes, header: str | None, secret: str, now: float | None = None) -> bool:
    """Check a Paystack-Signature header."""
    times, signatures = [], []
    for part in (header or "").split(","):
        name, _, value = part.strip().partition("=")
        if name == "t":
            times.append(value)
        elif name == "v1":  # there are two of these while a secret is being changed
            signatures.append(value.partition(":")[2])
    if len(times) != 1 or not (times[0].isascii() and times[0].isdigit()) or len(times[0]) > 12:
        return False
    if abs((time.time() if now is None else now) - int(times[0])) > TOLERANCE:
        return False
    expected = _hmac(secret, f"{times[0]}.".encode() + body)
    return any([_same(expected, s) for s in signatures])


def is_genuine_legacy(body: bytes, header: str | None, secret_key: str) -> bool:
    """Check an X-Paystack-Signature header."""
    return _same(_hmac(secret_key, body), header or "")
