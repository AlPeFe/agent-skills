# API de Minerva Archive, rutas y diagnóstico

Referencia complementaria de [SKILL.md](../SKILL.md) con los endpoints reales usados por [scripts/minerva.py](../scripts/minerva.py), variables de entorno de rutas y resolución de errores habituales.

## 1. Endpoints de la API de Minerva

| Endpoint | Uso |
|---|---|
| `GET /v1/api/rom/search?query=&tokenised=true&group=&console=&region=&offset=` | Búsqueda paginada (100 resultados por página: offset 0, 100, 200...); `region` casa por contención (`USA` encuentra `USA, Europe`). |
| `GET /rom?id=<id>&format=json` | Ficha JSON del ROM: `name`, `fullPath`, `size`, `console`, `group`, `region`, `magnet` (con `so=<índice>`), `torrentUrl`. |
| `GET /rom?id=<id>` | Ficha HTML usada como respaldo cuando `torrentUrl` viene `null` en JSON para extraer el enlace `/assets/.../*.torrent`. |
| `GET /v1/api/rom/filters` | Listas válidas de `groups`, `consoles`, `manufacturers` y `regions`. |
| `GET /v1/api/dashboard/latest` | Estado y seeders de colecciones activas. |
| `GET /assets/<coleccion>.torrent` | Archivo `.torrent` de la colección (ruta exacta resuelta desde la ficha del ROM). |

`so_id` de la búsqueda indica el índice del archivo dentro del torrent, pero el script no confía ciegamente en ese número: verifica la ruta relativa o el nombre exacto contra la lista real que devuelve qBittorrent.

## 2. Variables de entorno y mapeo de rutas

| Variable | Propósito |
|---|---|
| `MINERVA_API_BASE` | URL base alternativa de Minerva Archive (por defecto `https://minerva-archive.org`). |
| `QBT_URL`, `QBT_USER`, `QBT_PASS` | Conexión y credenciales de qBittorrent WebUI (preferir `--pass-file` frente a texto en claro). |
| `QBT_DOCKER_CONTAINER` | Nombre del contenedor Docker local para leer la contraseña temporal de sesión si no se pasa password (opcional, por defecto `qbittorrent`). |
| `QBT_SELECTIVE_SCRIPT` | Ruta explícita a `qbittorrent-selective/scripts/qbt_selective.py` si no está enlazado junto a esta skill. |
| `QBT_DOWNLOADS_DIR` | Carpeta de descargas de qBittorrent en el host (configurable; usada por `place` y `--to-nas` para traducir rutas del contenedor). |
| `QBT_CONTAINER_DOWNLOADS` | Prefijo de descargas visto dentro del contenedor qBittorrent (por defecto `/downloads`). |
| `MINERVA_OUTPUT_DIR` | Raíz de la biblioteca de ROMs destino (alternativa a `--output` o `output_dir` en `~/.config/minerva-archive/config.json`). |
| `KIVOTOS_URL`, `KIVOTOS_ADMIN_TOKEN` | URL y token opcionales para lanzar re-escaneo de biblioteca tras mover un ROM. |

## 3. Problemas típicos y soluciones

- **`HTTP 429` de Minerva:** el script respeta `Retry-After` y reintenta automáticamente; si persiste, reduce `--pages`.
- **`No encuentro scripts/qbt_selective.py`:** ejecuta `./install.sh --all` en el repositorio de skills o exporta `QBT_SELECTIVE_SCRIPT`.
- **`No encontre '<archivo>' entre los N archivos de <hash>`:** el torrent de la colección no contiene ese nombre; inspecciona con `qbt_selective.py files <HASH> --match "<texto>"`.
- **`torrentUrl` viene `null` en JSON:** comportamiento normal; el script lee el enlace `.torrent` desde el HTML de `/rom?id=<id>`.
- **Ficha sin `magnet`:** ese ROM no tiene torrent asociado (`so_id` nulo); elige otro resultado.
- **`Falta la carpeta de salida`:** pasa `--output <carpeta existente>`, define `MINERVA_OUTPUT_DIR` o configura `output_dir` en `~/.config/minerva-archive/config.json`.
- **`warning: El torrent ya estaba en qBittorrent`:** `torrents/add` rechazó el duplicado y el script reutilizó el torrent existente por su infohash; no es un error.

## 4. Checklist de verificación

- `python3 scripts/minerva.py --self-test`: sale con código `0` verificando helpers offline, `move_to_nas` y la ruta `/rom?id=<id>&format=json`.
- `search --json`: `found: true` con `matches` no vacío, o `found: false` con al menos una lista en `alternatives`.
- `download --dry-run --json`: `ok: true` y `torrent_url` con extensión `.torrent` (o `magnet`).
- Compatibilidad qBittorrent 5.x: login `204` sin cuerpo y `torrents/add` `202` con JSON (`added_torrent_ids`/`pending_count`).
- `download ... --json`: `ok: true`, `selected.index` numérico, `skipped_count == total_files - 1` y `started` acorde al flag.
- `place ... --json`: `nas.moved: true`, `nas.dest` dentro de `<output>/<sistema>/` y, si hay `kivotos` configurado, resultado de escaneo sin error.
