# Harness determinista y secretos

Las skills guían el criterio del agente, pero los prompts son probabilísticos. Esta carpeta saca las reglas mecánicas del prompt y las aplica por código en Antigravity (T3 Code), Claude Code y Git.

## Qué incluye

| Archivo | Para qué sirve |
|---|---|
| [scripts/pre_tool_guard.py](scripts/pre_tool_guard.py) | Hook `PreToolUse` (H2/H4): bloquea lectura de `.env`/claves (`~/.ssh`, `~/.aws`, `gh/hosts.yml`, `.netrc`, `.pem/.key`) tanto en lectura de archivos como en shell, bloquea `sshpass`, `rm -rf/-fr /`, `git push --force/-f` sobre `main/master`, tokens/claves PEM en comandos o ediciones, atribución IA y ramas Jira. Lee `~/.config/homelab-ops/inventory.json` (o `$HOMELAB_INVENTORY`) para pedir confirmación en servicios protegidos y frenar fugas de IPs/hostnames privados a GitHub. Exige confirmación explícita en operaciones externas (`git push`, `gh release create`, `gh pr merge`, `kubectl apply/delete`, `tofu apply`, `docker compose down -v`, `adb shell pm uninstall/disable-user`; desactivable con `ALLOW_UNATTENDED_EXTERNAL=1`). |
| [scripts/stop_verify.py](scripts/stop_verify.py) | Hook `Stop` (H1): pasa `check_slop.py` en `.md` modificados (omitiendo `skills/unslop/SKILL.md`), `check_ui_slop.py` en archivos UI modificados (omitiendo `skills/draw-style/`), ejecuta `check_brand.py` solo bajo opt-in (`"checkBrand": true` en `.agent-verify.json` o `BRAND_CHECK=1`) y corre los comandos de `.agent-verify.json`. |
| [scripts/prompt_secret_guard.py](scripts/prompt_secret_guard.py) | Hook `PreInvocation` / `UserPromptSubmit` (H3): revisa la entrada inicial del usuario (`invocationNum == 0` en Antigravity) buscando tokens (`hf_`, `ghp_`, `github_pat_`, `AKIA...`), `sshpass -p` y claves privadas PEM. Avisa sin repetir el valor y corta la ejecución ante claves PEM. |
| [scripts/session_context.py](scripts/session_context.py) | Hook `SessionStart` (H5): inyecta en menos de 50 ms la rama actual, cantidad de cambios locales, últimos 3 commits, presencia de `.agent-verify.json` y aviso si `origin` apunta a GitHub. |
| [antigravity/hooks.json](antigravity/hooks.json) | Configuración lista para `~/.gemini/config/hooks.json` (o `.agents/hooks.json` por proyecto) con claves `polaper-*` independientes para no tocar otros hooks como Orca. |
| [claude/settings.hooks.json](claude/settings.hooks.json) | Bloque `hooks` para fusionar en `~/.claude/settings.json` (o `.claude/settings.json`). |
| [git/lefthook.yml](git/lefthook.yml) | Red de seguridad Git (H7): `gitleaks`, `unslop`, `ui-unslop` y `audit_repo.py --fail-on high` en `pre-commit`, bloqueo de `Co-Authored-By` en `commit-msg`, control de rama Jira y comprobación anti-fuga de inventario privado en `pre-push`. |
| [templates/AGENTS.md](templates/AGENTS.md) | Plantilla corta (<60 líneas) de contexto base por repositorio. |
| [templates/agent-verify.rust.json](templates/agent-verify.rust.json), [agent-verify.dotnet.json](templates/agent-verify.dotnet.json), [agent-verify.python.json](templates/agent-verify.python.json), [agent-verify.agent-skills.json](templates/agent-verify.agent-skills.json) | Plantillas de `.agent-verify.json` listas por stack (con `checkBrand` desactivado por defecto). |

## Instalación rápida

1. Enlaza skills y hooks en `~/.agents/`, Antigravity, Claude Code y opcionalmente Hermes:
   ```bash
   ./install.sh --all --hooks
   ./install.sh --all --hooks --hermes
   ```
2. En proyectos donde quieras verificación de build o smoke automática en `Stop`, copia una plantilla de `harness/templates/agent-verify.*.json` como `.agent-verify.json` en la raíz:
   ```json
   {
     "commands": ["dotnet build --nologo"],
     "timeout": 120,
     "checkBrand": false
   }
   ```
   Si quieres activar la comprobación de colores contra `tokens.json`, cambia `"checkBrand": true` o exporta `BRAND_CHECK=1`.
3. Para el nivel Git (funciona con cualquier agente y commits manuales), copia `harness/git/lefthook.yml` a tu repo y ejecuta `lefthook install`.

## Autopruebas

Los cuatro scripts del harness incluyen `--self-test` determinista y offline:

```bash
python3 harness/scripts/pre_tool_guard.py --self-test
python3 harness/scripts/stop_verify.py --self-test
python3 harness/scripts/prompt_secret_guard.py --self-test
python3 harness/scripts/session_context.py --self-test
```

## Secretos con Bitwarden y agentes IA

Regla base: **el secreto real nunca debe entrar en la ventana de contexto del LLM**.

| Capa | Configuración recomendada |
|---|---|
| **1. Bloqueo en prompt y herramientas** | `prompt_secret_guard.py` detecta secretos pegados en el prompt y corta claves PEM. `pre_tool_guard.py` impide leer `.env`, `~/.ssh`, `~/.aws`, `hosts.yml`, `.netrc` o ejecutar `sshpass`, `bw get`, `bws secret get` o `printenv`. |
| **2. Secretos en disco** | Sustituir `.env` planos por `.env.schema` o `.env.template` sin valores reales. |
| **3. Inyección externa (Bitwarden)** | Guardar credenciales de desarrollo en **Bitwarden Secrets Manager (`bws`)** o variables fuera del shell del agente, y usar alias SSH con clave en `~/.ssh/config`. |
| **4. Última barrera en Git** | `gitleaks`, `audit_repo.py --fail-on high` y chequeo anti-fuga de inventario privado vía `lefthook.yml`. |
