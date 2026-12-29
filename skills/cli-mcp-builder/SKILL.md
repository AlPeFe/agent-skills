---
name: cli-mcp-builder
description: >-
  Diseño, construcción y evaluación basada en evidencia de CLIs componibles (Rust y .NET
  NativeAOT), servidores MCP (ModelContextProtocol 2.x y rmcp), capas semánticas sobre bases
  de datos o ERPs, higiene de memoria y trazas por rol, y suites de regresión con OTEL/SigNoz.
  No usar para cuantizar o evaluar modelos ONNX locales en CPU (usar onnx-cpu-ml), operar
  servidores/infra (usar homelab-ops) ni auditorías AppSec (usar security-audit).
---

# CLI & MCP Builder

Guía práctica para construir herramientas CLI limpias, servidores MCP robustos en `.NET` o `Rust` y harnesses de agentes evaluados con métricas reales antes de aceptar cambios.

## Cuándo usar

- Diseñar o implementar una herramienta CLI componible con contrato JSON estable en `Rust` o `.NET NativeAOT`.
- Construir, migrar o depurar servidores MCP (STDIO o Streamable HTTP) conectados a bases de datos, APIs o ERPs.
- Curar la capa semántica de un esquema legado, separar roles de visibilidad de trazas o endurecer la higiene de memoria del agente.
- Medir antes y después cambios en prompts, herramientas o recuperación usando una suite JSONL y telemetría OTEL/SigNoz.

## Cuándo NO usar

- **Modelos ML/ONNX locales en CPU (poda, cuantización, RSS de workers):** usar `onnx-cpu-ml`.
- **Despliegue, mantenimiento o diagnóstico de hosts y contenedores propios:** usar `homelab-ops`.
- **Auditoría AppSec, revisión de vulnerabilidades o `.mcp.json`:** usar `security-audit`.

## 1. Contrato CLI componible (Rust / .NET NativeAOT primero)

- Elegir `Rust` o `.NET NativeAOT` por defecto: cero Electron, presupuesto estricto de RAM en reposo y arranque rápido. Evitar Python salvo justificación clara.
- Exponer verbos estables y componibles: `discover` (listar entidades/esquemas), `resolve` (traducir nombres humanos a IDs canónicos), `read` (consulta sin efectos) y `write` (mutación validada, idealmente con `--dry-run`), además de `--version` y `doctor`.
- Soportar `--json` con esquema estable en `stdout`; enviar logs y diagnósticos exclusivamente a `stderr`.
- Devolver códigos de salida limpios: `0` éxito, `1` error operativo o de negocio, `2` argumentos o configuración inválidos.

## 2. Ingeniería de servidores MCP

Consultar el detalle técnico y ejemplos de código en [references/dotnet-rust-mcp.md](references/dotnet-rust-mcp.md):

- **.NET:** usar `ModelContextProtocol` 2.x en NuGet y descartar APIs obsoletas de `0.x-preview`.
- **Rust:** usar `rmcp` con esquemas tipados (`schemars`) y `tracing_subscriber` redirigido siempre a `stderr`.
- **Disciplina STDIO:** `stdout` solo transporta frames JSON-RPC; cualquier `Console.WriteLine`, banner o log en `stdout` corrompe el protocolo.
- **Transporte HTTP:** configurar modo stateless por defecto para sobrevivir reinicios y réplicas. Al operar detrás de proxy inverso con OAuth/OpenIddict, preservar cabeceras `X-Forwarded-*`, desactivar buffering en streaming y validar `iss`, `aud` y scopes.

## 3. Harness de agente y curación de capa semántica

- **Frontera MCP vs LLM:** mantener CRUD determinista, validación de entrada, deduplicación y políticas RLS dentro de las herramientas MCP. El LLM normaliza la intención del usuario y redacta la respuesta.
- **Curación de esquemas legados:** no adivinar columnas crípticas. Agrupar preguntas breves en lotes pequeños para el experto de dominio con soporte explícito de `skip` para aplazar campos dudosos.
- **Cero redacción silenciosa:** nunca ocultar ni truncar silenciosamente datos devueltos por una consulta; informar límites o paginación de forma explícita.
- **Trazas y memoria con higiene:** aislar SQL, nombres internos de herramientas y trazas detrás de flags por rol (nunca filtrar fontanería al usuario final). Bloquear el guardado de saludos, cortesías o ruido efímero en memoria a largo plazo.

## 4. Evaluación obligatoria guiada por evidencia

Antes de conservar un cambio de prompt, herramienta o capa semántica, medir primero una línea base fija y comparar contra el candidato usando trazas OTEL/SigNoz o ejecuciones reproducibles:

- Guardar cada ejecución en un directorio con marca propia (`runs/<stamp>/`) para no sobrescribir la línea base.
- Comparar tasa de acierto, latencia p50/p95, conteo de llamadas a herramientas, caché de prefijo (invalidaciones) y ausencia de fugas de SQL o fontanería en respuestas al usuario final.

```bash
python3 scripts/eval_mcp_suite.py --baseline runs/base.jsonl --candidate runs/cand.jsonl
python3 scripts/eval_mcp_suite.py --baseline runs/base.jsonl --candidate runs/cand.jsonl --json
python3 scripts/eval_mcp_suite.py --self-test
```
