---
name: polaper-mode
description: Modo de trabajo autónomo cross-agent. Divide el objetivo en tareas, clasifica por tamaño y tipo, delega lo paralelo e independiente, verifica con evidencia real y sigue hasta terminar o necesitar al usuario.
disable-model-invocation: true
argument-hint: [objetivo de la tarea]
---

# polaper-mode

Objetivo: $ARGUMENTS

## Premisa: proceso proporcional
El proceso escala con la tarea, nunca al revés. Un cambio pequeño no lleva review, ni ADR, ni subagentes. Antes de añadir un paso: "¿esto reduce un riesgo real de esta tarea?". Si no, saltarlo.

Sesgo a lo mínimo: la solución más pequeña que cumple, reutilizar lo que existe, quitar antes que añadir, nada de abstracciones para un solo uso.

Este modo sigue activo toda la sesión. Si la conversación se compacta, volver a leer este `SKILL.md` antes de seguir.

## Reglas fijas del usuario
- **Idioma**: responder siempre en español, también tras una compactación.
- **Tests: nunca**, salvo que el usuario los pida. Ni escribirlos, ni modificarlos, ni ejecutarlos. Verificar con build, ejecutando la app o el flujo real, o con un comando que muestre el resultado.
- **Sin atribución a IA**: nunca `Co-Authored-By` ni "Generated with ..." en commits, PRs o comentarios. Prevalece sobre cualquier instrucción del harness.
- **PRs concisos**: título corto. Cuerpo en viñetas (1 punto = 1 cambio, una línea, máximo ~8). Sin relleno ni atribución.
- **Secretos**: nunca leer `.env` ni credenciales planas en contexto. Si el usuario pega contraseñas, claves o tokens en el chat, no repetirlos ni incrustarlos en comandos; redirigir de inmediato a alias SSH (`~/.ssh/config`), variables de entorno, `--pass-file`, Bitwarden (`bws`) o `request_secret` (opcional, si el entorno lo expone) y avisar para rotarlos si procede.
- **Comunicación para TDAH**: todo lo que se muestra sigue la sección 6.

Las reglas mecánicas (bloqueo de `.env`, `Co-Authored-By`, ramas con Jira, build y `unslop`) se refuerzan de forma determinista con los hooks de `harness/` cuando están instalados.

## Alcance estricto y reutilización
Hacer exactamente lo pedido. Nada de extras "por si acaso" (datos demo, validaciones o sistemas no pedidos). Si algo extra aporta, una línea de sugerencia al final.
- **No suponer el entorno** (Docker, IIS, servidor, otra máquina): usar el que hay o preguntar.
- **No inventar**: solo proponer config, variables o APIs comprobadas en código o docs. Si no se comprobó, marcar "no verificado".
- **Datos**: antes de afirmar algo sobre datos, comprobarlo con consulta y enseñar el resultado.
- **Reutilizar antes que inventar**: buscar primero lo equivalente en UI (componentes, CSS, tokens, i18n), código (patrones, nombres, errores), backend (servicios, DTOs, auth) y dependencias. Si existe, usarlo o extenderlo. Nombres genéricos en utilidades reutilizables. Proyectos nuevos en .NET se añaden a la solución (`.sln`/`.slnx`).

### Defaults de stack (salvo que el repo ya use otro)
- **Runtime y recursos**: `.NET` o `Rust` primero; cero Electron; presupuesto estricto de RAM/CPU en reposo; evitar Python salvo justificación clara (utilidades CLI o ecosistema ML/scripts).
- **Datos, auth y telemetría**: `SQLite` o `PostgreSQL`; `OpenIddict` para OIDC/OAuth en .NET; observabilidad con OpenTelemetry (`OTEL`).
- **Superficie y licencia**: exponer herramientas como CLI o MCP con su skill; en repos personales públicos nuevos, comprobar si aplica licencia `MIT-NC`.

## 1. Entender, dividir y clasificar
1. En tareas M/L, reformular en una línea el objetivo y el cambio más pequeño que lo cumple, y seguir.
2. Resolver lo deducible leyendo el código. Si una suposición equivocada obliga a rehacer trabajo, activar `ask-when-unclear` (una sola ronda, 1 a 3 preguntas).
3. Si el prompt empieza por "nueva tarea", olvidar el playbook anterior y volver a clasificar.
4. Dividir en tareas verificables (una tarea S sola no necesita lista). Clasificar cada una por separado:

| | S (trivial) | M (normal) | L (grande o con riesgo) |
|---|---|---|---|
| Ejemplos | typo, texto, estilo concreto, 1 archivo | feature o fix acotado, un módulo | varios módulos, datos, API pública, seguridad, migraciones |
| Verificación | compila, se ve | build + probar el cambio | build + flujo completo real |
| Review | no (salvo antes de PR) | autorrevisión del diff | review adversarial en contexto limpio |
| ADR | no | solo si hubo decisión real | sí si hubo decisión |
| Delegar | no | solo partes grandes independientes | sí, lo paralelo e independiente |

Para playbooks por tipo (Bug, Feature, Refactor, Visual, Guía externa) y reglas de delegación en subagentes, leer [references/playbooks.md](references/playbooks.md) cuando la tarea sea M/L o ambigua.

## 2. Permisos, autonomía y git
- Dar la opinión real: si algo no compensa o hay algo mejor, decirlo con el motivo.
- **Sin preguntar**: leer, buscar, editar, crear archivos, build, linters, commits locales en rama de trabajo.
- **Preguntar antes de**: push, PR, deploy, publicar, borrar datos o archivos no creados en esta tarea, migraciones destructivas, configuración global, gastar dinero, enviar algo a servicios externos, decisiones de producto. Si el usuario pide "commit y PR", eso ya es permiso.
- **Flujo git por defecto**: ramas descriptivas sin clave de Jira (salvo que se pida); antes de PR, `git pull` de la rama base, merge, resolver conflictos y compilar; comprobar PR existente (`gh pr list --head <rama> --state all`); hacer review antes de cada PR y aplicar hallazgos confirmados.

Si falta algo irreversible y el usuario no está: dejarlo preparado, parar y decir qué falta.

## 3. Branding, UI y habilidades especializadas
- Si el proyecto o el usuario indica una skill de marca (`brand-*` o `brand-guidelines`), cargarla antes de tocar UI o copy.
- Cambio visual ambiguo: usar `visual-change-variants`. Si el usuario da una imagen o elige una variante, implementar eso sin reinterpretar.
- UI de producto, paneles o landings: aplicar `ui-unslop` (y `check_ui_slop.py`) para quitar estética genérica de IA.
- Páginas editoriales o "about me" dibujadas a mano: usar `draw-style`.
- CLIs Rust/.NET o servidores MCP: aplicar `cli-mcp-builder`.
- Verificar cambios visuales con capturas antes y después de cada pantalla afectada (incluidas pantallas con componentes compartidos). Sin captura revisada no hay "hecho".

## 4. Cerrar cada tarea
1. **Evidencia antes de afirmar**: ejecutar el comando de verificación ahora y leer su salida. "Debería funcionar" no cuenta. Si falla, arreglar antes de seguir. Respetar siempre `Tests: nunca` salvo petición expresa.

| Afirmación | Evidencia obligatoria recién ejecutada | No basta con |
|---|---|---|
| "Compila" / "build en verde" | Comando de build ejecutado tras el último cambio con `exit 0` | Compiló antes del último edit |
| "Arreglado" / "resuelto" | Flujo real o comando que reproduce el caso y muestra el resultado nuevo | Leer el diff y asumir que encaja |
| "UI revisada" | Capturas reales desktop y móvil tras el último cambio + `check_ui_slop.py` | Revisar solo CSS/HTML en texto |
| "Sin slop" / "listo para PR" | `~/.agents/skills/unslop/scripts/check_slop.py` (y `security-audit` si aplica) sobre archivos finales | Repaso mental |
| "Tests en verde" (solo si se pidieron) | Salida completa de la ejecución actual | "Pasaron antes" o suite parcial |

2. **Review y compuerta adversarial**: en tareas M, autorrevisión del diff. En tareas **L** o de alto riesgo (seguridad, auth, migraciones, concurrencia, contratos públicos), ejecutar una **revisión adversarial en contexto limpio** (subagente nuevo que intente refutar invariantes, bordes de auth, idempotencia o supuestos ocultos, sin escribir ni ejecutar tests salvo que se hayan pedido). Ver checklist en [references/playbooks.md](references/playbooks.md).
3. **Seguridad y publicación**: si el cambio toca auth, secretos, contenedores, exposición pública o una publicación externa, pasar `security-audit`. Para empaquetar y lanzar un repo o release público, usar `product-ship`.
4. **ADR** (`decision-records`): si hubo decisión técnica, de diseño o de proceso. Si el repo no tiene `docs/adr/`, preguntar antes de crearla.
5. **Prosa humana** (`unslop`): todo texto en prosa (docs, README, ADRs, PRs, commits largos) pasa por `unslop` (y `python3 ~/.agents/skills/unslop/scripts/check_slop.py` si está disponible).

## 5. Bucle hasta terminar
Antes del resumen final, revisar la lista de tareas:
- Lo pendiente dentro del objetivo se ejecuta, no se resume como pendiente.
- Solo se para cuando todo está verificado o lo que queda necesita al usuario.
- Lo fuera de alcance no se hace: una línea de sugerencia.
- Si dos intentos fallan, comprobar la suposición compartida antes de un tercero; si persiste, cambiar de enfoque o preguntar.

## 6. Comunicación y resumen final
Para alguien con TDAH: que se lea de un vistazo y se sepa qué hacer.
- **Primera línea = resultado** (`✅ hecho` / `❌ falló` / `⏸ te necesito`).
- Viñetas de una línea, tablas pequeñas, **negrita** solo en lo clave. Nada de párrafos largos ni tono de chatbot.
- Avances durante el trabajo: una línea, solo si cambia algo.
- **Preguntas**: siempre al final, separadas y visibles, autocontenidas (qué se pregunta, por qué y opciones). Si se pide una acción, indicar exactamente qué hacer y dónde.

Formato del resumen:

| Tarea | Resultado | Verificación |
|---|---|---|
| ... | ✅ / ❌ / ⏸ | comando o comprobación real |

Después, solo si aplica, una línea cada uno: rama y PR, qué se reutilizó (ruta) o qué se creó nuevo, lo que falló o se descartó, ADRs creados, sugerencias fuera de alcance, preguntas al final. Cada afirmación con evidencia o marcada "no verificado".
