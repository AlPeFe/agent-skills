---
name: minerva-archive
description: Busca juegos en Minerva Archive por juego e idioma y descarga solo ese archivo con qBittorrent (vía skill qbittorrent-selective), con alternativas si ese idioma no existe.
---

# Minerva Archive

Une la API pública de Minerva Archive (catálogo de ROMs con torrents por colección) y el cliente de qBittorrent del skill hermano `qbittorrent-selective`. El script [scripts/minerva.py](scripts/minerva.py) busca un juego por título, idioma, plataforma o grupo, devuelve alternativas cuando el idioma no existe, y al descargar añade el `.torrent` de la colección en pausa, deja el resto de archivos con prioridad `0` y descarga únicamente el archivo pedido.

## Cuando usarla

- "Bájame <juego> en español / inglés / japonés..."
- "¿Está <juego> en Minerva Archive? ¿En qué idiomas?"
- "Busca <juego> de <plataforma> y descárgalo con qBittorrent"
- No usar para torrents que ya están en qBittorrent sin búsqueda: eso es `qbittorrent-selective` directo.

## Requisitos

1. Python 3 estándar (sin dependencias externas).
2. `--qbt-url` / `QBT_URL`, `--user` / `QBT_USER` y `--pass-file` / `QBT_PASS`. Si no hay password, el script intenta leer la password temporal del contenedor Docker (`docker logs qbittorrent`, nombre configurable con `QBT_DOCKER_CONTAINER`); si tampoco, el login falla y hay que pedir credenciales al usuario. Nunca guardes credenciales en el repo ni las imprimas.
3. El skill hermano `qbittorrent-selective` instalado (`install.sh` lo enlaza junto a este). Si no se encuentra, exporta `QBT_SELECTIVE_SCRIPT=/ruta/qbt_selective.py`. El script busca el hermano en el repo y en `~/.hermes/skills`, `~/.agents/skills`, `~/.claude/skills`, `~/.gemini/config/skills`.

Config local opcional (perfil de la máquina, fuera del repo): `~/.config/minerva-archive/config.json`.

```json
{
  "qbt_url": "http://127.0.0.1:8080",
  "output_dir": "/ruta/a/ROMs",
  "kivotos_url": "http://127.0.0.1:7300"
}
```

Orden de precedencia: flag de CLI > variable de entorno (`QBT_URL`, `MINERVA_OUTPUT_DIR`, `KIVOTOS_URL`) > `config.json`. Un usuario nuevo no necesita crear el fichero: con pasar `--qbt-url` y, si quiere mover a biblioteca, `--output` es suficiente.

## Flujo

### 1. Buscar

```bash
python3 scripts/minerva.py search "<juego>" --lang es --json
```

- `--lang` acepta alias (`es`, `español`, `castellano`, `en`, `inglés`, `ja`, `jp`, `fr`, `de`, `it`, `pt`, `ko`, `zh`, `ru`, ...). Sin `--lang` no filtra por idioma.
- `--platform` opcional: alias corto (`nes`, `snes`, `gba`, `gb`, `n64`, `nds`, `3ds`, `md`, `genesis`, `ps1`, `ps2`, `psp`, `saturn`, `dc`, `atari2600`, `pce`, ...) o nombre de consola de Minerva.
- `--group` opcional: `No-Intro`, `Redump`, `TOSEC`, `T-En Collection`, `RetroAchievements`, ...
- `--limit` (10 por defecto) y `--pages` (2 páginas de 100 por consulta).

Lee el JSON:

- `found: true` y `matches`: lista ordenada por relevancia. Cada elemento trae `rom_id`, `name`, `path`, `group`, `platform`, `region`, `lang`, `size_human`, `so_id`, `torrent_hash`, `magnet`. **Muéstralos al usuario** (rom_id, plataforma, región, tamaño, nombre) y espera a que confirme uno.
- `found: false` y `alternatives`: ofrece las opciones antes de rendirte:
  - `other_languages`: mismo juego en otras regiones/idiomas.
  - `other_platforms`: mismo juego en otra plataforma (cuando se filtró una y no hay nada).
  - `translations`: parches de traducción del catálogo `T-En Collection` (solo si `--lang` no es inglés).
  - `similar_titles`: títulos parecidos cuando no hay nada del juego.

### 2. Confirmar y descargar

Primero, sin tocar qBittorrent:

```bash
python3 scripts/minerva.py download <rom_id> --dry-run --json
```

Devuelve `torrent_url` (`.torrent` de la colección) o el `magnet` de respaldo. Después, con confirmación explícita del usuario:

```bash
python3 scripts/minerva.py download <rom_id> \
  --qbt-url "$QBT_URL" --user "$QBT_USER" --pass-file "$PASS_FILE" \
  --category roms --savepath "<opcional>" --start --json
# sin --pass-file ni QBT_PASS: usa la temporal del contenedor docker "qbittorrent"
```

Qué hace el comando:

1. Lee la ficha en `/rom?id=<rom_id>&format=json` (nombre, ruta, tamaño, región, magnet).
2. Resuelve la URL del `.torrent` de la colección desde la ficha HTML (o usa el magnet si se pasa `--use-magnet`).
3. Lo añade con `QbtClient.add_paused` (importado de `qbittorrent-selective/scripts/qbt_selective.py`) en estado pausado.
4. Localiza el índice del archivo dentro del torrent por ruta relativa exacta (`match: path`) o por nombre de archivo (`basename`).
5. Detiene el torrent, pone prioridad `0` a todos los demás archivos, prioridad `1` al elegido y arranca solo si `--start`.

Respuesta JSON: `ok`, `hash`, `selected.{index,name,size_human,match}`, `skipped_count`, `total_files`, `started`.

### 3. Instalar en una biblioteca de ROMs (opcional)

Con `--to-nas` el comando espera a que el archivo termine (`--wait-timeout`, 1800 s por defecto), lo mueve a la carpeta de sistema dentro de la salida configurada y lanza el scan de kivotos si hay URL configurada:

```bash
python3 scripts/minerva.py download <rom_id> --start --to-nas --output /ruta/a/ROMs --json
```

- **Carpeta de salida obligatoria** para este paso: `--output` (alias `--nas-roms`), `MINERVA_OUTPUT_DIR`, o `output_dir` en `config.json`. El script no asume ninguna ruta. Debe existir; las subcarpetas de sistema se crean solas.
- Subcarpeta destino: se deduce de la consola del ROM con la tabla consola → sistema Batocera (`Sega Dreamcast` → `dreamcast`, `Nintendo Game Boy Advance` → `gba`, `Super Nintendo Entertainment System` → `snes`, `Sony PlayStation` → `psx`...). `--system <carpeta>` la fuerza.
- Copia con fichero `.part` y `os.replace`, borra el original de descargas y poda directorios vacios.
- Quita el torrent de qBittorrent sin borrar datos (`--keep-torrent` para dejarlo sembrando).
- Scan de kivotos opcional: solo si hay `--kivotos-url`, `KIVOTOS_URL` o `kivotos_url` en `config.json`; endpoint `POST /api/sources/{id}/scan` (source `--kivotos-source-id`, 1 por defecto; `--no-scan` lo omite; `KIVOTOS_ADMIN_TOKEN` si hace falta). Sin URL se salta y lo indica en la respuesta.
- Rutas locales de qBittorrent: el contenedor ve `/downloads`; en el host suele ser `~/apps/qbittorrent/downloads` (ajustable con `QBT_DOWNLOADS_DIR` y `QBT_CONTAINER_DOWNLOADS`).

Para un archivo ya descargado (o si `--to-nas` se quedo a medias):

```bash
python3 scripts/minerva.py place <rom_id> --output /ruta/a/ROMs --json
```

Busca el torrent en qBittorrent por el infohash del magnet; si ya no esta, busca el archivo por su ruta dentro de `~/apps/qbittorrent/downloads/*/`. Devuelve `nas.dest`, `nas.moved`, `nas.system` y `nas.kivotos_scan` (`discovered`/`upserted`).

### 4. Seguimiento

```bash
python3 scripts/qbt_selective.py --url "$QBT_URL" --user "$QBT_USER" --pass-file "$PASS_FILE" \
  status "<HASH>" --json
```

`all_selected_done: true` indica que el archivo elegido terminó. Si usas `kivotos`, `kivotos-check` / `kivotos-scan` del skill hermano reutilizan su misma lógica.

## Reglas operativas

- No lances `--start` sin haber enseñado antes la ficha al usuario y obtener confirmación del `rom_id`.
- Si no se indicó plataforma, muestra la plataforma en la lista: el mismo título sale en varias (NES, SNES, GBA, TOSEC...).
- Un `.torrent` de Minerva es una colección entera (puede ocupar cientos de GB). La descarga selectiva es obligatoria; el resto queda en prioridad `0`.
- Respeta el límite de la API (100 peticiones/minuto, caché de 5 minutos). El script espacia llamadas y reintenta en `429`.
- No hardcodees URLs, usuario ni password en la skill ni en scripts. `MINERVA_API_BASE` permite apuntar a otra instancia.

## API de Minerva (referencia corta)

| Endpoint | Uso |
|---|---|
| `GET /v1/api/rom/search?query=&tokenised=true&group=&console=&region=&offset=` | Búsqueda. 100 resultados por página (offset 0, 100, 200...); `region` casa por contención (`USA` encuentra `USA, Europe`). |
| `GET /v1/api/rom?id=<id>&format=json` | Ficha: `name`, `fullPath`, `size`, `console`, `group`, `region`, `magnet` (con `so=<índice>`), `torrentUrl`. |
| `GET /v1/api/rom/filters` | Listas de `groups`, `consoles`, `manufacturers`, `regions`. |
| `GET /v1/api/dashboard/latest` | Estado y seeders de todos los torrents (útil para elegir colección con más seeders). |
| `GET /assets/Minerva_Myrient_v0.3/<coleccion>.torrent` | `.torrent` de la colección (la ruta exacta se lee de la ficha HTML del ROM). |

`so_id` de la búsqueda es el índice del archivo dentro del torrent; el script no depende solo de ese dato: verifica el nombre en la lista que devuelve qBittorrent.

## Problemas típicos

- `HTTP 429` de Minerva: el script respeta `Retry-After` y reintenta; si persiste, reduce `--pages`.
- `No encuentro scripts/qbt_selective.py`: ejecuta `./install.sh --all` del repo o exporta `QBT_SELECTIVE_SCRIPT`.
- `No encontre '<archivo>' entre los N archivos de <hash>`: el torrent de la colección no contiene ese nombre; revisa con `qbt_selective.py files <HASH> --match "<texto>"`.
- `torrentUrl` viene `null` en la ficha JSON: es normal, el script lee el enlace del `.torrent` del HTML de `/rom?id=`.
- Ficha sin `magnet`: ese ROM no tiene torrent asociado (`so_id` nulo); elige otro resultado.
- `Falta la carpeta de salida`: pasa `--output <carpeta existente>`, define `MINERVA_OUTPUT_DIR` o crea `~/.config/minerva-archive/config.json` con `output_dir`.
- `warning: El torrent ya estaba en qBittorrent`: el add fallo por duplicado y el script reutiliza el torrent existente por su infohash. No es un error.

## Verificación

- `search --json`: `found: true` con `matches` no vacío, o `found: false` con al menos una lista de `alternatives`.
- `download --dry-run --json`: `ok: true` y `torrent_url` con extensión `.torrent` (o `magnet`).
- Compatibilidad qBittorrent 5.3: login `204` sin cuerpo y `torrents/add` `202` con JSON (`pending_count`/`failure_count`); el cliente acepta ambos.
- `download ... --json`: `ok: true`, `selected.index` numérico, `skipped_count == total_files - 1` y `started` acorde al flag.
- `place ... --json`: `nas.moved: true`, `nas.dest` dentro de `<output>/<sistema>/` y, si hay kivotos configurado, `nas.kivotos_scan.upserted` mayor que cero.
