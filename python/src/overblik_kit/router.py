"""The /overblik/ addresses, ready to mount in a FastAPI app.

    from overblik_kit import CentralLink, OverblikApp, build_router
    from overblik_kit.contract import Headline, Progress

    link = CentralLink.from_env()          # CENTRAL_URL and CENTRAL_TOKEN
    ov = OverblikApp(
        id="mad", name="Mad", icon="pot", color="orange",
        url="https://mad.silasm01.com", version=__version__,
        summary=lambda: [Headline(text="Lasagne", sub="Aftensmad · lav i dag"),
                         Progress(value=0.41, text="1 450 / 3 500 kcal")],
        tools=tools,
    )
    app.include_router(build_router(ov, link))

Only Central calls these addresses, with the app's Central token. Central decides what
Claude and Home Assistant may do, so the token can do everything here. Without Central
the app works on its own, and these addresses answer 503 (the manifest stays open).
"""

from __future__ import annotations

import inspect
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable, Sequence, Union

from fastapi import APIRouter, Depends, HTTPException, Request

from .contract import (AppColor, Block, HassEntity, HassState, Manifest, Summary,
                       ToolCall, ToolList, ToolResult)
from .central import CentralLink
from .tools import ToolRegistry

Maybe = Union[Any, Awaitable[Any]]


async def _value(fn: Callable[[], Maybe]) -> Any:
    out = fn()
    return await out if inspect.isawaitable(out) else out


@dataclass
class OverblikApp:
    id: str
    name: str
    icon: str
    url: str
    color: AppColor = "gray"
    version: str = "0.0.0"
    embed: bool = True
    summary: Callable[[], Maybe] | None = None                 # -> list of blocks
    tools: ToolRegistry | None = None
    hass: Callable[[], Maybe] | None = None                    # -> list of HassEntity
    buttons: dict[str, Callable[[], Maybe]] = field(default_factory=dict)
    push: bool = False
    calls: list[str] = field(default_factory=list)      # apps this app calls through Central
    shares: list[str] = field(default_factory=list)     # API path prefixes other apps may call through Central

    def manifest(self) -> Manifest:
        provides = []
        if self.summary:
            provides.append("summary")
        if self.tools and len(self.tools):
            provides.append("tools")
        if self.hass or self.buttons:
            provides.append("hass")
        if self.push:
            provides.append("push")
        return Manifest(id=self.id, name=self.name, version=self.version, icon=self.icon,
                        color=self.color, url=self.url, embed=self.embed, provides=provides,
                        calls=list(self.calls), shares=list(self.shares))


def build_router(ov: OverblikApp, link: CentralLink, prefix: str = "/overblik") -> APIRouter:
    ov.manifest()   # fail at start-up, not on the first request, if the app info is wrong
    r = APIRouter(prefix=prefix, tags=["overblik"])

    def central_only(request: Request) -> None:
        if not link.enabled:
            raise HTTPException(status_code=503, detail="not connected to Central (CENTRAL_URL and CENTRAL_TOKEN)")
        if not link.matches_header(request.headers.get("authorization")):
            raise HTTPException(status_code=401, detail="unknown token", headers={"WWW-Authenticate": "Bearer"})

    guard = [Depends(central_only)]

    @r.get("/manifest.json", response_model=Manifest)
    def manifest() -> Manifest:
        return ov.manifest()

    if ov.summary:
        @r.get("/summary", response_model=Summary, dependencies=guard)
        async def summary() -> Summary:
            blocks: Sequence[Block] = await _value(ov.summary)
            return Summary(app=ov.id, blocks=list(blocks))

    if ov.tools is not None:
        @r.get("/tools", response_model=ToolList, dependencies=guard)
        def tool_list() -> ToolList:
            return ToolList(app=ov.id, tools=ov.tools.specs())

        @r.post("/tools/{name}", response_model=ToolResult, dependencies=guard)
        async def tool_call(name: str, body: ToolCall) -> ToolResult:
            if ov.tools.get(name) is None:
                raise HTTPException(status_code=404, detail=f"unknown tool {name!r}")
            return await ov.tools.call(name, body.arguments)

    if ov.hass or ov.buttons:
        @r.get("/hass", response_model=HassState, dependencies=guard)
        async def hass() -> HassState:
            ents: list[HassEntity] = list(await _value(ov.hass)) if ov.hass else []
            ents += [HassEntity(key=k, name=k.replace("_", " ").capitalize(), kind="button")
                     for k in ov.buttons if not any(e.key == k for e in ents)]
            return HassState(app=ov.id, entities=ents)

        @r.post("/hass/{key}", dependencies=guard)
        async def press(key: str) -> dict:
            fn = ov.buttons.get(key)
            if fn is None:
                raise HTTPException(status_code=404, detail=f"unknown button {key!r}")
            await _value(fn)
            return {"ok": True}

    return r
