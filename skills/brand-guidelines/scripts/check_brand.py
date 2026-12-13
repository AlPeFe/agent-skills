#!/usr/bin/env python3
"""Valida que los colores hex usados en archivos UI pertenezcan a tokens.json."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

HEX_RE = re.compile(r"#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})\b")
URL_FRAGMENT_RE = re.compile(r"(?:https?://|href=|url\()[^\s\"')>]*")


def normalize_hex(value: str) -> str:
    h = value.upper()
    if len(h) == 4:
        return "#" + "".join(c * 2 for c in h[1:])
    return h


def collect_tokens(obj: object, out: set[str]) -> None:
    if isinstance(obj, dict):
        for v in obj.values():
            collect_tokens(v, out)
    elif isinstance(obj, list):
        for item in obj:
            collect_tokens(item, out)
    elif isinstance(obj, str) and HEX_RE.fullmatch(obj.strip()):
        out.add(normalize_hex(obj.strip()))


def check_file(path: Path, allowed: set[str]) -> list[str]:
    issues: list[str] = []
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError as exc:
        return [f"{path}: no se pudo leer ({exc})"]

    for idx, raw in enumerate(lines, start=1):
        cleaned = URL_FRAGMENT_RE.sub("", raw)
        for match in HEX_RE.finditer(cleaned):
            raw_hex = match.group(0)
            norm = normalize_hex(raw_hex)
            if norm not in allowed:
                issues.append(
                    f"{path}:{idx}: color {raw_hex} fuera de tokens.json (usar token o variable CSS)"
                )
    return issues


def main() -> int:
    parser = argparse.ArgumentParser(description="Detecta colores hex fuera de tokens.json.")
    parser.add_argument("--tokens", required=True, help="Ruta al archivo tokens.json")
    parser.add_argument("files", nargs="+", help="Archivos UI/CSS a validar")
    args = parser.parse_args()

    tokens_path = Path(args.tokens)
    try:
        data = json.loads(tokens_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"Error leyendo {tokens_path}: {exc}", file=sys.stderr)
        return 2

    allowed: set[str] = set()
    collect_tokens(data, allowed)
    if not allowed:
        print(f"No se encontraron colores hex en {tokens_path}", file=sys.stderr)
        return 2

    all_issues: list[str] = []
    for raw_file in args.files:
        p = Path(raw_file)
        if p.is_file():
            all_issues.extend(check_file(p, allowed))

    if all_issues:
        for issue in all_issues:
            print(issue)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
