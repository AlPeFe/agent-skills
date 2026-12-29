# Montajes NAS SMB sin root y convenciones de systemd y puertos

Guía genérica de apoyo para el paso 2 de [SKILL.md](../SKILL.md): montar shares SMB en espacio de usuario respetando el reposo de discos y mantener servicios persistentes con `systemd --user` sin requerir `sudo`.

## 1. Montaje SMB de NAS sin root (compatible con reposo de discos)

### Descubrimiento y diagnóstico previo

- Si el nombre corto no resuelve, prueba `getent hosts <nas-host>` y `<nas-host>.local` (mDNS/Avahi).
- Comprueba puertos abiertos sin necesidad de instalar `nmap`:

```bash
for p in 22 80 139 443 445 5000 5001 2049; do
  timeout 2 bash -c "echo >/dev/tcp/<nas-host>/$p" 2>/dev/null && echo "$p abierto"
done
```

- Si pruebas conectividad SMB desde Python en espacio de usuario (`pysmb`), recuerda dos detalles frecuentes:
  - `connect()` suele devolver `False` (sin lanzar excepción) cuando el NAS rechaza acceso de invitado.
  - En `listPath(share, '/')` la raíz del share es `/`; repetir el nombre del share en el segundo argumento produce `0xC0000034` (object name not found).

### Montaje persistente con `rclone` (sin `sudo` ni `cifs-utils`)

1. Instala el binario oficial en `~/.local/bin/rclone` (`chmod 0755`) y verifica que `/dev/fuse` es accesible y `fusermount3` está disponible.
2. Configura `~/.config/rclone/rclone.conf` con permisos estrictos (`chmod 600`) y la contraseña ofuscada mediante `rclone obscure` (nunca en claro):

```ini
[nas]
type = smb
host = <nas-host>
user = <nas-user>
pass = <password-obscured>
```

3. Valida el listado antes de montar: `rclone lsd nas:<Share>/<subruta>`.
4. Monta con opciones pensadas para reducir accesos innecesarios y respetar el reposo de discos:

```bash
rclone mount nas:<Share>/<subruta> ~/mnt/nas-share \
  --vfs-cache-mode writes \
  --vfs-cache-max-age 24h \
  --vfs-cache-max-size 2G \
  --dir-cache-time 5m \
  --attr-timeout 5m \
  --uid 1000 --gid 1000 --umask 022
```

- Evita `--allow-other` si no tienes root para habilitar `user_allow_other` en `/etc/fuse.conf`.
- Evita procesos de indexado o sondeo continuo sobre el punto de montaje si el NAS tiene `spindown_safe: true`.
- Si dispones de acceso root y usas montaje kernel `cifs` en `/etc/fstab` o unidades `.mount`, añade `noatime`, `x-systemd.automount` y `x-systemd.idle-timeout` para que el disco pueda entrar en reposo.

### Verificación obligatoria del montaje (5 comprobaciones)

No des un montaje por bueno solo porque el comando salió sin error:

1. `ls ~/mnt/nas-share` muestra las carpetas esperadas.
2. `df -h ~/mnt/nas-share` refleja el espacio real del NAS (confirma que el FS está montado).
3. Copia un archivo real en local y valida tamaño y tipo (`file`).
4. Crea y borra un archivo temporal de prueba si el montaje requiere escritura.
5. Confirma `systemctl --user is-active <unidad>` = `active` y revisa el final del log sin errores.

## 2. Convenciones de `systemd --user` y puertos

### Servicios permanentes en espacio de usuario

- Todo servicio de larga duración debe vivir en una unidad `systemd` habilitada al arranque, nunca en un proceso en segundo plano atado a una sesión de shell.
- Sin root, usa `~/.config/systemd/user/<servicio>.service` junto con `loginctl enable-linger "$USER"` y comprueba `loginctl show-user "$USER" -p Linger` (`Linger=yes`).
- Declara siempre un `PATH` explícito en la unidad (`Environment=PATH=%h/.local/bin:/usr/local/bin:/usr/bin:/bin`), porque las unidades de usuario heredan un `PATH` mínimo.
- Plantilla mínima para montaje `rclone` (con `Type=notify` y desmontaje limpio):

```ini
[Unit]
Description=Montaje SMB de usuario (rclone)
StartLimitIntervalSec=0

[Service]
Type=notify
ExecStartPre=%h/.local/bin/rclone mkdir nas:<Share>/<subruta>
ExecStart=%h/.local/bin/rclone mount nas:<Share>/<subruta> %h/mnt/nas-share \
  --vfs-cache-mode writes \
  --vfs-cache-max-age 24h \
  --vfs-cache-max-size 2G \
  --dir-cache-time 5m \
  --attr-timeout 5m \
  --uid 1000 --gid 1000 --umask 022
ExecStop=/usr/bin/fusermount3 -u %h/mnt/nas-share
Restart=on-failure
RestartSec=15

[Install]
WantedBy=default.target
```

### Reglas operativas de unidades, puertos y contenedores

- **No habilites unidades sin configuración válida:** `Restart=always` sobre una configuración incompleta crea un bucle infinito de reinicios (`activating` permanente). Si la unidad queda aparcada, déjala `disabled` con un comentario de cabecera explicando el motivo y el comando exacto para activarla.
- **`network-online.target` en unidades `--user`:** no ordena el arranque frente al target del sistema; confía en `Restart=on-failure` y `RestartSec=15` para absorber carreras de red tras un reinicio.
- **Paradas deliberadas frente a caídas:** `Restart=always` no relanza una unidad detenida manualmente con `systemctl stop`. Si un servicio crítico necesita vigilancia externa, usa un `.timer` de usuario que compruebe el puerto local y solo arranque la unidad si falta (con un archivo bandera para pausarlo en mantenimiento).
- **Puertos y pruebas previas:** inspecciona siempre los puertos ocupados con `ss -tlnp` antes de asignar uno nuevo y valida el servicio en `127.0.0.1:<puerto>` antes de exponerlo por túnel o reverse proxy.
- **Reconstrucción en Docker Compose:** `docker compose build` seguido de `docker restart` mantiene la imagen vieja en el contenedor en ejecución. Usa `docker compose up -d --force-recreate` (o recrea el contenedor) y verifica el contenido servido en vivo.
- **SSH con socket activation:** en hosts donde `ssh.socket` controla el puerto 22, desactivar solo `ssh.service` no cierra la escucha. Comprueba `systemctl is-enabled ssh ssh.socket` y consulta la configuración efectiva con `sshd -T`.
- **Detener procesos con seguridad:** usa `pkill -x <nombre-exacto>` o el PID concreto; evita `pkill -f <patrón>` porque puede coincidir con la propia línea de comandos del shell que lo invoca.
