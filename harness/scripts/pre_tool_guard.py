#!/usr/bin/env python3
"""PreToolUse guard dual para Antigravity (T3 Code) y Claude Code.

Bloquea de forma determinista:
- Lectura de archivos de secretos (.env reales, claves SSH/AWS/gh, .pem/.key).
- Volcado de variables de entorno o secretos Bitwarden en stdout.
- Comandos destructivos (rm -rf /, git push --force a main/master).
- Atribución a IA (Co-Authored-By / Generated with) en commits o PRs.
- Ramas nuevas con clave tipo Jira (ABC-123) salvo ALLOW_JIRA_BRANCH=1.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

SAFE_ENV_SUFFIXES = (".example", ".sample", ".template", ".schema", ".dist")

SENSITIVE_PATH_PATTERNS = [
    re.compile(r"(^|/)\.env(\.[^/\s]+)?$", re.IGNORECASE),
    re.compile(r"(^|/)\.ssh/(id_|config|known_hosts)?", re.IGNORECASE),
    re.compile(r"(^|/)\.aws/(credentials|config)$", re.IGNORECASE),
    re.compile(r"(^|/)\.config/gh/hosts\.yml$", re.IGNORECASE),
    re.compile(r"(^|/)\.netrc$", re.IGNORECASE),
    re.compile(r"\.(pem|key|p12|pfx)$", re.IGNORECASE),
]

DESTRUCTIVE_CMD_PATTERNS = [
    (re.compile(r"\brm\s+-[^\n]*r[^\n]*f[^\n]*\s+(/|~|\$HOME)(\s|$)"), "comando destructivo rm -rf sobre / o HOME"),
    (re.compile(r"\bgit\s+push\b[^\n]*(--force|-f)\b[^\n]*\b(main|master)\b"), "git push --force sobre main/master"),
    (re.compile(r"\b(bw\s+get\s+(password|item|notes)|bws\s+secret\s+get)\b"), "volcado directo de secretos de Bitwarden al contexto del agente"),
    (re.compile(r"(^|[;&|]\s*)(printenv|env)\s*($|[;&|])"), "volcado completo de variables de entorno al contexto"),
]

SHELL_READ_ENV_RE = re.compile(
    r"\b(cat|head|tail|less|more|sed|awk|grep|rg|bat|nl|type|Get-Content)\b[^\n]*?(^|[\s'\"/])(\.env(?:\.[^\s'\";|&]+)?)",
    re.IGNORECASE,
)

AI_ATTRIBUTION_RE = re.compile(
    r"(co-authored-by:\s*(claude|anthropic|copilot|gemini|openai|cursor|antigravity)|generated with\s+(claude|anthropic|copilot|gemini|openai|cursor|antigravity))",
    re.IGNORECASE,
)

BRANCH_CREATE_RE = re.compile(
    r"\bgit\s+(?:checkout\s+-b|switch\s+-c|branch)\s+['\"]?([A-Za-z0-9._/-]+)['\"]?"
)
JIRA_KEY_RE = re.compile(r"(^|[-_/])[A-Z]{2,10}-\d+($|[-_/])")


def is_sensitive_path(raw_path: str) -> bool:
    p = raw_path.strip().strip("'\"")
    if not p:
        return False
    lower = p.lower()
    if any(lower.endswith(suf) for suf in SAFE_ENV_SUFFIXES):
        return False
    return any(pat.search(p) for pat in SENSITIVE_PATH_PATTERNS)


def check_command(cmd: str) -> str | None:
    for pat, label in DESTRUCTIVE_CMD_PATTERNS:
        if pat.search(cmd):
            return f"Bloqueado por pre_tool_guard: {label}."

    for match in SHELL_READ_ENV_RE.finditer(cmd):
        env_token = match.group(3)
        if not any(env_token.lower().endswith(suf) for suf in SAFE_ENV_SUFFIXES):
            return (
                f"Bloqueado por pre_tool_guard: lectura de {env_token} prohibida "
                "para evitar filtrar secretos al contexto del LLM."
            )

    if ("git commit" in cmd or "gh pr create" in cmd or "gh pr edit" in cmd) and AI_ATTRIBUTION_RE.search(cmd):
        return "Bloqueado por pre_tool_guard: eliminar atribución a IA (Co-Authored-By / Generated with)."

    if "ALLOW_JIRA_BRANCH=1" not in cmd:
        m = BRANCH_CREATE_RE.search(cmd)
        if m and JIRA_KEY_RE.search(m.group(1)):
            return (
                f"Bloqueado por pre_tool_guard: la rama '{m.group(1)}' incluye clave tipo Jira. "
                "Usar nombre descriptivo sin clave (o prefijar ALLOW_JIRA_BRANCH=1 si el usuario la pidió)."
            )

    return None


def detect_protocol(payload: dict) -> str:
    if "hookEventName" in payload or "toolCall" in payload:
        return "antigravity"
    return "claude"


def extract_tool_and_args(payload: dict, protocol: str) -> tuple[str, dict]:
    if protocol == "antigravity":
        tc = payload.get("toolCall") or {}
        return str(tc.get("name", "")), tc.get("args") or {}
    return str(payload.get("tool_name", "")), payload.get("tool_input") or {}


def emit_deny(protocol: str, reason: str) -> int:
    if protocol == "antigravity":
        print(json.dumps({"decision": "deny", "reason": reason}, ensure_ascii=False))
        return 0
    sys.stderr.write(reason + "\n")
    return 2


def emit_allow(protocol: str) -> int:
    if protocol == "antigravity":
        print(json.dumps({"decision": "allow"}))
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
    tool_name, args = extract_tool_and_args(payload, protocol)
    tool_lower = tool_name.lower()

    # 1. Comprobar lectura de archivos sensibles
    if tool_lower in {"read", "read_file", "view_file", "grep", "grep_search", "glob"}:
        for key in ("Path", "path", "file_path", "AbsolutePath", "SearchPath"):
            val = args.get(key)
            if isinstance(val, str) and is_sensitive_path(val):
                return emit_deny(
                    protocol,
                    f"Bloqueado por pre_tool_guard: acceso a archivo sensible ({Path(val).name}) "
                    "deshabilitado para no exponer secretos al contexto.",
                )

    # 2. Comprobar comandos de shell
    if tool_lower in {"bash", "run_command"}:
        cmd = args.get("CommandLine") or args.get("command") or ""
        if isinstance(cmd, str) and cmd.strip():
            reason = check_command(cmd)
            if reason:
                return emit_deny(protocol, reason)

    return emit_allow(protocol)


if __name__ == "__main__":
    sys.exit(main())
