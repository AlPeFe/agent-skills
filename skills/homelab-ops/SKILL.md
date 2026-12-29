---
name: homelab-ops
description: >-
  Operaciones seguras en servidores propios y homelab (SSH sin contraseñas en claro, Docker Compose,
  K3s, OpenTofu, túneles Zero Trust, montajes NAS compatibles con reposo de discos y verificación
  en vivo post-deploy). Activar al desplegar, actualizar, migrar o diagnosticar servicios en nodos
  propios. No usar para auditorías AppSec de código fuente ni revisión de vulnerabilidades antes de
  publicar un repositorio (usar security-audit).
---

# Homelab Ops

Flujo determinista para operar, desplegar y diagnosticar servicios en servidores propios sin filtrar secretos, sin romper servicios críticos y verificando siempre el estado real publicado.

## Cuándo usar

- Desplegar, actualizar, reiniciar o migrar servicios en un nodo propio (Docker Compose, K3s, OpenTofu, `systemd` o túneles `cloudflared`).
- Revisar consumo de RAM, espacio en disco o estado de servicios en un servidor remoto o estación local.
- Configurar o depurar montajes NAS (SMB/NFS) y accesos detrás de un túnel Zero Trust.
- Comprobar que un despliegue quedó realmente activo en su URL pública o local, sin respuestas viejas en caché.

## Cuándo NO usar

- Auditoría AppSec de código fuente, revisión de vulnerabilidades o hardening previo a publicar un repositorio: usar `security-audit`.
- Cambios locales de código o diseño que no tocan ningún host ni despliegue.

## Inventario privado de hosts

La topología real del entorno nunca se guarda en git. El script [scripts/homelab_verify.py](scripts/homelab_verify.py) busca el inventario privado en este orden:

1. Flag `--inventory <ruta>`.
2. Variable de entorno `HOMELAB_INVENTORY`.
3. Ruta por defecto `~/.config/homelab-ops/inventory.json` (con permisos `chmod 600`).

Para crear el inventario local, copia la plantilla pública [resources/inventory.template.json](resources/inventory.template.json) fuera del repositorio y rellena tus nodos, presupuestos de RAM y servicios protegidos sin incluir secretos.

## Reglas de higiene de secretos

1. Nunca incrustes contraseñas SSH, tokens ni claves privadas en comandos, scripts, archivos del repositorio ni en `inventory.json`.
2. Exige acceso mediante alias en `~/.ssh/config` y clave SSH (`BatchMode=yes`).
3. Para credenciales de API o servicios externos, usa variables de entorno, `--pass-file` o un gestor externo (por ejemplo `bws`, u opcionalmente `request_secret` si el entorno lo ofrece).
4. Si el usuario pega una contraseña o token en el chat, no lo repitas en comandos ni salidas y propone moverlo a clave SSH o gestor de secretos.

## Flujo operativo

### Paso 1: pre-flight y guardia de servicios protegidos

Antes de tocar cualquier host, ejecuta la comprobación de solo lectura:

```bash
python3 scripts/homelab_verify.py preflight --host <alias> --json
```

La salida comprueba cuatro puntos sin modificar el sistema:
- Conectividad SSH en modo `BatchMode=yes` (sin pedir contraseña).
- Presupuesto de RAM configurado frente a la memoria libre real.
- Lista `protected_services` del inventario y estado actual de cada servicio.
- Políticas activas del nodo (túnel Zero Trust y montajes NAS).

Nunca detengas, reinicies ni modifiques un servicio listado en `protected_services` sin confirmación explícita del usuario.

### Paso 2: aplicar cambios respetando convenciones del nodo

- **Zero Trust:** si el inventario marca `zero_trust.skip_redundant_app_auth: true` para el dominio del servicio (por ejemplo detrás de Cloudflare Access), no añadas contraseñas ni tokens redundantes a nivel de aplicación salvo petición expresa.
- **Presupuesto de RAM:** comprueba que el nuevo servicio y su consumo en reposo caben dentro de `ram_budget_gb` con margen libre suficiente.
- **NAS, reposo de discos y unidades `systemd --user`:** cuando `spindown_safe: true`, usa opciones que no mantengan los discos despiertos (`noatime`, `x-systemd.automount`, `x-systemd.idle-timeout` en montajes kernel, o `rclone mount` sin root con caché VFS) y evita procesos de sondeo continuo sobre el punto de montaje. Consulta [references/nas-and-systemd.md](references/nas-and-systemd.md) para montaje SMB rootless, unidades `systemd --user` y convenciones de puertos.
- **Limpiezas destructivas:** ejecuta siempre una simulación previa (`--dry-run`, `tofu plan` o listado explícito de archivos, volúmenes o contenedores) y pide confirmación antes de borrar datos o recursos.

### Paso 3: verificación en vivo post-deploy (obligatoria)

No des un despliegue por completado solo porque el contenedor arrancó o el push terminó. Verifica la URL real servida:

```bash
python3 scripts/homelab_verify.py postdeploy \
  --url "https://app.apps.example.com" \
  --expect-text "<commit-o-marcador>" \
  --expect-header "cache-control=no-cache" \
  --json
```

El comando valida:
- Código HTTP 2xx en la respuesta en vivo.
- Cabeceras de caché (`Cache-Control`, `ETag`, `CF-Cache-Status`, `Age`) para detectar contenido obsoleto en CDN o proxy.
- Presencia de cada `--expect-text` (hash de commit, versión o texto nuevo) y cada `--expect-header`.
- Si el servicio reporta telemetría (por ejemplo SigNoz), añade `--telemetry-url "<url>"` o revisa trazas recientes para confirmar ausencia de errores nuevos.

## Autocomprobación del script

```bash
python3 scripts/homelab_verify.py --self-test
```

## Reglas operativas

- Ejecuta `preflight` antes de cualquier cambio remoto y `postdeploy` antes de declarar un despliegue listo.
- No operes con contraseñas en claro ni con `sshpass`.
- No toques ningún servicio de `protected_services` sin aprobación explícita.
- No escribas IPs privadas reales, nombres de hosts personales ni nombres de servicios internos en repositorios públicos.
