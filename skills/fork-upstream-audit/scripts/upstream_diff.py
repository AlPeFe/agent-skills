#!/usr/bin/env python3
"""Analizador Git de solo lectura para auditar un fork frente a su upstream.

Zero external dependencies (Python 3 stdlib only).
- Calcula ahead/behind, ancestro común y commits divergidos.
- Detecta hotspots y archivos modificados en ambos lados (riesgo de conflicto).
- Señala cambios sensibles del upstream (licencia, ficheros de build y CI).
- Emite estrategia recomendada y riesgo según matriz de triaje.
- --self-test: crea un repo Git temporal y verifica el análisis completo.
"""

from __future__ import annotations

import argparse
import collections
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

SAFE_REF_RE = re.compile(r"^[A-Za-z0-9._/@^~-]+$")

SENSITIVE_PATTERNS = [
    re.compile(r"(^|/)LICENSE(\.[^/]+)?$", re.IGNORECASE),
    re.compile(r"(^|/)COPYING(\.[^/]+)?$", re.IGNORECASE),
    re.compile(r"(^|/)Dockerfile(\.[^/]+)?$", re.IGNORECASE),
    re.compile(r"(^|/)(package\.json|Cargo\.toml|pyproject\.toml|go\.mod|Makefile)$"),
    re.compile(r"\.csproj$"),
    re.compile(r"^\.github/workflows/"),
]


def validate_ref(ref: str) -> str:
    if not ref or ref.startswith("-") or not SAFE_REF_RE.match(ref):
        raise ValueError(f"Referencia Git inválida: {ref!r}")
    return ref


def run_git(repo: Path, args: list[str]) -> subprocess.CompletedProcess[str]:
    cmd = ["git", "-C", str(repo), *args]
    return subprocess.run(cmd, capture_output=True, text=True, check=False)


def _rev_parse(repo: Path, ref: str) -> str:
    proc = run_git(repo, ["rev-parse", "--verify", "--quiet", ref])
    if proc.returncode != 0:
        raise ValueError(f"No se pudo resolver la referencia '{ref}' en {repo}")
    return proc.stdout.strip()


def _commit_list(repo: Path, rev_range: str, max_commits: int) -> list[dict[str, str]]:
    proc = run_git(
        repo,
        ["log", f"-n{max_commits}", "--format=%H%x1f%cs%x1f%s", rev_range, "--"],
    )
    if proc.returncode != 0:
        return []
    commits: list[dict[str, str]] = []
    for line in proc.stdout.splitlines():
        parts = line.split("\x1f", 2)
        if len(parts) == 3:
            commits.append({"sha": parts[0][:10], "date": parts[1], "subject": parts[2]})
    return commits


def _file_touches(repo: Path, rev_range: str) -> collections.Counter[str]:
    proc = run_git(repo, ["log", "--name-only", "--format=", rev_range, "--"])
    counter: collections.Counter[str] = collections.Counter()
    if proc.returncode != 0:
        return counter
    for line in proc.stdout.splitlines():
        path = line.strip()
        if path:
            counter[path] += 1
    return counter


def _recommend(status: str, ahead: int, behind: int, conflicts: int) -> tuple[str, str]:
    if status == "no_common_ancestor":
        return "report-only", "high"
    if status == "identical":
        return "up-to-date", "low"
    if status == "ahead":
        return "keep-local-patches", "low"
    if status == "behind":
        return "fast-forward", "low"
    # diverged
    if behind > 200 or ahead > 40 or conflicts >= 8:
        return "cherry-pick-or-patches", "high"
    if conflicts > 0 or behind > 30:
        return "merge-and-test", "medium"
    return "merge-and-test", "low"


def analyze_repo(
    repo: Path,
    base_ref: str = "HEAD",
    upstream_ref: str = "upstream/main",
    max_commits: int = 50,
) -> dict[str, Any]:
    validate_ref(base_ref)
    validate_ref(upstream_ref)
    if not repo.is_dir():
        raise FileNotFoundError(f"Directorio de repositorio no encontrado: {repo}")

    base_sha = _rev_parse(repo, base_ref)
    upstream_sha = _rev_parse(repo, upstream_ref)

    mb_proc = run_git(repo, ["merge-base", upstream_sha, base_sha])
    if mb_proc.returncode != 0:
        rec, risk = _recommend("no_common_ancestor", 0, 0, 0)
        return {
            "repo": str(repo.resolve()),
            "base_ref": base_ref,
            "base_sha": base_sha[:10],
            "upstream_ref": upstream_ref,
            "upstream_sha": upstream_sha[:10],
            "merge_base": None,
            "status": "no_common_ancestor",
            "ahead_by": 0,
            "behind_by": 0,
            "recommendation": rec,
            "risk": risk,
            "ahead_commits": [],
            "behind_commits": [],
            "conflict_candidates": [],
            "hotspots": [],
            "sensitive_upstream_changes": [],
        }

    merge_base = mb_proc.stdout.strip()
    ahead_cnt = int(run_git(repo, ["rev-list", "--count", f"{upstream_sha}..{base_sha}"]).stdout.strip() or "0")
    behind_cnt = int(run_git(repo, ["rev-list", "--count", f"{base_sha}..{upstream_sha}"]).stdout.strip() or "0")

    if ahead_cnt == 0 and behind_cnt == 0:
        status = "identical"
    elif ahead_cnt > 0 and behind_cnt == 0:
        status = "ahead"
    elif ahead_cnt == 0 and behind_cnt > 0:
        status = "behind"
    else:
        status = "diverged"

    ahead_commits = _commit_list(repo, f"{merge_base}..{base_sha}", max_commits)
    behind_commits = _commit_list(repo, f"{merge_base}..{upstream_sha}", max_commits)

    fork_touches = _file_touches(repo, f"{merge_base}..{base_sha}")
    upstream_touches = _file_touches(repo, f"{merge_base}..{upstream_sha}")

    conflict_candidates = sorted(set(fork_touches) & set(upstream_touches))
    all_files = set(fork_touches) | set(upstream_touches)
    hotspots = sorted(
        (
            {
                "file": f,
                "fork_touches": fork_touches[f],
                "upstream_touches": upstream_touches[f],
                "total_touches": fork_touches[f] + upstream_touches[f],
                "both_sides": f in fork_touches and f in upstream_touches,
            }
            for f in all_files
        ),
        key=lambda item: (-item["total_touches"], not item["both_sides"], item["file"]),
    )[:15]

    sensitive_upstream_changes = sorted(
        f for f in upstream_touches if any(pat.search(f) for pat in SENSITIVE_PATTERNS)
    )

    recommendation, risk = _recommend(status, ahead_cnt, behind_cnt, len(conflict_candidates))

    return {
        "repo": str(repo.resolve()),
        "base_ref": base_ref,
        "base_sha": base_sha[:10],
        "upstream_ref": upstream_ref,
        "upstream_sha": upstream_sha[:10],
        "merge_base": merge_base[:10],
        "status": status,
        "ahead_by": ahead_cnt,
        "behind_by": behind_cnt,
        "recommendation": recommendation,
        "risk": risk,
        "ahead_commits": ahead_commits,
        "behind_commits": behind_commits,
        "conflict_candidates": conflict_candidates,
        "hotspots": hotspots,
        "sensitive_upstream_changes": sensitive_upstream_changes,
    }


def format_text(report: dict[str, Any]) -> str:
    lines = [
        f"Fork vs Upstream: {report['base_ref']} ({report['base_sha']}) vs {report['upstream_ref']} ({report['upstream_sha']})",
        f"Estado: {report['status']} | ahead={report['ahead_by']} behind={report['behind_by']} | recomendación={report['recommendation']} (riesgo={report['risk']})",
        f"Candidatos a conflicto ({len(report['conflict_candidates'])}): {', '.join(report['conflict_candidates']) or 'ninguno'}",
        f"Cambios sensibles en upstream ({len(report['sensitive_upstream_changes'])}): {', '.join(report['sensitive_upstream_changes']) or 'ninguno'}",
    ]
    if report["hotspots"]:
        lines.append("Hotspots:")
        for h in report["hotspots"][:5]:
            lines.append(
                f"  - {h['file']} (fork={h['fork_touches']}, upstream={h['upstream_touches']}, ambos={h['both_sides']})"
            )
    return "\n".join(lines)


def _git_checked(repo: Path, args: list[str]) -> None:
    proc = run_git(repo, args)
    if proc.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} falló: {proc.stderr.strip()}")


def run_self_test() -> int:
    with tempfile.TemporaryDirectory() as td:
        repo = Path(td)
        _git_checked(repo, ["init", "-b", "main"])
        _git_checked(repo, ["config", "user.name", "Test Bot"])
        _git_checked(repo, ["config", "user.email", "test@example.com"])

        (repo / "README.md").write_text("# Demo\n", encoding="utf-8")
        (repo / "app.py").write_text("print('v1')\n", encoding="utf-8")
        (repo / "LICENSE").write_text("MIT\n", encoding="utf-8")
        _git_checked(repo, ["add", "--", "README.md", "app.py", "LICENSE"])
        _git_checked(repo, ["commit", "-m", "init base"])

        # Rama upstream con 2 commits (toca app.py y LICENSE)
        _git_checked(repo, ["checkout", "-b", "upstream-main"])
        (repo / "app.py").write_text("print('upstream fix')\n", encoding="utf-8")
        _git_checked(repo, ["add", "--", "app.py"])
        _git_checked(repo, ["commit", "-m", "upstream: fix bug in app.py"])

        (repo / "LICENSE").write_text("Apache-2.0\n", encoding="utf-8")
        (repo / "upstream_only.txt").write_text("u\n", encoding="utf-8")
        _git_checked(repo, ["add", "--", "LICENSE", "upstream_only.txt"])
        _git_checked(repo, ["commit", "-m", "upstream: update license"])

        # Rama fork con 2 commits (toca app.py y fork_feature.py)
        _git_checked(repo, ["checkout", "main"])
        (repo / "app.py").write_text("print('fork custom')\n", encoding="utf-8")
        _git_checked(repo, ["add", "--", "app.py"])
        _git_checked(repo, ["commit", "-m", "fork: custom behavior"])

        (repo / "fork_feature.py").write_text("FEATURE = True\n", encoding="utf-8")
        _git_checked(repo, ["add", "--", "fork_feature.py"])
        _git_checked(repo, ["commit", "-m", "fork: add custom feature"])

        report = analyze_repo(repo, base_ref="main", upstream_ref="upstream-main")
        assert report["status"] == "diverged"
        assert report["ahead_by"] == 2 and report["behind_by"] == 2
        assert report["conflict_candidates"] == ["app.py"]
        assert "LICENSE" in report["sensitive_upstream_changes"]
        assert report["recommendation"] == "merge-and-test"
        json.dumps(report)

    print("OK: upstream_diff.py self-test superado (diverged, conflictos, cambios sensibles).")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Analiza divergencia Git entre un fork y su referencia upstream (solo lectura)."
    )
    parser.add_argument("--self-test", action="store_true", help="Ejecuta autocomprobación en repo Git temporal.")
    parser.add_argument("--repo", default=".", help="Ruta del repositorio Git (por defecto '.').")
    parser.add_argument("--base", default="HEAD", help="Referencia del fork (por defecto HEAD).")
    parser.add_argument("--upstream", default="upstream/main", help="Referencia upstream (por defecto upstream/main).")
    parser.add_argument("--max-commits", type=int, default=50, help="Máximo de commits listados por lado.")
    parser.add_argument("--json", action="store_true", help="Salida estructurada en JSON.")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.self_test:
        return run_self_test()

    try:
        report = analyze_repo(
            Path(args.repo),
            base_ref=args.base,
            upstream_ref=args.upstream,
            max_commits=args.max_commits,
        )
    except (ValueError, FileNotFoundError, RuntimeError) as exc:
        if args.json:
            print(json.dumps({"error": str(exc)}, ensure_ascii=False, indent=2))
        else:
            print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(format_text(report))
    return 0


if __name__ == "__main__":
    sys.exit(main())
