"""The app's one link to Central: its address and its one token.

Central calls the app's /overblik/ addresses and its shared API paths with this token, and the
app uses the same token to call Central: to send a notification or to call another app.

    link = CentralLink.from_env()            # CENTRAL_URL and CENTRAL_TOKEN
    app.include_router(build_router(ov, link))
    kinds = link.get("kvittering", "/api/kinds")          # through Central, if Central allows it
    with link.client("kvittering") as c:                   # an httpx.Client with base_url = the other app
        c.post("/api/kurv/match", json={...})

Without CENTRAL_URL and CENTRAL_TOKEN the link is off: the app works on its own, without
the parts that need other apps.
"""

from __future__ import annotations

import hmac
import os
from dataclasses import dataclass
from typing import Any

import httpx

from .contract import Notification


class CentralError(RuntimeError):
    def __init__(self, status: int, detail: str):
        super().__init__(detail)
        self.status = status
        self.detail = detail


@dataclass
class CentralLink:
    url: str = ""
    token: str = ""
    timeout: float = 20

    @classmethod
    def from_env(cls, prefix: str = "CENTRAL") -> "CentralLink":
        return cls(url=os.environ.get(f"{prefix}_URL", "").strip().rstrip("/"),
                   token=os.environ.get(f"{prefix}_TOKEN", "").strip())

    @property
    def enabled(self) -> bool:
        return bool(self.url and self.token)

    def matches(self, token: str | None) -> bool:
        """True if token is the Central token (compared in constant time)."""
        return bool(self.token and token) and hmac.compare_digest(self.token.encode(), token.encode())

    def matches_header(self, authorization: str | None) -> bool:
        a = authorization or ""
        return a.lower().startswith("bearer ") and self.matches(a[7:].strip())

    # ---------- calls to Central ----------

    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.token}"}

    def base_for(self, app: str) -> str:
        """The address of another app, through Central."""
        return f"{self.url}/call/{app}"

    def client(self, app: str, transport: httpx.BaseTransport | None = None, **kw: Any) -> httpx.Client:
        if not self.enabled:
            raise CentralError(0, "Central er ikke sat op (CENTRAL_URL og CENTRAL_TOKEN)")
        return httpx.Client(base_url=self.base_for(app), headers=self._headers(), transport=transport,
                            timeout=kw.pop("timeout", self.timeout), **kw)

    def async_client(self, app: str, transport: httpx.AsyncBaseTransport | None = None, **kw: Any) -> httpx.AsyncClient:
        if not self.enabled:
            raise CentralError(0, "Central er ikke sat op (CENTRAL_URL og CENTRAL_TOKEN)")
        return httpx.AsyncClient(base_url=self.base_for(app), headers=self._headers(), transport=transport,
                                 timeout=kw.pop("timeout", self.timeout), **kw)

    def request(self, app: str, method: str, path: str, transport: httpx.BaseTransport | None = None,
                **kw: Any) -> Any:
        """Call another app through Central and return its JSON. Raises CentralError."""
        try:
            with self.client(app, transport=transport) as c:
                r = c.request(method, path, **kw)
        except httpx.HTTPError as exc:
            raise CentralError(0, f"kan ikke nå Central: {exc.__class__.__name__}") from None
        if r.status_code >= 300:
            try:
                detail = str(r.json().get("detail", ""))
            except ValueError:
                detail = r.text[:200]
            raise CentralError(r.status_code, detail or f"HTTP {r.status_code}")
        return r.json() if r.content else None

    def get(self, app: str, path: str, **kw: Any) -> Any:
        return self.request(app, "GET", path, **kw)

    def post(self, app: str, path: str, json: Any = None, **kw: Any) -> Any:
        return self.request(app, "POST", path, json=json, **kw)

    def notify(self, n: Notification, client: httpx.Client | None = None) -> bool:
        """Send a notification through Central. Never raises: a lost notification must not stop the app."""
        if not self.enabled:
            return False
        own = client is None
        c = client or httpx.Client(timeout=5)
        try:
            r = c.post(f"{self.url}/api/notify", json=n.model_dump(mode="json"), headers=self._headers())
            return r.status_code < 300
        except httpx.HTTPError:
            return False
        finally:
            if own:
                c.close()
