# Agent Skills

Skills portables (estándar `SKILL.md`) y harness determinista en español para **Antigravity (T3 Code)**, **Claude Code (T3 Code / Orca)** y cualquier agente compatible con Agent Skills.

## Skills (`skills/`)

| Skill | Qué hace |
|---|---|
| [polaper-mode](skills/polaper-mode/SKILL.md) | **Modo de trabajo** (`/polaper-mode <objetivo>`). Divide en tareas, clasifica por tamaño y tipo, delega lo paralelo, verifica con evidencia real y sigue hasta terminar. |
| [brand-guidelines](skills/brand-guidelines/SKILL.md) | Plantilla y flujo de **branding bajo demanda** (`brand.md` + `tokens.json`) con validador determinista de colores (`check_brand.py`). |
| [ask-when-unclear](skills/ask-when-unclear/SKILL.md) | Detecta dudas de alcance, enfoque o criterios antes de tocar código y pregunta solo lo que no se puede deducir. |
| [decision-records](skills/decision-records/SKILL.md) | Registra decisiones técnicas o de diseño como ADR en `docs/adr/<tipología>/` con índice global. |
| [concise-output](skills/concise-output/SKILL.md) | Respuestas al grano: resultado primero, formato más claro (tabla, gráfico, lista o texto breve) y sin relleno. |
| [unslop](skills/unslop/SKILL.md) | Quita patrones de escritura de IA en prosa + script determinista (`check_slop.py`). Adaptada al español de [poteto/noodle](https://github.com/poteto/noodle) (MIT). |
| [visual-change-variants](skills/visual-change-variants/SKILL.md) | Ante cambios visuales ambiguos, genera un preview aislado del componente con 2 a 4 variantes para elegir antes de editar el código. |

## Harness determinista (`harness/`)

Las reglas mecánicas salen del prompt y se aplican con código (detalles en [harness/README.md](harness/README.md)):
- **`PreToolUse` (`pre_tool_guard.py`)**: bloquea lectura de `.env`/claves (`~/.ssh`, `~/.aws`, `gh/hosts.yml`), volcados de Bitwarden (`bw`/`bws`), comandos destructivos, atribución a IA (`Co-Authored-By`) y ramas con clave Jira. Funciona en Antigravity y Claude Code con el mismo script.
- **`Stop` (`stop_verify.py`)**: al cerrar turno, pasa `check_slop.py` en docs modificados y ejecuta `.agent-verify.json` si el proyecto define build o smoke checks.
- **Git (`lefthook.yml`)**: `gitleaks` en `pre-commit`, bloqueo de atribución IA en `commit-msg` y control de rama en `pre-push`.
- **Plantilla `AGENTS.md`**: contexto base corto (<60 líneas) por repositorio.

## Flujo de `polaper-mode`

```mermaid
flowchart TD
    P["/polaper-mode objetivo"] --> U{"¿Dudas que obliguen<br/>a rehacer trabajo?"}
    U -->|sí| Q["ask-when-unclear<br/>1 ronda, 1-3 preguntas"]
    U -->|no| T
    Q --> T["Dividir y clasificar<br/>tamaño S / M / L + tipo"]
    T --> BR{"¿Toca UI o copy?"}
    BR -->|sí| BG["brand-guidelines /<br/>visual-change-variants"]
    BR -->|no| EX["Ejecutar playbook<br/>(o subagentes si es L)"]
    BG --> EX
    EX --> VER["Verificar con evidencia real<br/>+ hooks deterministas"]
    VER --> ADR{"¿Hubo decisión?"}
    ADR -->|sí| DR["decision-records"]
    ADR -->|no| UNS
    DR --> UNS["unslop + check_slop.py<br/>si hubo prosa"]
    UNS --> OK{"¿Queda algo del objetivo?"}
    OK -->|sí| T
    OK -->|necesita al usuario| H["Preguntar al final"]
    OK -->|no| S["Resumen final<br/>concise-output"]
```

## Instalación

### Opción 1: Instalador del repo (recomendado para T3 Code + Antigravity + Claude)
Enlaza por symlink todas las skills en `~/.agents/skills`, `~/.gemini/config/skills` y `~/.claude/skills`:

```bash
git clone https://github.com/AlPeFe/agent-skills.git ~/dev/agent-skills
cd ~/dev/agent-skills
./install.sh --all --hooks
```

Usa `--dry-run` si quieres ver los cambios antes de aplicarlos, o `--antigravity` / `--claude` para instalar solo uno.

### Opción 2: `npx skills` (cross-agent)
```bash
npx skills add AlPeFe/agent-skills -g
```

## Validación del repositorio

```bash
python3 scripts/validate_repo.py
```
