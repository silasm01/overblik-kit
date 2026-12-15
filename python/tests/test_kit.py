from __future__ import annotations

import importlib
import sys
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError

from overblik_kit import (CentralLink, MemoryModuleStore, Module, ModuleRegistry, OverblikApp,
                          SecretBox, SecretError, ToolRegistry, build_router, json_schema)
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
    link = CentralLink(url="http://central:3939", token="c" * 40)
    app = FastAPI()
    app.include_router(build_router(ov, link))
    return TestClient(app), link, pressed


H = {"Authorization": "Bearer " + "c" * 40}


def test_manifest_is_open_and_lists_parts():
    c, _, _ = _app()
    r = c.get("/overblik/manifest.json")
    assert r.status_code == 200
    assert set(r.json()["provides"]) == {"summary", "tools", "hass"}


def test_only_central_gets_in():
    c, link, _ = _app()
    assert c.get("/overblik/summary").status_code == 401
    assert c.get("/overblik/summary", headers={"Authorization": "Bearer nope"}).status_code == 401
    r = c.get("/overblik/summary", headers=H)
    assert r.status_code == 200 and r.json()["blocks"][0]["text"] == "Lasagne"
    link.token = ""                                   # not connected to Central
    assert c.get("/overblik/summary", headers=H).status_code == 503
    assert c.get("/overblik/manifest.json").status_code == 200


def test_tools_and_write_tools():
    c, _, _ = _app()
    assert c.post("/overblik/tools/ping", json={}, headers=H).json() == {"ok": True, "result": {"pong": True}, "error": None}
    # Central checks whether Claude may write before it calls; the app trusts Central
    assert c.post("/overblik/tools/wipe", json={}, headers=H).json()["result"] == {"wiped": True}
    assert c.post("/overblik/tools/nope", json={}, headers=H).status_code == 404


def test_hass_buttons():
    c, _, pressed = _app()
    ents = c.get("/overblik/hass", headers=H).json()["entities"]
    assert ents == [{"key": "sync_now", "name": "Sync now", "kind": "button", "state": None,
                     "unit": None, "icon": None, "attributes": {}}]
    assert c.post("/overblik/hass/sync_now", headers=H).json() == {"ok": True}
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

def test_demo_app_keeps_contract(monkeypatch):
    monkeypatch.setenv("CENTRAL_URL", "http://central:3939")
    monkeypatch.setenv("CENTRAL_TOKEN", "demo-token")
    sys.path.insert(0, str(Path(__file__).parents[1] / "examples"))
    sys.modules.pop("demo_app", None)
    demo = importlib.import_module("demo_app")
    with TestClient(demo.app, base_url="http://demo") as client:
        assert check_app("http://demo", "demo-token", client=client) == []
        # a broken summary is caught
        demo.ov.summary = lambda: [{"type": "ring", "done": 9, "total": 4}]
        with pytest.raises(Exception):
            client.get("/overblik/summary", headers={"Authorization": "Bearer demo-token"})


def test_notification_path_must_be_local():
    from overblik_kit.contract import Notification
    with pytest.raises(ValidationError):
        Notification(title="x", path="https://evil.example")


# ---------- Central ----------

def test_central_link_matches_and_notifies():
    import httpx
    from overblik_kit.contract import Notification
    link = CentralLink(url="http://central", token="c" * 40)
    assert link.matches_header("Bearer " + "c" * 40) and not link.matches_header("Bearer nope")
    seen = []

    def handler(req: httpx.Request) -> httpx.Response:
        seen.append((req.url.path, req.headers["authorization"]))
        return httpx.Response(202)

    assert link.notify(Notification(title="Lav mad", path="/plan"), client=httpx.Client(transport=httpx.MockTransport(handler)))
    assert seen == [("/api/notify", "Bearer " + "c" * 40)]
    assert CentralLink().notify(Notification(title="x")) is False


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
