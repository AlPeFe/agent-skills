#!/usr/bin/env bash
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DO_ANTIGRAVITY=0
DO_CLAUDE=0
DO_HOOKS=0
DRY_RUN=0

usage() {
  cat <<'EOF'
Uso: ./install.sh [--all | --antigravity | --claude] [--hooks] [--dry-run]

Opciones:
  --antigravity   Enlaza skills en ~/.gemini/config/skills/ (T3 Code / Antigravity)
  --claude        Enlaza skills en ~/.claude/skills/ (Claude Code / Orca / T3 Code)
  --all           Enlaza skills en ~/.agents/skills/, Antigravity y Claude (por defecto)
  --hooks         Instala harness en ~/.agents/harness y registra hooks (con copia .bak)
  --dry-run       Muestra qué haría sin tocar nada
  -h, --help      Muestra esta ayuda
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --antigravity) DO_ANTIGRAVITY=1 ;;
    --claude) DO_CLAUDE=1 ;;
    --all) DO_ANTIGRAVITY=1; DO_CLAUDE=1 ;;
    --hooks) DO_HOOKS=1 ;;
    --dry-run) DRY_RUN=1 ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Opción desconocida: $1" >&2; usage; exit 1 ;;
  esac
  shift
done

if [[ $DO_ANTIGRAVITY -eq 0 && $DO_CLAUDE -eq 0 ]]; then
  DO_ANTIGRAVITY=1
  DO_CLAUDE=1
fi

run() {
  if [[ $DRY_RUN -eq 1 ]]; then
    echo "[dry-run] $*"
  else
    "$@"
  fi
}

link_skills_into() {
  local target_dir="$1"
  run mkdir -p "$target_dir"
  for skill_dir in "$REPO_DIR"/skills/*/; do
    [[ -f "${skill_dir}SKILL.md" ]] || continue
    local name
    name="$(basename "$skill_dir")"
    run ln -sfn "${skill_dir%/}" "$target_dir/$name"
    echo "  skill: $name -> $target_dir/$name"
  done
}

echo "1. Base canónica (~/.agents/skills)"
link_skills_into "$HOME/.agents/skills"

if [[ $DO_ANTIGRAVITY -eq 1 ]]; then
  echo "2. Antigravity (~/.gemini/config/skills)"
  link_skills_into "$HOME/.gemini/config/skills"
fi

if [[ $DO_CLAUDE -eq 1 ]]; then
  echo "3. Claude Code (~/.claude/skills)"
  link_skills_into "$HOME/.claude/skills"
fi

if [[ $DO_HOOKS -eq 1 ]]; then
  echo "4. Harness (~/.agents/harness)"
  run mkdir -p "$HOME/.agents"
  run ln -sfn "$REPO_DIR/harness" "$HOME/.agents/harness"

  if [[ $DO_ANTIGRAVITY -eq 1 ]]; then
    local_agy_hooks="$HOME/.gemini/config/hooks.json"
    echo "   Merging hooks Antigravity -> $local_agy_hooks"
    if [[ $DRY_RUN -eq 0 ]]; then
      mkdir -p "$HOME/.gemini/config"
      python3 - "$local_agy_hooks" "$REPO_DIR/harness/antigravity/hooks.json" <<'PY'
import json, shutil, sys
from pathlib import Path

dst, src = Path(sys.argv[1]), Path(sys.argv[2])
incoming = json.loads(src.read_text(encoding="utf-8"))
existing = {}
if dst.exists():
    shutil.copy2(dst, dst.with_suffix(".json.bak"))
    existing = json.loads(dst.read_text(encoding="utf-8"))
existing.update(incoming)
dst.write_text(json.dumps(existing, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
PY
    else
      echo "[dry-run] merge $REPO_DIR/harness/antigravity/hooks.json -> $local_agy_hooks"
    fi
  fi

  if [[ $DO_CLAUDE -eq 1 ]]; then
    local_claude_settings="$HOME/.claude/settings.json"
    echo "   Merging hooks Claude Code -> $local_claude_settings"
    if [[ $DRY_RUN -eq 0 ]]; then
      mkdir -p "$HOME/.claude"
      python3 - "$local_claude_settings" "$REPO_DIR/harness/claude/settings.hooks.json" <<'PY'
import json, shutil, sys
from pathlib import Path

dst, src = Path(sys.argv[1]), Path(sys.argv[2])
incoming = json.loads(src.read_text(encoding="utf-8"))["hooks"]
existing = {}
if dst.exists():
    shutil.copy2(dst, dst.with_suffix(".json.bak"))
    existing = json.loads(dst.read_text(encoding="utf-8"))

hooks = existing.setdefault("hooks", {})
for event, entries in incoming.items():
    current = hooks.setdefault(event, [])
    existing_cmds = {
        h.get("command")
        for group in current
        for h in group.get("hooks", [])
    }
    for entry in entries:
        cmds = {h.get("command") for h in entry.get("hooks", [])}
        if not cmds.issubset(existing_cmds):
            current.append(entry)

dst.write_text(json.dumps(existing, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
PY
    else
      echo "[dry-run] merge $REPO_DIR/harness/claude/settings.hooks.json -> $local_claude_settings"
    fi
  fi
fi

echo "Listo."
