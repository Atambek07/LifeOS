#!/usr/bin/env python3
"""Read and update the local `.env` file without disturbing comments or key order.

Usage: lifeos-env.py get KEY
       lifeos-env.py set KEY VALUE
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ENV_FILE = Path(__file__).resolve().parents[2] / ".env"


def key_pattern(key: str) -> re.Pattern[str]:
    return re.compile(rf"^(?P<prefix>\s*#?\s*){re.escape(key)}=")


def quote(value: str) -> str:
    if value and re.fullmatch(r"[A-Za-z0-9_./:@+-]*", value):
        return value
    return '"' + value.replace('"', '\\"') + '"'


def get(key: str) -> str:
    if not ENV_FILE.exists():
        return ""
    active = re.compile(rf"^\s*{re.escape(key)}=")
    for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
        if line.lstrip().startswith("#") or not active.match(line):
            continue
        value = line.split("=", 1)[1].strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        return value
    return ""


def set_value(key: str, value: str) -> None:
    line = f"{key}={quote(value)}"
    lines = ENV_FILE.read_text(encoding="utf-8").splitlines() if ENV_FILE.exists() else []
    pattern = key_pattern(key)
    for index, existing in enumerate(lines):
        if pattern.match(existing):
            lines[index] = line
            break
    else:
        lines.append(line)
    ENV_FILE.write_text("\n".join(lines).rstrip("\n") + "\n", encoding="utf-8")


def main() -> int:
    if len(sys.argv) < 3:
        print(__doc__, file=sys.stderr)
        return 2
    command, key = sys.argv[1], sys.argv[2]
    if command == "get":
        print(get(key))
        return 0
    if command == "set":
        set_value(key, " ".join(sys.argv[3:]))
        return 0
    print(f"unknown command: {command}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
