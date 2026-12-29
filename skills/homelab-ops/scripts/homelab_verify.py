#!/usr/bin/env python3
"""Read-only pre-flight and live post-deploy verifier for homelab operations.

Zero external dependencies (Python 3 standard library only).
Loads private host constraints from:
  1. --inventory <path>
  2. $HOMELAB_INVENTORY
  3. ~/.config/homelab-ops/inventory.json
"""

from __future__ import annotations

import argparse
import http.server
import json
import os
import re
import shlex
import socket
import stat
import subprocess
import sys
import tempfile
import threading
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

DEFAULT_INVENTORY_PATH = Path.home() / ".config" / "homelab-ops" / "inventory.json"
SAFE_TOKEN_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:@-]{0,127}$")
SECRET_KEY_RE = re.compile(r"(?:pass(?:word|wd)?|secret|token|api[_-]?key|private[_-]?key)", re.IGNORECASE)
SECRET_VALUE_PATTERNS = [
    re.compile(r"\bhf_[A-Za-z0-9]{10,}\b"),
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{16,}\b"),
    re.compile(r"\bsk-[A-Za-z0-9]{16,}\b"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
]
CACHE_HEADER_NAMES = (
    "cache-control",
    "etag",
    "last-modified",
    "age",
    "cf-cache-status",
    "x-cache",
    "expires",
    "pragma",
)


def validate_safe_token(value: str, label: str) -> str:
    """Reject empty values, leading dashes, spaces, or shell metacharacters."""
    if not SAFE_TOKEN_RE.match(value):
        raise ValueError(
            f"Valor inválido para {label}: {value!r}. "
            "Usa solo letras, dígitos y . _ : @ - sin empezar por guion."
        )
    return value


def resolve_inventory_path(cli_path: str | None) -> tuple[Path, bool]:
    """Return (path, explicit). Explicit is True when provided via CLI or env."""
    if cli_path:
        return Path(cli_path).expanduser(), True
    env_path = os.environ.get("HOMELAB_INVENTORY", "").strip()
    if env_path:
        return Path(env_path).expanduser(), True
    return DEFAULT_INVENTORY_PATH, False


def scan_inventory_for_secrets(obj: Any, trail: str = "$") -> list[str]:
    """Return warnings if inventory JSON appears to contain plaintext secrets."""
    findings: list[str] = []
    if isinstance(obj, dict):
        for key, val in obj.items():
            sub_trail = f"{trail}.{key}"
            if SECRET_KEY_RE.search(str(key)) and isinstance(val, str) and val.strip():
                findings.append(f"Posible secreto en clave {sub_trail} (no guardes credenciales en inventory.json)")
            findings.extend(scan_inventory_for_secrets(val, sub_trail))
    elif isinstance(obj, list):
        for idx, item in enumerate(obj):
            findings.extend(scan_inventory_for_secrets(item, f"{trail}[{idx}]"))
    elif isinstance(obj, str):
        for pat in SECRET_VALUE_PATTERNS:
            if pat.search(obj):
                findings.append(f"Patrón de token/clave detectado en {trail}")
                break
    return findings


def load_inventory(cli_path: str | None) -> tuple[dict[str, Any] | None, Path, list[str]]:
    """Load private inventory JSON and return (data, path, warnings)."""
    path, explicit = resolve_inventory_path(cli_path)
    warnings: list[str] = []
    if not path.exists():
        if explicit:
            raise FileNotFoundError(f"Inventario no encontrado: {path}")
        warnings.append(
            f"No existe inventario privado en {path}. "
            "Copia resources/inventory.template.json allí con chmod 600."
        )
        return None, path, warnings

    try:
        mode = stat.S_IMODE(path.stat().st_mode)
        if mode & 0o077:
            warnings.append(
                f"Permisos amplios en {path} ({oct(mode)}). "
                "Recomendado: chmod 600."
            )
    except OSError:
        pass

    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"No se pudo leer JSON de inventario {path}: {exc}") from exc

    if not isinstance(data, dict) or not isinstance(data.get("hosts", {}), dict):
        raise ValueError(f"Esquema de inventario inválido en {path}: se esperaba objeto con clave 'hosts'.")

    warnings.extend(scan_inventory_for_secrets(data))
    return data, path, warnings


def normalize_protected_services(raw: Any) -> list[dict[str, str]]:
    services: list[dict[str, str]] = []
    if not isinstance(raw, list):
        return services
    for item in raw:
        if isinstance(item, str) and item.strip():
            services.append({"name": item.strip(), "kind": "systemd", "reason": ""})
        elif isinstance(item, dict) and str(item.get("name", "")).strip():
            services.append(
                {
                    "name": str(item["name"]).strip(),
                    "kind": str(item.get("kind", "systemd")).strip() or "systemd",
                    "reason": str(item.get("reason", "")).strip(),
                }
            )
    return services


def parse_meminfo(text: str) -> dict[str, Any]:
    """Parse /proc/meminfo text into MB and used percentage."""
    values_kb: dict[str, int] = {}
    for line in text.splitlines():
        m = re.match(r"^([A-Za-z0-9_()]+):\s+(\d+)\s*kB", line.strip())
        if m:
            values_kb[m.group(1)] = int(m.group(2))
    total_kb = values_kb.get("MemTotal")
    avail_kb = values_kb.get("MemAvailable")
    if avail_kb is None and total_kb is not None:
        avail_kb = (
            values_kb.get("MemFree", 0)
            + values_kb.get("Buffers", 0)
            + values_kb.get("Cached", 0)
        )
    if not total_kb or total_kb <= 0:
        return {"parsed": False}
    avail_kb = max(0, min(avail_kb or 0, total_kb))
    used_kb = total_kb - avail_kb
    total_mb = round(total_kb / 1024.0, 1)
    avail_mb = round(avail_kb / 1024.0, 1)
    used_mb = round(used_kb / 1024.0, 1)
    used_pct = round((used_kb / total_kb) * 100.0, 1)
    return {
        "parsed": True,
        "total_mb": total_mb,
        "available_mb": avail_mb,
        "used_mb": used_mb,
        "used_pct": used_pct,
    }


def evaluate_ram(mem: dict[str, Any], budget_gb: float | None, warn_pct: float = 80.0) -> dict[str, Any]:
    result = dict(mem)
    result["budget_gb"] = budget_gb
    result["warn_used_pct"] = warn_pct
    warnings: list[str] = []
    if mem.get("parsed"):
        if mem["used_pct"] >= warn_pct:
            warnings.append(
                f"Uso de RAM alto ({mem['used_pct']}% >= umbral {warn_pct}%)."
            )
        if budget_gb is not None:
            actual_gb = round(mem["total_mb"] / 1024.0, 2)
            result["actual_gb"] = actual_gb
            if actual_gb + 1.0 < budget_gb:
                warnings.append(
                    f"RAM detectada ({actual_gb} GiB) inferior al presupuesto declarado ({budget_gb} GiB)."
                )
    result["warnings"] = warnings
    return result


def build_remote_probe_script(services: list[dict[str, str]]) -> str:
    """Build a strictly read-only POSIX sh probe for /proc/meminfo and protected services."""
    lines = [
        "printf '__MEMINFO_START__\\n'",
        "cat /proc/meminfo 2>/dev/null || true",
        "printf '__MEMINFO_END__\\n'",
        "printf '__SERVICES_START__\\n'",
    ]
    for svc in services:
        name = validate_safe_token(svc["name"], "protected_service.name")
        q = shlex.quote(name)
        lines.append(
            f"st=unknown; "
            f"if command -v systemctl >/dev/null 2>&1; then "
            f"  s=$(systemctl is-active -- {q} 2>/dev/null || true); "
            f"  if [ -n \"$s\" ] && [ \"$s\" != \"unknown\" ] && [ \"$s\" != \"inactive\" ]; then st=\"systemd:$s\"; "
            f"  else "
            f"    su=$(systemctl --user is-active -- {q} 2>/dev/null || true); "
            f"    if [ -n \"$su\" ] && [ \"$su\" != \"unknown\" ] && [ \"$su\" != \"inactive\" ]; then st=\"systemd-user:$su\"; "
            f"    elif [ -n \"$s\" ]; then st=\"systemd:$s\"; fi; "
            f"  fi; "
            f"fi; "
            f"if [ \"$st\" = \"unknown\" ] || [ \"$st\" = \"systemd:inactive\" ]; then "
            f"  if command -v pgrep >/dev/null 2>&1 && pgrep -x -- {q} >/dev/null 2>&1; then st=\"process:running\"; fi; "
            f"fi; "
            f"printf '%s=%s\\n' {q} \"$st\""
        )
    lines.append("printf '__SERVICES_END__\\n'")
    return "; ".join(lines)


def parse_probe_output(stdout: str, services: list[dict[str, str]]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    mem_match = re.search(r"__MEMINFO_START__\n(.*?)__MEMINFO_END__", stdout, re.S)
    mem = parse_meminfo(mem_match.group(1)) if mem_match else {"parsed": False}

    svc_match = re.search(r"__SERVICES_START__\n(.*?)__SERVICES_END__", stdout, re.S)
    status_map: dict[str, str] = {}
    if svc_match:
        for line in svc_match.group(1).splitlines():
            if "=" in line:
                k, v = line.split("=", 1)
                status_map[k.strip()] = v.strip()

    out_services: list[dict[str, Any]] = []
    for svc in services:
        out_services.append(
            {
                "name": svc["name"],
                "kind": svc["kind"],
                "status": status_map.get(svc["name"], "unknown"),
                "do_not_touch": True,
                "reason": svc["reason"],
            }
        )
    return mem, out_services


def inspect_local_service(name: str) -> str:
    safe_name = validate_safe_token(name, "protected_service.name")
    last_sys: str | None = None
    for cmd_prefix, label in (
        (["systemctl", "is-active", "--", safe_name], "systemd"),
        (["systemctl", "--user", "is-active", "--", safe_name], "systemd-user"),
    ):
        try:
            proc = subprocess.run(cmd_prefix, capture_output=True, text=True, timeout=5, check=False)
            val = (proc.stdout or "").strip()
            if val and val not in {"unknown", "inactive"}:
                return f"{label}:{val}"
            if label == "systemd" and val:
                last_sys = f"{label}:{val}"
        except OSError:
            pass
    try:
        proc = subprocess.run(["pgrep", "-x", "--", safe_name], capture_output=True, text=True, timeout=5, check=False)
        if proc.returncode == 0:
            return "process:running"
    except OSError:
        pass
    return last_sys or "unknown"


def run_preflight(
    host_key: str,
    inventory_path: str | None,
    timeout: int = 8,
    strict_inventory: bool = False,
) -> tuple[dict[str, Any], int]:
    validate_safe_token(host_key, "host")
    inv, inv_path, warnings = load_inventory(inventory_path)
    host_cfg: dict[str, Any] = {}
    inventory_host_found = False

    if inv is not None:
        hosts = inv.get("hosts", {})
        if host_key in hosts and isinstance(hosts[host_key], dict):
            host_cfg = hosts[host_key]
            inventory_host_found = True
        else:
            available = sorted(hosts.keys())
            msg = f"Host {host_key!r} no está definido en {inv_path}. Disponibles: {available}."
            if strict_inventory:
                return (
                    {
                        "ok": False,
                        "mode": "preflight",
                        "host": host_key,
                        "inventory_path": str(inv_path),
                        "error": msg,
                        "warnings": warnings,
                    },
                    1,
                )
            warnings.append(msg)
    elif strict_inventory:
        return (
            {
                "ok": False,
                "mode": "preflight",
                "host": host_key,
                "inventory_path": str(inv_path),
                "error": f"Inventario requerido no encontrado en {inv_path}.",
                "warnings": warnings,
            },
            1,
        )

    is_local = bool(host_cfg.get("local", False)) or host_key in {"localhost", "local"}
    ssh_alias = str(host_cfg.get("ssh_alias") or host_key)
    validate_safe_token(ssh_alias, "ssh_alias")
    protected = normalize_protected_services(host_cfg.get("protected_services", []))
    budget_gb = host_cfg.get("ram_budget_gb")
    warn_pct = float(host_cfg.get("ram_warn_used_pct", 80.0))

    result: dict[str, Any] = {
        "ok": True,
        "mode": "preflight",
        "host": host_key,
        "ssh_alias": ssh_alias,
        "local": is_local,
        "inventory_path": str(inv_path),
        "inventory_host_found": inventory_host_found,
        "ssh_batchmode_ok": True if is_local else False,
        "ram": {},
        "protected_services": [],
        "zero_trust": host_cfg.get("zero_trust", {}),
        "nas_mounts": host_cfg.get("nas_mounts", []),
        "telemetry": host_cfg.get("telemetry", {}),
        "warnings": warnings,
    }

    if is_local:
        mem_path = Path("/proc/meminfo")
        mem_raw = mem_path.read_text(encoding="utf-8") if mem_path.is_file() else ""
        mem = parse_meminfo(mem_raw)
        result["ram"] = evaluate_ram(mem, budget_gb, warn_pct)
        result["warnings"].extend(result["ram"].get("warnings", []))
        result["protected_services"] = [
            {
                "name": s["name"],
                "kind": s["kind"],
                "status": inspect_local_service(s["name"]),
                "do_not_touch": True,
                "reason": s["reason"],
            }
            for s in protected
        ]
        return result, 0

    probe_cmd = build_remote_probe_script(protected)
    ssh_cmd = [
        "ssh",
        "-o",
        "BatchMode=yes",
        "-o",
        "NumberOfPasswordPrompts=0",
        "-o",
        f"ConnectTimeout={int(timeout)}",
        "--",
        ssh_alias,
        probe_cmd,
    ]
    try:
        proc = subprocess.run(
            ssh_cmd,
            capture_output=True,
            text=True,
            timeout=timeout + 5,
            check=False,
        )
    except FileNotFoundError:
        result["ok"] = False
        result["error"] = "No se encontró el binario 'ssh' en PATH."
        return result, 1
    except subprocess.TimeoutExpired:
        result["ok"] = False
        result["error"] = f"Tiempo de espera agotado conectando por SSH (BatchMode) a {ssh_alias!r}."
        return result, 1

    if proc.returncode != 0:
        result["ok"] = False
        result["ssh_batchmode_ok"] = False
        stderr_clean = (proc.stderr or "").strip().splitlines()
        result["error"] = (
            f"SSH BatchMode sin contraseña falló contra {ssh_alias!r} (rc={proc.returncode}). "
            "Configura alias y clave SSH en ~/.ssh/config; nunca uses contraseñas en claro."
        )
        if stderr_clean:
            result["ssh_stderr"] = stderr_clean[-1][:300]
        return result, 1

    result["ssh_batchmode_ok"] = True
    mem, svc_statuses = parse_probe_output(proc.stdout or "", protected)
    result["ram"] = evaluate_ram(mem, budget_gb, warn_pct)
    result["warnings"].extend(result["ram"].get("warnings", []))
    result["protected_services"] = svc_statuses
    return result, 0


def parse_header_expectation(raw: str) -> tuple[str, str]:
    if "=" not in raw:
        raise ValueError(f"--expect-header requiere formato 'Nombre=valor' (recibido: {raw!r})")
    name, val = raw.split("=", 1)
    name = name.strip().lower()
    if not name:
        raise ValueError(f"Nombre de cabecera vacío en --expect-header {raw!r}")
    return name, val.strip()


def validate_http_url(url: str) -> str:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError(f"URL inválida (solo http/https permitidos): {url!r}")
    return url


def run_postdeploy(
    url: str,
    expect_texts: list[str],
    expect_headers: list[str],
    timeout: int = 10,
    telemetry_url: str | None = None,
) -> tuple[dict[str, Any], int]:
    validate_http_url(url)
    parsed_headers = [parse_header_expectation(h) for h in expect_headers]
    if telemetry_url:
        validate_http_url(telemetry_url)

    checks: list[dict[str, Any]] = []
    warnings: list[str] = []
    result: dict[str, Any] = {
        "ok": True,
        "mode": "postdeploy",
        "url": url,
        "status": None,
        "final_url": None,
        "cache_headers": {},
        "checks": checks,
        "warnings": warnings,
    }

    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "homelab-verify/1.0",
            "Accept": "*/*",
        },
        method="GET",
    )

    body = ""
    headers_lower: dict[str, str] = {}
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            status = int(resp.status)
            result["status"] = status
            result["final_url"] = resp.geturl()
            raw_bytes = resp.read(2 * 1024 * 1024)
            body = raw_bytes.decode("utf-8", errors="replace")
            for k, v in resp.headers.items():
                lk = k.lower()
                headers_lower[lk] = f"{headers_lower[lk]}, {v}" if lk in headers_lower else v
    except urllib.error.HTTPError as exc:
        result["status"] = int(exc.code)
        result["final_url"] = exc.geturl()
        for k, v in exc.headers.items():
            lk = k.lower()
            headers_lower[lk] = f"{headers_lower[lk]}, {v}" if lk in headers_lower else v
        result["ok"] = False
        checks.append(
            {
                "name": "http_status_2xx",
                "ok": False,
                "detail": f"HTTP {exc.code} ({exc.reason})",
            }
        )
        return result, 1
    except (urllib.error.URLError, TimeoutError, socket.timeout, OSError) as exc:
        result["ok"] = False
        checks.append(
            {
                "name": "http_reachable",
                "ok": False,
                "detail": f"Error de red: {exc}",
            }
        )
        return result, 1

    status_ok = 200 <= (result["status"] or 0) < 300
    checks.append(
        {
            "name": "http_status_2xx",
            "ok": status_ok,
            "detail": f"HTTP {result['status']}",
        }
    )
    if not status_ok:
        result["ok"] = False

    cache_headers = {k: headers_lower[k] for k in CACHE_HEADER_NAMES if k in headers_lower}
    result["cache_headers"] = cache_headers
    if not cache_headers:
        warnings.append("La respuesta no incluye cabeceras de caché (Cache-Control / ETag).")
    elif cache_headers.get("cf-cache-status", "").upper() == "HIT":
        age = cache_headers.get("age", "?")
        warnings.append(
            f"Respuesta servida desde caché CDN (CF-Cache-Status: HIT, Age: {age}s). "
            "Confirma que el marcador de versión corresponde al despliegue nuevo."
        )

    for expected in expect_texts:
        found = expected in body
        checks.append(
            {
                "name": "expect_text",
                "expected": expected,
                "ok": found,
                "detail": "encontrado" if found else "no encontrado en la respuesta viva",
            }
        )
        if not found:
            result["ok"] = False

    for hname, hval in parsed_headers:
        actual = headers_lower.get(hname)
        if actual is None:
            passed = False
            detail = f"cabecera {hname!r} ausente"
        elif hval == "":
            passed = True
            detail = f"presente ({actual})"
        else:
            passed = hval.lower() in actual.lower()
            detail = f"{actual!r}" if passed else f"esperado {hval!r} en {actual!r}"
        checks.append(
            {
                "name": "expect_header",
                "header": hname,
                "expected": hval,
                "ok": passed,
                "detail": detail,
            }
        )
        if not passed:
            result["ok"] = False

    if telemetry_url:
        t_req = urllib.request.Request(
            telemetry_url,
            headers={"User-Agent": "homelab-verify/1.0"},
            method="GET",
        )
        try:
            with urllib.request.urlopen(t_req, timeout=timeout) as tresp:
                t_status = int(tresp.status)
                t_ok = 200 <= t_status < 400
                result["telemetry"] = {"url": telemetry_url, "status": t_status, "ok": t_ok}
        except urllib.error.HTTPError as exc:
            # 401/403 behind Zero Trust or auth still proves endpoint is up
            t_ok = exc.code in {401, 403}
            result["telemetry"] = {
                "url": telemetry_url,
                "status": int(exc.code),
                "ok": t_ok,
                "note": "protegido por autenticación" if t_ok else str(exc.reason),
            }
        except (urllib.error.URLError, TimeoutError, socket.timeout, OSError) as exc:
            result["telemetry"] = {"url": telemetry_url, "ok": False, "error": str(exc)}
            t_ok = False
        checks.append(
            {
                "name": "telemetry_reachable",
                "ok": t_ok,
                "detail": f"{telemetry_url} -> {result['telemetry'].get('status', result['telemetry'].get('error'))}",
            }
        )
        if not t_ok:
            result["ok"] = False

    return result, (0 if result["ok"] else 1)


def run_self_test(as_json: bool = False) -> int:
    """Offline deterministic tests for inventory loading, parsing, safety guards, and HTTP verification."""
    passed: list[str] = []

    # 1. Public template loads cleanly and has zero private strings or secrets
    template_path = Path(__file__).resolve().parents[1] / "resources" / "inventory.template.json"
    assert template_path.is_file(), f"Falta plantilla en {template_path}"
    inv, _, warns = load_inventory(str(template_path))
    assert inv is not None and "homelab" in inv["hosts"]
    assert not any("secreto" in w.lower() or "token" in w.lower() for w in warns), f"Falso positivo de secreto: {warns}"
    raw_tpl = template_path.read_text(encoding="utf-8")
    private_ip_re = re.compile(r"\b(?:192\.168\.|10\.|172\.(?:1[6-9]|2\d|3[01])\.)\d+")
    assert not private_ip_re.search(raw_tpl), "IP privada RFC 1918 encontrada en plantilla pública"
    assert "192.0.2.10" in raw_tpl, "La plantilla debe usar IPs de ejemplo RFC 5737"
    passed.append("template_public_safe")

    # 2. Inventory secret hygiene detector
    secret_hits = scan_inventory_for_secrets(
        {"hosts": {"h": {"ssh_password": "plain", "note": "hf_abcdefghijk123456"}}}
    )
    assert len(secret_hits) == 2, f"Se esperaban 2 hallazgos de secretos, obtenidos: {secret_hits}"
    passed.append("secret_hygiene_scan")

    # 3. Safe token validation rejects option injection and shell metacharacters
    assert validate_safe_token("homelab-01.local", "host") == "homelab-01.local"
    for bad in ("-oProxyCommand=id", "host;rm -rf /", "", "bad host"):
        try:
            validate_safe_token(bad, "host")
            raise AssertionError(f"Debió rechazar {bad!r}")
        except ValueError:
            pass
    passed.append("token_sanitization")

    # 4. /proc/meminfo parser & RAM budget evaluator
    sample_mem = (
        "MemTotal:       16384000 kB\n"
        "MemFree:         2000000 kB\n"
        "MemAvailable:    2048000 kB\n"
    )
    mem = parse_meminfo(sample_mem)
    assert mem["parsed"] is True
    assert mem["total_mb"] == 16000.0
    assert mem["used_pct"] == 87.5
    eval_mem = evaluate_ram(mem, budget_gb=16, warn_pct=80.0)
    assert len(eval_mem["warnings"]) == 1
    passed.append("meminfo_and_ram_budget")

    # 5. Probe parser extracts RAM and protected service states
    sample_probe = (
        "__MEMINFO_START__\n"
        + sample_mem
        + "__MEMINFO_END__\n"
        "__SERVICES_START__\n"
        "critical-daemon=systemd:active\n"
        "__SERVICES_END__\n"
    )
    pmem, psvcs = parse_probe_output(
        sample_probe,
        [{"name": "critical-daemon", "kind": "systemd", "reason": "core"}],
    )
    assert pmem["parsed"] is True
    assert psvcs[0]["status"] == "systemd:active" and psvcs[0]["do_not_touch"] is True
    passed.append("probe_output_parser")

    # 6. Inventory precedence (--inventory > HOMELAB_INVENTORY > default)
    with tempfile.TemporaryDirectory() as td:
        p1 = Path(td) / "a.json"
        p2 = Path(td) / "b.json"
        p1.write_text(json.dumps({"hosts": {}}), encoding="utf-8")
        p2.write_text(json.dumps({"hosts": {}}), encoding="utf-8")
        old_env = os.environ.get("HOMELAB_INVENTORY")
        try:
            os.environ["HOMELAB_INVENTORY"] = str(p2)
            rp1, ex1 = resolve_inventory_path(str(p1))
            assert rp1 == p1 and ex1 is True
            rp2, ex2 = resolve_inventory_path(None)
            assert rp2 == p2 and ex2 is True
        finally:
            if old_env is None:
                os.environ.pop("HOMELAB_INVENTORY", None)
            else:
                os.environ["HOMELAB_INVENTORY"] = old_env
    passed.append("inventory_precedence")

    # 7. Live postdeploy verification against local ephemeral HTTP server
    class _Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return

        def do_GET(self) -> None:  # noqa: N802
            if self.path == "/ok":
                body = b"<html><body>App build commit=a1b2c3d</body></html>"
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Cache-Control", "no-cache, must-revalidate")
                self.send_header("ETag", '"v2-a1b2c3d"')
                self.send_header("X-Release", "2026.12.27")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            elif self.path == "/health":
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b"ok")
            else:
                self.send_response(500)
                self.end_headers()
                self.wfile.write(b"boom")

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        base = f"http://127.0.0.1:{port}"
        res_ok, rc_ok = run_postdeploy(
            f"{base}/ok",
            expect_texts=["commit=a1b2c3d"],
            expect_headers=["cache-control=no-cache", "x-release=2026.12.27"],
            timeout=5,
            telemetry_url=f"{base}/health",
        )
        assert rc_ok == 0 and res_ok["ok"] is True, f"postdeploy ok falló: {res_ok}"

        res_stale, rc_stale = run_postdeploy(
            f"{base}/ok",
            expect_texts=["commit=deadbeef"],
            expect_headers=[],
            timeout=5,
        )
        assert rc_stale == 1 and res_stale["ok"] is False

        res_hdr, rc_hdr = run_postdeploy(
            f"{base}/ok",
            expect_texts=[],
            expect_headers=["cache-control=immutable"],
            timeout=5,
        )
        assert rc_hdr == 1 and res_hdr["ok"] is False

        res_500, rc_500 = run_postdeploy(f"{base}/fail", [], [], timeout=5)
        assert rc_500 == 1 and res_500["status"] == 500
    finally:
        server.shutdown()
        server.server_close()

    try:
        validate_http_url("file:///etc/passwd")
        raise AssertionError("Debió rechazar file://")
    except ValueError:
        pass
    passed.append("postdeploy_http_checks")

    # 8. inspect_local_service preserves systemd:inactive across second loop iteration
    from unittest.mock import patch

    def _cp(stdout: str = "", rc: int = 0) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(args=[], returncode=rc, stdout=stdout, stderr="")

    with patch.object(
        subprocess,
        "run",
        side_effect=[_cp("inactive\n", 3), _cp("inactive\n", 3), _cp("", 1)],
    ):
        st = inspect_local_service("demo-daemon")
        assert st == "systemd:inactive", f"Esperado systemd:inactive, obtenido {st!r}"

    with patch.object(
        subprocess,
        "run",
        side_effect=[_cp("inactive\n", 3), _cp("active\n", 0)],
    ):
        st = inspect_local_service("demo-daemon")
        assert st == "systemd-user:active", f"Esperado systemd-user:active, obtenido {st!r}"

    with patch.object(
        subprocess,
        "run",
        side_effect=[_cp("inactive\n", 3), OSError("no user bus"), _cp("1234\n", 0)],
    ):
        st = inspect_local_service("demo-daemon")
        assert st == "process:running", f"Esperado process:running, obtenido {st!r}"

    with patch.object(
        subprocess,
        "run",
        side_effect=[OSError("no systemctl"), OSError("no systemctl"), _cp("", 1)],
    ):
        st = inspect_local_service("demo-daemon")
        assert st == "unknown", f"Esperado unknown, obtenido {st!r}"
    passed.append("inspect_local_service_fallback")

    summary = {"ok": True, "mode": "self-test", "tests_passed": passed, "count": len(passed)}
    if as_json:
        print(json.dumps(summary, ensure_ascii=False, indent=2))
    else:
        print(f"OK: {len(passed)} self-tests passed ({', '.join(passed)})")
    return 0


def format_human(data: dict[str, Any]) -> str:
    mode = data.get("mode")
    lines: list[str] = []
    if mode == "preflight":
        status = "OK" if data.get("ok") else "FAIL"
        lines.append(f"[{status}] preflight host={data.get('host')} (ssh_alias={data.get('ssh_alias')}, local={data.get('local')})")
        lines.append(f"  inventario: {data.get('inventory_path')} (host_encontrado={data.get('inventory_host_found')})")
        if data.get("error"):
            lines.append(f"  error: {data['error']}")
        ram = data.get("ram") or {}
        if ram.get("parsed"):
            lines.append(
                f"  RAM: {ram['used_mb']} / {ram['total_mb']} MiB ({ram['used_pct']}% usado, "
                f"disponible {ram['available_mb']} MiB, presupuesto {ram.get('budget_gb')} GiB)"
            )
        svcs = data.get("protected_services") or []
        if svcs:
            lines.append("  servicios protegidos (NO TOCAR sin confirmación):")
            for s in svcs:
                reason = f" ({s['reason']})" if s.get("reason") else ""
                lines.append(f"    - {s['name']} [{s['kind']}]: {s['status']}{reason}")
        zt = data.get("zero_trust") or {}
        if zt.get("enabled"):
            lines.append(
                f"  Zero Trust: {zt.get('provider', 'activo')} "
                f"(dominios={zt.get('domains', [])}, skip_redundant_app_auth={zt.get('skip_redundant_app_auth')})"
            )
        for nm in data.get("nas_mounts") or []:
            lines.append(
                f"  NAS: {nm.get('host')} ({nm.get('protocol', 'smb')}) "
                f"spindown_safe={nm.get('spindown_safe')} avoid_polling={nm.get('avoid_polling')}"
            )
    elif mode == "postdeploy":
        status = "OK" if data.get("ok") else "FAIL"
        lines.append(f"[{status}] postdeploy {data.get('url')} -> HTTP {data.get('status')}")
        if data.get("cache_headers"):
            hdrs = ", ".join(f"{k}={v}" for k, v in data["cache_headers"].items())
            lines.append(f"  cache: {hdrs}")
        for chk in data.get("checks") or []:
            mark = "OK" if chk.get("ok") else "FAIL"
            lines.append(f"  [{mark}] {chk.get('name')}: {chk.get('detail')}")
    for w in data.get("warnings") or []:
        lines.append(f"  AVISO: {w}")
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--json", dest="json_out", action="store_true", default=argparse.SUPPRESS, help="Salida estructurada en JSON")
    common.add_argument("--inventory", dest="inventory", default=argparse.SUPPRESS, help="Ruta al inventario privado JSON")

    parser = argparse.ArgumentParser(
        description="Verificación read-only pre-flight y post-deploy para homelab-ops.",
    )
    parser.add_argument("--json", dest="json_out", action="store_true", default=False, help="Salida estructurada en JSON")
    parser.add_argument("--inventory", dest="inventory", default=None, help="Ruta al inventario privado JSON")
    parser.add_argument("--self-test", action="store_true", help="Ejecuta pruebas deterministas offline")

    sub = parser.add_subparsers(dest="command")

    p_pre = sub.add_parser("preflight", parents=[common], help="Comprobación read-only de SSH BatchMode, RAM y servicios protegidos")
    p_pre.add_argument("--host", required=True, help="Clave del host en el inventario o alias SSH")
    p_pre.add_argument("--timeout", type=int, default=8, help="Timeout SSH en segundos (default: 8)")
    p_pre.add_argument("--strict-inventory", action="store_true", help="Fallar si el host no existe en el inventario")

    p_post = sub.add_parser("postdeploy", parents=[common], help="Verifica HTTP 2xx en vivo, caché y marcadores de versión/commit")
    p_post.add_argument("--url", required=True, help="URL pública o local a verificar")
    p_post.add_argument("--expect-text", action="append", default=[], help="Texto o hash de commit esperado en el cuerpo (repetible)")
    p_post.add_argument("--expect-header", action="append", default=[], help="Cabecera esperada con formato Nombre=valor (repetible)")
    p_post.add_argument("--telemetry-url", default=None, help="URL opcional de telemetría (p. ej. SigNoz) a verificar")
    p_post.add_argument("--timeout", type=int, default=10, help="Timeout HTTP en segundos (default: 10)")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.self_test:
        return run_self_test(as_json=bool(args.json_out))

    if not args.command:
        parser.print_help()
        return 2

    try:
        if args.command == "preflight":
            data, rc = run_preflight(
                host_key=args.host,
                inventory_path=args.inventory,
                timeout=args.timeout,
                strict_inventory=args.strict_inventory,
            )
        elif args.command == "postdeploy":
            data, rc = run_postdeploy(
                url=args.url,
                expect_texts=args.expect_text,
                expect_headers=args.expect_header,
                timeout=args.timeout,
                telemetry_url=args.telemetry_url,
            )
        else:
            parser.print_help()
            return 2
    except (ValueError, FileNotFoundError) as exc:
        err = {"ok": False, "mode": args.command, "error": str(exc)}
        if args.json_out:
            print(json.dumps(err, ensure_ascii=False, indent=2))
        else:
            print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    if args.json_out:
        print(json.dumps(data, ensure_ascii=False, indent=2))
    else:
        print(format_human(data))
    return rc


if __name__ == "__main__":
    sys.exit(main())
