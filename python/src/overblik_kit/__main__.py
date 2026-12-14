"""python -m overblik_kit schema   -> the contract as JSON Schema
python -m overblik_kit check URL   -> check that an app at URL keeps the contract"""

from __future__ import annotations

import json
import sys


def main(argv: list[str]) -> int:
    if argv[:1] == ["schema"]:
        from .contract import json_schema
        print(json.dumps(json_schema(), indent=2))
        return 0
    if argv[:1] == ["check"] and len(argv) >= 2:
        from .check import check_app
        token = argv[2] if len(argv) > 2 else None
        problems = check_app(argv[1], token)
        for p in problems:
            print(f"FAIL {p}")
        if not problems:
            print("OK: the app keeps contract v1")
        return 1 if problems else 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
