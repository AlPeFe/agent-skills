# Prompt de reconstrucción: `<NOMBRE_STACK>`

Copia y adapta este archivo como `PROMPT.md` en la raíz del repositorio de recuperación del stack. Rellena todos los marcadores `<...>` con placeholders seguros y sin incluir secretos reales.

```markdown
# Reconstrucción completa de <NOMBRE_STACK>

Eres el encargado de reconstruir `<NOMBRE_STACK>` en este host desde cero usando únicamente los archivos de este repositorio y los secretos proporcionados fuera de git.

## Reglas obligatorias

1. No borres volúmenes, bases de datos ni archivos existentes sin confirmación explícita.
2. No desactives autenticación, TLS ni controles de acceso para "hacer que funcione".
3. No imprimas valores de secretos, tokens ni contraseñas en salidas, logs ni commits.
4. Pega las salidas reales de cada comando de verificación; no las sustituyas por resúmenes.
5. Si falta un prerrequisito, un binario o un secreto, detente e indícalo con exactitud.

## Variables y rutas del entorno

- Directorio del repositorio: `<RUTA_REPO>`
- Directorio de datos persistentes: `<RUTA_DATOS>`
- Dominio o URL base de verificación: `https://<app.example.com>`
- Archivo de entorno local (no versionado): `stack/.env`

## Fase 1: comprobar prerrequisitos

Verifica sistema operativo, espacio libre en disco, RAM disponible y versiones exactas requeridas:

- `<runtime-1>` versión esperada: `<vX.Y.Z>`
- `docker` y `docker compose` (o motor equivalente)
- Herramientas auxiliares: `<curl, jq, systemctl, etc.>`

Si alguna versión difiere de `docs/REBUILD.md`, anótalo antes de continuar.

## Fase 2: instalación idempotente

Ejecuta el instalador del repositorio y comprueba que no sobrescribe configuración previa:

1. `bash install.sh`
2. Verifica que las rutas generadas apuntan al `$HOME` actual y que los permisos son correctos (`chmod 600` en archivos de entorno).

## Fase 3: configuración de secretos

1. Copia `stack/.env.example` a `stack/.env` solo si no existe.
2. Solicita al operador (o inyecta desde gestor externo) las variables marcadas como obligatorias en `docs/REBUILD.md`.
3. Comprueba que `git status` no muestra ningún archivo `.env`, clave ni credencial sin ignorar.

## Fase 4: arranque ordenado

Levanta los servicios siguiendo el orden exacto de `docs/REBUILD.md`:

1. Red y volúmenes persistentes (o restauración de backup si se proporciona).
2. Servicios base (base de datos, caché, colas) y espera de estado `healthy`.
3. Servicios de aplicación y tareas programadas (`systemd` o timers si aplica).

## Fase 5: smoke checks de extremo a extremo

Ejecuta todas las comprobaciones y adjunta su salida real:

1. Estado de contenedores/servicios: todos activos y sin reinicios continuos.
2. Endpoint de salud local/público: código HTTP `200` y respuesta esperada.
3. Prueba funcional controlada: ejecuta una operación real de lectura/escritura en entorno seguro y verifica el delta antes y después.
4. Revisión breve de logs recientes: cero errores críticos ni fallos de conexión.

## Fase 6: limpieza de la prueba

Elimina el registro, archivo o recurso temporal creado durante la Fase 5 y confirma que el estado volvió al punto inicial.

## Informe final obligatorio

Entrega al terminar:
- Tabla de fases (`OK` / `FALLO` / `PENDIENTE`) con evidencia breve.
- Versiones reales instaladas en el host.
- Cualquier incidencia encontrada y pasos manuales que queden pendientes (por ejemplo, DNS, certificados o restauración de backup histórico).
```
