#!/usr/bin/env python3
"""Autovalidación determinista del repositorio agent-skills."""

from __future__ import annotations

import json
import py_compile
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LINK_RE = re.compile(r"\[[^\]]+\]\(([^)#]+)\)")


def fail(msg: str, errors: list[str]) -> None:
    errors.append(msg)


def validate_skills(errors: list[str]) -> None:
    skills_dir = ROOT / "skills"
    if not skills_dir.is_dir():
        fail("Falta carpeta skills/", errors)
        return

    found = sorted(p for p in skills_dir.iterdir() if p.is_dir())
    if not found:
        fail("No hay skills en skills/", errors)
        return

    for skill_dir in found:
        skill_md = skill_dir / "SKILL.md"
        if not skill_md.is_file():
            fail(f"{skill_dir.relative_to(ROOT)}: falta SKILL.md", errors)
            continue
        text = skill_md.read_text(encoding="utf-8")
        if not text.startswith("---\n"):
            fail(f"{skill_md.relative_to(ROOT)}: falta frontmatter YAML", errors)
            continue
        end = text.find("\n---\n", 4)
        if end == -1:
            fail(f"{skill_md.relative_to(ROOT)}: frontmatter YAML sin cierre", errors)
            continue
        fm = text[4:end]
        name_m = re.search(r"^name:\s*(\S+)\s*$", fm, re.MULTILINE)
        desc_m = re.search(r"^description:\s*(.+)$", fm, re.MULTILINE)
        if not name_m:
            fail(f"{skill_md.relative_to(ROOT)}: falta campo 'name'", errors)
        elif name_m.group(1) != skill_dir.name:
            fail(
                f"{skill_md.relative_to(ROOT)}: name '{name_m.group(1)}' != carpeta '{skill_dir.name}'",
                errors,
            )
        if not desc_m:
            fail(f"{skill_md.relative_to(ROOT)}: falta campo 'description'", errors)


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
            py_compile.compile(str(pf), doraise=True)
        except py_compile.PyCompileError as exc:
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

    # 3. stop_verify: respeta continuationActive y ejecuta .agent-verify.json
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

        # 4. check_brand: detecta hex fuera de tokens, acepta hex válido
        tokens = ROOT / "skills" / "brand-guidelines" / "references" / "tokens.template.json"
        css_ok = tdir / "ok.css"
        css_ok.write_text(".btn { color: #FFFFFF; background: #3B82F6; }\n", encoding="utf-8")
        p_ok = subprocess.run([sys.executable, str(brand), "--tokens", str(tokens), str(css_ok)], capture_output=True, text=True, check=False)
        if p_ok.returncode != 0:
            fail(f"check_brand falló en CSS válido: {p_ok.stdout}{p_ok.stderr}", errors)

        css_bad = tdir / "bad.css"
        css_bad.write_text(".btn { color: #123456; }\n", encoding="utf-8")
        p_bad = subprocess.run([sys.executable, str(brand), "--tokens", str(tokens), str(css_bad)], capture_output=True, text=True, check=False)
        if p_bad.returncode != 1:
            fail(f"check_brand no detectó hex inválido: rc={p_bad.returncode}", errors)

        # 5. check_slop: detecta slop real
        md_bad = tdir / "bad.md"
        md_bad.write_text("Cabe destacar que esto es fundamental — sin lugar a dudas.\n", encoding="utf-8")
        p_slop = subprocess.run([sys.executable, str(slop), str(md_bad)], capture_output=True, text=True, check=False)
        if p_slop.returncode != 1:
            fail(f"check_slop no detectó texto IA: rc={p_slop.returncode}", errors)


def main() -> int:
    errors: list[str] = []
    validate_skills(errors)
    validate_json_and_python(errors)
    validate_links(errors)
    validate_slop_on_docs(errors)
    validate_runtime_scripts(errors)

    if errors:
        print("FALLOS DE VALIDACIÓN:")
        for e in errors:
            print(f"- {e}")
        return 1

    print("OK: skills, JSON, Python, enlaces, unslop y hooks validados.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
