#!/usr/bin/env python3
"""SessionStart context injector dual para Antigravity y Claude Code (Hook H5).

Genera en <50 ms un resumen compacto del estado Git y configuración de verificación
una sola vez al arrancar la sesión:
- Rama actual y número de archivos con cambios locales.
- Últimos 3 commits (--oneline).
- Presencia de .agent-verify.json.
- Recordatorio si el remoto `origin` apunta a GitHub.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path


def detect_protocol(payload: dict) -> str:
    if (
        "hookEventName" in payload
        or "conversationId" in payload
        or "workspacePaths" in payload
        or "artifactDirectoryPath" in payload
    ):
        return "antigravity"
    return "claude"


def find_git_dir(start: Path) -> tuple[Path | None, Path | None]:
    """Devuelve (repo_root, dot_git_dir) sin invocar subprocesos."""
    cur = start.resolve()
    for candidate in (cur, *cur.parents):
        dot_git = candidate / ".git"
        if dot_git.is_dir():
            return candidate, dot_git
        if dot_git.is_file():
            try:
                content = dot_git.read_text(encoding="utf-8").strip()
                if content.startswith("gitdir:"):
                    raw_target = content.split(":", 1)[1].strip()
                    resolved = (candidate / raw_target).resolve()
                    if resolved.is_dir():
                        return candidate, resolved
            except OSError:
                return candidate, None
    return None, None


def read_branch_fast(dot_git: Path) -> str:
    head = dot_git / "HEAD"
    try:
        text = head.read_text(encoding="utf-8").strip()
    except OSError:
        return "unknown"
    if text.startswith("ref: refs/heads/"):
        return text[len("ref: refs/heads/") :]
    if text.startswith("ref: "):
        return text[len("ref: ") :]
    return text[:8] if text else "detached"


def read_origin_url_fast(dot_git: Path) -> str | None:
    cfg = dot_git / "config"
    # En worktrees, el config principal está en commondir
    common = dot_git / "commondir"
    if common.is_file():
        try:
            rel = common.read_text(encoding="utf-8").strip()
            cfg = (dot_git / rel / "config").resolve()
        except OSError:
            pass
    if not cfg.is_file():
        return None
    try:
        lines = cfg.read_text(encoding="utf-8", errors="ignore").splitlines()
    except OSError:
        return None

    in_origin = False
    for line in lines:
        s = line.strip()
        if s.startswith("["):
            in_origin = s.lower() == '[remote "origin"]'
            continue
        if in_origin and s.lower().startswith("url"):
            parts = s.split("=", 1)
            if len(parts) == 2:
                return parts[1].strip()
    return None


def run_git_status_porcelain(cwd: Path) -> str:
    try:
        proc = subprocess.run(
            ["git", "status", "--porcelain"],
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=2,
            check=False,
        )
        return proc.stdout if proc.returncode == 0 else ""
    except (OSError, subprocess.SubprocessError):
        return ""


def run_git_recent_commits(cwd: Path) -> str:
    try:
        proc = subprocess.run(
            ["git", "log", "-n", "3", "--oneline"],
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=2,
            check=False,
        )
        return proc.stdout if proc.returncode == 0 else ""
    except (OSError, subprocess.SubprocessError):
        return ""


def build_summary(cwd: Path) -> str:
    repo_root, dot_git = find_git_dir(cwd)
    verify_in_cwd = (cwd / ".agent-verify.json").is_file()
    verify_in_root = bool(repo_root and (repo_root / ".agent-verify.json").is_file())
    has_verify = verify_in_cwd or verify_in_root

    if not repo_root or not dot_git:
        verify_label = "sí" if has_verify else "no"
        return f"Contexto de sesión: directorio sin Git ({cwd.name}) | .agent-verify.json: {verify_label}."

    branch = read_branch_fast(dot_git)
    status_out = run_git_status_porcelain(repo_root)
    dirty_count = len([ln for ln in status_out.splitlines() if ln.strip()])

    log_out = run_git_recent_commits(repo_root).strip()
    commits = [ln.strip() for ln in log_out.splitlines() if ln.strip()]

    origin_url = read_origin_url_fast(dot_git) or ""
    gh_match = re.search(r"github\.com[:/]([^/\s]+/[^/\s]+?)(?:\.git)?$", origin_url, re.IGNORECASE)

    lines = [
        f"Contexto de sesión ({repo_root.name}): rama `{branch}` | cambios sin commitear: {dirty_count} | "
        f".agent-verify.json: {'sí' if has_verify else 'no'}."
    ]
    if commits:
        lines.append("Últimos commits: " + " ; ".join(commits))
    if gh_match:
        lines.append(
            f"Remoto GitHub (`{gh_match.group(1)}`): no incluir secretos, credenciales ni IPs/hostnames privados."
        )
    return "\n".join(lines)


def build_response(payload: dict) -> tuple[str, dict]:
    protocol = detect_protocol(payload)
    cwd_str = payload.get("cwd") or ""
    if not cwd_str and isinstance(payload.get("workspacePaths"), list) and payload["workspacePaths"]:
        cwd_str = str(payload["workspacePaths"][0])
    cwd = Path(cwd_str) if cwd_str else Path.cwd()
    if not cwd.is_dir():
        return protocol, {}

    summary = build_summary(cwd)
    if protocol == "antigravity":
        return protocol, {
            "injectSteps": [
                {
                    "systemMessage": {
                        "systemMessage": summary,
                    }
                }
            ]
        }
    return protocol, {
        "hookSpecificOutput": {
            "hookEventName": "SessionStart",
            "additionalContext": summary,
        }
    }


def run_self_test() -> int:
    errors: list[str] = []

    def expect(name: str, cond: bool, detail: str = "") -> None:
        if not cond:
            errors.append(f"{name}: {detail}")

    with tempfile.TemporaryDirectory() as td:
        tdir = Path(td)

        # 1. Directorio sin Git
        _, res_nogit = build_response({"hookEventName": "SessionStart", "cwd": str(tdir)})
        expect("nogit_agy_keys", set(res_nogit.keys()) == {"injectSteps"}, f"res={res_nogit}")

        # 2. Repo Git con commits, archivo sucio, .agent-verify.json y origin GitHub
        repo = tdir / "demo"
        repo.mkdir()
        subprocess.run(["git", "init", "-q", "-b", "main"], cwd=repo, check=True)
        subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=repo, check=True)
        subprocess.run(["git", "config", "user.name", "Test"], cwd=repo, check=True)
        subprocess.run(
            ["git", "remote", "add", "origin", "https://github.com/example/demo-repo.git"],
            cwd=repo,
            check=True,
        )
        for idx in range(1, 4):
            fname = f"f{idx}.txt"
            (repo / fname).write_text(f"v{idx}\n", encoding="utf-8")
            subprocess.run(["git", "add", "--", fname], cwd=repo, check=True)
            subprocess.run(["git", "commit", "-q", "-m", f"commit {idx}", "--"], cwd=repo, check=True)
        (repo / ".agent-verify.json").write_text('{"commands": []}\n', encoding="utf-8")
        (repo / "dirty.txt").write_text("wip\n", encoding="utf-8")

        t0 = time.perf_counter()
        _, res_agy = build_response({"hookEventName": "SessionStart", "cwd": str(repo)})
        elapsed_ms = (time.perf_counter() - t0) * 1000.0

        expect("agy_strict_protojson", set(res_agy.keys()) == {"injectSteps"}, f"res={res_agy}")
        msg_agy = res_agy["injectSteps"][0]["systemMessage"]["systemMessage"]
        expect("agy_branch", "`main`" in msg_agy, msg_agy)
        expect("agy_dirty", "cambios sin commitear: 2" in msg_agy, msg_agy)
        expect("agy_verify", ".agent-verify.json: sí" in msg_agy, msg_agy)
        expect("agy_commits", "commit 3" in msg_agy and "commit 1" in msg_agy, msg_agy)
        expect("agy_github_reminder", "example/demo-repo" in msg_agy, msg_agy)
        expect("fast_under_200ms", elapsed_ms < 200.0, f"tardó {elapsed_ms:.1f} ms")

        _, res_cl = build_response({"hook_event_name": "SessionStart", "cwd": str(repo)})
        ctx_cl = res_cl.get("hookSpecificOutput", {}).get("additionalContext", "")
        expect("claude_ctx", "`main`" in ctx_cl and "example/demo-repo" in ctx_cl, f"res={res_cl}")

    if errors:
        for e in errors:
            print(f"FAIL: {e}", file=sys.stderr)
        return 1
    print(f"OK: session_context.py self-test superado ({elapsed_ms:.1f} ms).")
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

    _, res = build_response(payload)
    if res:
        print(json.dumps(res, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
