#!/usr/bin/env python3
"""Stop verification gate dual para Antigravity (T3 Code) y Claude Code.

Al intentar cerrar un turno, valida de forma determinista:
1. Que los archivos .md modificados en el repo pasen unslop (check_slop.py).
2. Si existe .agent-verify.json en la raíz del proyecto, ejecuta sus comandos
   de verificación (ej. build o smoke check) y devuelve el error al agente si fallan.

Incluye guardia contra bucles infinitos (continuationActive / stop_hook_active).
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

_REPO_SLOP = Path(__file__).resolve().parents[2] / "skills" / "unslop" / "scripts" / "check_slop.py"
_HOME_SLOP = Path.home() / ".agents" / "skills" / "unslop" / "scripts" / "check_slop.py"
SLOP_SCRIPT = _REPO_SLOP if _REPO_SLOP.is_file() else _HOME_SLOP


def detect_protocol(payload: dict) -> str:
    if "hookEventName" in payload or "terminationReason" in payload or "continuationActive" in payload:
        return "antigravity"
    return "claude"


def is_continuation(payload: dict, protocol: str) -> bool:
    if protocol == "antigravity":
        return bool(payload.get("continuationActive")) or payload.get("terminationReason") in {
            "USER_CANCELED",
            "ERROR",
            "MAX_INVOCATIONS",
            "MAX_FORCED_INVOCATIONS",
            "MAX_TOKEN_BUDGET_EXCEEDED",
        }
    return bool(payload.get("stop_hook_active"))


def changed_markdown_files(cwd: Path) -> list[Path]:
    try:
        proc = subprocess.run(
            ["git", "status", "--porcelain"],
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return []

    if proc.returncode != 0:
        return []

    files: list[Path] = []
    for line in proc.stdout.splitlines():
        if len(line) < 4:
            continue
        status = line[:2]
        if "D" in status:
            continue
        rel = line[3:].strip()
        if " -> " in rel:
            rel = rel.split(" -> ", 1)[1]
        p = cwd / rel
        if p.suffix.lower() == ".md" and p.is_file() and "node_modules" not in p.parts:
            files.append(p)
    return files


def run_slop_check(cwd: Path) -> list[str]:
    if not SLOP_SCRIPT.is_file():
        return []
    md_files = changed_markdown_files(cwd)
    if not md_files:
        return []
    try:
        proc = subprocess.run(
            [sys.executable, str(SLOP_SCRIPT), *[str(f) for f in md_files]],
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return []
    if proc.returncode != 0 and proc.stdout.strip():
        lines = proc.stdout.strip().splitlines()[:10]
        return ["Hallazgos de unslop en docs modificados:\n" + "\n".join(lines)]
    return []


def run_project_verify(cwd: Path) -> list[str]:
    cfg_path = cwd / ".agent-verify.json"
    if not cfg_path.is_file():
        return []
    try:
        cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return [f"Error en .agent-verify.json: {exc}"]

    commands = cfg.get("commands") or []
    timeout = int(cfg.get("timeout", 90))
    failures: list[str] = []

    for cmd in commands:
        if not isinstance(cmd, str) or not cmd.strip():
            continue
        try:
            proc = subprocess.run(
                cmd,
                shell=True,
                cwd=cwd,
                capture_output=True,
                text=True,
                timeout=timeout,
                check=False,
            )
        except subprocess.TimeoutExpired:
            failures.append(f"Timeout ({timeout}s) ejecutando `{cmd}`")
            break
        if proc.returncode != 0:
            combined = (proc.stderr or proc.stdout or "").strip().splitlines()
            tail = "\n".join(combined[-15:])
            failures.append(f"Falló `{cmd}` (exit {proc.returncode}):\n{tail}")
            break

    return failures


def emit_continue(protocol: str, reason: str) -> int:
    if protocol == "antigravity":
        print(json.dumps({"decision": "continue", "reason": reason}, ensure_ascii=False))
        return 0
    sys.stderr.write(reason + "\n")
    return 2


def emit_stop(protocol: str) -> int:
    if protocol == "antigravity":
        print(json.dumps({"decision": "stop"}))
    return 0


def main() -> int:
    raw = sys.stdin.read().strip()
    if not raw:
        return 0
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        return 0

    protocol = detect_protocol(payload)
    if is_continuation(payload, protocol):
        return emit_stop(protocol)

    cwd_str = payload.get("cwd") or ""
    cwd = Path(cwd_str) if cwd_str else Path.cwd()
    if not cwd.is_dir():
        return emit_stop(protocol)

    failures = run_slop_check(cwd) + run_project_verify(cwd)
    if failures:
        msg = "Verificación automática fallida antes de cerrar:\n\n" + "\n\n".join(failures)
        return emit_continue(protocol, msg)

    return emit_stop(protocol)


if __name__ == "__main__":
    sys.exit(main())
