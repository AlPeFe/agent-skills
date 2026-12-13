# AGENTS.md (plantilla de proyecto)

> Mantener este archivo por debajo de 60 líneas: solo verdades permanentes del repo.
> Flujos, playbooks y branding viven en `skills/`, no aquí.

## Stack y estructura
- **Stack:** `<ej: .NET 10 + React 19 + SQLite>`
- **Carpetas clave:**
  - `src/` -> código de aplicación
  - `docs/adr/` -> decisiones técnicas registradas

## Comandos reales
- **Compilar:** `<ej: dotnet build --nologo>`
- **Arrancar local:** `<ej: dotnet run --project src/Api>`
- **Smoke check:** `<ej: curl -sf http://localhost:5000/health>`

## Reglas del proyecto
- Responder en español.
- No crear ni ejecutar tests salvo petición explícita.
- Reutilizar componentes, tokens CSS y patrones existentes antes de crear nuevos.
- Nunca leer `.env` ni credenciales planas; usar el gestor de secretos del entorno.
- Branding del proyecto: cargar skill `brand-<nombre>` antes de tocar UI o copy.

## Validación automática
Si existe `.agent-verify.json` en la raíz, el hook `Stop` ejecutará sus comandos antes de dar un turno por cerrado. Ejemplo:

```json
{
  "commands": ["dotnet build --nologo"],
  "timeout": 90
}
```
