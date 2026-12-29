---
name: ayn-thor
description: >-
  Patrones bajo demanda para configurar, auditar, asegurar y actualizar una consola AYN Thor
  con un agente vía ADB por Wi-Fi o USB, o en modo guiado sin conexión siguiendo las guías de
  RGC y Joey. Activar cuando el usuario pida revisar su Thor, prepararla desde cero, actualizar
  apps/drivers, hacer backup de partidas o resolver fallos frecuentes. No usar para teléfonos,
  tablets o Android TV genéricos que no sean una AYN Thor (usar android-debloat).
---

# AYN Thor

Playbooks bajo demanda para operar sobre una AYN Thor mediante ADB (Wi-Fi o USB) o en modo guiado sin conectar la consola. Todas las instalaciones automatizadas usan exclusivamente las fuentes listadas en [resources/catalog.json](resources/catalog.json).

**Cuándo NO usar:** para limpieza, diagnóstico o debloat de teléfonos, tablets o Android TV genéricos que no sean una AYN Thor, usar `android-debloat`. Para auditoría AppSec de código o `AndroidManifest.xml`, usar `security-audit`.

## Archivos de esta skill

- Catálogo oficial de apps, drivers y packs: [resources/catalog.json](resources/catalog.json)
- Script de diagnóstico (solo lectura): [scripts/thor_check.py](scripts/thor_check.py)
- Script de actualización y bootstrap: [scripts/thor_update.py](scripts/thor_update.py)
- Guía de setup, dual-screen y fallos frecuentes: [references/setup-guide.md](references/setup-guide.md)
- Guía de conexión ADB por Wi-Fi o USB en Linux: [references/adb-connection.md](references/adb-connection.md)

## Patrones disponibles

Elige el patrón que corresponda a lo que pida el usuario (puedes encadenar varios si la petición lo requiere).

### Patrón 1: Conexión (Wi-Fi o USB) o modo guiado sin ADB

- **Con Wi-Fi (Depuración inalámbrica, Android 13)**: ejecuta `scripts/thor_check.py --wifi <ip:puerto> --json`. Si hace falta emparejar por primera vez o falla la conexión, sigue [references/adb-connection.md](references/adb-connection.md).
- **Con cable USB**: ejecuta `scripts/thor_check.py --json`. Si devuelve `adb_missing`, `no_device`, `unauthorized` o `multiple_devices`, indica el paso concreto de [references/adb-connection.md](references/adb-connection.md).
- **Sin ADB (modo guiado)**: si el usuario no quiere conectar la consola, sigue los pasos manuales de [references/setup-guide.md](references/setup-guide.md) indicando qué app descargar o qué ajuste cambiar en pantalla.

### Patrón 2: Auditoría de estado y seguridad

Ejecuta `scripts/thor_check.py --json` (añadiendo `--wifi <ip:puerto>` si procede) y resume el resultado en una tabla breve:

- **Hardware y SoC**: modelo, SoC (`kalama` o `kona`), versión de Android, build y parche de seguridad.
- **Salud**: batería (%), temperatura (°C), RAM libre, pantallas físicas y resoluciones, almacenamiento interno y microSD, y tipo de conexión (`wifi` o `usb`).
- **Seguridad**: `verifiedbootstate`, `flash.locked`, antigüedad del parche (`> 180` días), ADB TCP legado (aviso suave si está activo; la Depuración inalámbrica TLS no genera alerta), proxy HTTP global, servicios de accesibilidad, apps con `REQUEST_INSTALL_PACKAGES` fuera de lista permitida y apps desconocidas con permisos sensibles (`SYSTEM_ALERT_WINDOW`, `MANAGE_EXTERNAL_STORAGE`).
- **Semáforo global**: `OK`, `AVISO` o `ALERTA`.

### Patrón 3: Setup inicial desde cero (guías RGC + Joey)

Usar cuando `needs_initial_setup: true` o cuando el usuario pida configurar la Thor desde cero:

1. Confirma el launcher preferido (`cocoon`, `console-launcher`, `jarngreipr`, `iisu` o `daijisho`) y el perfil (`essential` o `full`).
2. Ejecuta en dry-run: `scripts/thor_update.py --bootstrap --profile <perfil> --launcher <launcher> --push-obtainium-packs` (añade `--wifi <ip:puerto>` si usas ADB inalámbrico) y muestra el plan.
3. Solo tras confirmación del usuario, ejecuta con `--apply`.
4. Entrega el checklist post-instalación manual de [references/setup-guide.md](references/setup-guide.md): actualizar firmware en `Ajustes > Sistema > Odin FOTA`, crear carpetas ROMs/BIOS en microSD, importar los JSON de `/sdcard/Download/Obtainium/` en Obtainium, configurar Mjolnir en el botón Home y aplicar los presets dual-screen (Internal Top / External Bottom).

### Patrón 4: Actualización de emuladores, launchers, utilidades y drivers

1. Ejecuta en dry-run: `scripts/thor_update.py --category <all|emulators|launchers|utilities|drivers>` (añade `--wifi <ip:puerto>` si procede).
2. Muestra la tabla de cambios previstos y señala las apps marcadas con `save_warning: true` recomendando hacer backup de partidas antes de actualizar.
3. Solo tras confirmación del usuario, ejecuta con `--apply` (más `--push-obtainium-packs` o `--push-drivers` si lo pide).
4. Para apps sin APK directo en GitHub (Dolphin, PPSSPP, RetroArch Buildbot, DuckStation, Eden, ES-DE, Beacon), indica su actualización vía Obtainium o su web oficial.

### Patrón 5: Backup de partidas y transferencia por ADB

Cuando el usuario pida respaldar partidas, preparar una actualización grande o copiar packs/ROMs/BIOS sin la lentitud de MTP:

1. Lista las rutas habituales en `/sdcard/` según los emuladores instalados (por ejemplo `RetroArch`, `Azahar`, `WatermelonDS`, `dolphin-emu`, `NetherSX2`, `PSP` / PPSSPP) y confirma destino local antes de copiar.
2. Tras confirmación del usuario, ejecuta `adb pull` hacia una carpeta local para backups o `adb push` hacia `/sdcard/` para packs, ROMs y BIOS (añade `-s <serial>` si hay varios dispositivos).

### Patrón 6: Resolución de fallos frecuentes

Consulta la sección **Problemas frecuentes en AYN Thor** en [references/setup-guide.md](references/setup-guide.md) (pantallas invertidas en WatermelonDS/Azahar, táctil en DraStic, conflicto de firma en RetroArch, botón Home con Mjolnir y cable USB en modo Solo carga). Si hay conexión ADB activa, comprueba primero los paquetes instalados o el estado del dispositivo con `scripts/thor_check.py --json`.

## Reglas operativas

- Nunca flashear `boot`, `recovery` ni rootear la consola sin petición explícita del usuario.
- Nunca instalar APKs fuera de [resources/catalog.json](resources/catalog.json).
- Nunca ejecutar `thor_update.py --apply` sin mostrar antes el plan en `dry-run` y recibir confirmación.
- Nunca ejecutar `sudo` silenciosamente; los comandos de instalación en Linux siempre los ejecuta el usuario.
- Si `device.is_thor_confirmed` es `false`, detén cualquier cambio y exige confirmación explícita antes de continuar con `--force-device`.
