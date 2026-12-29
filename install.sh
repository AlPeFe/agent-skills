#!/usr/bin/env bash
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DO_ANTIGRAVITY=0
DO_CLAUDE=0
DO_HERMES=0
EXPLICIT_HERMES=0
DO_ALL=0
DO_HOOKS=0
DRY_RUN=0
PRIVATE_DIR="${AGENT_SKILLS_PRIVATE_DIR:-}"
EXPLICIT_PRIVATE_DIR=0

if [[ -n "$PRIVATE_DIR" ]]; then
  EXPLICIT_PRIVATE_DIR=1
fi

usage() {
  cat <<'EOF'
Uso: ./install.sh [--all | --antigravity | --claude | --hermes] [--private-dir <ruta>] [--hooks] [--dry-run]

Opciones:
  --antigravity          Enlaza skills en ~/.gemini/config/skills/ (T3 Code / Antigravity)
  --claude               Enlaza skills en ~/.claude/skills/ (Claude Code / Orca / T3 Code)
  --hermes               Enlaza skills en ~/.hermes/skills/agent-skills/ (categoría dedicada en Hermes)
  --all                  Enlaza skills en ~/.agents/skills/, Antigravity, Claude y en Hermes si existe ~/.hermes (por defecto)
  --private-dir <ruta>   Directorio adicional con skills privadas locales (o env AGENT_SKILLS_PRIVATE_DIR).
                         Si no se indica, se autodetectan ~/.config/agent-skills/private/skills y
                         <repo>/private-skills si existen.
  --hooks                Instala harness en ~/.agents/harness y registra los 4 hooks (con copia .bak, respetando hooks previos como Orca)
  --dry-run              Muestra qué haría sin tocar nada
  -h, --help             Muestra esta ayuda
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --antigravity) DO_ANTIGRAVITY=1 ;;
    --claude) DO_CLAUDE=1 ;;
    --hermes) DO_HERMES=1; EXPLICIT_HERMES=1 ;;
    --all) DO_ANTIGRAVITY=1; DO_CLAUDE=1; DO_ALL=1 ;;
    --private-dir)
      if [[ $# -lt 2 || -z "${2:-}" ]]; then
        echo "Error: --private-dir requiere una ruta." >&2
        usage >&2
        exit 1
      fi
      PRIVATE_DIR="$2"
      EXPLICIT_PRIVATE_DIR=1
      shift
      ;;
    --private-dir=*)
      PRIVATE_DIR="${1#*=}"
      if [[ -z "$PRIVATE_DIR" ]]; then
        echo "Error: --private-dir requiere una ruta." >&2
        usage >&2
        exit 1
      fi
      EXPLICIT_PRIVATE_DIR=1
      ;;
    --hooks) DO_HOOKS=1 ;;
    --dry-run) DRY_RUN=1 ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Opción desconocida: $1" >&2; usage >&2; exit 1 ;;
  esac
  shift
done

if [[ $DO_ANTIGRAVITY -eq 0 && $DO_CLAUDE -eq 0 && $DO_HERMES -eq 0 ]]; then
  DO_ANTIGRAVITY=1
  DO_CLAUDE=1
  DO_ALL=1
fi

if [[ $DO_ALL -eq 1 && -d "$HOME/.hermes" ]]; then
  DO_HERMES=1
fi

PRIVATE_DIRS=()
if [[ $EXPLICIT_PRIVATE_DIR -eq 1 ]]; then
  if [[ ! -d "$PRIVATE_DIR" ]]; then
    echo "Error: el directorio de skills privadas no existe: $PRIVATE_DIR" >&2
    exit 1
  fi
  PRIVATE_DIRS+=("$(cd "$PRIVATE_DIR" && pwd)")
else
  for candidate in "$HOME/.config/agent-skills/private/skills" "$REPO_DIR/private-skills"; do
    if [[ -d "$candidate" ]]; then
      PRIVATE_DIRS+=("$(cd "$candidate" && pwd)")
    fi
  done
fi

run() {
  if [[ $DRY_RUN -eq 1 ]]; then
    echo "[dry-run] $*"
  else
    "$@"
  fi
}

link_one_skill() {
  local skill_dir="$1"
  local target_dir="$2"
  local origin_label="$3"
  local name
  name="$(basename "$skill_dir")"
  local dest="$target_dir/$name"

  if [[ -e "$dest" && ! -L "$dest" ]]; then
    if [[ -d "$dest" && ! -f "$dest/SKILL.md" && ! -L "$dest/$name" ]]; then
      echo "  AVISO: $dest es un directorio real sin SKILL.md (posible categoría o carpeta ajena); se omite para no romperlo." >&2
      return 0
    fi
    local backup="${dest}.bak.$(date +%Y%m%d%H%M%S)"
    echo "  AVISO: $dest es un directorio o archivo real (no symlink); se respalda en $backup para evitar symlinks anidados." >&2
    run mv "$dest" "$backup"
  fi

  run ln -sfn "${skill_dir%/}" "$dest"
  echo "  skill ($origin_label): $name -> $dest"
}

link_skills_from_root() {
  local source_root="$1"
  local target_dir="$2"
  local origin_label="$3"

  for skill_dir in "$source_root"/*/; do
    [[ -f "${skill_dir}SKILL.md" ]] || continue
    link_one_skill "$skill_dir" "$target_dir" "$origin_label"
  done
}

link_skills_into() {
  local target_dir="$1"
  run mkdir -p "$target_dir"
  link_skills_from_root "$REPO_DIR/skills" "$target_dir" "public"

  if [[ ${#PRIVATE_DIRS[@]} -gt 0 ]]; then
    local pdir
    for pdir in "${PRIVATE_DIRS[@]}"; do
      link_skills_from_root "$pdir" "$target_dir" "private"
    done
  fi
}

if [[ ${#PRIVATE_DIRS[@]} -gt 0 ]]; then
  echo "Skills privadas detectadas: ${PRIVATE_DIRS[*]}"
fi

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

if [[ $DO_HERMES -eq 1 ]]; then
  echo "4. Hermes (~/.hermes/skills/agent-skills)"
  link_skills_into "$HOME/.hermes/skills/agent-skills"
fi

if [[ $DO_HOOKS -eq 1 ]]; then
  echo "5. Harness (~/.agents/harness)"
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
# Solo sobrescribe las claves polaper-*; conserva Orca y cualquier otro hook previo.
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

POLAPER_SCRIPTS = (
    "pre_tool_guard.py",
    "stop_verify.py",
    "prompt_secret_guard.py",
    "session_context.py",
)

def group_script_ids(group: dict) -> set[str]:
    ids: set[str] = set()
    for h in group.get("hooks", []):
        cmd = str(h.get("command", ""))
        for s in POLAPER_SCRIPTS:
            if s in cmd:
                ids.add(s)
    return ids

dst, src = Path(sys.argv[1]), Path(sys.argv[2])
incoming = json.loads(src.read_text(encoding="utf-8"))["hooks"]
existing = {}
if dst.exists():
    shutil.copy2(dst, dst.with_suffix(".json.bak"))
    existing = json.loads(dst.read_text(encoding="utf-8"))

hooks = existing.setdefault("hooks", {})
for event, entries in incoming.items():
    current = hooks.setdefault(event, [])
    for entry in entries:
        entry_scripts = group_script_ids(entry)
        replaced = False
        for idx, prev in enumerate(current):
            if entry_scripts and (group_script_ids(prev) & entry_scripts):
                current[idx] = entry
                replaced = True
                break
        if not replaced:
            current.append(entry)

dst.write_text(json.dumps(existing, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
PY
    else
      echo "[dry-run] merge $REPO_DIR/harness/claude/settings.hooks.json -> $local_claude_settings"
    fi
  fi
fi

echo "Listo."
