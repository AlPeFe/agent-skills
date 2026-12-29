---
name: minerva-archive
description: >-
  Busca juegos en Minerva Archive por título e idioma y descarga solo ese archivo con
  qBittorrent (vía skill qbittorrent-selective), con alternativas si ese idioma no existe.
  No usar cuando ya tienes un archivo .torrent, enlace magnet o hash de qBittorrent sin
  necesidad de buscar en Minerva Archive (usar qbittorrent-selective).
---

# Minerva Archive

Une la API pública de Minerva Archive y el cliente de qBittorrent del skill hermano `qbittorrent-selective`. El script [scripts/minerva.py](scripts/minerva.py) busca por título, idioma, plataforma o grupo, devuelve alternativas si el idioma no existe y añade el `.torrent` de la colección en pausa dejando prioridad `0` al resto de archivos.

## Cuándo usar y cuándo NO usar

- **Usar:** "Bájame `<juego>` en español / inglés / japonés", "¿Está `<juego>` en Minerva Archive?", "Busca `<juego>` de `<plataforma>` y descárgalo con qBittorrent".
- **No usar:** torrents, magnets o hashes ya disponibles en qBittorrent sin búsqueda en catálogo (usar `qbittorrent-selective`).

## Requisitos y configuración

- Python 3 estándar (sin dependencias externas) y skill hermano `qbittorrent-selective` accesible (o `QBT_SELECTIVE_SCRIPT=/ruta/qbt_selective.py`).
- Credenciales qBittorrent por `--qbt-url`/`QBT_URL`, `--user`/`QBT_USER` y `--pass-file`/`QBT_PASS` (fallback opcional a `docker logs $QBT_DOCKER_CONTAINER`). Nunca guardes credenciales en el repo.
- Config local opcional fuera del repo (`~/.config/minerva-archive/config.json`) con `qbt_url`, `output_dir` y `kivotos_url`. Precedencia: flag CLI > variable de entorno (`QBT_URL`, `MINERVA_OUTPUT_DIR`, `KIVOTOS_URL`) > `config.json`.
- Mapeo de rutas de descargas configurable mediante `$QBT_DOWNLOADS_DIR` (host) y `$QBT_CONTAINER_DOWNLOADS` (contenedor, `/downloads` por defecto).

## Flujo en 4 pasos

### 1. Buscar

```bash
python3 scripts/minerva.py search "<juego>" --lang es --platform <opcional> --json
```

- `--lang` acepta alias (`es`, `en`, `ja`, `fr`, `de`, `it`, `pt`, ...); `--platform` acepta alias (`nes`, `snes`, `gba`, `nds`, `3ds`, `md`, `ps1`, `ps2`, `psp`, `dc`, ...); `--group` filtra por colección (`No-Intro`, `Redump`, `TOSEC`, `T-En Collection`).
- Si `found: true`, muestra los `matches` (`rom_id`, plataforma, región, tamaño, nombre) y espera confirmación del usuario.
- Si `found: false`, ofrece las `alternatives` (`other_languages`, `other_platforms`, `translations`, `similar_titles`).

### 2. Confirmar y descargar

Primero en simulación sin tocar qBittorrent:

```bash
python3 scripts/minerva.py download <rom_id> --dry-run --json
```

Tras confirmación explícita del usuario sobre el `rom_id`:

```bash
python3 scripts/minerva.py download <rom_id> \
  --qbt-url "$QBT_URL" --user "$QBT_USER" --pass-file "$PASS_FILE" \
  --category roms --savepath "<opcional>" --start --json
```

El script lee la ficha en `GET /rom?id=<rom_id>&format=json`, resuelve el `.torrent` de la colección, lo añade pausado vía `QbtClient.add_paused`, pone prioridad `0` al resto de archivos, prioridad `1` al elegido y solo arranca con `--start`.

### 3. Instalar en biblioteca de ROMs (opcional)

Añade `--to-nas --output /ruta/a/ROMs` (o define `MINERVA_OUTPUT_DIR` / `output_dir`) para esperar al final de la descarga, mover atómicamente (`.part` + `os.replace`) a `<output>/<sistema>/` (deducido de la consola o forzado con `--system`), quitar el torrent (`--keep-torrent` para seguir sembrando) y lanzar scan opcional en `kivotos` si hay `KIVOTOS_URL`. Para un archivo ya descargado en `$QBT_DOWNLOADS_DIR`:

```bash
python3 scripts/minerva.py place <rom_id> --output /ruta/a/ROMs --json
```

### 4. Seguimiento y referencia técnica

Comprueba progreso con `qbt_selective.py status "<HASH>" --json` (`all_selected_done: true`). Para la tabla de endpoints de la API, resolución de errores frecuentes y checklist de verificación, consulta [references/api-y-diagnostico.md](references/api-y-diagnostico.md).

## Reglas operativas

- No lances `--start` sin mostrar antes la ficha y recibir confirmación del `rom_id`.
- Un `.torrent` de Minerva es una colección completa (cientos de GB): exige siempre descarga selectiva con prioridad `0` al resto.
- Respeta el límite de la API (100 req/min); no hardcodees URLs ni contraseñas (`MINERVA_API_BASE` permite otra instancia).
- Autocomprobación offline del script: `python3 scripts/minerva.py --self-test`.
