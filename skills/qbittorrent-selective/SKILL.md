---
name: qbittorrent-selective
description: >-
  Descarga selectiva de archivos individuales dentro de torrents multifichero mediante
  qBittorrent WebUI API v2 (compatible con v4 y v5), con filtrado por texto/idioma/extensión
  y comprobación o re-escaneo opcional en una biblioteca local (kivotos). Activar cuando el
  usuario quiera enviar un .torrent o magnet a qBittorrent eligiendo solo archivos concretos
  en lugar de bajar el paquete completo. No usar cuando haya que buscar primero un juego por
  título e idioma en Minerva Archive sin tener todavía un .torrent o magnet (usar
  minerva-archive).
---

# qBittorrent Selective

Flujo bajo demanda para gestionar descargas selectivas de archivos concretos dentro de torrents multifichero usando **qBittorrent WebUI API v2** y el script [scripts/qbt_selective.py](scripts/qbt_selective.py) (Python 3 estándar, sin dependencias externas, compatible con qBittorrent v4 y v5).

Si el origen es **Minerva Archive** (búsqueda por juego e idioma), usa el skill hermano [minerva-archive](../minerva-archive/SKILL.md): localiza el `.torrent` de la colección, elige el archivo y llama a este mismo `QbtClient` con prioridades `0/1`.

## Requisitos de entrada

Antes de operar, confirma con el usuario:
1. **URL de qBittorrent WebUI** (`QBT_URL`, p. ej. `http://192.0.2.10:8080`). Si no está definida en el entorno, **pídela siempre**.
2. **Credenciales** (si qBittorrent exige login): usa variables `QBT_USER` / `QBT_PASS`, un fichero seguro con `--pass-file` (o, de forma opcional si el entorno lo ofrece, `request_secret`). **Nunca** guardes contraseñas en archivos del repo ni las imprimas en logs.
3. **Origen del torrent proporcionado por el usuario:** ruta local a un `.torrent`, URL de `.torrent`, enlace `magnet:`, o un `hash` ya cargado en qBittorrent.

## Flujo estándar

### Paso 1: Verificar conexión (y catálogo local si aplica)

```bash
python3 scripts/qbt_selective.py --url "$QBT_URL" --user "$QBT_USER" --pass-file "$PASS_FILE" ping --json
```

Si el usuario usa `kivotos` (`KIVOTOS_URL`, p. ej. `http://192.0.2.10:7300`), comprueba antes si el título ya existe en su biblioteca local:

```bash
python3 scripts/qbt_selective.py kivotos-check --kivotos-url "$KIVOTOS_URL" --query "<título>" --json
```

### Paso 2: Añadir el torrent en pausa (sin descargar nada aún)

```bash
python3 scripts/qbt_selective.py --url "$QBT_URL" --user "$QBT_USER" --pass-file "$PASS_FILE" \
  add-paused "<archivo.torrent | url | magnet>" --category "<opcional>" --savepath "<opcional>" --json
```

> **Nota sobre `magnet:`:** los enlaces magnet no incluyen la lista de archivos hasta recibir los metadatos de la red. Para inspeccionar y elegir archivos antes de bajar un solo byte, es preferible pasar el archivo `.torrent` (o su URL).

### Paso 3: Buscar y filtrar archivos internos por nombre, idioma o extensión

```bash
python3 scripts/qbt_selective.py --url "$QBT_URL" --user "$QBT_USER" --pass-file "$PASS_FILE" \
  files "<HASH>" --match "<palabras clave>" --lang "<es|en|jp|fr|de|it|pt>" --ext "<.iso,.chd,.zip>" --json
```

- Si `--lang` devuelve coincidencias exactas, muéstralas al usuario con su índice (`index`), tamaño y ruta.
- Si no hay coincidencia exacta en el idioma pedido, el script devuelve automáticamente `alternatives` con el mismo `--match` en otros idiomas/regiones para que el usuario elija.

### Paso 4: Confirmar selección, poner prioridad `0` al resto y arrancar

Solo tras confirmación del usuario sobre los índices exactos:

```bash
python3 scripts/qbt_selective.py --url "$QBT_URL" --user "$QBT_USER" --pass-file "$PASS_FILE" \
  select "<HASH>" --indices "12,13" --start --json
```

El comando detiene el torrent, marca **prioridad `0` (no descargar)** a todos los demás archivos del paquete, fija prioridad `1` únicamente a los índices elegidos y reanuda la descarga (`--start`). El script acepta tanto el login clásico (`200 Ok.`) como el `204` de qBittorrent 5.x, y el `torrents/add` `200 Ok.` o `202` con JSON (`added_torrent_ids`, `pending_count`).

### Paso 5: Comprobar progreso y re-escanear biblioteca local (opcional)

```bash
python3 scripts/qbt_selective.py --url "$QBT_URL" --user "$QBT_USER" --pass-file "$PASS_FILE" \
  status "<HASH>" --json
```

Cuando `all_selected_done` sea `true` y el archivo esté en su carpeta final, si procede re-escanear `kivotos`:

```bash
python3 scripts/qbt_selective.py kivotos-scan --kivotos-url "$KIVOTOS_URL" --source-id 1 --json
```

*(Si el NAS usa automount con `TimeoutIdleSec`, recuerda no dejar procesos de sondeo continuo sobre el montaje del NAS.)*

## Reglas operativas

- **Nunca** arranques (`--start`) un torrent multifichero antes de aplicar `filePrio=0` al resto de archivos y confirmar los índices seleccionados con el usuario.
- **Nunca** hardcodees URLs, usuarios ni contraseñas en la skill ni en scripts; usa siempre argumentos, `--pass-file`, variables de entorno o (opcionalmente) `request_secret`.
- Opera únicamente con `.torrent`, `magnet:` o hashes que el usuario proporcione o que resuelva el skill `minerva-archive` tras confirmación explícita del usuario.
- Autocomprobación offline del script: `python3 scripts/qbt_selective.py --self-test`.
