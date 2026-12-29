#!/usr/bin/env python3
"""Autovalidación determinista v2 del repositorio agent-skills."""

from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

try:
    import yaml  # type: ignore
except ImportError:
    yaml = None

ROOT = Path(__file__).resolve().parents[1]
LINK_RE = re.compile(r"\[[^\]]+\]\(([^)#]+)\)")
MAX_SKILL_MD_BYTES = 20 * 1024  # 20 KB

BINARY_EXTENSIONS = {
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".webp",
    ".ico",
    ".woff",
    ".woff2",
    ".ttf",
    ".otf",
    ".pyc",
    ".pdf",
    ".zip",
    ".gz",
    ".bin",
}

# RFC 1918: 10.0.0.0/8, 172.16.0.0/12, 192.168.0.0/16
RFC1918_RE = re.compile(
    r"(?<![0-9.])("
    r"192\.168\.\d{1,3}\.\d{1,3}|"
    r"10\.\d{1,3}\.\d{1,3}\.\d{1,3}|"
    r"172\.(?:1[6-9]|2\d|3[0-1])\.\d{1,3}\.\d{1,3}"
    r")(?:/(\d{1,2}))?(?![0-9.])"
)

# Permitir solo excepciones explícitas documentadas si hiciera falta (actualmente vacío: cero IPs RFC 1918)
ALLOWED_TEST_RFC1918: dict[str, set[str]] = {}


def fail(msg: str, errors: list[str]) -> None:
    errors.append(msg)


def _valid_ipv4(ip: str) -> bool:
    parts = ip.split(".")
    if len(parts) != 4:
        return False
    return all(p.isdigit() and 0 <= int(p) <= 255 for p in parts)


def parse_frontmatter_strict(fm: str, rel: Path) -> tuple[dict[str, str], list[str]]:
    """Valida YAML frontmatter de forma estricta con o sin PyYAML instalado."""
    fm_errors: list[str] = []
    parsed: dict[str, str] = {}

    # 1. Comprobación determinista sin dependencias (detecta `: ` sin comillas en escalares planos)
    lines = fm.splitlines()
    i = 0
    while i < len(lines):
        raw = lines[i]
        i += 1
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        if raw.startswith("\t"):
            fm_errors.append(f"{rel}: tabulación prohibida en frontmatter YAML (línea {i})")
            continue
        if raw[0] == " ":
            continue

        m = re.match(r"^([A-Za-z0-9_-]+):\s*(.*)$", raw)
        if not m:
            fm_errors.append(f"{rel}: línea YAML inválida en frontmatter: {raw!r}")
            continue

        key, val = m.group(1), m.group(2).strip()

        # Bloque escalar multilínea (> , >- , | , |-)
        if val in {">", ">-", ">+", "|", "|-", "|+"}:
            block_lines: list[str] = []
            while i < len(lines):
                nxt = lines[i]
                if not nxt.strip():
                    block_lines.append("")
                    i += 1
                elif nxt.startswith(" ") or nxt.startswith("\t"):
                    if nxt.startswith("\t"):
                        fm_errors.append(f"{rel}: tabulación prohibida en bloque YAML de '{key}'")
                    block_lines.append(nxt.strip())
                    i += 1
                else:
                    break
            parsed[key] = " ".join(ln for ln in block_lines if ln).strip()
            continue

        # Lista o mapeo anidado sin valor en la misma línea
        if val == "":
            nested_lines: list[str] = []
            while i < len(lines) and (not lines[i].strip() or lines[i].startswith(" ")):
                if lines[i].strip():
                    nested_lines.append(lines[i].strip())
                i += 1
            parsed[key] = "\n".join(nested_lines)
            continue

        # Escalar con comillas
        if val[0] in {"'", '"'}:
            quote = val[0]
            if len(val) < 2 or not val.endswith(quote):
                fm_errors.append(f"{rel}: valor con comillas sin cerrar en '{key}'")
                parsed[key] = val
            else:
                parsed[key] = val[1:-1]
            continue

        # Escalar plano (sin comillas): en YAML un `: ` interno rompe el parser
        if not val.startswith(("[", "{")) and ": " in val:
            fm_errors.append(
                f"{rel}: campo '{key}' contiene ': ' sin comillas ni bloque '>/'|' (YAML inválido)"
            )
        parsed[key] = val

    # 2. Si PyYAML está disponible, confirmar también con yaml.safe_load
    if yaml is not None:
        try:
            loaded = yaml.safe_load(fm)
        except yaml.YAMLError as exc:
            fm_errors.append(f"{rel}: yaml.safe_load falló: {exc}")
        else:
            if not isinstance(loaded, dict):
                fm_errors.append(f"{rel}: frontmatter YAML debe ser un objeto/mapeo")
            else:
                for k, v in loaded.items():
                    if isinstance(k, str) and isinstance(v, (str, int, float, bool)):
                        parsed[k] = str(v).strip()

    return parsed, fm_errors


def validate_skills(errors: list[str]) -> list[str]:
    skills_dir = ROOT / "skills"
    if not skills_dir.is_dir():
        fail("Falta carpeta skills/", errors)
        return []

    found = sorted(p for p in skills_dir.iterdir() if p.is_dir())
    if not found:
        fail("No hay skills en skills/", errors)
        return []

    valid_names: list[str] = []
    for skill_dir in found:
        skill_md = skill_dir / "SKILL.md"
        rel = skill_md.relative_to(ROOT)
        if not skill_md.is_file():
            fail(f"{skill_dir.relative_to(ROOT)}: falta SKILL.md", errors)
            continue

        valid_names.append(skill_dir.name)
        size_bytes = skill_md.stat().st_size
        if size_bytes > MAX_SKILL_MD_BYTES:
            fail(
                f"{rel}: supera el techo de 20 KB ({size_bytes} bytes > {MAX_SKILL_MD_BYTES})",
                errors,
            )

        text = skill_md.read_text(encoding="utf-8")
        if not text.startswith("---\n"):
            fail(f"{rel}: falta frontmatter YAML", errors)
            continue
        end = text.find("\n---\n", 4)
        if end == -1:
            fail(f"{rel}: frontmatter YAML sin cierre", errors)
            continue

        fm = text[4:end]
        parsed, fm_errors = parse_frontmatter_strict(fm, rel)
        errors.extend(fm_errors)

        name_val = parsed.get("name", "").strip()
        desc_val = parsed.get("description", "").strip()
        if not name_val:
            fail(f"{rel}: falta campo 'name'", errors)
        elif name_val != skill_dir.name:
            fail(f"{rel}: name '{name_val}' != carpeta '{skill_dir.name}'", errors)
        if not desc_val:
            fail(f"{rel}: falta campo 'description'", errors)

    return valid_names


def validate_readme_sync(actual_skills: list[str], errors: list[str]) -> None:
    readme_path = ROOT / "README.md"
    if not readme_path.is_file():
        fail("Falta README.md en la raíz", errors)
        return

    text = readme_path.read_text(encoding="utf-8")
    expected_count = len(actual_skills)

    # 1. Tabla de skills en README.md
    table_matches = re.findall(
        r"^\|\s*\[([^\]]+)\]\(skills/([^/]+)/SKILL\.md\)\s*\|",
        text,
        re.MULTILINE,
    )
    table_skills = [folder for _, folder in table_matches]
    if len(table_skills) != expected_count:
        fail(
            f"README.md lista {len(table_skills)} skills en la tabla pero existen {expected_count} en skills/",
            errors,
        )

    missing = sorted(set(actual_skills) - set(table_skills))
    extra = sorted(set(table_skills) - set(actual_skills))
    if missing:
        fail(f"README.md omite skills existentes: {', '.join(missing)}", errors)
    if extra:
        fail(f"README.md referencia skills inexistentes: {', '.join(extra)}", errors)

    # 2. Badge de conteo de skills
    badge_url_m = re.search(r"skills-(\d+)%20portables", text)
    if not badge_url_m:
        fail("README.md: no se encontró el badge 'skills-<N>%20portables'", errors)
    else:
        badge_count = int(badge_url_m.group(1))
        if badge_count != expected_count:
            fail(
                f"README.md: badge indica {badge_count} skills pero hay {expected_count} en skills/",
                errors,
            )

    badge_alt_m = re.search(r'alt="(\d+)\s+skills\s+portables"', text)
    if badge_alt_m and int(badge_alt_m.group(1)) != expected_count:
        fail(
            f"README.md: texto alt del badge indica {badge_alt_m.group(1)} skills pero hay {expected_count}",
            errors,
        )


def validate_no_rfc1918_in_skills(errors: list[str]) -> None:
    skills_dir = ROOT / "skills"
    if not skills_dir.is_dir():
        return

    for path in sorted(skills_dir.rglob("*")):
        if not path.is_file():
            continue
        if "__pycache__" in path.parts or ".git" in path.parts:
            continue
        if path.suffix.lower() in BINARY_EXTENSIONS:
            continue

        rel_posix = path.relative_to(ROOT).as_posix()
        allowed_ips = ALLOWED_TEST_RFC1918.get(rel_posix, set())

        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except (OSError, UnicodeDecodeError):
            continue

        for idx, line in enumerate(lines, start=1):
            for match in RFC1918_RE.finditer(line):
                ip = match.group(1)
                cidr = match.group(2)
                if not _valid_ipv4(ip):
                    continue
                # Permitir bloques CIDR de documentación/redes genéricas (ej. 10.0.0.0/8, 192.168.0.0/16)
                if cidr is not None and ip.endswith(".0"):
                    continue
                if ip in allowed_ips:
                    continue
                fail(
                    f"{rel_posix}:{idx}: IP privada RFC 1918 detectada en repo público ({ip})",
                    errors,
                )


def validate_json_and_python(errors: list[str]) -> None:
    for jf in sorted(ROOT.rglob("*.json")):
        if ".git" in jf.parts:
            continue
        try:
            json.loads(jf.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            fail(f"JSON inválido en {jf.relative_to(ROOT)}: {exc}", errors)

    for pf in sorted(ROOT.rglob("*.py")):
        if ".git" in pf.parts:
            continue
        try:
            compile(pf.read_text(encoding="utf-8"), str(pf), "exec")
        except SyntaxError as exc:
            fail(f"Sintaxis Python inválida en {pf.relative_to(ROOT)}: {exc}", errors)


def validate_links(errors: list[str]) -> None:
    for md in sorted(ROOT.rglob("*.md")):
        if ".git" in md.parts:
            continue
        content = md.read_text(encoding="utf-8")
        in_fence = False
        for idx, line in enumerate(content.splitlines(), start=1):
            if line.strip().startswith("```"):
                in_fence = not in_fence
                continue
            if in_fence:
                continue
            for match in LINK_RE.finditer(line):
                target = match.group(1).strip()
                if target.startswith(("http://", "https://", "mailto:", "#")):
                    continue
                resolved = (md.parent / target).resolve()
                if not resolved.exists():
                    fail(f"{md.relative_to(ROOT)}:{idx}: enlace roto -> {target}", errors)


def validate_slop_on_docs(errors: list[str]) -> None:
    slop_script = ROOT / "skills" / "unslop" / "scripts" / "check_slop.py"
    skip = {ROOT / "skills" / "unslop" / "SKILL.md"}
    docs = [
        str(p)
        for p in sorted(ROOT.rglob("*.md"))
        if ".git" not in p.parts and p not in skip
    ]
    proc = subprocess.run(
        [sys.executable, str(slop_script), *docs],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        fail("check_slop.py detectó patrones en docs del repo:\n" + proc.stdout.strip(), errors)


def validate_script_self_tests(errors: list[str]) -> int:
    candidates = sorted(
        list((ROOT / "skills").glob("*/scripts/*.py"))
        + list((ROOT / "harness" / "scripts").glob("*.py"))
    )
    ran = 0
    for script in candidates:
        try:
            text = script.read_text(encoding="utf-8")
        except OSError:
            continue
        if "--self-test" not in text:
            continue
        ran += 1
        proc = subprocess.run(
            [sys.executable, str(script), "--self-test"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
        if proc.returncode != 0:
            detail = (proc.stderr or proc.stdout or "").strip()
            fail(
                f"{script.relative_to(ROOT)} --self-test falló (rc={proc.returncode}): {detail}",
                errors,
            )
    return ran


def validate_brand_contrast(errors: list[str]) -> None:
    brand = ROOT / "skills" / "brand-guidelines" / "scripts" / "check_brand.py"
    tokens = ROOT / "skills" / "brand-guidelines" / "references" / "tokens.template.json"
    proc = subprocess.run(
        [sys.executable, str(brand), "--tokens", str(tokens), "--check-contrast"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=20,
        check=False,
    )
    if proc.returncode != 0:
        detail = (proc.stdout + "\n" + proc.stderr).strip()
        fail(f"check_brand.py --check-contrast falló (rc={proc.returncode}):\n{detail}", errors)


def run_hook(script: Path, payload: dict) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(script)],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        check=False,
    )


def validate_runtime_scripts(errors: list[str]) -> None:
    guard = ROOT / "harness" / "scripts" / "pre_tool_guard.py"
    stop = ROOT / "harness" / "scripts" / "stop_verify.py"
    prompt_guard = ROOT / "harness" / "scripts" / "prompt_secret_guard.py"
    session_ctx = ROOT / "harness" / "scripts" / "session_context.py"
    brand = ROOT / "skills" / "brand-guidelines" / "scripts" / "check_brand.py"
    slop = ROOT / "skills" / "unslop" / "scripts" / "check_slop.py"

    # 1. pre_tool_guard: Antigravity bloquea .env, permite .env.example
    r = run_hook(guard, {"hookEventName": "PreToolUse", "toolCall": {"name": "read_file", "args": {"Path": "/app/.env.local"}}})
    if r.returncode != 0 or json.loads(r.stdout).get("decision") != "deny":
        fail(f"pre_tool_guard (Antigravity .env) no bloqueó: rc={r.returncode} out={r.stdout}", errors)

    r = run_hook(guard, {"hookEventName": "PreToolUse", "toolCall": {"name": "read_file", "args": {"Path": "/app/.env.example"}}})
    if r.returncode != 0 or json.loads(r.stdout).get("decision") != "allow":
        fail(f"pre_tool_guard (Antigravity .env.example) bloqueó indebidamente: out={r.stdout}", errors)

    # 2. pre_tool_guard: Claude Code bloquea Co-Authored-By, Jira branch, bw get password
    r = run_hook(guard, {"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": "git commit -m 'fix\n\nCo-Authored-By: Claude <noreply@anthropic.com>'"}})
    if r.returncode != 2:
        fail(f"pre_tool_guard (Claude Co-Authored-By) esperaba exit 2, obtuvo {r.returncode}", errors)

    r = run_hook(guard, {"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": "git checkout -b GNET-123-fix-login"}})
    if r.returncode != 2:
        fail(f"pre_tool_guard (Claude Jira branch) esperaba exit 2, obtuvo {r.returncode}", errors)

    r = run_hook(guard, {"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": "ALLOW_JIRA_BRANCH=1 git checkout -b GNET-123-fix-login"}})
    if r.returncode != 0:
        fail(f"pre_tool_guard (ALLOW_JIRA_BRANCH=1) esperaba exit 0, obtuvo {r.returncode}", errors)

    r = run_hook(guard, {"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": "bw get password prod-db"}})
    if r.returncode != 2:
        fail(f"pre_tool_guard (Bitwarden dump) esperaba exit 2, obtuvo {r.returncode}", errors)

    # 3. prompt_secret_guard y session_context: contrato protojson básico
    r = run_hook(prompt_guard, {"hookEventName": "PreInvocation", "invocationNum": 0, "lastUserInput": "Hola"})
    if r.returncode != 0 or json.loads(r.stdout) != {}:
        fail(f"prompt_secret_guard (limpio) esperaba {{}}: rc={r.returncode} out={r.stdout}", errors)

    r = run_hook(session_ctx, {"hookEventName": "SessionStart", "cwd": str(ROOT)})
    if r.returncode != 0 or "injectSteps" not in json.loads(r.stdout):
        fail(f"session_context (Antigravity) sin injectSteps: rc={r.returncode} out={r.stdout}", errors)

    # 4. stop_verify: respeta continuationActive y ejecuta .agent-verify.json
    r = run_hook(stop, {"hookEventName": "Stop", "continuationActive": True, "cwd": str(ROOT)})
    if r.returncode != 0 or json.loads(r.stdout).get("decision") != "stop":
        fail(f"stop_verify (continuationActive) esperaba stop: out={r.stdout}", errors)

    with tempfile.TemporaryDirectory() as td:
        tdir = Path(td)
        (tdir / ".agent-verify.json").write_text(json.dumps({"commands": ["exit 1"]}), encoding="utf-8")
        r = run_hook(stop, {"hookEventName": "Stop", "continuationActive": False, "cwd": str(tdir)})
        if r.returncode != 0 or json.loads(r.stdout).get("decision") != "continue":
            fail(f"stop_verify (.agent-verify fallo Antigravity) esperaba continue: out={r.stdout}", errors)

        r = run_hook(stop, {"hook_event_name": "Stop", "stop_hook_active": False, "cwd": str(tdir)})
        if r.returncode != 2:
            fail(f"stop_verify (.agent-verify fallo Claude) esperaba exit 2, obtuvo {r.returncode}", errors)

        # 5. check_brand: detecta hex fuera de tokens, acepta hex válido
        tokens = ROOT / "skills" / "brand-guidelines" / "references" / "tokens.template.json"
        css_ok = tdir / "ok.css"
        css_ok.write_text(".btn { color: #1E1F1C; background: #2B7DE9; }\n", encoding="utf-8")
        p_ok = subprocess.run([sys.executable, str(brand), "--tokens", str(tokens), str(css_ok)], capture_output=True, text=True, check=False)
        if p_ok.returncode != 0:
            fail(f"check_brand falló en CSS válido: {p_ok.stdout}{p_ok.stderr}", errors)

        css_bad = tdir / "bad.css"
        css_bad.write_text(".btn { color: #123456; }\n", encoding="utf-8")
        p_bad = subprocess.run([sys.executable, str(brand), "--tokens", str(tokens), str(css_bad)], capture_output=True, text=True, check=False)
        if p_bad.returncode != 1:
            fail(f"check_brand no detectó hex inválido: rc={p_bad.returncode}", errors)

        # 6. check_slop: detecta slop real
        md_bad = tdir / "bad.md"
        md_bad.write_text("Cabe destacar que esto es fundamental — sin lugar a dudas.\n", encoding="utf-8")
        p_slop = subprocess.run([sys.executable, str(slop), str(md_bad)], capture_output=True, text=True, check=False)
        if p_slop.returncode != 1:
            fail(f"check_slop no detectó texto IA: rc={p_slop.returncode}", errors)


def main() -> int:
    errors: list[str] = []
    actual_skills = validate_skills(errors)
    validate_readme_sync(actual_skills, errors)
    validate_no_rfc1918_in_skills(errors)
    validate_json_and_python(errors)
    validate_links(errors)
    validate_slop_on_docs(errors)
    self_tests_ran = validate_script_self_tests(errors)
    validate_brand_contrast(errors)
    validate_runtime_scripts(errors)

    if errors:
        print("FALLOS DE VALIDACIÓN:")
        for e in errors:
            print(f"- {e}")
        return 1

    print(
        f"OK: {len(actual_skills)} skills (YAML estricto, <=20KB, README sync, sin RFC1918), "
        f"JSON, Python, enlaces, unslop, contraste brand, {self_tests_ran} self-tests y hooks validados."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
