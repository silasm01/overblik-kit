# overblik-kit

Shared parts for the apps in the Overblik ecosystem (Overblik, Mad, Helbred,
Kurv, Kvittering, CalManage). Each app keeps its own repo and runs on its own;
this kit is what must be the same in all of them.

| Package | Path | What it holds |
| --- | --- | --- |
| `overblik-kit` (Python) | `python/` | The app contract v1, the `/overblik/` router, scoped tokens, MCP tools, the module system, settings fields and the secret box |
| `@silasm01/overblik-ui` (Svelte 5) | `web/` (package.json at the root) | CalManage tokens with dark mode and app colours, icons, app logos, the home-page card and embed mode |

## The contract (v1)

An app offers these addresses. Overblik only uses them, so an app can change
everything else without breaking Overblik.

| Address | Method | Token scope | What it gives |
| --- | --- | --- | --- |
| `/overblik/manifest.json` | GET | none | Name, icon, colour, address and the parts the app provides |
| `/overblik/summary` | GET | `read` | Blocks for the app's card on the home page |
| `/overblik/tools` | GET | `read` | The app's MCP tools |
| `/overblik/tools/<name>` | POST | `read`, and `write` for tools that change data | Call one tool |
| `/overblik/hass` | GET | `hass` | Sensors and buttons for Home Assistant |
| `/overblik/hass/<key>` | POST | `hass` | Press one button |

Apps send notifications the other way: `POST <overblik>/api/notify` with a `Notification` and the notify token made in Overblik (`overblik_kit.Notifier` does it).

Card blocks: `headline`, `stat`, `progress`, `ring`, `rows` (max 3), `badge`, `link`.
`python -m overblik_kit schema` prints the whole contract as JSON Schema.

## Use it in an app (Python)

```python
from overblik_kit import FileStore, OverblikApp, ScopedTokens, ToolRegistry, build_router
from overblik_kit.contract import Headline, Progress

tokens = ScopedTokens(FileStore(data_dir / "overblik-tokens.json"))
tools = ToolRegistry()

@tools.tool("week_plan", "The meal plan for this week.")
def week_plan() -> dict: ...

ov = OverblikApp(id="mad", name="Mad", icon="pot", color="orange",
                 url="https://mad.silasm01.com", version=__version__,
                 summary=lambda: [Headline(text="Lasagne", sub="Aftensmad · lav i dag"),
                                  Progress(value=0.41, text="1 450 / 3 500 kcal")],
                 tools=tools)
app.include_router(build_router(ov, tokens))
```

Make the token for Overblik once (shown once, only a hash is stored):

```python
tokens.issue("overblik", ["read", "hass"])          # add "write" to allow tools that change data
```

## Use it in an app (Svelte)

```js
import '@silasm01/overblik-ui/fonts.css';
import '@silasm01/overblik-ui/tokens.css';
import { AppLogo, SummaryCard, applyEmbed } from '@silasm01/overblik-ui';

applyEmbed();   // in the root layout: html[data-embed] hides the app's own logo line
```

## Install

The repo is public, so no token is needed. Pin a commit or a tag:

```bash
pip install "overblik-kit @ git+https://github.com/silasm01/overblik-kit@<commit>#subdirectory=python"
npm install "github:silasm01/overblik-kit#<commit>"          # the UI package; import from "@silasm01/overblik-ui"
```

A Docker image needs `git` for these lines (`apt-get install git` or `apk add git`).

## Central

Every app has one link to Central: `CENTRAL_URL` and `CENTRAL_TOKEN` in its `.env`
(`overblik_kit.CentralLink.from_env()`). Central calls the app with that token, and the
app uses it to call Central:

```python
link = CentralLink.from_env()
tokens = ScopedTokens(store, central=link)            # the Central token has every scope
ov = OverblikApp(..., calls=["kvittering"], shares=["/overblik/tools/"])
kinds = link.get("kvittering", "/api/kinds")           # another app, through Central
link.notify(Notification(title="Lav mad"))             # Web Push, through Central
```

`calls` lists the apps this app calls; `shares` lists the API path prefixes other apps
may call. Central only lets a call through when the pair is allowed in its access table
and the path is shared. An API endpoint that other apps call must accept the Central
token too (`link.matches_header(request.headers.get("authorization"))`).

## Check an app (phase 1 test)

```bash
cd python && pip install -e ".[dev]" uvicorn
OVERBLIK_DEMO_DATA=/tmp/demo uvicorn demo_app:app --app-dir examples   # prints a token
python -m overblik_kit check http://127.0.0.1:8000 <token>             # "OK: the app keeps contract v1"
pytest
```

## Moved from CalManage

`fields.py` is copied as it is. `secretbox.py` and `modules.py` are made
general: no CalManage settings, and the module store is given by the app.
CalManage's `after_sync()` becomes a hook: `registry.emit("sync", ctx)`
calls `on_sync()` on every module that is on.
