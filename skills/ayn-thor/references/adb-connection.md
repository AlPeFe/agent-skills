# Conexión ADB por Wi-Fi o USB (Linux / CachyOS / Arch)

Esta guía explica cómo conectar una AYN Thor a tu ordenador Linux mediante ADB para usar los scripts de la skill `ayn-thor`. Puedes conectarte por Wi-Fi (sin cables) o por USB, según prefieras.

## 1. Prerrequisito en Linux (CachyOS / Arch)

Ejecuta manualmente en tu terminal (la skill nunca lanza `sudo` por su cuenta):

```bash
sudo pacman -S android-tools android-udev && sudo udevadm control --reload-rules && sudo udevadm trigger
```

Comprueba si tu usuario pertenece a `adbusers` o `plugdev`:

```bash
id
# Si falta adbusers y tu sistema lo requiere (opcional):
# sudo usermod -aG adbusers "$USER"
```

Si añades el grupo, cierra sesión y vuelve a entrar para que surta efecto.

## 2. Opción A: Depuración inalámbrica por Wi-Fi (Android 13, sin cables)

Es la opción más cómoda para revisar estado, actualizar APKs o mover archivos sin depender del cable ni de MTP.

1. En la AYN Thor, asegúrate de tener activadas las Opciones para desarrolladores (**Ajustes > Acerca de la tablet / consola > pulsa 7 veces en Número de compilación**).
2. Entra en **Ajustes > Sistema > Opciones para desarrolladores > Depuración inalámbrica** y actívala.
3. Pulsa dentro de **Depuración inalámbrica** y elige **Emparejar dispositivo con código de vinculación**. Anota la IP, el puerto de emparejamiento y el código de 6 dígitos.
4. En tu terminal Linux, empareja la consola (solo hace falta hacerlo una vez por ordenador):

```bash
adb pair <IP>:<PUERTO_EMPAREJAMIENTO>
```

5. Cuando termine el emparejamiento, mira el puerto de conexión principal en la pantalla de **Depuración inalámbrica** (puede ser distinto al de emparejamiento) y conéctate:

```bash
adb connect <IP>:<PUERTO>
adb devices -l
```

También puedes pasar el destino directamente a los scripts de la skill:

```bash
python3 skills/ayn-thor/scripts/thor_check.py --wifi <IP>:<PUERTO> --json
python3 skills/ayn-thor/scripts/thor_update.py --wifi <IP>:<PUERTO>
```

### Nota de seguridad sobre Wi-Fi

La **Depuración inalámbrica** de Android 13 usa TLS cifrado y resulta adecuada en una red doméstica de confianza. Desactívala cuando te conectes a redes públicas o compartidas, y evita dejar abierto el modo legado `adb tcpip 5555` (si alguna vez lo activaste, ciérralo con `adb usb`).

## 3. Opción B: Conexión por cable USB

1. Activa las Opciones para desarrolladores (7 toques en **Número de compilación**).
2. Entra en **Ajustes > Sistema > Opciones para desarrolladores** y activa **Depuración USB**.
3. Conecta la consola con un cable USB-C de datos (evita cables solo de carga).
4. Baja la cortina de notificaciones de Android, toca el aviso de conexión USB y cambia de **Solo carga** a **Transferencia de archivos (MTP)**.
5. Cuando aparezca el diálogo de autorización RSA en la pantalla de la Thor, marca confiar en este ordenador y acepta.
6. Comprueba la conexión desde Linux:

```bash
adb devices -l
```

Si la consola aparece con estado `device`, ya está lista. Si sale `unauthorized`, revisa la pantalla de la Thor para aceptar el diálogo RSA.
