#!/usr/bin/env python3
"""Validador determinista de preparación de release para product-ship (stdlib only).

Comprueba:
- Presencia de archivo LICENSE y detección de tipo SPDX (incluye MIT-NC y MIT).
- Revisión de README.md con check_slop.py (si está disponible) o chequeo básico integrado.
- Resolución de enlaces relativos Markdown (imágenes y archivos locales).
- Endurecimiento de workflows en .github/workflows/*.yml (acciones fijadas por SHA y permissions:).
- Estado limpio del árbol Git y commit HEAD actual.
- Longitud de borrador para X <= 280 caracteres con cómputo de URLs (23 chars por URL).
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tempfile
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

TCO_URL_LEN = 23
X_MAX_CHARS = 280

URL_RE = re.compile(r"https?://[^\s<>()]+", re.IGNORECASE)
MD_LINK_RE = re.compile(r"!?\[[^\]]*\]\(([^)]+)\)")
USES_RE = re.compile(r"^\s*(?:-\s*)?uses\s*:\s*['\"]?([^'\"#\s]+)['\"]?")
SHA_PIN_RE = re.compile(r"^[0-9a-fA-F]{40}$")
PERMISSIONS_KEY_RE = re.compile(r"^(\s*)permissions\s*:\s*(.*)$")
INLINE_CODE_RE = re.compile(r"`[^`]*`")

LICENSE_CANDIDATES = (
    "LICENSE",
    "LICENSE.md",
    "LICENSE.txt",
    "LICENCE",
    "LICENCE.md",
    "COPYING",
)


@dataclass(frozen=True)
class CheckResult:
    name: str
    status: str  # "pass" | "warn" | "fail" | "skip"
    summary: str
    details: list[str]


def detect_license(repo: Path) -> CheckResult:
    found: Path | None = None
    for name in LICENSE_CANDIDATES:
        candidate = repo / name
        if candidate.is_file():
            found = candidate
            break

    if found is None:
        return CheckResult(
            name="license",
            status="fail",
            summary="Falta archivo LICENSE en la raíz del repositorio.",
            details=["Añade LICENSE con licencia explícita (por ejemplo MIT o MIT-NC)."],
        )

    text = found.read_text(encoding="utf-8", errors="replace")
    low = text.lower()
    spdx = "UNKNOWN"

    if (
        "mit-nc" in low
        or "mit non-commercial" in low
        or "mit noncommercial" in low
        or ("mit license" in low and ("non-commercial" in low or "noncommercial" in low))
    ):
        spdx = "MIT-NC"
    elif "permission is hereby granted, free of charge" in low and "the software is provided \"as is\"" in low:
        spdx = "MIT"
    elif "apache license" in low and "version 2.0" in low:
        spdx = "Apache-2.0"
    elif "gnu affero general public license" in low and "version 3" in low:
        spdx = "AGPL-3.0"
    elif "gnu general public license" in low and "version 3" in low:
        spdx = "GPL-3.0"
    elif "mozilla public license" in low and "2.0" in low:
        spdx = "MPL-2.0"
    elif "redistribution and use in source and binary forms" in low:
        if "neither the name of" in low:
            spdx = "BSD-3-Clause"
        else:
            spdx = "BSD-2-Clause"
    elif "isc license" in low or "permission to use, copy, modify, and/or distribute this software" in low:
        spdx = "ISC"
    elif "this is free and unencumbered software released into the public domain" in low:
        spdx = "Unlicense"

    if spdx == "UNKNOWN":
        return CheckResult(
            name="license",
            status="warn",
            summary=f"Archivo {found.name} encontrado, pero SPDX no reconocido automáticamente.",
            details=[f"file={found.name}", "spdx=UNKNOWN"],
        )

    return CheckResult(
        name="license",
        status="pass",
        summary=f"Licencia detectada: {spdx} ({found.name}).",
        details=[f"file={found.name}", f"spdx={spdx}"],
    )


def find_slop_script(explicit: str | None) -> Path | None:
    if explicit:
        p = Path(explicit).expanduser().resolve()
        return p if p.is_file() else None
    sibling = Path(__file__).resolve().parents[2] / "unslop" / "scripts" / "check_slop.py"
    if sibling.is_file():
        return sibling
    return None


def check_readme_slop(repo: Path, slop_script: Path | None) -> CheckResult:
    readme = repo / "README.md"
    if not readme.is_file():
        return CheckResult(
            name="readme_slop",
            status="fail",
            summary="Falta README.md en la raíz del repositorio.",
            details=["Crea un README.md conciso antes de lanzar."],
        )

    if slop_script is not None:
        proc = subprocess.run(
            [sys.executable, str(slop_script), str(readme)],
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode == 0:
            return CheckResult(
                name="readme_slop",
                status="pass",
                summary="README.md pasó check_slop.py sin hallazgos.",
                details=[f"checker={slop_script.name}"],
            )
        lines = [ln.strip() for ln in (proc.stdout + "\n" + proc.stderr).splitlines() if ln.strip()]
        return CheckResult(
            name="readme_slop",
            status="fail",
            summary=f"check_slop.py encontró {len(lines)} aviso(s) en README.md.",
            details=lines,
        )

    # Fallback básico cuando check_slop.py no está disponible
    issues: list[str] = []
    in_fence = False
    for idx, line in enumerate(readme.read_text(encoding="utf-8", errors="replace").splitlines(), start=1):
        stripped = line.strip()
        if stripped.startswith("```") or stripped.startswith("~~~"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        clean = INLINE_CODE_RE.sub("", line)
        if "—" in clean:
            issues.append(f"README.md:{idx}: raya larga '—' detectada")
    if issues:
        return CheckResult(
            name="readme_slop",
            status="fail",
            summary=f"Chequeo básico detectó {len(issues)} aviso(s) en README.md.",
            details=issues,
        )
    return CheckResult(
        name="readme_slop",
        status="warn",
        summary="README.md sin rayas largas (check_slop.py no encontrado; solo chequeo básico).",
        details=["Usa --slop-script para ejecutar el validador completo de unslop."],
    )


def _extract_link_target(raw_target: str) -> str:
    target = raw_target.strip()
    if target.startswith("<") and ">" in target:
        target = target[1 : target.index(">")].strip()
    else:
        # Eliminar título opcional: path/to/img.png "title"
        parts = target.split(None, 1)
        target = parts[0] if parts else ""
    target = target.split("#", 1)[0].split("?", 1)[0].strip()
    return target


def check_markdown_links(repo: Path) -> CheckResult:
    readme = repo / "README.md"
    if not readme.is_file():
        return CheckResult(
            name="markdown_links",
            status="skip",
            summary="README.md ausente; comprobación de enlaces omitida.",
            details=[],
        )

    broken: list[str] = []
    checked = 0
    in_fence = False
    lines = readme.read_text(encoding="utf-8", errors="replace").splitlines()
    for idx, line in enumerate(lines, start=1):
        stripped = line.strip()
        if stripped.startswith("```") or stripped.startswith("~~~"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        no_code = INLINE_CODE_RE.sub("", line)
        for match in MD_LINK_RE.finditer(no_code):
            raw = match.group(1).strip()
            if raw.startswith(("http://", "https://", "mailto:", "#", "data:", "tel:")):
                continue
            target = _extract_link_target(raw)
            if not target:
                continue
            checked += 1
            resolved = (readme.parent / target).resolve()
            if not resolved.exists():
                broken.append(f"README.md:{idx}: enlace roto -> {target}")

    if broken:
        return CheckResult(
            name="markdown_links",
            status="fail",
            summary=f"{len(broken)} enlace(s) relativo(s) roto(s) en README.md.",
            details=broken,
        )

    return CheckResult(
        name="markdown_links",
        status="pass",
        summary=f"Todos los enlaces relativos en README.md resuelven ({checked} comprobados).",
        details=[f"checked={checked}"],
    )


def check_github_workflows(repo: Path) -> CheckResult:
    wf_dir = repo / ".github" / "workflows"
    if not wf_dir.is_dir():
        return CheckResult(
            name="github_workflows",
            status="skip",
            summary="No existe .github/workflows/; comprobación de Actions omitida.",
            details=[],
        )

    wf_files = sorted(
        p for p in wf_dir.iterdir() if p.is_file() and p.suffix.lower() in {".yml", ".yaml"}
    )
    if not wf_files:
        return CheckResult(
            name="github_workflows",
            status="skip",
            summary="No hay archivos .yml/.yaml en .github/workflows/.",
            details=[],
        )

    issues: list[str] = []
    for wf in wf_files:
        rel = wf.relative_to(repo).as_posix()
        lines = wf.read_text(encoding="utf-8", errors="replace").splitlines()
        has_permissions = False

        for idx, line in enumerate(lines, start=1):
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue

            perm_m = PERMISSIONS_KEY_RE.match(line)
            if perm_m:
                has_permissions = True
                val = perm_m.group(2).strip().lower()
                if val == "write-all":
                    issues.append(f"{rel}:{idx}: 'permissions: write-all' viola mínimo privilegio")

            uses_m = USES_RE.match(line)
            if uses_m:
                ref = uses_m.group(1)
                if ref.startswith("./") or ref.startswith("docker://"):
                    continue
                if "@" not in ref:
                    issues.append(f"{rel}:{idx}: acción sin referencia de versión/SHA ({ref})")
                    continue
                action_name, pin = ref.rsplit("@", 1)
                if not SHA_PIN_RE.match(pin):
                    issues.append(
                        f"{rel}:{idx}: acción sin fijar por SHA de 40 hex ({action_name}@{pin})"
                    )

        if not has_permissions:
            issues.append(f"{rel}: falta declaración explícita de 'permissions:'")

    if issues:
        return CheckResult(
            name="github_workflows",
            status="fail",
            summary=f"{len(issues)} problema(s) de seguridad en workflows de GitHub Actions.",
            details=issues,
        )

    return CheckResult(
        name="github_workflows",
        status="pass",
        summary=f"Workflows endurecidos ({len(wf_files)} archivo(s) con SHA pinning y permissions:).",
        details=[f"workflows={len(wf_files)}"],
    )


def check_git_state(repo: Path, allow_dirty: bool) -> CheckResult:
    try:
        inside = subprocess.run(
            ["git", "rev-parse", "--is-inside-work-tree"],
            cwd=str(repo),
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError as exc:
        return CheckResult(
            name="git_state",
            status="warn",
            summary=f"No se pudo invocar git ({exc}).",
            details=[],
        )

    if inside.returncode != 0 or inside.stdout.strip() != "true":
        return CheckResult(
            name="git_state",
            status="warn",
            summary="El directorio objetivo no es un repositorio Git.",
            details=[],
        )

    head_proc = subprocess.run(
        ["git", "rev-parse", "--short", "HEAD"],
        cwd=str(repo),
        capture_output=True,
        text=True,
        check=False,
    )
    head_sha = head_proc.stdout.strip() if head_proc.returncode == 0 else "NO_COMMITS"

    status_proc = subprocess.run(
        ["git", "status", "--porcelain"],
        cwd=str(repo),
        capture_output=True,
        text=True,
        check=False,
    )
    dirty_lines = [ln for ln in status_proc.stdout.splitlines() if ln.strip()]

    if head_sha == "NO_COMMITS":
        return CheckResult(
            name="git_state",
            status="fail",
            summary="El repositorio Git no tiene ningún commit (HEAD inexistente).",
            details=[],
        )

    if dirty_lines:
        status = "warn" if allow_dirty else "fail"
        return CheckResult(
            name="git_state",
            status=status,
            summary=f"Árbol Git con {len(dirty_lines)} cambio(s) sin confirmar (HEAD={head_sha}).",
            details=dirty_lines[:20],
        )

    return CheckResult(
        name="git_state",
        status="pass",
        summary=f"Árbol Git limpio en HEAD={head_sha}.",
        details=[f"head={head_sha}"],
    )


def compute_x_length(text: str) -> tuple[int, list[str]]:
    """Calcula la longitud efectiva en X contando cada URL http(s) como 23 caracteres."""
    cleaned = text.strip()
    urls: list[str] = []
    effective = cleaned
    offset = 0
    for match in URL_RE.finditer(cleaned):
        raw_url = match.group(0).rstrip(".,!?;:)'\"")
        if not raw_url:
            continue
        urls.append(raw_url)
        start = match.start() + offset
        end = start + len(raw_url)
        placeholder = "x" * TCO_URL_LEN
        effective = effective[:start] + placeholder + effective[end:]
        offset += TCO_URL_LEN - len(raw_url)
    return len(effective), urls


def check_x_draft(draft_arg: str) -> CheckResult:
    p = Path(draft_arg)
    if p.is_file():
        text = p.read_text(encoding="utf-8", errors="replace").strip()
        source = str(p)
    else:
        text = draft_arg.strip()
        source = "inline"

    if not text:
        return CheckResult(
            name="x_draft",
            status="fail",
            summary="El borrador de X está vacío.",
            details=[f"source={source}"],
        )

    eff_len, urls = compute_x_length(text)
    details = [f"source={source}", f"effective_chars={eff_len}/{X_MAX_CHARS}", f"urls={len(urls)}"]
    issues: list[str] = []

    if eff_len > X_MAX_CHARS:
        issues.append(f"Excede el límite de {X_MAX_CHARS} caracteres por {eff_len - X_MAX_CHARS}.")
    if "—" in text:
        issues.append("Contiene raya larga '—' (reemplazar por punto, coma o paréntesis).")

    if issues:
        return CheckResult(
            name="x_draft",
            status="fail",
            summary=f"Borrador de X no válido ({eff_len}/{X_MAX_CHARS} chars).",
            details=details + issues,
        )

    return CheckResult(
        name="x_draft",
        status="pass",
        summary=f"Borrador de X válido ({eff_len}/{X_MAX_CHARS} chars, {len(urls)} URL).",
        details=details,
    )


def evaluate_repo(
    repo: Path,
    slop_script: Path | None,
    x_draft: str | None,
    allow_dirty: bool,
) -> dict[str, Any]:
    results = [
        detect_license(repo),
        check_readme_slop(repo, slop_script),
        check_markdown_links(repo),
        check_github_workflows(repo),
        check_git_state(repo, allow_dirty=allow_dirty),
    ]
    if x_draft is not None:
        results.append(check_x_draft(x_draft))

    counts = {
        "pass": sum(1 for r in results if r.status == "pass"),
        "warn": sum(1 for r in results if r.status == "warn"),
        "fail": sum(1 for r in results if r.status == "fail"),
        "skip": sum(1 for r in results if r.status == "skip"),
    }
    return {
        "repo": str(repo),
        "ok": counts["fail"] == 0,
        "counts": counts,
        "checks": [asdict(r) for r in results],
    }


def _git_init_commit(repo: Path) -> None:
    subprocess.run(["git", "init", "-q"], cwd=str(repo), check=True)
    subprocess.run(["git", "config", "user.name", "Test User"], cwd=str(repo), check=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=str(repo), check=True)
    subprocess.run(["git", "add", "."], cwd=str(repo), check=True)
    subprocess.run(["git", "commit", "-q", "-m", "initial"], cwd=str(repo), check=True)


def run_self_test(as_json: bool) -> int:
    slop_script = find_slop_script(None)
    failures: list[str] = []

    with tempfile.TemporaryDirectory() as td:
        base = Path(td)

        # Caso 1: repositorio listo para release (MIT-NC, limpio, Actions con SHA + permissions, X válido con URL larga)
        good = base / "good-repo"
        (good / "assets").mkdir(parents=True)
        (good / ".github" / "workflows").mkdir(parents=True)
        (good / "assets" / "hero.png").write_bytes(b"PNG")
        (good / "LICENSE").write_text(
            "MIT Non-Commercial License (MIT-NC)\nPermission is hereby granted, free of charge.\n",
            encoding="utf-8",
        )
        (good / "README.md").write_text(
            "# Demo Tool\n\nFast local CLI utility.\n\n![Hero](assets/hero.png)\n",
            encoding="utf-8",
        )
        (good / ".github" / "workflows" / "ci.yml").write_text(
            "name: CI\npermissions:\n  contents: read\njobs:\n  test:\n    runs-on: ubuntu-latest\n"
            "    steps:\n      - uses: actions/checkout@11bd71901bbe5b1630ceea73d27597364c9af683\n",
            encoding="utf-8",
        )
        _git_init_commit(good)

        long_url = "https://github.com/example-org/very-long-repository-name-for-release-testing/releases/tag/v1.0.0"
        x_ok = f"Released Demo Tool v1.0: fast local CLI with zero background daemon. {long_url}"
        rep_good = evaluate_repo(good, slop_script, x_ok, allow_dirty=False)
        if not rep_good["ok"]:
            failures.append(f"good-repo debería pasar: {rep_good}")
        lic_good = next(c for c in rep_good["checks"] if c["name"] == "license")
        if "spdx=MIT-NC" not in lic_good["details"]:
            failures.append(f"No detectó MIT-NC: {lic_good}")
        x_res = next(c for c in rep_good["checks"] if c["name"] == "x_draft")
        if x_res["status"] != "pass":
            failures.append(f"X draft con URL larga debió pasar: {x_res}")

        # Caso 2: repositorio con todos los fallos esperados
        bad = base / "bad-repo"
        (bad / ".github" / "workflows").mkdir(parents=True)
        (bad / "README.md").write_text(
            "# Bad Tool\n\nCabe destacar que esto es fundamental — prueba.\n\n![Missing](assets/missing.png)\n",
            encoding="utf-8",
        )
        (bad / ".github" / "workflows" / "release.yml").write_text(
            "name: Release\njobs:\n  build:\n    runs-on: ubuntu-latest\n"
            "    steps:\n      - uses: actions/checkout@v4\n",
            encoding="utf-8",
        )
        _git_init_commit(bad)
        (bad / "dirty.txt").write_text("untracked\n", encoding="utf-8")

        x_too_long = "A" * 285
        rep_bad = evaluate_repo(bad, slop_script, x_too_long, allow_dirty=False)
        if rep_bad["ok"]:
            failures.append("bad-repo debería fallar y devolvió ok=True")
        by_name = {c["name"]: c["status"] for c in rep_bad["checks"]}
        for required_fail in ("license", "readme_slop", "markdown_links", "github_workflows", "git_state", "x_draft"):
            if by_name.get(required_fail) != "fail":
                failures.append(f"bad-repo esperaba fail en {required_fail}, obtuvo {by_name.get(required_fail)}")

    payload = {"self_test": "check_release_ready.py", "ok": not failures, "failures": failures}
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
    else:
        if failures:
            print("SELF-TEST FAIL:")
            for f in failures:
                print(f"- {f}")
        else:
            print("SELF-TEST OK: license, slop, markdown links, workflows SHA/permissions, git state y X length.")
    return 0 if not failures else 1


def print_human(report: dict[str, Any]) -> None:
    status_label = "READY" if report["ok"] else "NOT READY"
    print(f"Release readiness ({report['repo']}): {status_label}")
    for chk in report["checks"]:
        tag = chk["status"].upper().ljust(4)
        print(f"  [{tag}] {chk['name']}: {chk['summary']}")
        for det in chk["details"]:
            if chk["status"] in {"fail", "warn"}:
                print(f"         - {det}")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Verifica preparación de release público (licencia, README, enlaces, Actions, Git y borrador X)."
    )
    parser.add_argument("repo", nargs="?", default=".", help="Ruta del repositorio a comprobar (por defecto: .)")
    parser.add_argument("--x-draft", default=None, help="Archivo o texto de borrador para X (máximo 280 chars)")
    parser.add_argument("--slop-script", default=None, help="Ruta explícita a check_slop.py")
    parser.add_argument("--allow-dirty", action="store_true", help="Degradar árbol Git sucio de error a aviso")
    parser.add_argument("--json", action="store_true", dest="as_json", help="Salida estructurada en JSON")
    parser.add_argument("--self-test", action="store_true", help="Ejecutar pruebas internas en directorio temporal")
    args = parser.parse_args()

    if args.self_test:
        return run_self_test(as_json=args.as_json)

    repo = Path(args.repo).expanduser().resolve()
    if not repo.is_dir():
        err = {"ok": False, "error": f"Directorio no encontrado: {repo}"}
        if args.as_json:
            print(json.dumps(err, indent=2, ensure_ascii=False))
        else:
            print(err["error"], file=sys.stderr)
        return 2

    slop_script = find_slop_script(args.slop_script)
    report = evaluate_repo(repo, slop_script, args.x_draft, allow_dirty=args.allow_dirty)

    if args.as_json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        print_human(report)

    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
