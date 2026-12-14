"""A small app that keeps the contract: the phase 1 test app.

    pip install -e "python[dev]" uvicorn
    OVERBLIK_DEMO_DATA=/tmp/demo uvicorn demo_app:app --app-dir python/examples
    python -m overblik_kit check http://127.0.0.1:8000 <token printed at start>
"""

from __future__ import annotations

import os
from pathlib import Path

from fastapi import FastAPI
from pydantic import BaseModel, Field

from overblik_kit import FileStore, OverblikApp, ScopedTokens, ToolError, ToolRegistry, build_router
from overblik_kit.contract import Badge, Headline, HassEntity, Link, Progress, Ring, Rows, Row

data_dir = Path(os.environ.get("OVERBLIK_DEMO_DATA", "./demo-data"))
tokens = ScopedTokens(FileStore(data_dir / "overblik-tokens.json"))

state = {"done": 4, "total": 9, "weight": [74.0]}
tools = ToolRegistry()


class WeightArgs(BaseModel):
    kg: float = Field(gt=30, lt=200, description="Weight in kg")


@tools.tool("checklist", "Today's checklist: how many items are done.")
def checklist() -> dict:
    return {"done": state["done"], "total": state["total"]}


@tools.tool("log_weight", "Log today's weight in kg.", args=WeightArgs, write=True)
def log_weight(args: WeightArgs) -> dict:
    if args.kg == state["weight"][-1]:
        raise ToolError("same weight as last time; nothing logged")
    state["weight"].append(args.kg)
    return {"logged": args.kg}


def summary():
    return [
        Headline(text="Næste: shake kl. 15", sub="Træningsdag"),
        Ring(done=state["done"], total=state["total"]),
        Progress(value=state["done"] / state["total"], text=f"{state['done']} af {state['total']} klaret"),
        Rows(rows=[Row(time="15:00", text="Shake"), Row(time="16:00", text="Træning")]),
        Badge(text="Demo", tone="neutral"),
        Link(path="/i-dag"),
    ]


def hass():
    return [HassEntity(key="checklist", name="Tjekliste", state=round(100 * state["done"] / state["total"]),
                       unit="%", icon="mdi:check-circle-outline"),
            HassEntity(key="weight", name="Vægt", state=state["weight"][-1], unit="kg")]


def reset() -> None:
    state["done"] = 0


ov = OverblikApp(id="demo", name="Demo", icon="heart", color="green", url="http://127.0.0.1:8000",
                 version="0.1.0", summary=summary, tools=tools, hass=hass, buttons={"reset_checklist": reset})

app = FastAPI(title="Overblik demo")
app.include_router(build_router(ov, tokens))

if os.environ.get("OVERBLIK_DEMO_PRINT_TOKEN", "1") == "1" and not tokens.store.load():
    print("read+hass token for Overblik:", tokens.issue("overblik", ["read", "hass"]))
