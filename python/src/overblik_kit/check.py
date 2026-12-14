"""Check that an app keeps the contract: the phase 1 test.

    python -m overblik_kit check https://mad.silasm01.com <read-token>

It reads the manifest and every part the manifest says the app provides,
and checks each answer against the contract models.
"""

from __future__ import annotations

from typing import Any

import httpx
from pydantic import ValidationError

from .contract import HassState, Manifest, Summary, ToolList


def _validate(model, data: Any, what: str, problems: list[str]):
    try:
        return model.model_validate(data)
    except ValidationError as exc:
        problems.append(f"{what}: {exc.errors(include_url=False)}")
        return None


def check_app(base_url: str, token: str | None = None, client: Any = None,
              hass_token: str | None = None) -> list[str]:
    """A list of problems; empty means the app keeps contract v1."""
    problems: list[str] = []
    own = client is None
    client = client or httpx.Client(timeout=5)
    base = base_url.rstrip("/")

    def get(path: str, tok: str | None):
        headers = {"Authorization": f"Bearer {tok}"} if tok else {}
        return client.get(f"{base}{path}", headers=headers)

    try:
        res = get("/overblik/manifest.json", None)
        if res.status_code != 200:
            return [f"manifest: HTTP {res.status_code}"]
        m = _validate(Manifest, res.json(), "manifest", problems)
        if m is None:
            return problems
        if m.overblik != 1:
            problems.append(f"manifest: contract version {m.overblik}, this checker knows 1")
        checks = {"summary": ("/overblik/summary", Summary, token),
                  "tools": ("/overblik/tools", ToolList, token),
                  "hass": ("/overblik/hass", HassState, hass_token or token)}
        for part in m.provides:
            if part not in checks:
                continue
            path, model, tok = checks[part]
            if not tok:
                problems.append(f"{part}: no token given, cannot check")
                continue
            r = get(path, tok)
            if r.status_code != 200:
                problems.append(f"{part}: HTTP {r.status_code}")
                continue
            got = _validate(model, r.json(), part, problems)
            if got is not None and getattr(got, "app", m.id) != m.id:
                problems.append(f"{part}: app is {got.app!r}, manifest says {m.id!r}")
            if part in checks and get(path, None).status_code != 401:
                problems.append(f"{part}: answers without a token")
    finally:
        if own:
            client.close()
    return problems
