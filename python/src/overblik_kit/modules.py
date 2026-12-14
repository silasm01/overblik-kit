"""Modules: optional features that you turn on or off (Settings -> Modules).

From CalManage, made general. A module that is off has no menu item, its API
answers 404, its jobs do nothing and its hooks are not called.

    registry = ModuleRegistry(store=MyStore())

    @registry.register
    class Hours(Module):
        key = "hours"
        name = "Work hours"
        fields = [FieldSpec("rate", "Hourly rate", kind="number")]

        def router(self, ctx): ...            # endpoints under /api/m/hours/...
        def jobs(self, ctx): ...              # background jobs
        def on_sync(self, ctx, **kw): ...     # a hook: registry.emit("sync", ctx, ...)

The app decides where module state lives by giving a ModuleStore (a
database table in CalManage). Hooks replace CalManage's after_sync(): each
app names its own hooks and calls registry.emit(name, ...).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Callable, Protocol

from fastapi import Depends, HTTPException

from .fields import FieldSpec, OptionError, clean

if TYPE_CHECKING:
    from fastapi import APIRouter

log = logging.getLogger(__name__)


@dataclass
class Job:
    id: str
    func: Callable[[], Any]
    trigger: str = "interval"                  # APScheduler trigger
    args: dict = field(default_factory=dict)   # for example {"minutes": 10} or {"hour": 3}


class Module:
    key: str = ""
    name: str = ""
    description: str = ""
    nav: list[dict] = []
    fields: list[FieldSpec] = []
    default_enabled: bool = False
    trial: bool = False                        # shown as "trial" in the app

    def router(self, ctx: Any) -> "APIRouter | None":
        return None

    def jobs(self, ctx: Any) -> list[Job]:
        return []

    def problems(self, ctx: Any, now: Any) -> list:
        return []


class ModuleStore(Protocol):
    def get(self, key: str) -> tuple[bool, dict] | None: ...
    def put(self, key: str, enabled: bool, settings: dict) -> None: ...


@dataclass
class MemoryModuleStore:
    rows: dict[str, tuple[bool, dict]] = field(default_factory=dict)

    def get(self, key: str) -> tuple[bool, dict] | None:
        return self.rows.get(key)

    def put(self, key: str, enabled: bool, settings: dict) -> None:
        self.rows[key] = (enabled, dict(settings))


class ModuleRegistry:
    def __init__(self, store: ModuleStore):
        self.store = store
        self._modules: dict[str, Module] = {}

    def register(self, cls: type[Module]) -> type[Module]:
        if not cls.key:
            raise ValueError(f"{cls.__name__} has no key")
        if cls.key in self._modules:
            raise ValueError(f"module {cls.key!r} is already registered")
        self._modules[cls.key] = cls()
        return cls

    def all(self) -> list[Module]:
        return list(self._modules.values())

    def get(self, key: str) -> Module:
        try:
            return self._modules[key]
        except KeyError:
            raise KeyError(f"unknown module {key!r}") from None

    def is_enabled(self, key: str) -> bool:
        row = self.store.get(key)
        if row is None:
            mod = self._modules.get(key)
            return bool(mod and mod.default_enabled)
        return row[0]

    def settings(self, key: str) -> dict:
        mod = self._modules.get(key)
        defaults = {f.name: f.default for f in (mod.fields if mod else []) if f.default is not None}
        row = self.store.get(key)
        return {**defaults, **(row[1] if row else {})}

    def save(self, key: str, *, enabled: bool | None = None, settings: dict | None = None,
             raw: bool = False) -> None:
        """Turn a module on/off and store its settings. raw=True stores settings as given."""
        mod = self.get(key)
        row = self.store.get(key)
        cur_enabled, cur_settings = row if row else (mod.default_enabled, {})
        if enabled is None:
            enabled = cur_enabled
        if settings is not None:
            if not raw:
                try:
                    cleaned = clean(mod.fields, settings)
                except OptionError as exc:
                    raise ValueError(str(exc)) from None
                settings = {**cur_settings, **cleaned}   # keep what the module stores itself
        else:
            settings = cur_settings
        self.store.put(key, enabled, settings)

    def describe(self, key: str) -> dict:
        m = self.get(key)
        return {"key": m.key, "name": m.name, "description": m.description,
                "enabled": self.is_enabled(m.key), "nav": m.nav, "trial": m.trial,
                "fields": [f.describe() for f in m.fields], "settings": self.settings(m.key)}

    def required(self, key: str):
        """A FastAPI dependency: 404 while the module is off."""
        def dep() -> None:
            if not self.is_enabled(key):
                raise HTTPException(status_code=404, detail=f"module {key} is off")
        return Depends(dep)

    def emit(self, hook: str, ctx: Any, **kwargs: Any) -> None:
        """Call on_<hook>(ctx, **kwargs) on every module that is on. One failing module never stops the others."""
        for mod in self.all():
            fn = getattr(mod, f"on_{hook}", None)
            if fn is None or not self.is_enabled(mod.key):
                continue
            try:
                fn(ctx, **kwargs)
            except Exception:  # noqa: BLE001
                log.exception("module %s: on_%s failed", mod.key, hook)
