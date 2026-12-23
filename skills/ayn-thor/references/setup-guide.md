# Guía de configuración inicial de AYN Thor

Esta guía resume el setup completo para la AYN Thor basándose en las fuentes primarias:

- Retro Game Corps: [Dual-Screen Android Handheld Guide](https://retrogamecorps.com/2025/10/27/dual-screen-android-handheld-guide/) (actualizada abr 2026).
- Joey's Retro Handhelds: [AYN Thor Setup Guide](https://www.joeysretrohandhelds.com/guides/ayn-thor-setup-guide/) y [Dual-Screen Android Setup Guide](https://www.joeysretrohandhelds.com/guides/dual-screen-android-setup-guide/) (dic 2026).

## Hardware clave y orden de pantallas

En la AYN Thor la asignación de pantallas es opuesta a la de la AYANEO Pocket DS o el Retroid Dual Screen:

- **Pantalla superior (interna / primaria)**: 6" AMOLED, `1920x1080`, 120 Hz.
- **Pantalla inferior (externa / secundaria)**: 3,92", `1240x1080`, 60 Hz, táctil.

En emuladores y launchers con ajuste de pantalla externa, la pantalla de juego superior siempre apunta a **Internal / Top**, y la inferior a **External / Bottom**.

## Roadmap paso a paso

### 1. Sistema, microSD y conexión ADB

1. Actualiza el firmware oficial desde `Ajustes > Sistema > Odin FOTA`.
2. Inserta la tarjeta microSD (512 GB o 1 TB recomendada) y formatéala como **almacenamiento portátil**.
3. Prepara la conexión ADB por **Wi-Fi (Depuración inalámbrica)** o **cable USB** siguiendo [adb-connection.md](adb-connection.md).

### 2. Estructura de carpetas ROMs y BIOS

Crea el árbol de carpetas en la microSD usando uno de los paquetes de referencia:

- [retrogamecorps/ES-DE-Directories](https://github.com/retrogamecorps/ES-DE-Directories/releases)
- [JoeysRetroHandhelds/joeys-es-de-folders](https://github.com/JoeysRetroHandhelds/joeys-es-de-folders/releases)

Formatos recomendados:

| Sistema | Formato recomendado |
|---|---|
| NDS | `.nds` o `.zip` |
| 3DS | `.3ds`, `.cci` o `.zcci` (descifrados) |
| Wii U | `.wua` |
| PS1 / PS2 / Dreamcast / PSP | `.chd` |
| GameCube / Wii | `.rvz` |

### 3. Obtainium y packs de actualización

1. Instala **Obtainium** (`dev.imranr.obtainium`) desde `ImranR98/Obtainium`.
2. Descarga e importa los JSON desde `/sdcard/Download/Obtainium/` (o ejecútalos con `thor_update.py --push-obtainium-packs --apply`):
   - `RJNY/Obtainium-Emulation-Pack` (paquete general de emulación).
   - `TheGildedGoo/thor-obtainium-pack` (pack específico de AYN Thor).
3. En **Obtainium**, marca la verificación automática para mantener al día emuladores, launchers y utilidades.

### 4. Configuración dual-screen por emulador

#### WatermelonDS (NDS principal)
- Sucesor de MelonDualDS con soporte nativo para dos pantallas.
- `Video > Dual Screen Presets > Internal: Top, External: Bottom`.
- `Soft Input Behavior > Always Invisible` (para evitar controles superpuestos).
- Asigna `Fast Forward` al gatillo `R2`.

#### DraStic (fork Thor `R-YaTian/DraStic_rev_i18n`)
- Úsalo cuando busques soporte táctil fiable en la pantalla inferior de la Thor.
- `External Display Screen > Bottom Screen`.
- `Border > 14%` o `15%` para alinear el borde visual con el marco inferior.

#### Azahar y Azahar RF (3DS)
- **Azahar** (`azahar-emu/azahar`): opción principal recomendada por RGC (usa la variante `vanilla` fuera de Play Store).
- **Azahar RF** (`rfandango/azahar-rf`): fork recomendado por Joey (dic 2026).
- Ajustes recomendados:
  - Backend gráfico: **Vulkan**.
  - `Async Shader Compilation`: **ON**.
  - `Internal Resolution`: **4x** en Thor Base/Pro/Max (`kalama`, Snapdragon 8 Gen 2) o **2x-3x** en Thor Lite (`kona`, Snapdragon 865).
  - `Landscape Screen Layout`: **Single Screen**.
  - `Secondary Display Screen Layout`: **Bottom Screen**.
  - `V-Sync`: **OFF**.
  - Oculta el overlay táctil.

#### Citra MMJ (3DS alternativo por juego)
- Útil para títulos concretos que rindan mejor con la variante `StorageAccess Antutu`.
- Activa `New 3DS Mode: ON`, `Async Shader: ON` y oculta los botones en pantalla.

#### Cemu DS (Wii U)
- Repositorio `SapphireRhodonite/Cemu`.
- Dentro del juego, haz el gesto atrás y activa `Show Pad: ON` junto con `External Pad Screen: ON` para mostrar el GamePad en la pantalla inferior.

#### Otros sistemas
- **RetroArch**: instala siempre la build **Stable AArch64** desde `https://buildbot.libretro.com/stable` (nunca la versión de Google Play, por límites de cores y conflictos de firma).
- **Dolphin** (GameCube/Wii): web oficial o Obtainium (pack RJNY).
- **PPSSPP** (PSP): web oficial; existe el fork experimental `SapphireRhodonite/ppsspp` para pruebas de doble pantalla.
- **NetherSX2 / NetherSX2-Turnip / ARMSX2** (PS2): usa `NetherSX2-patch` (o el fork Turnip) o prueba `ARMSX2` como alternativa.
- **DuckStation** (PS1 standalone): web oficial o Obtainium.
- **Flycast** (Dreamcast): GitHub oficial.
- **Eden / Eden Duo** (Switch): `eden` desde su `release.json` estable, o `igawa6/eden-duo` si buscas soporte de doble pantalla.

### 5. Launchers y botón Home con Mjolnir

Opciones principales para doble pantalla:

- **Cocoon FE** (`KansoMirai/CocoonFE`): estética 3DS y manejo directo de doble panel. Opción preferida en RGC y Joey.
- **ES-DE + ES-DE Companion**: frontend clásico con complemento para mostrar info/arte en el panel inferior.
- **Console Launcher Beta** (`likeich/console-launcher`): usa la build Beta de GitHub para habilitar doble pantalla.
- **Jarngreipr** (`BrianJr03/Jarngreipr`): launcher personalizable diseñado para combinarse con **Mjolnir**.
- **iiSU**, **Daijisho** y **Beacon**: alternativas según prefieras estética visual, rapidez o minimalismo.

Configura **Mjolnir** (`blacksheepmvp/mjolnir`) como app de inicio y asigna el botón Home para dirigir cada pantalla al frontend elegido (por ejemplo, Cocoon arriba y utilidades o launcher secundario abajo).

### 6. Utilidades y extras recomendados

- **Bifrost** (`Pollux-MoonBench/Bifrost`): control de LEDs y efecto Ambilight.
- **ClusterTune** (`AurelioB/ClusterTune`): underclocking para bajar temperatura, ruido de ventilador y consumo.
- **JamesDSP**: mejora de ecualización de audio (instalación opcional).
- **Pixel Guide Android** (`rexmont/Pixel-Guide-Android`): lector offline de guías en la pantalla inferior mientras juegas arriba.
- **Syncthing-Fork** (`researchxxl/syncthing-android`): sincronización automática de partidas guardadas entre dispositivos.
- **ROCKNIX** (opcional): si más adelante quieres arrancar Linux en la Thor desde una microSD dedicada.

## Problemas frecuentes en AYN Thor

- **Pantallas invertidas en WatermelonDS o Azahar**: en la Thor la pantalla superior es la interna/primaria y la inferior es la externa/secundaria (al revés que en otros dispositivos dual-screen). En WatermelonDS selecciona `Video > Dual Screen Presets > Internal: Top, External: Bottom`. En Azahar fija `Landscape Screen Layout: Single Screen` y `Secondary Display Screen Layout: Bottom Screen`.
- **Táctil sin respuesta en la pantalla inferior en DraStic**: la build clásica falla con el panel táctil inferior de la Thor. Instala el fork `R-YaTian/DraStic_rev_i18n`, configura `External Display Screen > Bottom Screen` y ajusta `Border` al `14%` o `15%`.
- **Conflicto de firma al actualizar RetroArch (`INSTALL_FAILED_UPDATE_INCOMPATIBLE`)**: ocurre al mezclar la versión de Google Play con la build Stable AArch64 de Buildbot porque están firmadas con claves distintas. Antes de desinstalar la versión previa para cambiar, exporta tus partidas y configuraciones.
- **El botón Home descoloca las dos pantallas**: instala **Mjolnir** (`blacksheepmvp/mjolnir`) y configúralo como home router para que cada pulsación de Home mande cada pantalla al frontend asignado.
- **El cable USB solo carga al conectar al PC**: baja la cortina de notificaciones de Android, pulsa en la notificación de USB y cambia de **Solo carga** a **Transferencia de archivos (MTP)**; comprueba también que el cable sea de datos o pasa directamente a **Depuración inalámbrica por Wi-Fi** (ver [adb-connection.md](adb-connection.md)).
