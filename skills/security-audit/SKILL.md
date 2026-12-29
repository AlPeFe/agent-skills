---
name: security-audit
description: >-
  Auditoría de seguridad AppSec, hardening de empaquetado/contenedores/Android, revisión de
  diffs de PR y configuración MCP antes de publicar un repo, lanzar una versión o desplegar un
  servicio nuevo. No usar para despliegues u operación rutinaria de infraestructura (usar
  homelab-ops) ni para pruebas funcionales generales.
---

# Auditoría de seguridad (security-audit)

Revisión estructurada de seguridad en código, configuración y artefactos antes de publicar o desplegar. Combina escaneo estático determinista con inspección manual y una segunda pasada obligatoria contra falsos positivos.

## Cuándo usar

- Antes de abrir un repositorio al público o lanzar una versión.
- Antes de exponer un servicio web, API, bot o servidor MCP nuevo.
- En revisión de seguridad enfocada al diff de una PR o rama (`--diff <git-ref>`).
- Al revisar hardening de contenedores, manifiestos Android, archivos `.mcp.json`, higiene de secretos, requisitos normativos (RGPD, ENS, EU AI Act) o hallazgos de escáneres externos/homelab.

## Cuándo NO usar

- **Operación o despliegue de infraestructura en producción/homelab:** usar `homelab-ops`.
- **Pruebas funcionales, QA visual o depuración de lógica de negocio sin foco de seguridad:** fuera del alcance de esta skill.

## Regla de autorización y seguridad del entorno de análisis

- Nunca ejecutar explotación activa, fuzzing intrusivo ni escaneos contra objetivos externos o de terceros sin autorización explícita y por escrito del propietario. El análisis se limita al código fuente local, artefactos entregados y entornos locales controlados.
- **Aislamiento al auditar repos no confiables:** iniciar el análisis fuera del repo objetivo para no cargar configuraciones o hooks locales automáticamente. Si necesitas invocar herramientas de compilación o resolución de dependencias sobre código ajeno, bloquea red y scripts arbitrarios (`CARGO_NET_OFFLINE=true`, `PIP_NO_INDEX=1`, `NPM_CONFIG_OFFLINE=true`, evitar ejecutar `build.rs`, `setup.py` o hooks `postinstall`).

## Flujo en 5 pasos

### Paso 1: Pre-escaneo estático determinista (completo o por diff de PR)

Ejecutar el escáner local sin dependencias externas sobre el repositorio objetivo:

```bash
# Escaneo completo con salida JSON
python3 scripts/audit_repo.py <ruta-del-repo> --json

# Modo PR diff-review (escanea solo archivos modificados respecto a una ref Git)
python3 scripts/audit_repo.py <ruta-del-repo> --diff main --json

# Falla en CI (exit 1) si hay hallazgos de severidad High o superior
python3 scripts/audit_repo.py <ruta-del-repo> --fail-on high --json

# Autocomprobación interna del escáner
python3 scripts/audit_repo.py --self-test
```

El escáner cubre secretos/PEM, subprocesos inseguros (`.py` incluyendo llamadas multilínea, `.js`/`.ts`, `.cs`, `.rs`, `.go`), XSS/eval/CORS, `Dockerfile`, `AndroidManifest.xml`, archivos `.mcp.json` (runners sin versión fija, envoltorios de shell y tokens hardcodeados) y bloqueo de escapes por enlaces simbólicos fuera del repositorio.

### Paso 2: Revisión manual (superficie de ataque o diff de PR)

En modo **PR diff-review**, prioriza los cambios que toquen fronteras de confianza: rutas nuevas, autenticación/autorización, validaciones eliminadas, deserialización, nuevos servidores en `.mcp.json` o cambios de dependencias.

Inspecciona puntos de entrada no confiables (HTTP, webhooks, CLI, archivos, IPC, herramientas MCP) cubriendo:

- **SSRF y path traversal:** validación estricta de esquemas/IPs privadas, normalización con `realpath`/prefix check al abrir archivos o descomprimir.
- **XSS, CORS y CSP:** evitar HTML sin sanitizar, bloquear `Access-Control-Allow-Origin: *` junto con credenciales y definir CSP restrictiva.
- **Inyección de comandos y argumentos:** evitar `shell=True`, `cmd /c`, `sh -c`, `Process.Start` con interpolación y separar banderas de valores dinámicos con `--`.
- **Autenticación, sesión y OAuth/OpenIddict:** validación de firma, `aud`/`iss`, rotación de tokens, CSRF, `HttpOnly`/`Secure`/`SameSite`, autorización por recurso (IDOR).
- **SQLi y aislamiento de datos (RLS):** consultas parametrizadas obligatorias y políticas Row-Level Security en entornos multitenant.

### Paso 3: Cadena de suministro, MCP, empaquetado y secretos

- **Servidores MCP (`.mcp.json`):** fijar versiones exactas en `npx`/`uvx`, prohibir envoltorios de shell con argumentos dinámicos y mover cualquier token a variables de entorno o gestor de secretos. Ver checklist en [references/checklists.md](references/checklists.md).
- **Contenedores (`Dockerfile`):** fijar imágenes base por digest `@sha256:`, ejecutar con usuario no-root (`USER`), eliminar `curl | sh` y no copiar secretos en capas de build.
- **Android (`AndroidManifest.xml`):** desactivar `allowBackup`, `usesCleartextTraffic` y `debuggable`, exigir permisos en componentes `exported="true"` y aplicar mínimo privilegio en permisos.
- **Higiene de secretos:** revisar código, archivos `.env` y el historial de Git (`git log` / `gitleaks`). Si hubo exposición, priorizar revocación y rotación antes que reescribir commits.

### Paso 4: Segunda pasada obligatoria contra falsos positivos (gate)

Antes de reportar cualquier hallazgo `High` o `Critical`, ejecuta una verificación independiente sobre el código real:

1. **Leer el contexto completo** alrededor de la línea señalada (caller, middleware, filtros y configuración efectiva).
2. **Trazar alcanzabilidad desde entrada no confiable:** confirmar que un atacante puede controlar el dato sin un guardián o sanitizador previo.
3. **Descartar código muerto, fixtures de prueba y placeholders:** si el archivo es un test, ejemplo o ruta inalcanzable, descartar o rebajar severidad con motivo explícito.
4. **Confirmar ruta de explotación concreta:** si no puedes formular cómo explotarlo en la configuración real, no lo eleves como `High`/`Critical`.

### Paso 5: Cumplimiento normativo y triaje de escáneres externos (opcional)

- **Cumplimiento normativo:** si el proyecto trata datos sensibles, opera en sector regulado o expone IA a usuarios, aplicar [references/checklists.md](references/checklists.md) (RGPD Art. 9, ENS, EU AI Act Art. 50).
- **Triaje de hallazgos externos/homelab (p. ej. informes de Artex u otros escáneres automáticos):** antes de recomendar cambios disruptivos, clasifica cada hallazgo por exposición real (Internet público, detrás de Zero Trust/proxy, LAN interna o loopback), verifica la configuración efectiva en solo lectura (`sshd -T`, puertos en escucha, reglas de túnel) y asegura un mecanismo de recuperación antes de endurecer accesos (por ejemplo, comprobar acceso con clave SSH y respaldo antes de desactivar `PasswordAuthentication`). Consulta la rúbrica en [references/checklists.md](references/checklists.md).

## Formato de salida obligatorio

Entregar siempre una tabla priorizada de mayor a menor severidad (`Critical`, `High`, `Medium`, `Low`) con ruta exacta, vector de explotación concreto y remediación mínima segura:

| Severidad | Archivo:Línea | Hallazgo | Ruta de explotación | Remediación mínima segura |
|---|---|---|---|---|
| Critical | `src/api.py:42` | CORS `*` con credenciales | Sitio externo lee respuestas autenticadas vía `fetch(..., {credentials:'include'})` | Restringir `allow_origins` a una lista explícita de orígenes confiables |

Cerrar con un breve resumen de recuentos por severidad, indicar cuántos candidatos se descartaron en la segunda pasada anti-FP y señalar qué áreas no pudieron verificarse (por ejemplo, secretos rotados en CI o configuración del proxy externo).
