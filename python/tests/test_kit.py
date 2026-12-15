from __future__ import annotations

import importlib
import sys
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError

from overblik_kit import (MemoryModuleStore, MemoryStore, Module, ModuleRegistry, OverblikApp,
                          ScopedTokens, SecretBox, SecretError, ToolRegistry, build_router, json_schema)
from overblik_kit.check import check_app
from overblik_kit.contract import Headline, Link, Manifest, Ring, Rows, Summary
from overblik_kit.fields import FieldSpec

# ---------- contract ----------

def test_manifest_rejects_bad_id_and_url():
    with pytest.raises(ValidationError):
        Manifest(id="Mad!", name="Mad", icon="pot", url="https://mad.example")
    with pytest.raises(ValidationError):
        Manifest(id="mad", name="Mad", icon="pot", url="mad.example")
    m = Manifest(id="mad", name="Mad", icon="pot", url="https://mad.example/")
    assert m.url == "https://mad.example" and m.overblik == 1


def test_blocks_limits():
    with pytest.raises(ValidationError):
        Ring(done=5, total=4)
    with pytest.raises(ValidationError):
        Rows(rows=[])
    with pytest.raises(ValidationError):
        Link(path="//evil.example")
    s = Summary.model_validate({"app": "mad", "blocks": [{"type": "headline", "text": "Lasagne"},
                                                          {"type": "stat", "value": "21"}]})
    assert [b.type for b in s.blocks] == ["headline", "stat"]


def test_unknown_fields_are_skipped():
    m = Manifest.model_validate({"id": "mad", "name": "Mad", "icon": "pot", "url": "https://x.example",
                                 "future_field": 1})
    assert not hasattr(m, "future_field")


def test_json_schema_has_all_models():
    defs = json_schema()["$defs"]
    assert {"Manifest", "Summary", "ToolList", "HassState"} <= set(defs)

# ---------- tokens ----------

def test_tokens_scopes_and_revoke():
    t = ScopedTokens(MemoryStore())
    tok = t.issue("overblik", ["read"])
    assert t.check(tok) == ("overblik", {"read"})
    assert t.check("nope") is None
    assert tok not in str(t.store.load())          # only the hash is stored
    t.set_scopes("overblik", ["read", "write"])
    assert t.check(tok)[1] == {"read", "write"}
    t.revoke("overblik")
    assert t.check(tok) is None
    with pytest.raises(ValueError):
        t.issue("x", ["admin"])

# ---------- router ----------

def _app():
    tools = ToolRegistry()

    @tools.tool("ping", "Answer pong.")
    def ping():
        return {"pong": True}

    @tools.tool("wipe", "Delete everything.", write=True)
    async def wipe():
        return {"wiped": True}

    pressed = []
    ov = OverblikApp(id="mad", name="Mad", icon="pot", color="orange", url="https://mad.example",
                     summary=lambda: [Headline(text="Lasagne")], tools=tools,
                     buttons={"sync_now": lambda: pressed.append(1)})
    tokens = ScopedTokens(MemoryStore())
    app = FastAPI()
    app.include_router(build_router(ov, tokens))
    return TestClient(app), tokens, pressed


def test_manifest_is_open_and_lists_parts():
    c, _, _ = _app()
    r = c.get("/overblik/manifest.json")
    assert r.status_code == 200
    assert set(r.json()["provides"]) == {"summary", "tools", "hass"}


def test_summary_needs_read_token():
    c, tokens, _ = _app()
    assert c.get("/overblik/summary").status_code == 401
    hass_only = tokens.issue("hass", ["hass"])
    assert c.get("/overblik/summary", headers={"Authorization": f"Bearer {hass_only}"}).status_code == 403
    tok = tokens.issue("overblik", ["read"])
    r = c.get("/overblik/summary", headers={"Authorization": f"Bearer {tok}"})
    assert r.status_code == 200 and r.json()["blocks"][0]["text"] == "Lasagne"


def test_write_tool_needs_write_scope():
    c, tokens, _ = _app()
    tok = tokens.issue("overblik", ["read"])
    h = {"Authorization": f"Bearer {tok}"}
    assert c.post("/overblik/tools/ping", json={}, headers=h).json() == {"ok": True, "result": {"pong": True}, "error": None}
    assert c.post("/overblik/tools/wipe", json={}, headers=h).status_code == 403
    tokens.set_scopes("overblik", ["read", "write"])
    assert c.post("/overblik/tools/wipe", json={}, headers=h).json()["result"] == {"wiped": True}
    assert c.post("/overblik/tools/nope", json={}, headers=h).status_code == 404


def test_hass_buttons():
    c, tokens, pressed = _app()
    tok = tokens.issue("hass", ["hass"])
    h = {"Authorization": f"Bearer {tok}"}
    ents = c.get("/overblik/hass", headers=h).json()["entities"]
    assert ents == [{"key": "sync_now", "name": "Sync now", "kind": "button", "state": None,
                     "unit": None, "icon": None, "attributes": {}}]
    assert c.post("/overblik/hass/sync_now", headers=h).json() == {"ok": True}
    assert pressed == [1]

# ---------- tools ----------

@pytest.mark.anyio
async def test_tool_bad_arguments():
    from pydantic import BaseModel

    class A(BaseModel):
        n: int

    tools = ToolRegistry()

    @tools.tool("double", "Double n.", args=A)
    def double(a: A):
        return a.n * 2

    assert (await tools.call("double", {"n": 2})).result == 4
    bad = await tools.call("double", {"n": "x"})
    assert not bad.ok and "bad arguments" in bad.error

# ---------- modules ----------

def test_modules_toggle_settings_and_hooks():
    reg = ModuleRegistry(MemoryModuleStore())
    seen = []

    @reg.register
    class Hours(Module):
        key = "hours"
        name = "Hours"
        fields = [FieldSpec("rate", "Rate", kind="number", default=150)]

        def on_sync(self, ctx, **kw):
            seen.append(kw)

    assert not reg.is_enabled("hours")
    reg.emit("sync", None, n=1)
    assert seen == []
    reg.save("hours", enabled=True, settings={"rate": "180"})
    assert reg.settings("hours") == {"rate": 180}
    reg.emit("sync", None, n=2)
    assert seen == [{"n": 2}]
    with pytest.raises(ValueError):
        reg.save("hours", settings={"rate": "abc"})
    with pytest.raises(ValueError):
        reg.register(Hours)

# ---------- secretbox ----------

def test_secretbox(tmp_path: Path):
    box = SecretBox(key_file=tmp_path / "secret.key")
    blob = box.seal({"token": "abc"})
    assert box.unseal(blob) == {"token": "abc"}
    assert oct((tmp_path / "secret.key").stat().st_mode)[-3:] == "600"
    other = SecretBox(secret_key="different")
    with pytest.raises(SecretError):
        other.unseal(blob)

# ---------- phase 1 test: the demo app keeps the contract ----------

def test_demo_app_keeps_contract(tmp_path, monkeypatch):
    monkeypatch.setenv("OVERBLIK_DEMO_DATA", str(tmp_path))
    monkeypatch.setenv("OVERBLIK_DEMO_PRINT_TOKEN", "0")
    sys.path.insert(0, str(Path(__file__).parents[1] / "examples"))
    demo = importlib.import_module("demo_app")
    tok = demo.tokens.issue("overblik", ["read", "hass"])
    with TestClient(demo.app, base_url="http://demo") as client:
        assert check_app("http://demo", tok, client=client) == []
        # a broken summary is caught
        demo.ov.summary = lambda: [{"type": "ring", "done": 9, "total": 4}]
        with pytest.raises(Exception):
            client.get("/overblik/summary", headers={"Authorization": f"Bearer {tok}"})


# ---------- notifications ----------

def test_notifier_sends_and_never_raises():
    import httpx
    from overblik_kit import Notifier
    from overblik_kit.contract import Notification
    seen = []

    def handler(req: httpx.Request) -> httpx.Response:
        seen.append((req.url.path, req.headers["authorization"], req.read()))
        return httpx.Response(202 if "good" in req.headers["authorization"] else 401)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    n = Notification(title="Lav overnight oats", path="/plan")
    assert Notifier("https://ov.example/", "good-token", client).send(n) is True
    assert seen[0][0] == "/api/notify" and seen[0][1] == "Bearer good-token"
    assert Notifier("https://ov.example", "bad", client).send(n) is False
    assert Notifier(None, None).send(n) is False
    with pytest.raises(ValidationError):
        Notification(title="x", path="https://evil.example")


# ---------- Central ----------

def test_central_token_has_every_scope():
    from overblik_kit import CentralLink, MemoryStore, ScopedTokens
    link = CentralLink(url="http://central", token="c" * 40)
    t = ScopedTokens(MemoryStore(), central=link)
    assert t.check("c" * 40) == ("central", {"read", "write", "hass"})
    assert t.check("x" * 40) is None
    assert ScopedTokens(MemoryStore()).check("c" * 40) is None
    assert link.matches_header("Bearer " + "c" * 40) and not link.matches_header("Bearer nope")


def test_central_link_calls_through_central():
    import httpx
    from overblik_kit import CentralError, CentralLink
    seen = {}

    def handler(req: httpx.Request) -> httpx.Response:
        seen["url"], seen["auth"] = str(req.url), req.headers["authorization"]
        if req.url.path.endswith("/nope"):
            return httpx.Response(403, json={"detail": "mad må ikke kalde kvittering"})
        return httpx.Response(200, json={"ok": True})

    link = CentralLink(url="http://central:3939", token="t" * 40)
    assert link.get("kvittering", "/api/kinds", transport=httpx.MockTransport(handler)) == {"ok": True}
    assert seen == {"url": "http://central:3939/call/kvittering/api/kinds", "auth": "Bearer " + "t" * 40}
    with pytest.raises(CentralError) as e:
        link.get("kvittering", "/nope", transport=httpx.MockTransport(handler))
    assert e.value.status == 403 and "må ikke" in e.value.detail
    assert not CentralLink().enabled


def test_manifest_calls_and_shares():
    from overblik_kit.contract import Manifest
    m = Manifest(id="mad", name="Mad", icon="pot", url="https://mad.x", calls=["kvittering"], shares=["/overblik/tools/"])
    assert m.calls == ["kvittering"]
    with pytest.raises(Exception):
        Manifest(id="mad", name="Mad", icon="pot", url="https://mad.x", shares=["api"])
