<p align="center">
  <img src="assets/logo.svg" alt="agent-skills (AGT AI &amp; Agents)" width="460">
</p>

<p align="center">
  <strong>Skills portables (<code>SKILL.md</code>) y harness determinista en español para Antigravity (T3 Code), Claude Code, Hermes y agentes compatibles.</strong>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/linea-AGT%20AI%20%26%20Agents-161715?labelColor=c6b5ff" alt="AGT AI &amp; Agents">
  <img src="https://img.shields.io/badge/skills-23%20portables-161715?labelColor=2aa36b" alt="23 skills portables">
  <a href="https://github.com/AlPeFe/brand">
    <img src="https://img.shields.io/badge/brand-alpefe%20%2F%20polaper-161715?labelColor=5aa2ff" alt="Brand alpefe / polaper">
  </a>
</p>

---

## Skills (`skills/`)

| Skill | Qué hace |
|---|---|
| [polaper-mode](skills/polaper-mode/SKILL.md) | **Modo de trabajo** (`/polaper-mode <objetivo>`). Divide en tareas, clasifica por tamaño y tipo, delega lo paralelo, exige evidencia antes de afirmar y revisión adversarial en tareas L, y sigue hasta terminar. |
| [research](skills/research/SKILL.md) | **Investigación práctica sin paywalls** (web, GitHub, Reddit, YouTube, Hacker News, registros). Enrutamiento a fuentes primarias, fallback en cascada, triangulación y protección anti *prompt injection*. |
| [brand-guidelines](skills/brand-guidelines/SKILL.md) | Flujo ligero de **branding bajo demanda** (`brand.md` + `tokens.json`) con validador determinista (`check_brand.py`). Para la marca `alpefe` / `polaper`, la guía, los tokens y las fuentes viven en [AlPeFe/brand](https://github.com/AlPeFe/brand). |
| [ask-when-unclear](skills/ask-when-unclear/SKILL.md) | Detecta dudas de alcance, enfoque o criterios antes de tocar código y pregunta solo lo que no se puede deducir. |
| [decision-records](skills/decision-records/SKILL.md) | Registra decisiones técnicas o de diseño como ADR en `docs/adr/<tipología>/` con índice global. |
| [unslop](skills/unslop/SKILL.md) | Quita patrones de escritura de IA en prosa (reglas 3–33 de [pstack/unslop](https://github.com/cursor/plugins/blob/main/pstack/skills/unslop/SKILL.md) de `poteto`, MIT) con protección de citas/datos, defensa anti *prompt injection* y script determinista (`check_slop.py`). |
| [ui-unslop](skills/ui-unslop/SKILL.md) | **Anti-slop para UI/CSS** (HTML, JSX/TSX, Razor, Vue, Svelte). Elimina estética genérica de IA (bordes laterales de acento, menús numerados, tarjetas repetitivas, jerga técnica visible) con preview HTTP local y QA visual. |
| [visual-change-variants](skills/visual-change-variants/SKILL.md) | Ante cambios visuales ambiguos, genera un preview aislado del componente con 2 a 4 variantes para elegir antes de editar el código. |
| [draw-style](skills/draw-style/SKILL.md) | **Estilo dibujado a mano** para páginas personales: papel y tinta, trazos SVG que tiemblan (`sketch.py`), letra manuscrita autoalojada y una capa fija encima del scroll. |
| [3d-character](skills/3d-character/SKILL.md) | Pipeline para crear NPCs humanos semi-chibi 3D al estilo PSX / *Tokyo Bus Guide* × Nintendo 3DS con texturas pintadas ortográficas, esculpido anatómico en Blender 5.3 y validación en Godot 4. |
| [3d-environment](skills/3d-environment/SKILL.md) | Pipeline para construir entornos y calles urbanas japonesas 3D en Blender 5.3, Godot 4 y visor Three.js/WebGL con texturas PBR CC0, relieve arquitectónico retranqueado, árboles *alpha-cutout*, Vertex Color AO y cielo panorámico. |
| [ayn-thor](skills/ayn-thor/SKILL.md) | Patrones bajo demanda de setup inicial, auditoría de salud y seguridad, backup y actualización de emuladores, launchers, utilidades y drivers en AYN Thor vía ADB (Wi-Fi o USB) o en modo guiado. |
| [android-debloat](skills/android-debloat/SKILL.md) | **Limpieza reversible de Android por ADB** para móviles, tablets y Android TV genéricos: auditoría de solo lectura (`usagestats`, Widevine L1/L3), plan `Safe/Caution/Keep` en dry-run y generación obligatoria de `restore.sh` antes de aplicar cambios (`adb_debloat.py`). |
| [qbittorrent-selective](skills/qbittorrent-selective/SKILL.md) | Descarga selectiva de archivos individuales dentro de torrents multifichero vía qBittorrent WebUI API v2 (v4/v5) con filtrado por texto/idioma/extensión y comprobación/re-escaneo opcional en `kivotos`. |
| [minerva-archive](skills/minerva-archive/SKILL.md) | Busca juegos en Minerva Archive por juego e idioma (o plataforma/grupo), propone alternativas si ese idioma no existe y descarga solo el archivo elegido reutilizando `qbittorrent-selective`. |
| [homelab-ops](skills/homelab-ops/SKILL.md) | **Operación y despliegue en homelab** (Docker Compose, K3s, túneles, NAS compatible con reposo de discos y verificación post-deploy). Protege servicios críticos, exige higiene de secretos y lee la topología local desde configuración privada externa (`~/.config/homelab-ops/inventory.json`). |
| [stack-recovery-repo](skills/stack-recovery-repo/SKILL.md) | **Repositorios de recuperación ante desastres (DR)** para stacks autoalojados: empaquetado sin secretos ni IPs privadas con `PROMPT.md` reconstruible de principio a fin, `.env.example`, manifiestos y smoke checks. |
| [security-audit](skills/security-audit/SKILL.md) | **Auditoría AppSec y pre-publicación** para repositorios, PRs (`--diff`), servicios, APIs y servidores MCP (`.mcp.json`): escaneo de secretos, inyecciones, segunda pasada anti falsos positivos, triaje de hallazgos externos y revisión antes de publicar o desplegar. |
| [fork-upstream-audit](skills/fork-upstream-audit/SKILL.md) | **Auditoría de forks frente a upstream**: triage de commits ahead/behind, clasificación de parches propios frente a cambios del proyecto original, mapa de conflictos y control de licencia antes de hacer rebase o cherry-pick (`upstream_diff.py`). |
| [product-ship](skills/product-ship/SKILL.md) | **Lanzamiento y empaquetado OSS**: recon pre-release, GitHub Actions con SHA pinning y permisos mínimos, licencia `MIT`/`MIT-NC`, capturas y gráficas desde `HEAD`, README sin slop, Release multiplataforma y copy calibrado para X (`<= 280`), LinkedIn y Show HN (`check_release_ready.py`). |
| [cli-mcp-builder](skills/cli-mcp-builder/SKILL.md) | **CLIs componibles y servidores MCP** en Rust (`rmcp`) o .NET (`ModelContextProtocol` 2.x, NativeAOT, cero Electron): contrato JSON (`discover/resolve/read/write`), transporte STDIO/HTTP stateless, capa semántica y evaluación antes/después con OTEL/SigNoz (`eval_mcp_suite.py`). |
| [demo-video](skills/demo-video/SKILL.md) | **Vídeos demo y grabaciones de terminal** (Blender, FFmpeg, VHS/asciinema): captura verificada contra `HEAD`, audio silenciado en headless, compuerta obligatoria de borrador 720p antes del render final, ducking de BGM y comprobación con `ffprobe` (`mux_and_probe.py`). |
| [onnx-cpu-ml](skills/onnx-cpu-ml/SKILL.md) | **Inferencia ONNX en CPU con presupuesto estricto de RAM**: poda de vocabulario, cuantización INT8/INT4/híbrida, patrón de worker efímero de ~0 MB RSS en reposo y tabla comparativa de precisión, latencia p50/p95 y memoria (`bench_rss_latency.py`). |

## Harness determinista (`harness/`)

Las reglas mecánicas salen del prompt y se aplican con código (detalles en [harness/README.md](harness/README.md)):
- **`PreToolUse` (`pre_tool_guard.py`)**: bloquea lectura de `.env`/claves (`~/.ssh`, `~/.aws`, `gh/hosts.yml`, `.netrc`, `*.pem`/`*.key`) en lectura directa y shell, `sshpass`, `rm -rf`/`rm -fr`, `git push --force` a `main`/`master` en cualquier orden, volcados de Bitwarden (`bw`/`bws`), secretos en línea, atribución a IA (`Co-Authored-By`), ramas con clave Jira, acciones destructivas sobre `protected_services` y fugas de IPs/hostnames del inventario privado en repos públicos. Pide confirmación explícita (`force_ask`) en operaciones externas o irreversibles (`git push`, `gh release create`, `gh pr merge`, `kubectl apply|delete`, `tofu apply`, `docker compose down -v`, `adb shell pm uninstall|disable-user`). Funciona en Antigravity y Claude Code con el mismo script.
- **`Stop` (`stop_verify.py`)**: al cerrar turno, pasa `check_slop.py` en docs `.md` modificados, pasa `check_ui_slop.py` en archivos UI modificados (omitiendo `skills/draw-style/`), ejecuta `check_brand.py` solo si está activado explícitamente (`"checkBrand": true` en `.agent-verify.json` o `BRAND_CHECK=1`) y corre `.agent-verify.json` si el proyecto define build o smoke checks.
- **`PreInvocation` / `UserPromptSubmit` (`prompt_secret_guard.py`)**: detecta secretos de alta confianza pegados en el prompt (`hf_`, `ghp_`, `github_pat_`, `AKIA...`, claves privadas PEM, `sshpass -p`), advierte para no repetirlos ni guardarlos y corta el turno si detecta una clave privada PEM.
- **`SessionStart` (`session_context.py`)**: inyecta una vez por sesión un resumen rápido de rama Git, archivos modificados, últimos 3 commits, presencia de `.agent-verify.json` y aviso si `origin` apunta a GitHub.
- **Git (`lefthook.yml`)**: `gitleaks`, `ui-unslop` en UI en stage, `audit_repo.py --fail-on High` y `unslop` en `pre-commit`; bloqueo de atribución IA en `commit-msg`; control de rama y fuga de inventario privado en `pre-push`.
- **Plantillas (`harness/templates/`)**: contexto base `AGENTS.md` (<60 líneas) y perfiles listos de `.agent-verify.json` para Rust, .NET, Python y `agent-skills`.

## Flujo de `polaper-mode`

```mermaid
flowchart TD
    P["/polaper-mode objetivo"] --> U{"¿Dudas que obliguen<br/>a rehacer trabajo?"}
    U -->|sí| Q["ask-when-unclear<br/>1 ronda, 1-3 preguntas"]
    U -->|no| T
    Q --> T["Dividir y clasificar<br/>tamaño S / M / L + tipo"]
    T --> DOM{"¿Dominio especializado?"}
    DOM -->|UI o copy| UI["brand-guidelines / visual-change-variants<br/>ui-unslop / draw-style"]
    DOM -->|CLI o MCP| MCP["cli-mcp-builder<br/>Rust / .NET + evals"]
    DOM -->|general| EX["Ejecutar playbook<br/>(o subagentes si es L)"]
    UI --> EX
    MCP --> EX
    EX --> VER["Verificar con evidencia real<br/>+ hooks deterministas"]
    VER --> SEC{"¿Público, seguridad<br/>o release?"}
    SEC -->|sí| SP["security-audit<br/>+ product-ship"]
    SEC -->|no| ADR
    SP --> ADR{"¿Hubo decisión?"}
    ADR -->|sí| DR["decision-records"]
    ADR -->|no| UNS
    DR --> UNS["unslop + check_slop.py<br/>si hubo prosa"]
    UNS --> OK{"¿Queda algo del objetivo?"}
    OK -->|sí| T
    OK -->|necesita al usuario| H["Preguntar al final"]
    OK -->|no| S["Resumen final<br/>formato TDAH"]
```

## Instalación

### Opción 1: Instalador del repo (recomendado para T3 Code + Antigravity + Claude + Hermes)
Enlaza por symlink todas las skills en `~/.agents/skills`, `~/.gemini/config/skills`, `~/.claude/skills` y opcionalmente `~/.hermes/skills`:

```bash
git clone https://github.com/AlPeFe/agent-skills.git ~/dev/agent-skills
cd ~/dev/agent-skills
./install.sh --all --hooks --hermes
```

Opciones útiles:
- `--dry-run`: muestra los cambios antes de aplicarlos.
- `--antigravity`, `--claude`, `--hermes`: selecciona destinos concretos (con `--all`, también enlaza `~/.hermes/skills` si el directorio existe).
- `--private-dir <ruta>`: enlaza además un directorio local de skills privadas (también vía `AGENT_SKILLS_PRIVATE_DIR`).
- `--hooks`: enlaza `~/.agents/harness` y fusiona los 4 hooks (`polaper-safety-guard`, `polaper-stop-verify`, `polaper-prompt-secret-guard`, `polaper-session-context`) preservando cualquier hook previo (como Orca).

### Separación entre skills públicas y privadas
Este repositorio es **público**: todo lo que vive en `skills/` debe estar libre de IPs privadas, nombres de máquina internos o credenciales.

- **Skills privadas locales**: colócalas fuera del repo en `~/.config/agent-skills/private/skills` (o en `private-skills/` dentro del clon, ignorado en `.gitignore`). También puedes pasar `--private-dir <ruta>` o definir `AGENT_SKILLS_PRIVATE_DIR`.
- **Instalación conjunta segura**: `./install.sh` autodetecta esos directorios privados y enlaza tanto las skills públicas como las privadas en los harnesses seleccionados. Si en destino existe un directorio real previo (no symlink), avisa y lo respalda con sufijo `.bak.<timestamp>` antes de enlazar para evitar symlinks anidados.
- **Configuración sensible por máquina**: datos privados de infraestructura o inventario viven fuera del repo (por ejemplo `~/.config/homelab-ops/inventory.json` con `chmod 600`), nunca dentro de `skills/`.

### Opción 2: Manifiestos de plugin (Antigravity y Claude Code)
El repositorio incluye manifiestos ligeros para cargarlo como bundle de plugin en entornos compatibles:
- **Antigravity**: [.antigravity-plugin/plugin.json](.antigravity-plugin/plugin.json) (declara el paquete con `skills/` y referencia a `harness/antigravity/hooks.json`; el descubrimiento nativo carga `skills/` automáticamente y `./install.sh --hooks` registra los hooks globales).
- **Claude Code**: [.claude-plugin/plugin.json](.claude-plugin/plugin.json) (manifiesto ligero con `skills/` y `harness/claude/settings.hooks.json`).

### Opción 3: `npx skills` (cross-agent)
```bash
npx skills add AlPeFe/agent-skills -g
```

## Uso diario

### 1. Invocar skills en T3 Code (Antigravity / Claude), Hermes u Orca
| Qué quieres hacer | Cómo pedirlo |
|---|---|
| Arrancar una tarea en modo autónomo | `/polaper-mode <objetivo>` (en Claude Code) o "usa la skill `polaper-mode` para `<objetivo>`" |
| Investigar tecnología, herramientas o datos externos | "usa `research` para investigar `<tema>`" (o se activa sola al pedir comparativas, verificación o investigación externa) |
| Aplicar una marca concreta en UI o copy | `/brand-<nombre>` o "aplica `brand-<nombre>` a esta pantalla" |
| Limpiar un texto que suena a IA | "pasa `unslop` a este texto" o `python3 ~/.agents/skills/unslop/scripts/check_slop.py <archivo.md>` |
| Skills automáticas (`ask-when-unclear`, `visual-change-variants`, `decision-records`, `ui-unslop`, `security-audit`) | Se activan solas según la petición o desde `polaper-mode`. |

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
2. **Gate automático al cerrar turno (`Stop`)**: crea `.agent-verify.json` (puedes partir de `harness/templates/agent-verify.*.json`) con los comandos que deben pasar siempre. La validación de marca es opt-in (`"checkBrand": true`):
   ```json
   {
     "commands": ["dotnet build --nologo"],
     "timeout": 90,
     "checkBrand": false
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

## Validación del repositorio y evals de triggers

```bash
python3 scripts/validate_repo.py
python3 evals/check_triggers.py
python3 evals/check_triggers.py --self-test
```

La suite [evals/triggers.json](evals/triggers.json) y [evals/check_triggers.py](evals/check_triggers.py) (con soporte `--json` y `--self-test`, sin dependencias externas) comprueban de forma determinista:
- Cobertura 100% de todas las carpetas `skills/*/SKILL.md` (ninguna skill sin pruebas positivas y negativas).
- Parseo YAML estricto del frontmatter, coincidencia `name` = carpeta, `description` no vacía y techo de 20 KB por `SKILL.md`.
- Enrutado negativo explícito en los pares de colisión entre skills hermanas (`unslop` / `ui-unslop` / `draw-style` / `visual-change-variants` / `brand-guidelines`, `homelab-ops` / `security-audit` / `stack-recovery-repo`, `minerva-archive` / `qbittorrent-selective`, `ayn-thor` / `android-debloat`, `product-ship` / `demo-video`, `cli-mcp-builder` / `onnx-cpu-ml`, `fork-upstream-audit` / `security-audit`).
