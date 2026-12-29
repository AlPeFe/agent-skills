#!/usr/bin/env python3
"""Stop verification gate dual para Antigravity (T3 Code) y Claude Code (Hook H1).

Al intentar cerrar un turno, valida de forma determinista:
1. Que los archivos .md modificados pasen unslop (check_slop.py), omitiendo skills/unslop/SKILL.md.
2. Que los archivos UI modificados pasen check_ui_slop.py, omitiendo skills/draw-style/.
3. De forma estrictamente OPT-IN (checkBrand: true en .agent-verify.json o BRAND_CHECK=1),
   ejecuta check_brand.py sobre los archivos UI modificados.
4. Si existe .agent-verify.json en la raíz del proyecto, ejecuta sus comandos
   de verificación y devuelve el error al agente si fallan.

Incluye guardia contra bucles infinitos (continuationActive / stop_hook_active).
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[2]
_HOME_SKILLS = Path.home() / ".agents" / "skills"


def _resolve_skill_script(skill: str, script: str) -> Path:
    local = _REPO_ROOT / "skills" / skill / "scripts" / script
    if local.is_file():
        return local
    return _HOME_SKILLS / skill / "scripts" / script


SLOP_SCRIPT = _resolve_skill_script("unslop", "check_slop.py")
UI_SLOP_SCRIPT = _resolve_skill_script("ui-unslop", "check_ui_slop.py")
BRAND_SCRIPT = _resolve_skill_script("brand-guidelines", "check_brand.py")

UI_EXTENSIONS = {
    ".html",
    ".css",
    ".scss",
    ".jsx",
    ".tsx",
    ".razor",
    ".vue",
    ".svelte",
    ".astro",
}

SKIP_DIRS = {
    "node_modules",
    "dist",
    "build",
    "target",
    ".venv",
    "venv",
    "bin",
    "obj",
    "__pycache__",
}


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


def parse_porcelain_z(raw_output: str) -> list[str]:
    """Parsea la salida de `git status --porcelain -z` (sin comillas ni truncado UTF-8)."""
    if not raw_output:
        return []
    entries = raw_output.split("\0")
    paths: list[str] = []
    i = 0
    while i < len(entries):
        item = entries[i]
        i += 1
        if len(item) < 4:
            continue
        status = item[:2]
        rel = item[3:]
        # En renombres/copias (-z), git emite NEW_PATH\0OLD_PATH\0
        if status[0] in {"R", "C"} or status[1] in {"R", "C"}:
            i += 1
        if "D" in status:
            continue
        if rel:
            paths.append(rel)
    return paths


def changed_files(cwd: Path) -> list[Path]:
    try:
        proc = subprocess.run(
            ["git", "status", "--porcelain", "-z"],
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
    for rel in parse_porcelain_z(proc.stdout):
        p = cwd / rel
        if not p.is_file():
            continue
        if any(part in SKIP_DIRS for part in p.parts):
            continue
        files.append(p)
    return files


def _is_unslop_skill_doc(path: Path, cwd: Path) -> bool:
    try:
        rel_posix = path.resolve().relative_to(cwd.resolve()).as_posix()
    except ValueError:
        rel_posix = path.as_posix()
    return rel_posix == "skills/unslop/SKILL.md" or rel_posix.endswith("/skills/unslop/SKILL.md")


def _is_draw_style_path(path: Path, cwd: Path) -> bool:
    try:
        rel_posix = path.resolve().relative_to(cwd.resolve()).as_posix()
    except ValueError:
        rel_posix = path.as_posix()
    return rel_posix.startswith("skills/draw-style/") or "/skills/draw-style/" in rel_posix


def load_verify_config(cwd: Path) -> tuple[dict, str | None]:
    cfg_path = cwd / ".agent-verify.json"
    if not cfg_path.is_file():
        return {}, None
    try:
        data = json.loads(cfg_path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return {}, "Error en .agent-verify.json: debe ser un objeto JSON."
        return data, None
    except (OSError, json.JSONDecodeError) as exc:
        return {}, f"Error en .agent-verify.json: {exc}"


def run_slop_check(cwd: Path, modified: list[Path]) -> list[str]:
    if not SLOP_SCRIPT.is_file():
        return []
    md_files = [p for p in modified if p.suffix.lower() == ".md" and not _is_unslop_skill_doc(p, cwd)]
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


def run_ui_slop_check(cwd: Path, modified: list[Path]) -> list[str]:
    if not UI_SLOP_SCRIPT.is_file():
        return []
    ui_files = [
        p
        for p in modified
        if p.suffix.lower() in UI_EXTENSIONS and not _is_draw_style_path(p, cwd)
    ]
    if not ui_files:
        return []
    try:
        proc = subprocess.run(
            [sys.executable, str(UI_SLOP_SCRIPT), *[str(f) for f in ui_files]],
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return []
    if proc.returncode != 0 and (proc.stdout.strip() or proc.stderr.strip()):
        out = (proc.stdout or proc.stderr).strip().splitlines()[:10]
        return ["Hallazgos de ui-unslop en archivos UI modificados:\n" + "\n".join(out)]
    return []


def _find_brand_tokens(cwd: Path, cfg: dict) -> Path | None:
    custom = cfg.get("brandTokens")
    if isinstance(custom, str) and custom.strip():
        p = Path(custom).expanduser()
        return p if p.is_absolute() else (cwd / p)
    for rel in ("tokens.json", "brand/tokens.json", "design/tokens.json", "src/tokens.json"):
        cand = cwd / rel
        if cand.is_file():
            return cand
    return None


def run_brand_check_opt_in(cwd: Path, modified: list[Path], cfg: dict) -> list[str]:
    enabled = (cfg.get("checkBrand") is True) or (os.environ.get("BRAND_CHECK") == "1")
    if not enabled or not BRAND_SCRIPT.is_file():
        return []

    ui_files = [
        p
        for p in modified
        if p.suffix.lower() in UI_EXTENSIONS and not _is_draw_style_path(p, cwd)
    ]
    if not ui_files:
        return []

    tokens = _find_brand_tokens(cwd, cfg)
    if not tokens or not tokens.is_file():
        if cfg.get("brandTokens"):
            return [f"checkBrand activo pero falta tokens.json en: {cfg.get('brandTokens')}"]
        return []

    try:
        proc = subprocess.run(
            [sys.executable, str(BRAND_SCRIPT), "--tokens", str(tokens), *[str(f) for f in ui_files]],
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return []

    if proc.returncode != 0 and (proc.stdout.strip() or proc.stderr.strip()):
        out = (proc.stdout or proc.stderr).strip().splitlines()[:10]
        return ["Hallazgos de brand-guidelines (opt-in):\n" + "\n".join(out)]
    return []


def run_project_verify(cwd: Path, cfg: dict) -> list[str]:
    commands = cfg.get("commands") or []
    timeout = int(cfg.get("timeout", 90))
    failures: list[str] = []

    for cmd in commands:
        if not isinstance(cmd, str) or not cmd.strip():
            continue
        try:
            proc = subprocess.run(
                ["sh", "-c", cmd],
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


def evaluate_stop(cwd: Path) -> list[str]:
    cfg, cfg_err = load_verify_config(cwd)
    if cfg_err:
        return [cfg_err]
    modified = changed_files(cwd)
    failures: list[str] = []
    failures.extend(run_slop_check(cwd, modified))
    failures.extend(run_ui_slop_check(cwd, modified))
    failures.extend(run_brand_check_opt_in(cwd, modified, cfg))
    failures.extend(run_project_verify(cwd, cfg))
    return failures


def run_self_test() -> int:
    errors: list[str] = []

    def expect(name: str, cond: bool, detail: str = "") -> None:
        if not cond:
            errors.append(f"{name}: {detail}")

    # 1. parse_porcelain_z con espacios, UTF-8, renombres y borrados
    sample_z = " M docs/guía rápida.md\0R  nuevo nombre.md\0viejo nombre.md\0 D borrado.md\0?? notas.md\0"
    parsed = parse_porcelain_z(sample_z)
    expect(
        "porcelain_z",
        parsed == ["docs/guía rápida.md", "nuevo nombre.md", "notas.md"],
        f"obtuvo {parsed}",
    )

    with tempfile.TemporaryDirectory() as td:
        repo = Path(td)
        subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
        subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=repo, check=True)
        subprocess.run(["git", "config", "user.name", "Test"], cwd=repo, check=True)

        # 2. Omitir skills/unslop/SKILL.md aunque contenga ejemplos de slop
        unslop_md = repo / "skills" / "unslop" / "SKILL.md"
        unslop_md.parent.mkdir(parents=True)
        unslop_md.write_text("Cabe destacar que esto es fundamental — sin lugar a dudas.\n", encoding="utf-8")
        expect("skip_unslop_skill", evaluate_stop(repo) == [], f"falló: {evaluate_stop(repo)}")

        # 3. Detectar slop en .md normal con espacios y acento
        bad_md = repo / "guía rápida.md"
        bad_md.write_text("Cabe destacar que esto es fundamental — sin lugar a dudas.\n", encoding="utf-8")
        res_md = evaluate_stop(repo)
        expect("detect_md_slop", any("unslop" in f for f in res_md), f"obtuvo {res_md}")
        bad_md.unlink()

        # 4. Omitir skills/draw-style/ en ui-unslop
        draw_css = repo / "skills" / "draw-style" / "assets" / "draw.css"
        draw_css.parent.mkdir(parents=True)
        draw_css.write_text(".tape { transform: rotate(3deg); }\n", encoding="utf-8")
        expect("skip_draw_style", evaluate_stop(repo) == [], f"falló: {evaluate_stop(repo)}")

        # 5. Detectar ui-slop en archivo UI normal
        bad_ui = repo / "page.html"
        bad_ui.write_text('<div class="card border-l-4 border-l-purple-500">Hola</div>\n', encoding="utf-8")
        res_ui = evaluate_stop(repo)
        expect("detect_ui_slop", any("ui-unslop" in f for f in res_ui), f"obtuvo {res_ui}")
        bad_ui.unlink()

        # 6. Brand check estrictamente opt-in
        tokens = repo / "tokens.json"
        tokens.write_text(json.dumps({"colors": {"light": {"bg": "#FFFFFF", "ink": "#111111"}}}), encoding="utf-8")
        clean_css = repo / "app.css"
        clean_css.write_text(".btn { color: #123456; }\n", encoding="utf-8")

        old_brand_env = os.environ.pop("BRAND_CHECK", None)
        try:
            expect("brand_off_by_default", evaluate_stop(repo) == [], f"corrió sin opt-in: {evaluate_stop(repo)}")

            (repo / ".agent-verify.json").write_text(json.dumps({"checkBrand": True}), encoding="utf-8")
            res_brand = evaluate_stop(repo)
            expect("brand_opt_in_cfg", any("brand-guidelines" in f for f in res_brand), f"obtuvo {res_brand}")

            (repo / ".agent-verify.json").unlink()
            os.environ["BRAND_CHECK"] = "1"
            res_brand_env = evaluate_stop(repo)
            expect("brand_opt_in_env", any("brand-guidelines" in f for f in res_brand_env), f"obtuvo {res_brand_env}")
        finally:
            if old_brand_env is None:
                os.environ.pop("BRAND_CHECK", None)
            else:
                os.environ["BRAND_CHECK"] = old_brand_env

        # 7. continuationActive evita bucles
        expect(
            "continuation_guard",
            is_continuation({"hookEventName": "Stop", "continuationActive": True}, "antigravity"),
            "debe devolver True",
        )

    if errors:
        for e in errors:
            print(f"FAIL: {e}", file=sys.stderr)
        return 1
    print("OK: stop_verify.py self-test superado (porcelain -z, unslop, ui-unslop, brand opt-in).")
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

    protocol = detect_protocol(payload)
    if is_continuation(payload, protocol):
        return emit_stop(protocol)

    cwd_str = payload.get("cwd") or ""
    cwd = Path(cwd_str) if cwd_str else Path.cwd()
    if not cwd.is_dir():
        return emit_stop(protocol)

    failures = evaluate_stop(cwd)
    if failures:
        msg = "Verificación automática fallida antes de cerrar:\n\n" + "\n\n".join(failures)
        return emit_continue(protocol, msg)

    return emit_stop(protocol)


if __name__ == "__main__":
    sys.exit(main())
