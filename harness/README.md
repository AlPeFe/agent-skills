# Harness determinista y secretos

Las skills guían el criterio del agente, pero los prompts son probabilísticos. Esta carpeta saca las reglas mecánicas del prompt y las aplica por código en Antigravity (T3 Code), Claude Code y Git.

## Qué incluye

| Archivo | Para qué sirve |
|---|---|
| [scripts/pre_tool_guard.py](scripts/pre_tool_guard.py) | Bloquea lectura de `.env`/claves (`~/.ssh`, `~/.aws`, `gh/hosts.yml`), `rm -rf /`, `git push --force` a main/master, atribución IA en commits/PRs y ramas con clave Jira. |
| [scripts/stop_verify.py](scripts/stop_verify.py) | Gate al cerrar turno: pasa `check_slop.py` en `.md` modificados y ejecuta `.agent-verify.json` si el proyecto define comandos de build o smoke check. |
| [antigravity/hooks.json](antigravity/hooks.json) | Configuración lista para `~/.gemini/config/hooks.json` (o `.agents/hooks.json` por proyecto). |
| [claude/settings.hooks.json](claude/settings.hooks.json) | Bloque `hooks` para fusionar en `~/.claude/settings.json` (o `.claude/settings.json`). |
| [git/lefthook.yml](git/lefthook.yml) | Red de seguridad independiente del agente: `gitleaks`, `unslop` en docs staged, bloqueo de `Co-Authored-By` en `commit-msg` y aviso de rama Jira. |
| [templates/AGENTS.md](templates/AGENTS.md) | Plantilla corta (<60 líneas) de contexto base por repositorio. |

## Instalación rápida

1. Enlaza skills y scripts en `~/.agents/`:
   ```bash
   ./install.sh --all --hooks
   ```
2. En proyectos donde quieras verificación de build/smoke automática en `Stop`, crea `.agent-verify.json` en la raíz:
   ```json
   {
     "commands": ["dotnet build --nologo"],
     "timeout": 90
   }
   ```
3. Para el nivel Git (funciona con cualquier agente y commits manuales), copia `harness/git/lefthook.yml` a tu repo y ejecuta `lefthook install`.

## Secretos con Bitwarden + agentes IA

Regla base: **el secreto real nunca debe entrar en la ventana de contexto del LLM**.

| Capa | Configuración recomendada |
|---|---|
| **1. Bloqueo local (ya activo)** | `pre_tool_guard.py` impide leer `.env`, `~/.ssh`, `~/.aws`, `hosts.yml` o ejecutar `bw get` / `bws secret get` / `printenv`. |
| **2. Secretos en disco** | Sustituir `.env` planos por `.env.schema` o `.env.template` sin valores reales. |
| **3. Inyección / Proxy (Bitwarden)** | **Opción ligera (manteniendo Bitwarden):** guardar las credenciales de desarrollo en **Bitwarden Secrets Manager (`bws`)** y usar **Varlock** (o un wrapper fuera del agente) para inyectar placeholders/env al arrancar la app, no en el shell del agente.<br>**Opción completa self-hosted:** desplegar **Infisical + Agent Vault** (proxy HTTP que sustituye `{{SECRET:...}}` en red) para tokens de API/CI de agentes, manteniendo Bitwarden para contraseñas humanas. |
| **4. Última barrera en Git** | `gitleaks` vía `lefthook.yml` en `pre-commit`. |
