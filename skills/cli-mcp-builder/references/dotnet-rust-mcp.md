# Referencia técnica: MCP en .NET 2.x, Rust rmcp y capa semántica

Notas de implementación verificables para evitar errores recurrentes al construir CLIs componibles, servidores MCP y harnesses de agentes.

## 1. .NET: ModelContextProtocol 2.x vs trampas 0.x

Los modelos suelen generar código de versiones `0.x-preview` (namespaces antiguos, registro manual incompatible o métodos renombrados). Fijar siempre la rama estable `2.x`:

- Paquetes NuGet: `ModelContextProtocol` (`2.x`) para STDIO y `ModelContextProtocol.AspNetCore` (`2.x`) para Streamable HTTP.
- Comprobar versión instalada antes de escribir handlers (`dotnet list package`).

### Disciplina de STDIO en .NET

En transporte STDIO, cualquier texto en `stdout` ajeno a JSON-RPC rompe al cliente MCP. Redirigir todos los logs a `stderr`:

```csharp
var builder = Host.CreateApplicationBuilder(args);
builder.Logging.ClearProviders();
builder.Logging.AddConsole(options =>
{
    options.LogToStandardErrorThreshold = LogLevel.Trace;
});
builder.Services
    .AddMcpServer()
    .WithStdioServerTransport()
    .WithToolsFromAssembly();
await builder.Build().RunAsync();
```

Evitar `Console.WriteLine`, banners de arranque y mensajes de `Microsoft.Hosting.Lifetime` en `stdout`.

### Streamable HTTP stateless, proxy inverso y OAuth/OpenIddict

- **Stateless por defecto:** activar modo sin estado en el transporte HTTP salvo que el servidor necesite notificaciones push de larga duración por sesión. Así el servicio escala, tolera reinicios y no retiene RAM por sesiones abandonadas.
- **Proxy inverso (Nginx / Traefik / Cloudflare):**
  - Configurar `UseForwardedHeaders` (`X-Forwarded-For`, `X-Forwarded-Proto`, `X-Forwarded-Host`) para que las URLs de discovery OAuth usen el dominio público HTTPS.
  - Desactivar buffering en endpoints SSE/streaming (`X-Accel-Buffering: no`) y ajustar timeouts de lectura.
- **OAuth / OpenIddict:**
  - Exponer metadata `/.well-known/oauth-protected-resource` coherente con el issuer real.
  - Validar `iss`, `aud`, expiración y scopes requeridos por herramienta; nunca confiar en cabeceras de usuario sin firma ni delegar RLS al prompt del modelo.

## 2. Rust: rmcp y contrato CLI componible

### Servidor MCP con rmcp

- Usar `rmcp` sobre `tokio` con structs de entrada derivados con `serde::Deserialize` y `schemars::JsonSchema`.
- Configurar `tracing_subscriber::fmt().with_writer(std::io::stderr).init()` antes de iniciar el transporte STDIO.
- Compilar con perfil `release` y medir RSS en reposo; evitar mantener caches ilimitados en memoria.

### Contrato de subcomandos CLI

Para que una herramienta sea componible por humanos y agentes:

| Subcomando | Propósito | Salida `--json` esperada |
|---|---|---|
| `discover` | Listar recursos, tablas, perfiles o capacidades | Array de objetos con `id`, `name`, `kind` |
| `resolve <query>` | Traducir texto ambiguo a ID canónico | Objeto con `id`, `confidence`, `candidates` |
| `read <id>` | Consultar estado sin mutar nada | Payload completo + metadatos de paginación |
| `write <id>` | Aplicar mutación validada (soportar `--dry-run`) | Objeto con `applied`, `changes`, `id` |
| `doctor` | Verificar configuración, permisos y conectividad | Estado por chequeo sin exponer secretos |

## 3. Curación de capa semántica (formato Q&A con skip)

Cuando un esquema ERP o base de datos legada contiene abreviaturas ambiguas, enviar bloques cortos (máximo 5 preguntas) al experto de dominio en lugar de inferir reglas de negocio:

```markdown
### Lote de aclaración (responde con la opción o escribe `skip`)
1. `tbl_mov.cod_tip` (valores frecuentes: `01`, `04`, `99`):
   - Hipótesis: `01` entrada, `04` salida, `99` ajuste interno.
   - ¿Confirmas o corriges? (`skip` si prefieres revisarlo luego)
2. `vw_cli.estado = 'B'`:
   - ¿Debe excluirse por defecto de consultas activas? (`sí` / `no` / `skip`)
```

Reglas asociadas:
- Guardar las respuestas confirmadas como artefacto versionado de la capa semántica (diccionario YAML/JSON).
- Marcar los campos con `skip` como `pending_review` para que la herramienta informe incertidumbre en lugar de inventar semántica.
- **Higiene de memoria del agente:** filtrar mensajes triviales (`hola`, `gracias`, `ok`, pruebas cortas) antes de persistir recuerdos a largo plazo.
- **Visibilidad por rol:** exponer SQL ejecutado, nombres de herramientas y trazas únicamente cuando la sesión tiene rol `operator` o `debug`; en rol `end_user` devolver solo datos de negocio y errores comprensibles.

## 4. Formato JSONL para eval_mcp_suite.py

Cada línea de `baseline.jsonl` y `candidate.jsonl` representa un caso ejecutado (exportado desde un runner local o desde trazas OTEL/SigNoz):

```json
{"id": "q01", "passed": true, "latency_ms": 420, "tool_calls": 2, "role": "end_user", "response": "Hay 14 pedidos pendientes en la delegación norte."}
```

Campos reconocidos:
- `id` (o `case_id`): identificador estable del caso para emparejar baseline y candidato.
- `passed` (o `ok` bool, o `status` igual a `"pass"`/`"ok"`): resultado funcional del caso.
- `latency_ms` (o `duration_ms`): latencia total en milisegundos.
- `tool_calls`: entero o lista de invocaciones realizadas.
- `role`: opcional (`end_user` por defecto; roles `debug`, `operator`, `admin`, `developer` permiten trazas técnicas).
- `response` (o `output` / `answer`): texto final devuelto al usuario, analizado para detectar fugas de SQL o fontanería MCP.
