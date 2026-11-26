"""Process-local bootstrap/session and signed query-bound cursors."""

import base64
import hmac
import json
import secrets
import time
from threading import Lock
from typing import Any
from liqva.storage import StorageError, canonical


class Security:
    def __init__(self, token: str | None = None) -> None:
        self.startup_token = token or secrets.token_urlsafe(32)
        self.expires = time.monotonic() + 300
        self.sessions: dict[str, tuple[str, float]] = {}
        self.key = secrets.token_bytes(32)
        self.gate = Lock()

    def bootstrap(self, token: str) -> str:
        with self.gate:
            return self._bootstrap(token)

    def _bootstrap(self, token: str) -> str:
        if (
            not self.startup_token
            or time.monotonic() >= self.expires
            or not hmac.compare_digest(token.encode(), self.startup_token.encode())
        ):
            raise StorageError("session_required")
        self.startup_token = ""
        session = secrets.token_urlsafe(32)
        self.sessions[session] = secrets.token_urlsafe(32), time.monotonic() + 43200
        return session

    def csrf(self, session: str | None) -> str:
        with self.gate:
            return self._csrf(session)

    def _csrf(self, session: str | None) -> str:
        if (
            session is None
            or session not in self.sessions
            or self.sessions[session][1] <= time.monotonic()
        ):
            raise StorageError("session_required")
        return self.sessions[session][0]

    def logout(self, session: str | None) -> None:
        with self.gate:
            if session is not None:
                self.sessions.pop(session, None)

    def encode(self, value: object) -> str:
        body = canonical(value).encode()
        return (
            base64.urlsafe_b64encode(body + hmac.digest(self.key, body, "sha256"))
            .decode()
            .rstrip("=")
        )

    def decode(self, cursor: str) -> dict[str, Any]:
        try:
            if len(cursor) > 4096:
                raise ValueError()
            raw = base64.b64decode(cursor + "=" * (-len(cursor) % 4), altchars=b"-_", validate=True)
            body, signature = raw[:-32], raw[-32:]
            if not hmac.compare_digest(signature, hmac.digest(self.key, body, "sha256")):
                raise ValueError()
            result = json.loads(body)
            if not isinstance(result, dict):
                raise ValueError()
            return result
        except (ValueError, TypeError):
            raise StorageError("invalid_cursor") from None
