<p align="center">
  <img src="assets/logo.svg" alt="agent-skills (AGT AI &amp; Agents)" width="460">
</p>

<p align="center">
  <strong>Skills portables (<code>SKILL.md</code>) y harness determinista en español para Antigravity (T3 Code), Claude Code y agentes compatibles.</strong>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/linea-AGT%20AI%20%26%20Agents-161715?labelColor=c6b5ff" alt="AGT AI &amp; Agents">
  <img src="https://img.shields.io/badge/skills-13%20portables-161715?labelColor=2aa36b" alt="13 skills portables">
  <a href="https://github.com/AlPeFe/brand">
    <img src="https://img.shields.io/badge/brand-alpefe%20%2F%20polaper-161715?labelColor=5aa2ff" alt="Brand alpefe / polaper">
  </a>
</p>

---

## Skills (`skills/`)

| Skill | Qué hace |
|---|---|
| [polaper-mode](skills/polaper-mode/SKILL.md) | **Modo de trabajo** (`/polaper-mode <objetivo>`). Divide en tareas, clasifica por tamaño y tipo, delega lo paralelo, verifica con evidencia real y sigue hasta terminar. |
| [research](skills/research/SKILL.md) | **Investigación práctica sin paywalls** (web, GitHub, Reddit, YouTube, Hacker News, registros). Enrutamiento a fuentes primarias, fallback en cascada, triangulación y protección anti *prompt injection*. |
| [brand-guidelines](skills/brand-guidelines/SKILL.md) | Flujo ligero de **branding bajo demanda** (`brand.md` + `tokens.json`) con validador determinista (`check_brand.py`). Para la marca `alpefe` / `polaper`, la guía, los tokens y las fuentes viven en [AlPeFe/brand](https://github.com/AlPeFe/brand). |
| [ask-when-unclear](skills/ask-when-unclear/SKILL.md) | Detecta dudas de alcance, enfoque o criterios antes de tocar código y pregunta solo lo que no se puede deducir. |
| [decision-records](skills/decision-records/SKILL.md) | Registra decisiones técnicas o de diseño como ADR en `docs/adr/<tipología>/` con índice global. |
| [unslop](skills/unslop/SKILL.md) | Quita patrones de escritura de IA en prosa (reglas 3–33 de [pstack/unslop](https://github.com/cursor/plugins/blob/main/pstack/skills/unslop/SKILL.md) de `poteto`, MIT) + script determinista (`check_slop.py`). |
| [visual-change-variants](skills/visual-change-variants/SKILL.md) | Ante cambios visuales ambiguos, genera un preview aislado del componente con 2 a 4 variantes para elegir antes de editar el código. |
| [draw-style](skills/draw-style/SKILL.md) | **Estilo dibujado a mano** para páginas personales: papel y tinta, trazos SVG que tiemblan (`sketch.py`), letra manuscrita autoalojada y una capa fija encima del scroll. |
| [3d-character](skills/3d-character/SKILL.md) | Pipeline para crear NPCs humanos semi-chibi 3D al estilo PSX / *Tokyo Bus Guide* × Nintendo 3DS con texturas pintadas ortográficas, esculpido anatómico en Blender 5.3 y validación en Godot 4. |
| [3d-environment](skills/3d-environment/SKILL.md) | Pipeline para construir entornos y calles urbanas japonesas 3D en Blender 5.3 y Godot 4 con texturas PBR CC0, relieve arquitectónico retranqueado, árboles *alpha-cutout*, Vertex Color AO y cielo panorámico. |
| [ayn-thor](skills/ayn-thor/SKILL.md) | Patrones bajo demanda de setup inicial, auditoría de salud y seguridad, backup y actualización de emuladores, launchers, utilidades y drivers en AYN Thor vía ADB (Wi-Fi o USB) o en modo guiado. |
| [qbittorrent-selective](skills/qbittorrent-selective/SKILL.md) | Descarga selectiva de archivos individuales dentro de torrents multifichero vía qBittorrent WebUI API v2 (v4/v5) con filtrado por texto/idioma/extensión y comprobación/re-escaneo opcional en `kivotos`. |
| [minerva-archive](skills/minerva-archive/SKILL.md) | Busca juegos en Minerva Archive por juego e idioma (o plataforma/grupo), propone alternativas si ese idioma no existe y descarga solo el archivo elegido reutilizando `qbittorrent-selective`. |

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
    OK -->|no| S["Resumen final<br/>formato TDAH"]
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

## Uso diario

### 1. Invocar skills en T3 Code (Antigravity / Claude) u Orca
| Qué quieres hacer | Cómo pedirlo |
|---|---|
| Arrancar una tarea en modo autónomo | `/polaper-mode <objetivo>` (en Claude Code) o "usa la skill `polaper-mode` para `<objetivo>`" |
| Investigar tecnología, herramientas o datos externos | "usa `research` para investigar `<tema>`" (o se activa sola al pedir comparativas, verificación o investigación externa) |
| Aplicar una marca concreta en UI o copy | `/brand-<nombre>` o "aplica `brand-<nombre>` a esta pantalla" |
| Limpiar un texto que suena a IA | "pasa `unslop` a este texto" o `python3 ~/.agents/skills/unslop/scripts/check_slop.py <archivo.md>` |
| Skills automáticas (`ask-when-unclear`, `visual-change-variants`, `decision-records`) | Se activan solas según la petición o desde `polaper-mode`. |

### 2. Crear branding para un proyecto nuevo
Para productos de `alpefe` / `polaper`, usa directamente [AlPeFe/brand](https://github.com/AlPeFe/brand) (láminas visuales, `BRAND.md`, `tokens.json`, `tokens.css` y fuentes `.woff2` / `.ttf` + `OFL`). Si necesitas una marca separada para otro proyecto:
```bash
cp -r ~/dev/agent-skills/skills/brand-guidelines ~/dev/agent-skills/skills/brand-miapp
```
1. En `skills/brand-miapp/SKILL.md`: cambia `name: brand-miapp` y añade `disable-model-invocation: true` si quieres cargarla solo cuando la pidas.
2. Renombra y rellena `references/brand-template.md` -> `brand.md` y `references/tokens.template.json` -> `tokens.json`.
3. Reejecuta `./install.sh --all` para enlazar la nueva skill.
4. Valida cambios UI contra tus tokens:
   ```bash
   python3 ~/.agents/skills/brand-miapp/scripts/check_brand.py --tokens ~/.agents/skills/brand-miapp/references/tokens.json src/styles.css
   ```

### 3. Activar validación automática en un proyecto
En la raíz de cualquier repositorio donde trabajes con agentes:
1. **Contexto base**: copia `harness/templates/AGENTS.md` como `AGENTS.md` y rellena los comandos reales de build/arranque.
2. **Gate automático al cerrar turno (`Stop`)**: crea `.agent-verify.json` con los comandos que deben pasar siempre (si falla, el agente recibe el error y se autocorrige):
   ```json
   {
     "commands": ["dotnet build --nologo"],
     "timeout": 90
   }
   ```
3. **Barrera Git independiente del agente**:
   ```bash
   cp ~/dev/agent-skills/harness/git/lefthook.yml .
   lefthook install
   ```

### 4. Actualizar skills y hooks
Como `install.sh` crea symlinks, basta con bajar los últimos cambios:
```bash
cd ~/dev/agent-skills && git pull
```
Solo hace falta volver a ejecutar `./install.sh --all` si se añade una carpeta de skill nueva.

## Validación del repositorio

```bash
python3 scripts/validate_repo.py
```
