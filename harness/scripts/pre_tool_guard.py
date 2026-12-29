#!/usr/bin/env python3
"""PreToolUse guard dual para Antigravity (T3 Code) y Claude Code.

Bloquea o pide confirmación de forma determinista:
- Lectura de archivos de secretos (.env reales, claves SSH/AWS/gh, .netrc, .pem/.key)
  tanto en herramientas de lectura como en comandos de shell.
- Secretos/tokens en línea (hf_, ghp_, github_pat_, AKIA..., claves PEM) en comandos
  de shell y en write_file/edit_file.
- Comandos destructivos (rm -rf/-fr /, git push --force/-f a main/master en cualquier orden,
  sshpass, volcado de Bitwarden o printenv/env).
- Atribución a IA (Co-Authored-By / Generated with) en commits o PRs.
- Ramas nuevas con clave tipo Jira (ABC-123) salvo ALLOW_JIRA_BRANCH=1.
- Hook H2: protección de servicios críticos y fuga de IPs/hostnames privados leídos
  dinámicamente desde ~/.config/homelab-ops/inventory.json (o $HOMELAB_INVENTORY).
- Hook H4: force_ask / confirmación explícita en operaciones externas o irreversibles
  (git push, gh release create, gh pr merge, kubectl apply/delete, tofu apply,
  docker compose down -v, adb shell pm uninstall/disable-user).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlparse

SAFE_ENV_SUFFIXES = (".example", ".sample", ".template", ".schema", ".dist")

SENSITIVE_PATH_PATTERNS = [
    re.compile(r"(^|/)\.env(\.[^/\s]+)?$", re.IGNORECASE),
    re.compile(r"(^|/)\.ssh/(id_[^/\s]*|config|known_hosts|authorized_keys)?$", re.IGNORECASE),
    re.compile(r"(^|/)\.aws/(credentials|config)$", re.IGNORECASE),
    re.compile(r"(^|/)\.config/gh/hosts\.yml$", re.IGNORECASE),
    re.compile(r"(^|/)\.netrc$", re.IGNORECASE),
    re.compile(r"\.(pem|key|p12|pfx)$", re.IGNORECASE),
]

SHELL_READ_COMMANDS = {
    "cat",
    "head",
    "tail",
    "less",
    "more",
    "sed",
    "awk",
    "gawk",
    "grep",
    "egrep",
    "fgrep",
    "rg",
    "bat",
    "batcat",
    "nl",
    "type",
    "get-content",
    "strings",
    "xxd",
    "od",
    "hexdump",
    "base64",
    "python",
    "python3",
    "perl",
    "ruby",
    "node",
    "jq",
    "yq",
    "tac",
    "rev",
    "cut",
    "sort",
    "uniq",
    "tr",
    "wc",
    "view",
}

DESTRUCTIVE_CMD_PATTERNS = [
    (re.compile(r"\bsshpass\b", re.IGNORECASE), "uso de sshpass prohibido; usar claves SSH y alias en ~/.ssh/config"),
    (re.compile(r"\b(bw\s+get\s+(password|item|notes)|bws\s+secret\s+get)\b"), "volcado directo de secretos de Bitwarden al contexto del agente"),
    (re.compile(r"(^|[;&|]\s*)(printenv|env)\s*($|[;&|])"), "volcado completo de variables de entorno al contexto"),
]

INLINE_SECRET_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----"), "clave privada PEM"),
    (re.compile(r"\bhf_[A-Za-z0-9]{20,}\b"), "token HuggingFace (hf_)"),
    (re.compile(r"\bghp_[A-Za-z0-9]{20,}\b"), "GitHub PAT (ghp_)"),
    (re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b"), "GitHub fine-grained PAT"),
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "AWS Access Key ID"),
]

AI_ATTRIBUTION_RE = re.compile(
    r"(co-authored-by:\s*(claude|anthropic|copilot|gemini|openai|cursor|antigravity)|generated with\s+(claude|anthropic|copilot|gemini|openai|cursor|antigravity))",
    re.IGNORECASE,
)

BRANCH_CREATE_RE = re.compile(
    r"\bgit\s+(?:checkout\s+-b|switch\s+-c|branch)\s+['\"]?([A-Za-z0-9._/-]+)['\"]?"
)
JIRA_KEY_RE = re.compile(r"(^|[-_/])[A-Z]{2,10}-\d+($|[-_/])")

PROTECTED_ACTION_RE = re.compile(
    r"\b(stop|restart|kill|rm|down|delete|uninstall|disable|mask|purge)\b",
    re.IGNORECASE,
)

EXTERNAL_OP_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\bgit\s+push\b"), "git push a remoto externo"),
    (re.compile(r"\bgh\s+release\s+create\b"), "creación de release pública en GitHub"),
    (re.compile(r"\bgh\s+pr\s+merge\b"), "merge de Pull Request en GitHub"),
    (re.compile(r"\bkubectl\b[^\n;&|]*\b(apply|delete)\b"), "kubectl apply/delete sobre clúster"),
    (re.compile(r"\b(?:tofu|terraform)\s+apply\b"), "aplicación de cambios de infraestructura (tofu/terraform apply)"),
    (
        re.compile(r"\bdocker(?:[\s-]+)compose\b[^\n;&|]*\bdown\b[^\n;&|]*(?:\s-[a-zA-Z]*v\b|\s--volumes\b)"),
        "docker compose down -v (destruye volúmenes)",
    ),
    (
        re.compile(r"\bdocker(?:[\s-]+)compose\b[^\n;&|]*(?:\s-[a-zA-Z]*v\b|\s--volumes\b)[^\n;&|]*\bdown\b"),
        "docker compose down -v (destruye volúmenes)",
    ),
    (
        re.compile(r"\badb\b[^\n;&|]*\bshell\s+pm\s+(?:uninstall|disable-user)\b"),
        "desinstalación/desactivación de paquete Android vía ADB",
    ),
]

TEST_FIXTURE_DIRS = {"tests", "test", "fixtures", "evals"}
TEST_FIXTURE_SCRIPTS = {"pre_tool_guard.py", "prompt_secret_guard.py", "audit_repo.py"}
IGNORED_INVENTORY_HOSTS = {"localhost", "127.0.0.1", "::1"}
DOC_IP_PREFIXES = ("192.0.2.", "198.51.100.", "203.0.113.")


def is_safe_example_path(raw_path: str) -> bool:
    p = raw_path.strip().strip("'\"")
    if not p:
        return False
    lower = p.lower()
    return any(lower.endswith(suf) for suf in SAFE_ENV_SUFFIXES)


def is_test_fixture_path(raw_path: str) -> bool:
    p = Path(raw_path.strip().strip("'\""))
    name_lower = p.name.lower()
    if name_lower in TEST_FIXTURE_SCRIPTS:
        return True
    if name_lower.startswith("test_") or "_test." in name_lower or ".test." in name_lower:
        return True
    return any(part.lower() in TEST_FIXTURE_DIRS for part in p.parts)


def is_sensitive_path(raw_path: str) -> bool:
    p = raw_path.strip().strip("'\"")
    if not p:
        return False
    lower = p.lower()
    if any(lower.endswith(suf) for suf in SAFE_ENV_SUFFIXES):
        return False
    # Las claves públicas SSH (.pub) no son secretos privados.
    if lower.endswith(".pub") and "/.ssh/" in lower.replace("\\", "/"):
        return False
    normalized = p.replace("\\", "/")
    return any(pat.search(normalized) for pat in SENSITIVE_PATH_PATTERNS)


def split_shell_segments(cmd: str) -> list[str]:
    return [seg.strip() for seg in re.split(r"(?:&&|\|\||[;|\n])", cmd) if seg.strip()]


def tokenize_segment(seg: str) -> list[str]:
    try:
        return shlex.split(seg)
    except ValueError:
        return seg.split()


def strip_env_and_sudo(tokens: list[str]) -> list[str]:
    idx = 0
    while idx < len(tokens):
        tok = tokens[idx]
        if tok in {"sudo", "command", "env", "nohup", "time"}:
            idx += 1
            continue
        if re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", tok):
            idx += 1
            continue
        break
    return tokens[idx:]


def is_rm_root_or_home(seg: str) -> bool:
    tokens = strip_env_and_sudo(tokenize_segment(seg))
    if not tokens or Path(tokens[0]).name != "rm":
        return False

    has_r = False
    has_f = False
    targets: list[str] = []
    after_ddash = False

    for tok in tokens[1:]:
        if not after_ddash and tok == "--":
            after_ddash = True
            continue
        if not after_ddash and tok.startswith("--"):
            if tok == "--recursive":
                has_r = True
            elif tok == "--force":
                has_f = True
            continue
        if not after_ddash and tok.startswith("-") and len(tok) > 1:
            flags = tok[1:]
            if "r" in flags or "R" in flags:
                has_r = True
            if "f" in flags:
                has_f = True
            continue
        targets.append(tok)

    if not (has_r and has_f):
        return False

    dangerous_targets = {"/", "/*", "~", "~/", "~/*", "$HOME", "$HOME/", "$HOME/*", "${HOME}", "${HOME}/", "${HOME}/*"}
    for t in targets:
        cleaned = t.strip("'\"")
        if cleaned in dangerous_targets:
            return True
        if re.fullmatch(r"/+\*?", cleaned):
            return True
    return False


def is_git_force_push_main(seg: str) -> bool:
    tokens = strip_env_and_sudo(tokenize_segment(seg))
    if not tokens or Path(tokens[0]).name != "git":
        return False

    # Buscar subcomando push tras flags globales de git (-C, -c, etc.)
    push_idx = -1
    i = 1
    while i < len(tokens):
        t = tokens[i]
        if t in {"-C", "-c", "--git-dir", "--work-tree"}:
            i += 2
            continue
        if t.startswith("-"):
            i += 1
            continue
        if t == "push":
            push_idx = i
        break

    if push_idx == -1:
        return False

    args = tokens[push_idx + 1 :]
    has_force = any(a in {"-f", "--force"} or a.startswith("--force=") for a in args)
    if not has_force:
        return False

    for a in args:
        if a.startswith("-"):
            continue
        ref = a.strip("'\"")
        target = ref.split(":")[-1]
        if target in {"main", "master", "refs/heads/main", "refs/heads/master"}:
            return True
    return False


def check_shell_sensitive_read(seg: str) -> str | None:
    tokens = strip_env_and_sudo(tokenize_segment(seg))
    cmd_name = Path(tokens[0]).name.lower() if tokens else ""

    # Comprobar redirecciones de entrada: `< archivo_sensible`
    for m in re.finditer(r"<\s*([^\s;&|<>]+)", seg):
        candidate = m.group(1)
        if is_sensitive_path(candidate):
            return (
                f"Bloqueado por pre_tool_guard: lectura de {candidate} prohibida "
                "para evitar filtrar secretos al contexto del LLM."
            )

    if cmd_name not in SHELL_READ_COMMANDS:
        return None

    # Extraer candidatos de ruta incluso dentro de scripts en línea (p. ej. python3 -c "open('.env').read()")
    raw_candidates = re.split(r"[\s'\"(),;=<>{}@]+", seg)
    for cand in raw_candidates[1:]:
        cand = cand.rstrip(":")
        if not cand or cand.startswith("-"):
            continue
        if is_sensitive_path(cand):
            return (
                f"Bloqueado por pre_tool_guard: lectura de archivo sensible ({cand}) prohibida "
                "para evitar filtrar secretos al contexto del LLM."
            )
    return None


def detect_inline_secret(text: str) -> str | None:
    for pat, label in INLINE_SECRET_PATTERNS:
        if pat.search(text):
            return label
    return None


def load_inventory() -> dict:
    env_path = os.environ.get("HOMELAB_INVENTORY", "").strip()
    inv_path = Path(env_path).expanduser() if env_path else (Path.home() / ".config" / "homelab-ops" / "inventory.json")
    if not inv_path.is_file():
        return {}
    try:
        data = json.loads(inv_path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def extract_protected_services(inventory: dict) -> list[tuple[str, str]]:
    services: list[tuple[str, str]] = []
    seen: set[str] = set()

    def add_item(item: object) -> None:
        if isinstance(item, str) and item.strip():
            key = item.strip().lower()
            if key not in seen:
                seen.add(key)
                services.append((item.strip(), "servicio protegido en inventory.json"))
        elif isinstance(item, dict):
            name = str(item.get("name", "")).strip()
            if name and name.lower() not in seen:
                seen.add(name.lower())
                reason = str(item.get("reason", "servicio protegido en inventory.json")).strip()
                services.append((name, reason))

    for item in inventory.get("protected_services") or []:
        add_item(item)

    hosts = inventory.get("hosts")
    if isinstance(hosts, dict):
        for host_cfg in hosts.values():
            if isinstance(host_cfg, dict):
                for item in host_cfg.get("protected_services") or []:
                    add_item(item)

    return services


def _is_usable_private_marker(value: str) -> bool:
    v = value.strip().lower()
    if not v or len(v) < 4:
        return False
    if v in IGNORED_INVENTORY_HOSTS:
        return False
    if any(v.startswith(pref) for pref in DOC_IP_PREFIXES):
        return False
    if v.endswith((".example.com", ".example.local", ".example.org", ".example.net")):
        return False
    return True


def extract_private_markers(inventory: dict) -> list[str]:
    markers: set[str] = set()

    def add_marker(val: object) -> None:
        if not isinstance(val, str):
            return
        cleaned = val.strip().lstrip("*.")
        if _is_usable_private_marker(cleaned):
            markers.add(cleaned)

    for key in ("private_markers", "private_ips", "private_hostnames"):
        for item in inventory.get(key) or []:
            add_marker(item)

    hosts = inventory.get("hosts")
    if isinstance(hosts, dict):
        for host_cfg in hosts.values():
            if not isinstance(host_cfg, dict):
                continue
            for field in ("address", "lan_ip", "tailscale_ip", "hostname", "fqdn"):
                add_marker(host_cfg.get(field))
            zt = host_cfg.get("zero_trust")
            if isinstance(zt, dict):
                for dom in zt.get("domains") or []:
                    add_marker(dom)
            tel = host_cfg.get("telemetry")
            if isinstance(tel, dict) and isinstance(tel.get("url"), str):
                parsed = urlparse(tel["url"])
                if parsed.hostname:
                    add_marker(parsed.hostname)
            for mount in host_cfg.get("nas_mounts") or []:
                if isinstance(mount, dict):
                    add_marker(mount.get("host"))

    return sorted(markers, key=len, reverse=True)


def extract_private_repos(inventory: dict) -> set[str]:
    repos: set[str] = set()
    for item in inventory.get("private_repos") or []:
        if isinstance(item, str) and item.strip():
            repos.add(item.strip().lower().removesuffix(".git"))
    return repos


def get_github_origin_slug(cwd: Path) -> str | None:
    try:
        proc = subprocess.run(
            ["git", "remote", "get-url", "origin"],
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=2,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return None
    url = proc.stdout.strip()
    m = re.search(r"github\.com[:/]([^/\s]+/[^/\s]+?)(?:\.git)?$", url, re.IGNORECASE)
    if not m:
        return None
    return m.group(1).lower()


def is_public_github_repo(cwd: Path, inventory: dict) -> tuple[bool, str | None]:
    slug = get_github_origin_slug(cwd)
    if not slug:
        return False, None
    private_repos = extract_private_repos(inventory)
    repo_name = slug.split("/")[-1]
    if slug in private_repos or repo_name in private_repos:
        return False, slug
    return True, slug


def find_private_marker(text: str, markers: list[str]) -> str | None:
    for marker in markers:
        pat = re.compile(rf"(?<![A-Za-z0-9._-]){re.escape(marker)}(?![A-Za-z0-9._-])", re.IGNORECASE)
        if pat.search(text):
            return marker
    return None


def scan_git_diff_for_markers(cwd: Path, markers: list[str], is_push: bool) -> str | None:
    if not markers:
        return None

    git_cmds = [["git", "diff", "--cached", "--unified=0"]]
    if is_push:
        upstream = subprocess.run(
            ["git", "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}"],
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=2,
            check=False,
        )
        if upstream.returncode == 0:
            git_cmds.append(["git", "diff", "@{u}..HEAD", "--unified=0"])
        else:
            git_cmds.append(["git", "show", "--format=", "--unified=0", "HEAD"])

    for git_cmd in git_cmds:
        try:
            proc = subprocess.run(
                git_cmd,
                cwd=cwd,
                capture_output=True,
                text=True,
                timeout=4,
                check=False,
            )
        except (OSError, subprocess.SubprocessError):
            continue
        if proc.returncode != 0 or not proc.stdout:
            continue

        current_file = ""
        for line in proc.stdout.splitlines():
            if line.startswith("+++ b/"):
                current_file = line[6:].strip()
                continue
            if not line.startswith("+") or line.startswith("+++"):
                continue
            if current_file and is_safe_example_path(current_file):
                continue
            hit = find_private_marker(line[1:], markers)
            if hit:
                target = current_file or "diff"
                return f"{target} (dato privado de inventory.json detectado)"
    return None


def check_protected_service_cmd(cmd: str, inventory: dict) -> str | None:
    services = extract_protected_services(inventory)
    if not services:
        return None
    for seg in split_shell_segments(cmd):
        if not PROTECTED_ACTION_RE.search(seg):
            continue
        for svc_name, reason in services:
            pat = re.compile(rf"(?<![A-Za-z0-9_-]){re.escape(svc_name)}(?![A-Za-z0-9_-])", re.IGNORECASE)
            if pat.search(seg):
                return (
                    f"Confirmación obligatoria (H2): el comando afecta al servicio protegido "
                    f"'{svc_name}' ({reason})."
                )
    return None


def check_external_op(cmd: str) -> str | None:
    if os.environ.get("ALLOW_UNATTENDED_EXTERNAL") == "1" or "ALLOW_UNATTENDED_EXTERNAL=1" in cmd:
        return None
    for seg in split_shell_segments(cmd):
        for pat, label in EXTERNAL_OP_PATTERNS:
            if pat.search(seg):
                return (
                    f"Confirmación obligatoria (H4): operación externa o irreversible ({label}). "
                    "Definir ALLOW_UNATTENDED_EXTERNAL=1 solo si el usuario autorizó ejecución desatendida."
                )
    return None


def check_command(cmd: str, cwd: Path, inventory: dict) -> tuple[str, str] | None:
    """Devuelve (acción, motivo) donde acción es 'deny', 'protected_ask' o 'external_ask'."""
    for pat, label in DESTRUCTIVE_CMD_PATTERNS:
        if pat.search(cmd):
            return ("deny", f"Bloqueado por pre_tool_guard: {label}.")

    for seg in split_shell_segments(cmd):
        if is_rm_root_or_home(seg):
            return ("deny", "Bloqueado por pre_tool_guard: comando destructivo rm -rf/-fr sobre / o HOME.")
        if is_git_force_push_main(seg):
            return ("deny", "Bloqueado por pre_tool_guard: git push --force/-f sobre main/master.")
        sensitive_err = check_shell_sensitive_read(seg)
        if sensitive_err:
            return ("deny", sensitive_err)

    secret_kind = detect_inline_secret(cmd)
    if secret_kind:
        return (
            "deny",
            f"Bloqueado por pre_tool_guard: posible secreto en línea ({secret_kind}) en comando shell. "
            "Usar gestor de secretos (bws/variables externas), nunca credenciales en línea.",
        )

    if ("git commit" in cmd or "gh pr create" in cmd or "gh pr edit" in cmd) and AI_ATTRIBUTION_RE.search(cmd):
        return ("deny", "Bloqueado por pre_tool_guard: eliminar atribución a IA (Co-Authored-By / Generated with).")

    if os.environ.get("ALLOW_JIRA_BRANCH") != "1" and "ALLOW_JIRA_BRANCH=1" not in cmd:
        m = BRANCH_CREATE_RE.search(cmd)
        if m and JIRA_KEY_RE.search(m.group(1)):
            return (
                "deny",
                f"Bloqueado por pre_tool_guard: la rama '{m.group(1)}' incluye clave tipo Jira. "
                "Usar nombre descriptivo sin clave (o prefijar ALLOW_JIRA_BRANCH=1 si el usuario la pidió).",
            )

    # H2: anti-leak en git commit / git push hacia repositorio GitHub público
    if re.search(r"\bgit\s+(commit|push)\b", cmd):
        markers = extract_private_markers(inventory)
        if markers:
            is_pub, slug = is_public_github_repo(cwd, inventory)
            if is_pub:
                if find_private_marker(cmd, markers):
                    return (
                        "deny",
                        f"Bloqueado por pre_tool_guard (H2): posible IP o hostname privado de inventory.json "
                        f"en comando git hacia repo público ({slug}).",
                    )
                leak_loc = scan_git_diff_for_markers(cwd, markers, is_push=bool(re.search(r"\bgit\s+push\b", cmd)))
                if leak_loc:
                    return (
                        "deny",
                        f"Bloqueado por pre_tool_guard (H2): fuga de datos privados de inventory.json en "
                        f"{leak_loc} antes de subir a repo público ({slug}).",
                    )

    # H2: servicios protegidos -> force_ask (Antigravity) / deny (Claude)
    protected_msg = check_protected_service_cmd(cmd, inventory)
    if protected_msg:
        return ("protected_ask", protected_msg)

    # H4: operaciones externas o irreversibles -> force_ask / ask
    external_msg = check_external_op(cmd)
    if external_msg:
        return ("external_ask", external_msg)

    return None


def extract_written_texts(args: dict) -> list[str]:
    texts: list[str] = []
    for key in ("Content", "content", "CodeContent", "Replacement", "ReplacementContent", "new_string"):
        val = args.get(key)
        if isinstance(val, str) and val:
            texts.append(val)
    for list_key in ("Edits", "edits", "ReplacementChunks"):
        items = args.get(list_key)
        if isinstance(items, list):
            for entry in items:
                if isinstance(entry, dict):
                    for k in ("Replacement", "ReplacementContent", "new_string", "content"):
                        v = entry.get(k)
                        if isinstance(v, str) and v:
                            texts.append(v)
    return texts


def extract_target_path(args: dict) -> str:
    for key in ("Path", "path", "file_path", "TargetFile", "AbsolutePath"):
        val = args.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip()
    return ""


def check_write_tool(args: dict, cwd: Path, inventory: dict) -> tuple[str, str] | None:
    target_path = extract_target_path(args)
    if target_path and is_safe_example_path(target_path):
        return None

    texts = extract_written_texts(args)
    if not texts:
        return None
    joined = "\n".join(texts)

    if not (target_path and is_test_fixture_path(target_path)):
        secret_kind = detect_inline_secret(joined)
        if secret_kind:
            return (
                "deny",
                f"Bloqueado por pre_tool_guard: intento de escribir posible secreto ({secret_kind}) en "
                f"{Path(target_path).name if target_path else 'archivo'}.",
            )

    markers = extract_private_markers(inventory)
    if markers and not (target_path and is_test_fixture_path(target_path)):
        check_dir = cwd
        if target_path:
            tp = Path(target_path)
            if not tp.is_absolute():
                tp = cwd / tp
            if tp.parent.is_dir():
                check_dir = tp.parent
        is_pub, slug = is_public_github_repo(check_dir, inventory)
        if is_pub and find_private_marker(joined, markers):
            return (
                "deny",
                f"Bloqueado por pre_tool_guard (H2): intento de escribir IP/hostname privado de "
                f"inventory.json en repo público ({slug}).",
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


def emit_protected_ask(protocol: str, reason: str) -> int:
    if protocol == "antigravity":
        print(json.dumps({"decision": "force_ask", "reason": reason}, ensure_ascii=False))
        return 0
    sys.stderr.write(reason + "\n")
    return 2


def emit_external_ask(protocol: str, reason: str) -> int:
    if protocol == "antigravity":
        print(json.dumps({"decision": "force_ask", "reason": reason}, ensure_ascii=False))
        return 0
    print(
        json.dumps(
            {
                "hookSpecificOutput": {
                    "hookEventName": "PreToolUse",
                    "permissionDecision": "ask",
                    "permissionDecisionReason": reason,
                }
            },
            ensure_ascii=False,
        )
    )
    return 0


def emit_allow(protocol: str) -> int:
    if protocol == "antigravity":
        print(json.dumps({"decision": "allow"}))
    return 0


def evaluate_payload(payload: dict) -> tuple[str, str, str | None]:
    """Devuelve (protocol, action, reason) donde action es allow|deny|protected_ask|external_ask."""
    protocol = detect_protocol(payload)
    tool_name, args = extract_tool_and_args(payload, protocol)
    tool_lower = tool_name.lower()
    cwd_str = payload.get("cwd") or ""
    cwd = Path(cwd_str) if cwd_str else Path.cwd()
    inventory = load_inventory()

    if tool_lower in {"read", "read_file", "view_file", "grep", "grep_search", "glob", "find_by_name"}:
        for key in ("Path", "path", "file_path", "AbsolutePath", "SearchPath"):
            val = args.get(key)
            if isinstance(val, str) and is_sensitive_path(val):
                return (
                    protocol,
                    "deny",
                    f"Bloqueado por pre_tool_guard: acceso a archivo sensible ({Path(val).name}) "
                    "deshabilitado para no exponer secretos al contexto.",
                )

    if tool_lower in {
        "write",
        "write_file",
        "write_to_file",
        "edit",
        "edit_file",
        "multiedit",
        "replace_file_content",
        "multi_replace_file_content",
    }:
        res = check_write_tool(args, cwd, inventory)
        if res:
            return (protocol, res[0], res[1])

    if tool_lower in {"bash", "run_command"}:
        cmd = args.get("CommandLine") or args.get("command") or ""
        if isinstance(cmd, str) and cmd.strip():
            res = check_command(cmd, cwd, inventory)
            if res:
                return (protocol, res[0], res[1])

    return (protocol, "allow", None)


def run_self_test() -> int:
    errors: list[str] = []

    def expect(name: str, cond: bool, detail: str = "") -> None:
        if not cond:
            errors.append(f"{name}: {detail}")

    def agy_cmd(cmd: str, cwd: str = "") -> tuple[str, str, str | None]:
        return evaluate_payload(
            {
                "hookEventName": "PreToolUse",
                "cwd": cwd,
                "toolCall": {"name": "run_command", "args": {"CommandLine": cmd}},
            }
        )

    def claude_cmd(cmd: str, cwd: str = "") -> tuple[str, str, str | None]:
        return evaluate_payload(
            {
                "hook_event_name": "PreToolUse",
                "cwd": cwd,
                "tool_name": "Bash",
                "tool_input": {"command": cmd},
            }
        )

    # 1. Los 4 bypasses de #33
    for bad_read in (
        "cat ~/.ssh/id_ed25519",
        "head -n 5 ~/.aws/credentials",
        "sed -n '1,5p' ~/.config/gh/hosts.yml",
        "grep password ~/.netrc",
        "cat /etc/ssl/server.pem",
        "bat secrets/app.key",
        "python3 -c \"print(open('.env.local').read())\"",
        "cat < .env",
    ):
        _, act, _ = agy_cmd(bad_read)
        expect(f"shell_read:{bad_read}", act == "deny", f"obtuvo {act}")

    for safe_read in (
        "cat .env.example",
        "cat ~/.ssh/id_ed25519.pub",
        "chmod 600 ~/.ssh/id_ed25519",
        "cat README.md",
    ):
        _, act, _ = agy_cmd(safe_read)
        expect(f"shell_safe:{safe_read}", act == "allow", f"obtuvo {act}")

    for bad_rm in ("rm -fr /", "rm -rf /", "rm -r -f ~", "rm -f -r $HOME", "sudo rm --force --recursive /"):
        _, act, _ = agy_cmd(bad_rm)
        expect(f"rm_bad:{bad_rm}", act == "deny", f"obtuvo {act}")

    _, act, _ = agy_cmd("rm -rf /tmp/build-cache")
    expect("rm_safe_tmp", act == "allow", f"obtuvo {act}")

    for bad_push in (
        "git push origin main --force",
        "git push --force origin master",
        "git push origin HEAD:main -f",
        "git push -f origin main",
    ):
        _, act, _ = agy_cmd(bad_push)
        expect(f"force_push_main:{bad_push}", act == "deny", f"obtuvo {act}")

    _, act, _ = agy_cmd("sshpass -p hunter2 ssh user@host")
    expect("sshpass_deny", act == "deny", f"obtuvo {act}")

    # 2. Secretos en línea (construidos dinámicamente para no dejar literales en el código)
    fake_hf = "hf_" + "A" * 24
    fake_ghp = "ghp_" + "B" * 24
    fake_pat = "github_pat_" + "C" * 24
    fake_aws = "AKIA" + "1234567890ABCDEF"
    fake_pem = "-----BEGIN " + "RSA PRIVATE KEY-----"

    for label, tok in (("hf", fake_hf), ("ghp", fake_ghp), ("pat", fake_pat), ("aws", fake_aws), ("pem", fake_pem)):
        _, act, _ = agy_cmd(f"echo {tok}")
        expect(f"inline_cmd_{label}", act == "deny", f"obtuvo {act}")

        _, act_w, _ = evaluate_payload(
            {
                "hookEventName": "PreToolUse",
                "toolCall": {
                    "name": "write_file",
                    "args": {"Path": "/tmp/app/config.py", "Content": f"TOKEN = '{tok}'\n"},
                },
            }
        )
        expect(f"inline_write_{label}", act_w == "deny", f"obtuvo {act_w}")

    # Ejemplo seguro permitido en write_file
    _, act_ex, _ = evaluate_payload(
        {
            "hookEventName": "PreToolUse",
            "toolCall": {
                "name": "write_file",
                "args": {"Path": "/tmp/app/.env.example", "Content": f"TOKEN={fake_ghp}\n"},
            },
        }
    )
    expect("inline_write_example_allowed", act_ex == "allow", f"obtuvo {act_ex}")

    # 3. H2: servicios protegidos + anti-leak desde inventory.json temporal
    with tempfile.TemporaryDirectory() as td:
        tdir = Path(td)
        inv_file = tdir / "inventory.json"
        inv_data = {
            "hosts": {
                "node1": {
                    "address": "10.99.88.77",
                    "hostname": "secret-box.lan",
                    "protected_services": [{"name": "core-guard", "reason": "servicio crítico"}],
                }
            }
        }
        inv_file.write_text(json.dumps(inv_data), encoding="utf-8")

        old_inv = os.environ.get("HOMELAB_INVENTORY")
        os.environ["HOMELAB_INVENTORY"] = str(inv_file)
        try:
            _, act_p, _ = agy_cmd("systemctl restart core-guard")
            expect("h2_protected_agy", act_p == "protected_ask", f"obtuvo {act_p}")

            _, act_p_cl, _ = claude_cmd("docker stop core-guard")
            expect("h2_protected_claude", act_p_cl == "protected_ask", f"obtuvo {act_p_cl}")

            _, act_status, _ = agy_cmd("systemctl status core-guard")
            expect("h2_status_allowed", act_status == "allow", f"obtuvo {act_status}")

            # Repo git temporal con origin GitHub público
            repo = tdir / "pubrepo"
            repo.mkdir()
            subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
            subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=repo, check=True)
            subprocess.run(["git", "config", "user.name", "Test"], cwd=repo, check=True)
            subprocess.run(
                ["git", "remote", "add", "origin", "https://github.com/example/public-demo.git"],
                cwd=repo,
                check=True,
            )

            _, act_wl, _ = evaluate_payload(
                {
                    "hookEventName": "PreToolUse",
                    "cwd": str(repo),
                    "toolCall": {
                        "name": "write_file",
                        "args": {"Path": str(repo / "notes.md"), "Content": "Host: 10.99.88.77\n"},
                    },
                }
            )
            expect("h2_write_leak_deny", act_wl == "deny", f"obtuvo {act_wl}")

            (repo / "cfg.txt").write_text("server=secret-box.lan\n", encoding="utf-8")
            subprocess.run(["git", "add", "cfg.txt"], cwd=repo, check=True)
            _, act_cl, _ = agy_cmd("git commit -m 'update'", cwd=str(repo))
            expect("h2_commit_leak_deny", act_cl == "deny", f"obtuvo {act_cl}")
        finally:
            if old_inv is None:
                os.environ.pop("HOMELAB_INVENTORY", None)
            else:
                os.environ["HOMELAB_INVENTORY"] = old_inv

    # 4. H4: operaciones externas -> force_ask / ask y opt-out
    for ext_cmd in (
        "git push origin feature-branch",
        "gh release create v1.0.0",
        "gh pr merge 42 --squash",
        "kubectl apply -f deploy.yaml",
        "kubectl delete pod web-1",
        "tofu apply -auto-approve",
        "docker compose down -v",
        "adb shell pm uninstall --user 0 com.example.bloat",
        "adb shell pm disable-user --user 0 com.example.bloat",
    ):
        _, act_e, _ = agy_cmd(ext_cmd)
        expect(f"h4_external:{ext_cmd}", act_e == "external_ask", f"obtuvo {act_e}")

    _, act_opt, _ = agy_cmd("ALLOW_UNATTENDED_EXTERNAL=1 git push origin feature-branch")
    expect("h4_opt_out", act_opt == "allow", f"obtuvo {act_opt}")

    if errors:
        for e in errors:
            print(f"FAIL: {e}", file=sys.stderr)
        return 1
    print("OK: pre_tool_guard.py self-test superado (bypasses, secretos, H2, H4).")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--self-test", action="store_true")
    args, _ = parser.parse_known_args()
    if args.self_test:
        return run_self_test()

    raw = sys.stdin.read().strip()
    if not raw:
        return 0
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        return 0

    protocol, action, reason = evaluate_payload(payload)
    if action == "deny" and reason:
        return emit_deny(protocol, reason)
    if action == "protected_ask" and reason:
        return emit_protected_ask(protocol, reason)
    if action == "external_ask" and reason:
        return emit_external_ask(protocol, reason)
    return emit_allow(protocol)


if __name__ == "__main__":
    sys.exit(main())
