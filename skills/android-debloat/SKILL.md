---
name: android-debloat
description: >-
  Auditoría de solo lectura, limpieza reversible de bloatware, cambio de launcher y comprobación
  de nivel DRM Widevine en cualquier dispositivo Android genérico (Android TV, tablet o teléfono)
  vía ADB por USB o Wi-Fi. No usar en una consola AYN Thor para emuladores, drivers Turnip,
  Obtainium o perfiles de doble pantalla (usar ayn-thor).
---

# Android Debloat

Flujo seguro y reversible para auditar y limpiar dispositivos Android genéricos vía ADB, sin deshabilitar componentes críticos ni perder DRM por sorpresa.

## Cuándo usar

- Auditar paquetes instalados, uso real (`usagestats`) y launcher activo en un Android TV, tablet o móvil vía ADB.
- Deshabilitar o retirar bloatware para el usuario `0` con plan previo clasificado y script de restauración reversible.
- Evaluar la viabilidad de cambiar el launcher o instalar una ROM personalizada comprobando antes el nivel Widevine (`L1`/`L3`).

## Cuándo NO usar

- Configuración específica de una consola AYN Thor (emuladores, drivers Turnip, packs Obtainium, presets dual-screen o backups de partidas): usar `ayn-thor`.

## Descubrimiento automático de `adb`

Muchos entornos Linux tienen `adb` instalado en el SDK pero fuera de `PATH`. El script [scripts/adb_debloat.py](scripts/adb_debloat.py) busca en este orden:

1. Flag `--adb <ruta>`.
2. `adb` en `PATH`.
3. `~/Android/Sdk/platform-tools/adb`.

## Flujo en 4 pasos

### Paso 1: auditoría de solo lectura

Antes de proponer ningún cambio, recoge el inventario real del dispositivo:

```bash
python3 scripts/adb_debloat.py audit --json
```

La auditoría inspecciona sin modificar nada:
- Paquetes habilitados y deshabilitados del usuario actual.
- Uso real reciente mediante `dumpsys usagestats` para no tocar apps que el usuario sí utiliza.
- Launcher activo actual (para no deshabilitar el único launcher configurado).
- Nivel DRM Widevine (`L1`, `L3` o desconocido). **Regla dura:** nunca sugieras desbloquear bootloader ni instalar una custom ROM sin avisar antes del impacto sobre Widevine L1 (degradación a L3 y pérdida de streaming HD).

### Paso 2: plan en modo simulación (`dry-run` por defecto)

Genera el plan clasificando paquetes en `Safe` (bloatware/telemetría sin uso), `Caution` (apps de fabricante con posibles dependencias) y `Keep` (sistema base, launcher activo y apps usadas recientemente):

```bash
python3 scripts/adb_debloat.py plan --json
```

Revisa la tabla con el usuario y exige confirmación explícita sobre la lista exacta antes de aplicar nada.

### Paso 3: generación previa de `restore.sh` y aplicación (`--apply`)

Solo tras confirmación explícita del usuario, ejecuta la aplicación real:

```bash
python3 scripts/adb_debloat.py apply --packages com.example.bloat --apply --json
```

El script genera y verifica **primero** un archivo ejecutable con marca de tiempo `restore_YYYYMMDD_HHMMSS.sh` (con `pm install-existing --user 0` y `pm enable`) antes de ejecutar cualquier `pm disable-user --user 0` o `pm uninstall -k --user 0`. Sin `--apply`, el comando permanece en simulación.

### Paso 4: verificación post-cambio

Vuelve a ejecutar `audit --json`, confirma que el launcher responde con normalidad, verifica ausencia de errores repetidos y entrega al usuario la ruta exacta del `restore_*.sh` guardado.

## Autocomprobación del script

```bash
python3 scripts/adb_debloat.py --self-test
```
