#!/usr/bin/env python3
"""Pre-escáner estático determinista para auditorías de seguridad (stdlib only).

Escanea un repositorio o el diff de una rama buscando señales comunes de riesgo:
- Secretos/claves/tokens hardcodeados y cabeceras PEM.
- Patrones inseguros de subprocesos y shell (.py incluyendo multilínea, .js/.ts, .cs, .rs, .go).
- Riesgos web/frontend (XSS, eval/new Function, CORS '*' con o sin credenciales).
- Endurecimiento de Dockerfile (tags sin digest/:latest, usuario root, curl|sh).
- Riesgos en AndroidManifest.xml (debuggable, cleartext, allowBackup, exported, permisos).
- Cadena de suministro y secretos en archivos .mcp.json (npx/uvx sin versión fija, shell, tokens).
- Guardia contra escapes por enlaces simbólicos fuera del repositorio objetivo.
"""

from __future__ import annotations

import argparse
import ast
import json
import os
import re
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Iterable

SEVERITY_ORDER = {"Critical": 4, "High": 3, "Medium": 2, "Low": 1}

SKIP_DIRS = {
    ".git",
    ".hg",
    ".svn",
    "node_modules",
    ".venv",
    "venv",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    "target",
    "dist",
    "build",
    "out",
    "bin",
    "obj",
    ".next",
    ".nuxt",
    ".gradle",
    "vendor",
}

BINARY_EXTENSIONS = {
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".webp",
    ".ico",
    ".bmp",
    ".pdf",
    ".zip",
    ".tar",
    ".gz",
    ".bz2",
    ".xz",
    ".7z",
    ".jar",
    ".war",
    ".apk",
    ".aab",
    ".exe",
    ".dll",
    ".so",
    ".dylib",
    ".wasm",
    ".ttf",
    ".otf",
    ".woff",
    ".woff2",
    ".mp3",
    ".mp4",
    ".wav",
    ".ogg",
    ".webm",
    ".onnx",
    ".bin",
    ".blend",
    ".glb",
    ".gltf",
    ".sqlite",
    ".db",
}

EXAMPLE_SUFFIXES = (".example", ".sample", ".template", ".dist", ".schema")

WEB_EXTENSIONS = {
    ".js",
    ".jsx",
    ".ts",
    ".tsx",
    ".mjs",
    ".cjs",
    ".html",
    ".htm",
    ".vue",
    ".svelte",
    ".cshtml",
    ".razor",
    ".php",
}

CORS_EXTENSIONS = WEB_EXTENSIONS | {
    ".py",
    ".cs",
    ".go",
    ".rs",
    ".java",
    ".kt",
    ".rb",
    ".conf",
    ".nginx",
    ".yml",
    ".yaml",
    ".json",
    ".toml",
}

SUBPROCESS_EXTENSIONS = {
    ".py",
    ".js",
    ".jsx",
    ".ts",
    ".tsx",
    ".mjs",
    ".cjs",
    ".sh",
    ".bash",
    ".cs",
    ".rs",
    ".go",
}

MCP_CONFIG_NAMES = {
    ".mcp.json",
    "mcp.json",
    "mcp_config.json",
    "claude_desktop_config.json",
}

SHELL_BINARIES = {
    "sh",
    "bash",
    "zsh",
    "dash",
    "ksh",
    "cmd",
    "cmd.exe",
    "powershell",
    "powershell.exe",
    "pwsh",
    "pwsh.exe",
}

MAX_FILE_BYTES = 2 * 1024 * 1024

# Patrones construidos de forma segura para evitar falsos positivos al autoescanearse.
PEM_RE = re.compile(
    r"-----BEGIN\s+(?:RSA\s+|EC\s+|DSA\s+|OPENSSH\s+|PGP\s+)?PRIVATE\s+KEY-----"
)
AWS_KEY_RE = re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")
GITHUB_TOKEN_RE = re.compile(
    r"\b(?:ghp_[A-Za-z0-9]{36}|github_pat_[A-Za-z0-9_]{22,}|gh[osu]_[A-Za-z0-9]{36})\b"
)
HF_TOKEN_RE = re.compile(r"\bhf_[A-Za-z0-9]{20,}\b")

GENERIC_SECRET_RE = re.compile(
    r"""(?i)\b(api[_-]?key|secret[_-]?key|client[_-]?secret|access[_-]?token|auth[_-]?token|private[_-]?key|db[_-]?password|password|passwd)\b"""
    r"""\s*(?:=|:)\s*["']([^"'\s]{16,})["']"""
)

ENV_SECRET_LINE_RE = re.compile(
    r"""(?i)^\s*(?:export\s+)?([A-Z0-9_]*(?:KEY|SECRET|TOKEN|PASSWORD|PASSWD|PRIVATE)[A-Z0-9_]*)\s*=\s*["']?([^"'\s#]{12,})["']?"""
)

MCP_SECRET_KEY_RE = re.compile(
    r"(?i)(?:key|secret|token|password|passwd|auth|bearer|pat|credential|private)"
)

PLACEHOLDER_WORDS = (
    "example",
    "sample",
    "template",
    "changeme",
    "change_me",
    "replace",
    "your_",
    "your-",
    "dummy",
    "placeholder",
    "fake",
    "test_",
    "xxxx",
    "000000",
    "12345678",
    "redacted",
    "not_a_secret",
    "akiaiosfodnn7example",
)

PY_SHELL_TRUE_RE = re.compile(r"\bsubprocess\.\w+\s*\([^)]*shell\s*=\s*True")
PY_OS_SYSTEM_RE = re.compile(r"\bos\.(?:system|popen)\s*\(")
JS_EXEC_RE = re.compile(r"\b(?:child_process\.)?exec(?:Sync)?\s*\(\s*(?:`[^`]*\$\{|[^,)]*\+)")
PY_SUBPROCESS_LIST_RE = re.compile(
    r"""\bsubprocess\.(?:run|Popen|call|check_output|check_call)\s*\(\s*\[([^\]]+)\]"""
)
PY_SUBPROCESS_FUNCS = {"run", "Popen", "call", "check_output", "check_call"}

CS_PROCESS_SHELL_RE = re.compile(
    r"""(?i)\b(?:Process\.Start\s*\(\s*(?:@?\$"|[^,\n)]*\+|["'](?:(?:/bin/)?(?:sh|bash|zsh)|cmd(?:\.exe)?|powershell(?:\.exe)?|pwsh(?:\.exe)?)["'])"""
    r"""|UseShellExecute\s*=\s*true\b"""
    r"""|\bArguments\s*=\s*(?:@?\$"|[^;\n]*\+))"""
)
RS_COMMAND_SHELL_RE = re.compile(
    r"""\bCommand::new\s*\(\s*["'](?:(?:/usr)?/bin/)?(?:sh|bash|zsh|dash|cmd(?:\.exe)?|powershell(?:\.exe)?|pwsh(?:\.exe)?)["']\s*\)"""
)
GO_EXEC_SHELL_RE = re.compile(
    r"""\bexec\.Command(?:Context)?\s*\(\s*(?:[^,\n]+,\s*)?["'](?:(?:/usr)?/bin/)?(?:sh|bash|zsh|dash|cmd(?:\.exe)?|powershell(?:\.exe)?|pwsh(?:\.exe)?)["']"""
)

FLAG_SENSITIVE_CMDS = {
    "git",
    "tar",
    "rsync",
    "grep",
    "rg",
    "find",
    "ssh",
    "scp",
    "curl",
    "wget",
    "rm",
    "mv",
    "cp",
    "chmod",
    "chown",
}

XSS_DOM_RE = re.compile(
    r"(?:\.(?:innerHTML|outerHTML)\s*(?:\+?=)|\bdocument\.write\s*\(|\binsertAdjacentHTML\s*\()"
)
XSS_FRAMEWORK_RE = re.compile(
    r"(?:\bdangerouslySetInnerHTML\b|\bv-html\s*=|\{@html\b|@Html\.Raw\s*\()"
)
JS_EVAL_RE = re.compile(r"(?<![.\w])eval\s*\(|\bnew\s+Function\s*\(")

CORS_WILDCARD_RE = re.compile(
    r"""(?i)(?:Access-Control-Allow-Origin['":\s=]+\*"""
    r"""|allow_origins\s*=\s*\[\s*["']\*["']\s*\]"""
    r"""|origin\s*:\s*["']\*["']"""
    r"""|\.AllowAnyOrigin\s*\(\s*\))"""
)
CORS_CREDS_RE = re.compile(
    r"""(?i)(?:Access-Control-Allow-Credentials['":\s=]+true"""
    r"""|allow_credentials\s*=\s*True"""
    r"""|credentials\s*:\s*true"""
    r"""|\.AllowCredentials\s*\(\s*\))"""
)

DOCKER_FROM_RE = re.compile(r"(?i)^\s*FROM\s+(?:--platform=\S+\s+)?([^\s]+)(?:\s+AS\s+(\S+))?")
DOCKER_USER_RE = re.compile(r"(?i)^\s*USER\s+([^\s#]+)")
DOCKER_PIPE_SH_RE = re.compile(
    r"(?i)\b(?:curl|wget)\b[^\n|]*\|\s*(?:env\s+)?(?:sh|bash|dash|zsh)\b"
)
DOCKER_ADD_URL_RE = re.compile(r"(?i)^\s*ADD\s+(?:--[^\s]+\s+)*https?://")

DANGEROUS_ANDROID_PERMS = {
    "android.permission.READ_SMS",
    "android.permission.RECEIVE_SMS",
    "android.permission.SEND_SMS",
    "android.permission.READ_CALL_LOG",
    "android.permission.PROCESS_OUTGOING_CALLS",
    "android.permission.READ_CONTACTS",
    "android.permission.ACCESS_FINE_LOCATION",
    "android.permission.ACCESS_BACKGROUND_LOCATION",
    "android.permission.RECORD_AUDIO",
    "android.permission.CAMERA",
    "android.permission.SYSTEM_ALERT_WINDOW",
    "android.permission.REQUEST_INSTALL_PACKAGES",
    "android.permission.QUERY_ALL_PACKAGES",
    "android.permission.MANAGE_EXTERNAL_STORAGE",
}

ANDROID_NS = "{http://schemas.android.com/apk/res/android}"


@dataclass(frozen=True)
class Finding:
    severity: str
    rule_id: str
    category: str
    file: str
    line: int
    message: str
    snippet: str


def is_example_or_test_path(rel_path: str) -> bool:
    lower = rel_path.lower()
    name = Path(lower).name
    if any(name.endswith(sfx) for sfx in EXAMPLE_SUFFIXES):
        return True
    parts = Path(lower).parts
    if any(p in {"tests", "test", "__tests__", "fixtures", "testdata", "examples"} for p in parts):
        return True
    if name.startswith("test_") or name.endswith(("_test.py", ".test.js", ".test.ts", ".spec.js", ".spec.ts")):
        return True
    return False


def is_dockerfile(path: Path) -> bool:
    name = path.name.lower()
    return (
        name == "dockerfile"
        or name.startswith("dockerfile.")
        or name.endswith(".dockerfile")
        or name == "containerfile"
        or name.startswith("containerfile.")
    )


def is_env_file(path: Path) -> bool:
    name = path.name.lower()
    if any(name.endswith(sfx) for sfx in EXAMPLE_SUFFIXES):
        return False
    return name == ".env" or name.startswith(".env.")


def is_mcp_config(path: Path) -> bool:
    name = path.name.lower()
    if any(name.endswith(sfx) for sfx in EXAMPLE_SUFFIXES):
        return False
    return name in MCP_CONFIG_NAMES


def is_placeholder_value(val: str) -> bool:
    low = val.lower()
    if any(w in low for w in PLACEHOLDER_WORDS):
        return True
    if "${" in val or val.startswith("$") or (val.startswith("<") and val.endswith(">")):
        return True
    if len(set(val)) <= 4:
        return True
    return False


def redact_snippet(line: str, secret_val: str | None = None) -> str:
    text = line.strip()
    if secret_val and secret_val in text:
        masked = (
            f"{secret_val[:4]}...{secret_val[-2:]}"
            if len(secret_val) > 10
            else "[REDACTED]"
        )
        text = text.replace(secret_val, masked)
    if len(text) > 160:
        text = text[:157] + "..."
    return text


def is_within_root(path: Path, root_resolved: Path) -> bool:
    """Reject symlinks and any path whose canonical target escapes root_resolved."""
    if path.is_symlink():
        return False
    try:
        resolved = path.resolve(strict=True)
        resolved.relative_to(root_resolved)
        return True
    except (OSError, ValueError):
        return False


def iter_repo_files(root: Path) -> tuple[list[Path], int]:
    root_resolved = root.resolve()
    files: list[Path] = []
    skipped_symlinks = 0

    for dirpath, dirnames, filenames in os.walk(root_resolved, followlinks=False):
        dp = Path(dirpath)
        kept_dirs: list[str] = []
        for d in sorted(dirnames):
            if d in SKIP_DIRS:
                continue
            dpath = dp / d
            if dpath.is_symlink():
                skipped_symlinks += 1
                continue
            kept_dirs.append(d)
        dirnames[:] = kept_dirs

        for fname in sorted(filenames):
            fpath = dp / fname
            if fpath.is_symlink():
                skipped_symlinks += 1
                continue
            if not fpath.is_file() or not is_within_root(fpath, root_resolved):
                skipped_symlinks += 1
                continue
            if fpath.suffix.lower() in BINARY_EXTENSIONS:
                continue
            try:
                if fpath.stat().st_size > MAX_FILE_BYTES:
                    continue
            except OSError:
                continue
            files.append(fpath)

    return files, skipped_symlinks


def collect_diff_files(root: Path, diff_ref: str) -> tuple[list[Path], int]:
    if not diff_ref or diff_ref.startswith("-"):
        raise ValueError(f"Referencia Git inválida para --diff: {diff_ref!r}")
    root_resolved = root.resolve()
    proc = subprocess.run(
        ["git", "-C", str(root_resolved), "diff", "--name-only", "--diff-filter=ACMRT", diff_ref, "--"],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout or "").strip()
        raise RuntimeError(f"git diff falló para '{diff_ref}': {err}")

    files: list[Path] = []
    skipped_symlinks = 0
    seen: set[Path] = set()
    for raw_rel in proc.stdout.splitlines():
        rel = raw_rel.strip()
        if not rel:
            continue
        candidate = root_resolved / rel
        if any(part in SKIP_DIRS for part in Path(rel).parts):
            continue
        if candidate.is_symlink():
            skipped_symlinks += 1
            continue
        if not candidate.exists() or not candidate.is_file():
            continue
        if not is_within_root(candidate, root_resolved):
            skipped_symlinks += 1
            continue
        if candidate.suffix.lower() in BINARY_EXTENSIONS:
            continue
        try:
            if candidate.stat().st_size > MAX_FILE_BYTES:
                continue
        except OSError:
            continue
        if candidate not in seen:
            seen.add(candidate)
            files.append(candidate)

    files.sort()
    return files, skipped_symlinks


def read_text_safe(path: Path) -> str | None:
    try:
        raw = path.read_bytes()
    except OSError:
        return None
    if b"\x00" in raw[:4096]:
        return None
    return raw.decode("utf-8", errors="replace")


def scan_secrets(rel_path: str, path: Path, lines: list[str], include_examples: bool) -> list[Finding]:
    findings: list[Finding] = []
    example_or_test = is_example_or_test_path(rel_path)
    env_file = is_env_file(path)

    for idx, line in enumerate(lines, start=1):
        if PEM_RE.search(line):
            findings.append(
                Finding(
                    severity="Critical",
                    rule_id="SEC001",
                    category="secrets",
                    file=rel_path,
                    line=idx,
                    message="Cabecera de clave privada PEM detectada en el repositorio.",
                    snippet=redact_snippet(line),
                )
            )

        for match in AWS_KEY_RE.finditer(line):
            val = match.group(0)
            if is_placeholder_value(val):
                continue
            findings.append(
                Finding(
                    severity="Critical",
                    rule_id="SEC002",
                    category="secrets",
                    file=rel_path,
                    line=idx,
                    message="Posible AWS Access Key ID hardcodeada.",
                    snippet=redact_snippet(line, val),
                )
            )

        for match in GITHUB_TOKEN_RE.finditer(line):
            val = match.group(0)
            if is_placeholder_value(val):
                continue
            findings.append(
                Finding(
                    severity="Critical",
                    rule_id="SEC003",
                    category="secrets",
                    file=rel_path,
                    line=idx,
                    message="Token de GitHub hardcodeado.",
                    snippet=redact_snippet(line, val),
                )
            )

        for match in HF_TOKEN_RE.finditer(line):
            val = match.group(0)
            if is_placeholder_value(val):
                continue
            findings.append(
                Finding(
                    severity="High",
                    rule_id="SEC004",
                    category="secrets",
                    file=rel_path,
                    line=idx,
                    message="Token de HuggingFace hardcodeado.",
                    snippet=redact_snippet(line, val),
                )
            )

        if env_file:
            env_m = ENV_SECRET_LINE_RE.match(line)
            if env_m and not is_placeholder_value(env_m.group(2)):
                findings.append(
                    Finding(
                        severity="High",
                        rule_id="SEC006",
                        category="secrets",
                        file=rel_path,
                        line=idx,
                        message=f"Archivo .env con credencial '{env_m.group(1)}' versionado.",
                        snippet=redact_snippet(line, env_m.group(2)),
                    )
                )
            continue

        if example_or_test and not include_examples:
            continue
        if path.suffix.lower() in {".md", ".rst", ".txt"}:
            continue

        gen_m = GENERIC_SECRET_RE.search(line)
        if gen_m:
            val = gen_m.group(2)
            if not is_placeholder_value(val):
                findings.append(
                    Finding(
                        severity="High",
                        rule_id="SEC005",
                        category="secrets",
                        file=rel_path,
                        line=idx,
                        message=f"Posible secreto hardcodeado asignado a '{gen_m.group(1)}'.",
                        snippet=redact_snippet(line, val),
                    )
                )

    return findings


def _list_has_dynamic_arg(items: list[str]) -> bool:
    for item in items[1:]:
        token = item.strip()
        if not token:
            continue
        is_literal = (
            (token.startswith('"') and token.endswith('"'))
            or (token.startswith("'") and token.endswith("'"))
        )
        if not is_literal:
            return True
    return False


def _scan_python_subprocess_ast(rel_path: str, text: str, lines: list[str]) -> list[Finding] | None:
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return None

    findings: list[Finding] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        if not isinstance(func, ast.Attribute) or not isinstance(func.value, ast.Name):
            continue
        mod = func.value.id
        attr = func.attr
        lineno = getattr(node, "lineno", 1)
        snippet = redact_snippet(lines[lineno - 1]) if 1 <= lineno <= len(lines) else ""

        if mod == "os" and attr in {"system", "popen"}:
            findings.append(
                Finding(
                    severity="High",
                    rule_id="SUB002",
                    category="subprocess",
                    file=rel_path,
                    line=lineno,
                    message="Uso de os.system/os.popen; preferir subprocess con lista de argumentos.",
                    snippet=snippet,
                )
            )
            continue

        if mod == "subprocess" and attr in PY_SUBPROCESS_FUNCS:
            for kw in node.keywords:
                if kw.arg == "shell" and isinstance(kw.value, ast.Constant) and kw.value.value is True:
                    findings.append(
                        Finding(
                            severity="High",
                            rule_id="SUB001",
                            category="subprocess",
                            file=rel_path,
                            line=lineno,
                            message="Uso de subprocess con shell=True (riesgo de inyección de comandos).",
                            snippet=snippet,
                        )
                    )
                    break

            cmd_arg: ast.AST | None = node.args[0] if node.args else None
            if cmd_arg is None:
                for kw in node.keywords:
                    if kw.arg == "args":
                        cmd_arg = kw.value
                        break

            if isinstance(cmd_arg, (ast.List, ast.Tuple)) and cmd_arg.elts:
                first = cmd_arg.elts[0]
                if isinstance(first, ast.Constant) and isinstance(first.value, str):
                    cmd = Path(first.value).name
                    rest = cmd_arg.elts[1:]
                    has_sep = any(
                        isinstance(el, ast.Constant) and el.value == "--"
                        for el in rest
                    )
                    has_dynamic = any(
                        not (isinstance(el, ast.Constant) and isinstance(el.value, str))
                        for el in rest
                    )
                    if cmd in FLAG_SENSITIVE_CMDS and not has_sep and has_dynamic:
                        findings.append(
                            Finding(
                                severity="Medium",
                                rule_id="SUB003",
                                category="subprocess",
                                file=rel_path,
                                line=lineno,
                                message=(
                                    f"Invocación de '{cmd}' con argumentos dinámicos sin separador '--' "
                                    "(riesgo de inyección de opciones)."
                                ),
                                snippet=snippet,
                            )
                        )

    return findings


def scan_subprocess(rel_path: str, path: Path, text: str, lines: list[str]) -> list[Finding]:
    ext = path.suffix.lower()
    if ext not in SUBPROCESS_EXTENSIONS:
        return []
    findings: list[Finding] = []

    if ext == ".py":
        ast_findings = _scan_python_subprocess_ast(rel_path, text, lines)
        if ast_findings is not None:
            return ast_findings

    for idx, line in enumerate(lines, start=1):
        stripped = line.strip()
        if stripped.startswith(("#", "//", "/*", "*")):
            continue

        if ext == ".py":
            if PY_SHELL_TRUE_RE.search(line):
                findings.append(
                    Finding(
                        severity="High",
                        rule_id="SUB001",
                        category="subprocess",
                        file=rel_path,
                        line=idx,
                        message="Uso de subprocess con shell=True (riesgo de inyección de comandos).",
                        snippet=redact_snippet(line),
                    )
                )
            if PY_OS_SYSTEM_RE.search(line):
                findings.append(
                    Finding(
                        severity="High",
                        rule_id="SUB002",
                        category="subprocess",
                        file=rel_path,
                        line=idx,
                        message="Uso de os.system/os.popen; preferir subprocess con lista de argumentos.",
                        snippet=redact_snippet(line),
                    )
                )
            list_m = PY_SUBPROCESS_LIST_RE.search(line)
            if list_m:
                raw_items = [p.strip() for p in list_m.group(1).split(",") if p.strip()]
                if raw_items:
                    first = raw_items[0].strip("'\"")
                    cmd = Path(first).name
                    has_sep = any(item.strip("'\"") == "--" for item in raw_items[1:])
                    if cmd in FLAG_SENSITIVE_CMDS and not has_sep and _list_has_dynamic_arg(raw_items):
                        findings.append(
                            Finding(
                                severity="Medium",
                                rule_id="SUB003",
                                category="subprocess",
                                file=rel_path,
                                line=idx,
                                message=(
                                    f"Invocación de '{cmd}' con argumentos dinámicos sin separador '--' "
                                    "(riesgo de inyección de opciones)."
                                ),
                                snippet=redact_snippet(line),
                            )
                        )
        elif ext in {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs"}:
            if JS_EXEC_RE.search(line):
                findings.append(
                    Finding(
                        severity="High",
                        rule_id="SUB002",
                        category="subprocess",
                        file=rel_path,
                        line=idx,
                        message="Uso de exec/execSync con interpolación; preferir execFile con lista de argumentos.",
                        snippet=redact_snippet(line),
                    )
                )
        elif ext == ".cs":
            if CS_PROCESS_SHELL_RE.search(line):
                findings.append(
                    Finding(
                        severity="High",
                        rule_id="SUB004",
                        category="subprocess",
                        file=rel_path,
                        line=idx,
                        message="Invocación insegura de Process.Start/ProcessStartInfo en C# (shell o argumentos interpolados); usar ArgumentList y UseShellExecute=false.",
                        snippet=redact_snippet(line),
                    )
                )
        elif ext == ".rs":
            if RS_COMMAND_SHELL_RE.search(line):
                findings.append(
                    Finding(
                        severity="High",
                        rule_id="SUB005",
                        category="subprocess",
                        file=rel_path,
                        line=idx,
                        message="Uso de Command::new con intérprete de shell en Rust; invocar el binario directamente con .arg().",
                        snippet=redact_snippet(line),
                    )
                )
        elif ext == ".go":
            if GO_EXEC_SHELL_RE.search(line):
                findings.append(
                    Finding(
                        severity="High",
                        rule_id="SUB006",
                        category="subprocess",
                        file=rel_path,
                        line=idx,
                        message="Uso de exec.Command con intérprete de shell en Go; invocar el binario directamente con argumentos separados.",
                        snippet=redact_snippet(line),
                    )
                )

    return findings


def _is_npx_pkg_pinned(pkg: str) -> bool:
    if pkg.startswith((".", "/", "file:")):
        return True
    if pkg.startswith("@"):
        # Scoped package: @scope/name@version
        rest = pkg[1:]
        if "/" not in rest:
            return False
        _, after_slash = rest.split("/", 1)
        if "@" not in after_slash:
            return False
        ver = after_slash.rsplit("@", 1)[1].strip().lower()
        return bool(ver) and ver not in {"latest", "next", "canary"}
    if "@" not in pkg:
        return False
    ver = pkg.rsplit("@", 1)[1].strip().lower()
    return bool(ver) and ver not in {"latest", "next", "canary"}


def _is_uvx_pkg_pinned(pkg: str) -> bool:
    if pkg.startswith((".", "/", "file:")):
        return True
    if "==" in pkg:
        ver = pkg.split("==", 1)[1].strip()
        return bool(ver)
    if "@" in pkg:
        ref = pkg.rsplit("@", 1)[1].strip()
        return bool(ref) and ref.lower() not in {"main", "master", "head", "latest"}
    return False


def _extract_runner_package(runner: str, args: list[str]) -> str | None:
    skip_next = False
    flags_with_value = {
        "npx": {"-p", "--package", "-c", "--call", "--cache", "--userconfig"},
        "uvx": {"--from", "--with", "--python", "-p", "--index-url", "--extra-index-url"},
    }.get(runner, set())

    for idx, arg in enumerate(args):
        if skip_next:
            skip_next = False
            continue
        if arg in {"--from", "-p", "--package"} and idx + 1 < len(args):
            return args[idx + 1]
        if arg.startswith(("--from=", "--package=")):
            return arg.split("=", 1)[1]
        if arg in flags_with_value:
            skip_next = True
            continue
        if arg.startswith("-"):
            continue
        return arg
    return None


def scan_mcp_config(rel_path: str, path: Path, text: str, lines: list[str]) -> list[Finding]:
    if not is_mcp_config(path):
        return []
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return []
    if not isinstance(data, dict):
        return []

    servers = data.get("mcpServers") or data.get("servers")
    if not isinstance(servers, dict):
        return []

    findings: list[Finding] = []
    for srv_name, cfg in servers.items():
        if not isinstance(cfg, dict):
            continue
        srv_line = _find_line(lines, f'"{srv_name}"')
        cmd_raw = str(cfg.get("command") or "").strip()
        cmd_bin = Path(cmd_raw).name.lower() if cmd_raw else ""
        raw_args = cfg.get("args")
        args = [str(a) for a in raw_args] if isinstance(raw_args, list) else []

        # MCP001: unpinned npx / uvx package runner
        if cmd_bin in {"npx", "npx.cmd", "uvx", "uvx.exe"}:
            runner = "npx" if cmd_bin.startswith("npx") else "uvx"
            pkg = _extract_runner_package(runner, args)
            if pkg:
                pinned = _is_npx_pkg_pinned(pkg) if runner == "npx" else _is_uvx_pkg_pinned(pkg)
                if not pinned:
                    ln = _find_line(lines, pkg, srv_line)
                    findings.append(
                        Finding(
                            severity="High",
                            rule_id="MCP001",
                            category="mcp",
                            file=rel_path,
                            line=ln,
                            message=(
                                f"Servidor MCP '{srv_name}' ejecuta '{runner}' con paquete sin versión fija ({pkg}); "
                                "fijar versión exacta para evitar supply-chain drift."
                            ),
                            snippet=redact_snippet(lines[ln - 1]),
                        )
                    )

        # MCP002: shell wrapper command in MCP server
        if cmd_bin in SHELL_BINARIES or (
            cmd_bin == "env" and any(Path(a).name.lower() in SHELL_BINARIES for a in args)
        ):
            ln = _find_line(lines, cmd_raw, srv_line) if cmd_raw else srv_line
            findings.append(
                Finding(
                    severity="High",
                    rule_id="MCP002",
                    category="mcp",
                    file=rel_path,
                    line=ln,
                    message=(
                        f"Servidor MCP '{srv_name}' invoca un intérprete de shell ('{cmd_raw}'); "
                        "ejecutar el binario directamente sin shell."
                    ),
                    snippet=redact_snippet(lines[ln - 1]),
                )
            )

        # MCP003: hardcoded secrets in env or args
        env_map = cfg.get("env")
        if isinstance(env_map, dict):
            for ek, ev in env_map.items():
                if not isinstance(ev, str):
                    continue
                val = ev.strip()
                if len(val) < 8 or is_placeholder_value(val):
                    continue
                if MCP_SECRET_KEY_RE.search(str(ek)):
                    ln = _find_line(lines, f'"{ek}"', srv_line)
                    findings.append(
                        Finding(
                            severity="High",
                            rule_id="MCP003",
                            category="mcp",
                            file=rel_path,
                            line=ln,
                            message=(
                                f"Servidor MCP '{srv_name}' incluye posible secreto hardcodeado en env '{ek}'; "
                                "inyectar desde variable de entorno o gestor de secretos."
                            ),
                            snippet=redact_snippet(lines[ln - 1], val),
                        )
                    )

        for a_idx, arg in enumerate(args):
            if "=" in arg:
                k, v = arg.split("=", 1)
                if MCP_SECRET_KEY_RE.search(k) and len(v.strip()) >= 8 and not is_placeholder_value(v.strip()):
                    ln = _find_line(lines, k, srv_line)
                    findings.append(
                        Finding(
                            severity="High",
                            rule_id="MCP003",
                            category="mcp",
                            file=rel_path,
                            line=ln,
                            message=(
                                f"Servidor MCP '{srv_name}' pasa posible secreto en args ('{k}'); "
                                "usar variable de entorno en tiempo de ejecución."
                            ),
                            snippet=redact_snippet(lines[ln - 1], v.strip()),
                        )
                    )
            elif arg.startswith("-") and MCP_SECRET_KEY_RE.search(arg) and a_idx + 1 < len(args):
                nxt = args[a_idx + 1].strip()
                if len(nxt) >= 8 and not nxt.startswith("-") and not is_placeholder_value(nxt):
                    ln = _find_line(lines, arg, srv_line)
                    findings.append(
                        Finding(
                            severity="High",
                            rule_id="MCP003",
                            category="mcp",
                            file=rel_path,
                            line=ln,
                            message=(
                                f"Servidor MCP '{srv_name}' pasa posible secreto tras bandera '{arg}'; "
                                "usar variable de entorno en tiempo de ejecución."
                            ),
                            snippet=redact_snippet(lines[ln - 1], nxt),
                        )
                    )

    return findings


def scan_web(rel_path: str, path: Path, lines: list[str]) -> list[Finding]:
    ext = path.suffix.lower()
    findings: list[Finding] = []

    if ext in WEB_EXTENSIONS:
        for idx, line in enumerate(lines, start=1):
            stripped = line.strip()
            if stripped.startswith(("//", "/*", "*", "<!--")):
                continue
            if XSS_DOM_RE.search(line):
                findings.append(
                    Finding(
                        severity="High",
                        rule_id="WEB001",
                        category="web",
                        file=rel_path,
                        line=idx,
                        message="Escritura directa en el DOM (innerHTML/outerHTML/document.write); riesgo de XSS.",
                        snippet=redact_snippet(line),
                    )
                )
            if XSS_FRAMEWORK_RE.search(line):
                findings.append(
                    Finding(
                        severity="High",
                        rule_id="WEB002",
                        category="web",
                        file=rel_path,
                        line=idx,
                        message="Renderizado de HTML sin escapar (dangerouslySetInnerHTML/v-html/@html/@Html.Raw).",
                        snippet=redact_snippet(line),
                    )
                )
            if JS_EVAL_RE.search(line):
                findings.append(
                    Finding(
                        severity="High",
                        rule_id="WEB005",
                        category="web",
                        file=rel_path,
                        line=idx,
                        message="Ejecución dinámica de código con eval() o new Function().",
                        snippet=redact_snippet(line),
                    )
                )

    if ext in CORS_EXTENSIONS:
        wildcard_lines: list[int] = []
        creds_lines: list[int] = []
        for idx, line in enumerate(lines, start=1):
            if CORS_WILDCARD_RE.search(line):
                wildcard_lines.append(idx)
            if CORS_CREDS_RE.search(line):
                creds_lines.append(idx)

        for wline in wildcard_lines:
            paired = any(abs(wline - cline) <= 25 for cline in creds_lines)
            if paired:
                findings.append(
                    Finding(
                        severity="Critical",
                        rule_id="WEB003",
                        category="web",
                        file=rel_path,
                        line=wline,
                        message="CORS con origen comodín '*' combinado con credenciales habilitadas.",
                        snippet=redact_snippet(lines[wline - 1]),
                    )
                )
            else:
                findings.append(
                    Finding(
                        severity="Medium",
                        rule_id="WEB004",
                        category="web",
                        file=rel_path,
                        line=wline,
                        message="CORS permisivo con origen comodín '*'; verificar si la API requiere restricción.",
                        snippet=redact_snippet(lines[wline - 1]),
                    )
                )

    return findings


def scan_dockerfile(rel_path: str, path: Path, lines: list[str]) -> list[Finding]:
    if not is_dockerfile(path):
        return []
    findings: list[Finding] = []
    stage_aliases: set[str] = set()
    final_stage_line = 0
    final_user: tuple[int, str] | None = None

    for idx, line in enumerate(lines, start=1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue

        from_m = DOCKER_FROM_RE.match(line)
        if from_m:
            image = from_m.group(1)
            alias = from_m.group(2)
            final_stage_line = idx
            final_user = None
            image_low = image.lower()

            if image_low != "scratch" and image not in stage_aliases:
                if "@sha256:" not in image_low:
                    if image_low.endswith(":latest") or ":" not in image_low:
                        msg = f"Imagen base '{image}' sin versión fija ni digest @sha256."
                        sev = "High"
                    else:
                        msg = f"Imagen base '{image}' usa tag flotante sin digest @sha256."
                        sev = "Medium"
                    findings.append(
                        Finding(
                            severity=sev,
                            rule_id="DOC001",
                            category="docker",
                            file=rel_path,
                            line=idx,
                            message=msg,
                            snippet=redact_snippet(line),
                        )
                    )
            if alias:
                stage_aliases.add(alias)
            continue

        user_m = DOCKER_USER_RE.match(line)
        if user_m:
            final_user = (idx, user_m.group(1).strip().lower())
            continue

        if DOCKER_PIPE_SH_RE.search(line):
            findings.append(
                Finding(
                    severity="High",
                    rule_id="DOC003",
                    category="docker",
                    file=rel_path,
                    line=idx,
                    message="Instalación remota mediante curl/wget entubado a shell.",
                    snippet=redact_snippet(line),
                )
            )

        if DOCKER_ADD_URL_RE.match(line):
            findings.append(
                Finding(
                    severity="Medium",
                    rule_id="DOC004",
                    category="docker",
                    file=rel_path,
                    line=idx,
                    message="Uso de ADD con URL remota; preferir descarga verificada con checksum o COPY.",
                    snippet=redact_snippet(line),
                )
            )

    if final_stage_line > 0:
        if final_user is None:
            findings.append(
                Finding(
                    severity="High",
                    rule_id="DOC002",
                    category="docker",
                    file=rel_path,
                    line=final_stage_line,
                    message="La etapa final del Dockerfile no declara USER no-root (se ejecuta como root).",
                    snippet=redact_snippet(lines[final_stage_line - 1]),
                )
            )
        else:
            uline, uname = final_user
            user_part = uname.split(":", 1)[0]
            if user_part in {"root", "0"}:
                findings.append(
                    Finding(
                        severity="High",
                        rule_id="DOC002",
                        category="docker",
                        file=rel_path,
                        line=uline,
                        message="La etapa final del Dockerfile establece USER root/0.",
                        snippet=redact_snippet(lines[uline - 1]),
                    )
                )

    return findings


def _find_line(lines: list[str], needle: str, start_idx: int = 1) -> int:
    for idx in range(start_idx, len(lines) + 1):
        if needle in lines[idx - 1]:
            return idx
    for idx, line in enumerate(lines, start=1):
        if needle in line:
            return idx
    return 1


def _is_launcher_activity(elem: ET.Element) -> bool:
    for intent_filter in elem.findall("intent-filter"):
        actions = {a.attrib.get(f"{ANDROID_NS}name") for a in intent_filter.findall("action")}
        cats = {c.attrib.get(f"{ANDROID_NS}name") for c in intent_filter.findall("category")}
        if "android.intent.action.MAIN" in actions and "android.intent.category.LAUNCHER" in cats:
            return True
    return False


def scan_android_manifest(rel_path: str, path: Path, text: str, lines: list[str]) -> list[Finding]:
    if path.name != "AndroidManifest.xml":
        return []
    findings: list[Finding] = []
    try:
        root = ET.fromstring(text)
    except ET.ParseError:
        return findings

    app = root.find("application")
    if app is not None:
        if app.attrib.get(f"{ANDROID_NS}debuggable") == "true":
            ln = _find_line(lines, "debuggable")
            findings.append(
                Finding(
                    severity="High",
                    rule_id="AND001",
                    category="android",
                    file=rel_path,
                    line=ln,
                    message="AndroidManifest.xml habilita android:debuggable='true'.",
                    snippet=redact_snippet(lines[ln - 1]),
                )
            )
        if app.attrib.get(f"{ANDROID_NS}usesCleartextTraffic") == "true":
            ln = _find_line(lines, "usesCleartextTraffic")
            findings.append(
                Finding(
                    severity="High",
                    rule_id="AND002",
                    category="android",
                    file=rel_path,
                    line=ln,
                    message="AndroidManifest.xml habilita tráfico HTTP en claro (usesCleartextTraffic='true').",
                    snippet=redact_snippet(lines[ln - 1]),
                )
            )
        if app.attrib.get(f"{ANDROID_NS}allowBackup") == "true":
            ln = _find_line(lines, "allowBackup")
            findings.append(
                Finding(
                    severity="Medium",
                    rule_id="AND003",
                    category="android",
                    file=rel_path,
                    line=ln,
                    message="AndroidManifest.xml habilita android:allowBackup='true'.",
                    snippet=redact_snippet(lines[ln - 1]),
                )
            )

        for tag in ("activity", "activity-alias", "service", "receiver", "provider"):
            for comp in app.findall(tag):
                exported = comp.attrib.get(f"{ANDROID_NS}exported")
                perm = comp.attrib.get(f"{ANDROID_NS}permission")
                read_perm = comp.attrib.get(f"{ANDROID_NS}readPermission")
                write_perm = comp.attrib.get(f"{ANDROID_NS}writePermission")
                comp_name = comp.attrib.get(f"{ANDROID_NS}name", tag)
                if exported == "true" and not (perm or read_perm or write_perm):
                    if tag in {"activity", "activity-alias"} and _is_launcher_activity(comp):
                        continue
                    ln = _find_line(lines, comp_name)
                    findings.append(
                        Finding(
                            severity="High",
                            rule_id="AND004",
                            category="android",
                            file=rel_path,
                            line=ln,
                            message=(
                                f"Componente Android '{comp_name}' ({tag}) exportado sin "
                                "android:permission."
                            ),
                            snippet=redact_snippet(lines[ln - 1]),
                        )
                    )

    for perm_el in root.findall("uses-permission"):
        pname = perm_el.attrib.get(f"{ANDROID_NS}name", "")
        if pname in DANGEROUS_ANDROID_PERMS:
            ln = _find_line(lines, pname)
            findings.append(
                Finding(
                    severity="Medium",
                    rule_id="AND005",
                    category="android",
                    file=rel_path,
                    line=ln,
                    message=f"Permiso Android sensible declarado ({pname}); validar mínimo privilegio.",
                    snippet=redact_snippet(lines[ln - 1]),
                )
            )

    return findings


def scan_repo(
    target: Path,
    include_examples: bool = False,
    diff_ref: str | None = None,
) -> dict[str, Any]:
    root = target.resolve()
    files_scanned = 0
    skipped_symlinks = 0
    findings: list[Finding] = []

    if root.is_file():
        if diff_ref:
            raise ValueError("--diff requiere un directorio de repositorio Git, no un archivo individual.")
        file_list = [root]
        base = root.parent
    elif diff_ref:
        file_list, skipped_symlinks = collect_diff_files(root, diff_ref)
        base = root
    else:
        file_list, skipped_symlinks = iter_repo_files(root)
        base = root

    for fpath in file_list:
        text = read_text_safe(fpath)
        if text is None:
            continue
        files_scanned += 1
        rel = str(fpath.relative_to(base))
        lines = text.splitlines()

        findings.extend(scan_secrets(rel, fpath, lines, include_examples=include_examples))
        findings.extend(scan_subprocess(rel, fpath, text, lines))
        findings.extend(scan_mcp_config(rel, fpath, text, lines))
        findings.extend(scan_web(rel, fpath, lines))
        findings.extend(scan_dockerfile(rel, fpath, lines))
        findings.extend(scan_android_manifest(rel, fpath, text, lines))

    findings.sort(key=lambda f: (-SEVERITY_ORDER[f.severity], f.file, f.line, f.rule_id))

    by_severity = {k: 0 for k in ("Critical", "High", "Medium", "Low")}
    by_category: dict[str, int] = {
        "secrets": 0,
        "subprocess": 0,
        "mcp": 0,
        "web": 0,
        "docker": 0,
        "android": 0,
    }
    for f in findings:
        by_severity[f.severity] += 1
        by_category[f.category] = by_category.get(f.category, 0) + 1

    report: dict[str, Any] = {
        "target": str(root),
        "files_scanned": files_scanned,
        "skipped_symlinks": skipped_symlinks,
        "summary": {
            "total": len(findings),
            "by_severity": by_severity,
            "by_category": by_category,
        },
        "findings": [asdict(f) for f in findings],
    }
    if diff_ref:
        report["diff_ref"] = diff_ref
    return report


def run_self_test(as_json: bool = False) -> int:
    with tempfile.TemporaryDirectory(prefix="security-audit-selftest-") as td:
        outer = Path(td)
        root = outer / "repo"
        root.mkdir()

        # 0. Archivo sensible fuera del repo + symlink de escape (debe ignorarse)
        outside_secret = outer / "outside_secret.txt"
        outside_secret.write_text("AWS=" + "AKIA" + "1111222233334444\n", encoding="utf-8")
        try:
            (root / "escape_link.txt").symlink_to(outside_secret)
            symlink_created = True
        except OSError:
            symlink_created = False

        # 1. Secretos (sintéticos, construidos por partes) + plantilla segura
        fake_pem = "-----BEGIN " + "RSA PRIVATE KEY-----\nMIIEFAKE\n"
        fake_aws = "AKIA" + "9876543210ABCDEF"
        fake_gh = "ghp_" + ("Qm9wRt7vYp2nLx4kHz8cVf3bNd6mJs5qWa9e")
        fake_hf = "hf_" + ("Kp7mQx2nVz9rLw4tYb8cDf3gHj")
        fake_gen = "api_key = '" + "s3cr3t_Pr0d_T0k3n_987654" + "'\n"

        (root / "secrets.py").write_text(
            fake_pem + f'AWS = "{fake_aws}"\nGH = "{fake_gh}"\nHF = "{fake_hf}"\n' + fake_gen,
            encoding="utf-8",
        )
        (root / ".env").write_text("API_SECRET_KEY=" + "LiveProdSecretValue998877\n", encoding="utf-8")
        (root / ".env.example").write_text(
            "API_SECRET_KEY=changeme_placeholder_value\n", encoding="utf-8"
        )

        # 2. Subprocess inseguro (incluyendo multilínea Python, C#, Rust, Go) + seguro
        sp = "subprocess."
        (root / "runner.py").write_text(
            "import os, subprocess\n"
            "def bad(user_arg):\n"
            f"    {sp}run(\n"
            "        f'ls {user_arg}',\n"
            "        sh" + "ell=True,\n"
            "    )\n"
            "    os." + "system('id')\n"
            f"    {sp}run(\n"
            "        [\n"
            "            'git',\n"
            "            'log',\n"
            "            user_arg,\n"
            "        ]\n"
            "    )\n"
            "def good(user_arg):\n"
            f"    {sp}run(['git', 'status'])\n"
            f"    {sp}run(['git', 'log', '--', user_arg])\n",
            encoding="utf-8",
        )

        (root / "Runner.cs").write_text(
            "using System.Diagnostics;\n"
            "class Runner {\n"
            "  void Bad(string arg) {\n"
            '    Process.' + 'Start("cmd.exe", $"/c echo {arg}");\n'
            "  }\n"
            "}\n",
            encoding="utf-8",
        )
        (root / "SafeRunner.cs").write_text(
            "using System.Diagnostics;\n"
            "class SafeRunner {\n"
            "  void Good(string arg) {\n"
            '    var psi = new ProcessStartInfo("git") { UseShellExecute = false };\n'
            "    psi.ArgumentList.Add(arg);\n"
            "  }\n"
            "}\n",
            encoding="utf-8",
        )

        (root / "runner.rs").write_text(
            "use std::process::Command;\n"
            "fn bad(arg: &str) {\n"
            '    let _ = Command::' + 'new("sh").arg("-c").arg(arg).status();\n'
            "}\n",
            encoding="utf-8",
        )
        (root / "safe_runner.rs").write_text(
            "use std::process::Command;\n"
            "fn good(arg: &str) {\n"
            '    let _ = Command::new("git").arg("status").arg("--").arg(arg).status();\n'
            "}\n",
            encoding="utf-8",
        )

        (root / "runner.go").write_text(
            'package main\nimport "os/exec"\n'
            "func bad(arg string) {\n"
            '    _ = exec.' + 'Command("sh", "-c", arg).Run()\n'
            "}\n",
            encoding="utf-8",
        )
        (root / "safe_runner.go").write_text(
            'package main\nimport "os/exec"\n'
            "func good(arg string) {\n"
            '    _ = exec.Command("git", "log", "--", arg).Run()\n'
            "}\n",
            encoding="utf-8",
        )

        # 3. MCP config vulnerable y seguro
        fake_mcp_secret = "mcp_live_token_" + "9988776655"
        (root / ".mcp.json").write_text(
            json.dumps(
                {
                    "mcpServers": {
                        "unpinned-npx": {
                            "command": "npx",
                            "args": ["-y", "@modelcontextprotocol/server-filesystem"],
                        },
                        "unpinned-uvx": {
                            "command": "uvx",
                            "args": ["mcp-server-git"],
                        },
                        "shell-wrap": {
                            "command": "sh",
                            "args": ["-c", "echo hi"],
                        },
                        "secret-env": {
                            "command": "/usr/local/bin/my-mcp",
                            "args": [],
                            "env": {
                                "MCP_API_TOKEN": fake_mcp_secret,
                            },
                        },
                    }
                },
                indent=2,
            ),
            encoding="utf-8",
        )
        safe_mcp_dir = root / "safe_cfg"
        safe_mcp_dir.mkdir()
        (safe_mcp_dir / "mcp.json").write_text(
            json.dumps(
                {
                    "mcpServers": {
                        "pinned-npx": {
                            "command": "npx",
                            "args": ["-y", "@modelcontextprotocol/server-filesystem@0.6.2", "/workspace"],
                            "env": {"API_TOKEN": "${API_TOKEN}"},
                        },
                        "pinned-uvx": {
                            "command": "uvx",
                            "args": ["mcp-server-git==0.6.1"],
                        },
                    }
                },
                indent=2,
            ),
            encoding="utf-8",
        )

        # 4. Web XSS, eval y CORS
        (root / "app.tsx").write_text(
            "export function View({html}: {html: string}) {\n"
            "  document.body.innerHTML = html;\n"
            "  const fn = new Function('return 1');\n"
            "  eval('1+1');\n"
            "  return <div dangerouslySetInnerHTML={{__html: html}} />;\n"
            "}\n",
            encoding="utf-8",
        )
        (root / "cors_bad.py").write_text(
            "app.add_middleware(\n"
            "    CORSMiddleware,\n"
            "    allow_" + "origins=['*'],\n"
            "    allow_" + "credentials=True,\n"
            ")\n",
            encoding="utf-8",
        )
        (root / "cors_open.conf").write_text(
            "add_header Access-Control-" + "Allow-Origin *;\n",
            encoding="utf-8",
        )

        # 5. Dockerfiles: uno vulnerable y otro endurecido
        (root / "Dockerfile").write_text(
            "FROM python:latest\n"
            "RUN curl -sSL https://example.invalid/install.sh | sh\n"
            "ADD https://example.invalid/app.tar.gz /app/\n",
            encoding="utf-8",
        )
        (root / "Dockerfile.safe").write_text(
            "FROM python:3.12-slim@sha256:" + ("a" * 64) + " AS base\n"
            "USER 10001:10001\n"
            "COPY app.py /app/app.py\n",
            encoding="utf-8",
        )

        # 6. AndroidManifest.xml
        (root / "AndroidManifest.xml").write_text(
            '<?xml version="1.0" encoding="utf-8"?>\n'
            '<manifest xmlns:android="http://schemas.android.com/apk/res/android" package="com.example.app">\n'
            '  <uses-permission android:name="android.permission.READ_SMS" />\n'
            '  <application android:allowBackup="true" android:usesCleartextTraffic="true" android:debuggable="true">\n'
            '    <activity android:name=".MainActivity" android:exported="true">\n'
            '      <intent-filter>\n'
            '        <action android:name="android.intent.action.MAIN" />\n'
            '        <category android:name="android.intent.category.LAUNCHER" />\n'
            '      </intent-filter>\n'
            '    </activity>\n'
            '    <service android:name=".ExportedSyncService" android:exported="true" />\n'
            '  </application>\n'
            '</manifest>\n',
            encoding="utf-8",
        )

        report = scan_repo(root)
        rules_found = {f["rule_id"] for f in report["findings"]}
        files_flagged = {f["file"] for f in report["findings"]}

        expected_rules = {
            "SEC001",
            "SEC002",
            "SEC003",
            "SEC004",
            "SEC005",
            "SEC006",
            "SUB001",
            "SUB002",
            "SUB003",
            "SUB004",
            "SUB005",
            "SUB006",
            "MCP001",
            "MCP002",
            "MCP003",
            "WEB001",
            "WEB002",
            "WEB003",
            "WEB004",
            "WEB005",
            "DOC001",
            "DOC002",
            "DOC003",
            "DOC004",
            "AND001",
            "AND002",
            "AND003",
            "AND004",
            "AND005",
        }

        missing = sorted(expected_rules - rules_found)
        safe_fixtures = {
            ".env.example",
            "Dockerfile.safe",
            "SafeRunner.cs",
            "safe_runner.rs",
            "safe_runner.go",
            "safe_cfg/mcp.json",
            "escape_link.txt",
        }
        unexpected_safe_hits = sorted(files_flagged & safe_fixtures)
        symlink_guard_ok = (not symlink_created) or (
            report["skipped_symlinks"] >= 1 and "escape_link.txt" not in files_flagged
        )

        # 7. Prueba de modo --diff en repo Git temporal
        diff_ok = False
        git_repo = outer / "git_repo"
        git_repo.mkdir()
        git_env = {
            **os.environ,
            "GIT_AUTHOR_NAME": "SelfTest",
            "GIT_AUTHOR_EMAIL": "selftest@example.invalid",
            "GIT_COMMITTER_NAME": "SelfTest",
            "GIT_COMMITTER_EMAIL": "selftest@example.invalid",
        }
        init_p = subprocess.run(
            ["git", "init", "-q"],
            cwd=git_repo,
            env=git_env,
            capture_output=True,
            text=True,
            check=False,
        )
        if init_p.returncode == 0:
            (git_repo / "old.py").write_text("import os\nos." + "system('whoami')\n", encoding="utf-8")
            subprocess.run(["git", "add", "--", "old.py"], cwd=git_repo, env=git_env, check=True)
            subprocess.run(
                ["git", "commit", "-q", "-m", "initial"],
                cwd=git_repo,
                env=git_env,
                check=True,
            )
            (git_repo / "new.rs").write_text(
                'use std::process::Command;\nfn f(){ let _ = Command::' + 'new("sh"); }\n',
                encoding="utf-8",
            )
            subprocess.run(["git", "add", "--", "new.rs"], cwd=git_repo, env=git_env, check=True)
            subprocess.run(
                ["git", "commit", "-q", "-m", "add new"],
                cwd=git_repo,
                env=git_env,
                check=True,
            )
            diff_report = scan_repo(git_repo, diff_ref="HEAD~1")
            diff_files = {f["file"] for f in diff_report["findings"]}
            diff_ok = diff_files == {"new.rs"} and diff_report.get("diff_ref") == "HEAD~1"

        # Verificar que los secretos están redactados en los snippets
        leaked_raw = any(
            raw in f["snippet"]
            for f in report["findings"]
            for raw in (fake_aws, fake_gh, fake_hf, "s3cr3t_Pr0d_T0k3n_987654", fake_mcp_secret)
        )

        ok = (
            not missing
            and not unexpected_safe_hits
            and not leaked_raw
            and symlink_guard_ok
            and diff_ok
        )
        payload = {
            "self_test": "PASS" if ok else "FAIL",
            "expected_rules": len(expected_rules),
            "matched_rules": len(expected_rules & rules_found),
            "missing_rules": missing,
            "unexpected_safe_hits": unexpected_safe_hits,
            "secret_redaction_ok": not leaked_raw,
            "symlink_guard_ok": symlink_guard_ok,
            "diff_mode_ok": diff_ok,
            "summary": report["summary"],
        }
        if as_json:
            print(json.dumps(payload, indent=2, ensure_ascii=False))
        else:
            print(
                f"self-test: {payload['self_test']} "
                f"({payload['matched_rules']}/{payload['expected_rules']} reglas, "
                f"redacción={payload['secret_redaction_ok']}, "
                f"symlink={payload['symlink_guard_ok']}, "
                f"diff={payload['diff_mode_ok']})"
            )
            if missing:
                print(f"Reglas faltantes: {', '.join(missing)}")
            if unexpected_safe_hits:
                print(f"Falsos positivos en fixtures seguros: {', '.join(unexpected_safe_hits)}")
        return 0 if ok else 1


def format_human(report: dict[str, Any]) -> str:
    s = report["summary"]
    sev = s["by_severity"]
    lines = [
        f"Objetivo: {report['target']}",
        f"Archivos escaneados: {report['files_scanned']}",
        (
            f"Hallazgos: {s['total']} "
            f"(Critical={sev['Critical']}, High={sev['High']}, "
            f"Medium={sev['Medium']}, Low={sev['Low']})"
        ),
    ]
    if report.get("diff_ref"):
        lines.insert(1, f"Modo diff: {report['diff_ref']}")
    if report.get("skipped_symlinks"):
        lines.append(f"Enlaces simbólicos omitidos: {report['skipped_symlinks']}")
    if report["findings"]:
        lines.append("")
        lines.append("Severidad | Regla  | Ubicación | Descripción")
        lines.append("----------|--------|-----------|------------")
        for f in report["findings"]:
            lines.append(f"{f['severity']:<9} | {f['rule_id']:<6} | {f['file']}:{f['line']} | {f['message']}")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Pre-escáner estático de seguridad (secretos, subprocess, MCP, web, Docker, Android)."
    )
    parser.add_argument(
        "target",
        nargs="?",
        default=".",
        help="Directorio o archivo objetivo a escanear (por defecto: directorio actual).",
    )
    parser.add_argument("--json", action="store_true", help="Emitir salida estructurada en JSON.")
    parser.add_argument(
        "--diff",
        metavar="GIT_REF",
        default=None,
        help="Escanear únicamente archivos modificados respecto a la referencia Git indicada (p. ej. main o HEAD~1).",
    )
    parser.add_argument(
        "--include-examples",
        action="store_true",
        help="Incluir archivos de ejemplo y pruebas en la detección de secretos genéricos.",
    )
    parser.add_argument(
        "--fail-on",
        choices=("none", "low", "medium", "high", "critical"),
        default="none",
        help="Salir con código 1 si hay hallazgos de esta severidad o superior (por defecto: none).",
    )
    parser.add_argument(
        "--self-test",
        action="store_true",
        help="Ejecutar batería interna de pruebas sobre fixtures temporales.",
    )
    args = parser.parse_args()

    if args.self_test:
        return run_self_test(as_json=args.json)

    target = Path(args.target)
    if not target.exists():
        print(f"Error: la ruta '{target}' no existe.", file=sys.stderr)
        return 2

    try:
        report = scan_repo(target, include_examples=args.include_examples, diff_ref=args.diff)
    except (ValueError, RuntimeError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        print(format_human(report))

    if args.fail_on != "none":
        threshold = SEVERITY_ORDER[args.fail_on.capitalize()]
        if any(SEVERITY_ORDER[f["severity"]] >= threshold for f in report["findings"]):
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
