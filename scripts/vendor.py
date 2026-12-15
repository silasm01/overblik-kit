#!/usr/bin/env python3
"""Copy the server part of overblik-kit into an app that cannot install it from the private repo
(for example an app whose GitHub Actions build has no token for it).

    python scripts/vendor.py ../kvittering/src/kvittering/overblik_kit

Copies the contract, the router, the tools, the tokens and the notifier (no CLI, no modules,
no SecretBox). Run it again to update; do not change the copy by hand.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

KIT = Path(__file__).resolve().parent.parent / "python" / "src" / "overblik_kit"
FILES = ["contract.py", "router.py", "tools.py", "tokens.py", "notify.py"]


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    target = Path(sys.argv[1])
    target.mkdir(parents=True, exist_ok=True)
    commit = subprocess.run(["git", "-C", str(KIT), "rev-parse", "--short", "HEAD"], capture_output=True,
                            text=True).stdout.strip() or "unknown"
    version = next(line.split('"')[1] for line in (KIT / "__init__.py").read_text().splitlines()
                   if line.startswith("__version__"))
    for name in FILES:
        shutil.copyfile(KIT / name, target / name)
    (target / "__init__.py").write_text(f'''"""overblik-kit {version} (commit {commit}), copied by overblik-kit/scripts/vendor.py.

Do not change these files here: change overblik-kit and copy again.
"""

from .contract import CONTRACT_VERSION, json_schema
from .notify import Notifier
from .router import OverblikApp, build_router
from .tokens import MemoryStore, ScopedTokens
from .tools import ToolError, ToolRegistry

__version__ = "{version}"
__all__ = ["CONTRACT_VERSION", "MemoryStore", "Notifier", "OverblikApp", "ScopedTokens", "ToolError",
           "ToolRegistry", "build_router", "json_schema"]
''')
    print(f"overblik-kit {version} ({commit}) -> {target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
