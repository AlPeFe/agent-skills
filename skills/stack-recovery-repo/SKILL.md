---
name: stack-recovery-repo
description: >-
  Empaquetado de un stack autoalojado (Docker Compose, manifiestos, unidades systemd y scripts)
  como repositorio privado de recuperación ante desastres sin secretos, con PROMPT.md listo para
  reconstrucción completa por un agente, plantillas .env.example y comprobaciones de humo. No
  usar para operar, desplegar o diagnosticar servidores vivos (usar homelab-ops).
---

# Stack Recovery Repo

Convierte un stack autoalojado que ya funciona en un repositorio privado y limpio que permita reconstruirlo desde cero sin depender de memoria ni exponer credenciales.

## Cuándo usar

- Empaquetar un stack existente (Compose, manifiestos, unidades `systemd`, scripts y documentación) para poder reconstruirlo tras la pérdida de un host.
- Preparar un `PROMPT.md` verificable para que una persona o un agente levante el stack paso a paso en una máquina nueva.
- Estandarizar plantillas `.env.example`, `install.sh` idempotente y smoke checks de un conjunto de servicios propios.

## Cuándo NO usar

- Operar, desplegar, reiniciar o diagnosticar servicios en un servidor vivo: usar `homelab-ops`.
- Auditar vulnerabilidades AppSec de código fuente antes de publicar una aplicación: usar `security-audit`.

## Principio rector

El repositorio funciona como un manual ejecutable de reconstrucción, no como un volcado de archivos. Debe incluir qué versiones reales corren, qué datos quedan fuera de git, cómo se instala de forma idempotente y cómo se demuestra que quedó operativo.

## Estructura recomendada

```text
README.md          resumen, diagrama de flujo, tabla de servicios y arranque rápido
PROMPT.md          encargo paso a paso para reconstrucción autónoma
install.sh         instalador idempotente que reescribe rutas con $HOME
.gitignore         exclusión explícita de .env, claves y volúmenes de datos
stack/             compose.yaml + .env.example (solo placeholders)
systemd/           unidades y plantillas *.env.example (si aplica)
docs/              ARQUITECTURA.md, REBUILD.md y OPERACIONES.md
```

## Flujo en 5 pasos

### Paso 1: inventario medido desde el host vivo

Registra versiones exactas medidas en ejecución (versiones de runtimes, tags fijos o digests de imágenes, unidades activas y puertos). Nunca documentes de memoria ni dejes `:latest` sin anotar la versión real probada.

### Paso 2: documentación con decisiones y límites reales

- `docs/ARQUITECTURA.md`: recoge el motivo técnico medido detrás de cada decisión no obvia para evitar regresiones futuras.
- `docs/REBUILD.md`: orden exacto de arranque, secretos a rellenar manualmente y lista explícita de datos no regenerables (bases de datos, volúmenes persistentes, certificados).
- `docs/OPERACIONES.md`: tareas rutinarias y fallos conocidos con comando de diagnóstico y recuperación.

### Paso 3: redactar `PROMPT.md` ejecutable

Parte de la plantilla [references/prompt-template.md](references/prompt-template.md). Incluye restricciones duras, orden cerrado de despliegue, prueba funcional de punta a punta con verificación medible y limpieza de artefactos de prueba.

### Paso 4: higiene estricta de secretos e IPs

- Cero contraseñas, tokens, claves privadas ni direcciones IP privadas RFC 1918 hardcodeadas. Usa placeholders claros en `.env.example` y variables de entorno en Compose/unidades.
- Lista los ficheros sensibles uno a uno en `.gitignore` en lugar de reglas amplias que oculten configuración legítima.
- En `install.sh`, usa copias que no pisen `.env` existente (`cp --update=none` o comprobación previa `[ -e ... ]`) y adapta rutas a `$HOME`.
- Antes de hacer push, pasa el escáner de `security-audit` y busca por valor literal los secretos reales del host para confirmar cero coincidencias.

### Paso 5: validación en sandbox y anti-deriva

Prueba `install.sh` con un `HOME` temporal aislado (`HOME=/tmp/stack_sandbox bash install.sh`) sin tocar el entorno real ni habilitar servicios del host. Publica en un repositorio **privado** y refleja cualquier cambio futuro del host en el mismo turno (actualizando también la lista de archivos de `install.sh`).
