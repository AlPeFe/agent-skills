---
name: demo-video
description: >-
  Producción local de vídeos cortos (10 a 45 s) con Blender headless, grabación de terminal
  (VHS, asciinema o FFmpeg), locución normalizada y mezcla de música con ducking. Activar al
  crear demos animadas de producto, clips CLI o piezas 3D en MP4/GIF. No usar para capturas
  estáticas, README o releases sin vídeo (usar product-ship) ni para modelar personajes o
  entornos 3D desde cero (usar 3d-character o 3d-environment).
---

# Demo Video

Flujo reproducible para producir demos cortas en vídeo (MP4 y GIF) sin perder horas en renders definitivos prematuros ni publicar grabaciones desactualizadas.

## Cuándo usar

- Crear un vídeo demo corto (10 a 45 s) de un CLI, aplicación o escena 3D con FFmpeg o Blender headless.
- Generar una pareja MP4 + GIF ligera para documentación o lanzamiento a partir de ejecución real.
- Mezclar locución o TTS con música de fondo aplicando normalización y ducking verificables.

## Cuándo NO usar

- Capturas estáticas, redacción de README, gráficas de benchmark o empaquetado de release sin vídeo: usar `product-ship`.
- Modelado, esculpido, texturizado o construcción de escenas 3D desde cero: usar `3d-character` o `3d-environment`.

## Reglas previas (obligatorias)

1. **Coincidencia con `HEAD`:** antes de grabar o renderizar, comprueba que el binario, la app o la escena corresponden al commit actual (`git status` limpio y build reciente). Nunca captures builds obsoletos.
2. **Salida real:** en demos de terminal ejecuta siempre el comando real. Si la salida se rompe o se recorta, corrige la herramienta o ajusta el ancho antes de grabar; nunca inventes stdout.
3. **Audio silenciado en headless:** en capturas o renders desatendidos desactiva cualquier salida de audio en vivo (flags de silencio o `-an` en proxy) para evitar ruido y fallos de dispositivo.
4. **Puerta de render en 2 fases:** nunca lances el render definitivo en alta resolución sin aprobación previa de un borrador rápido a 720p.

## Flujo en 4 pasos

### Paso 1: guion corto y preflight

Define de 3 a 5 escenas ordenadas por valor (ayuda breve, caso principal, variante útil y cierre con marca) con una duración objetivo de 10 a 45 s. Verifica `ffmpeg` y `ffprobe`, y precalienta cachés del CLI si las consultas tocan red.

### Paso 2: borrador rápido 720p (aprobación obligatoria)

Produce primero una vista previa rápida a 720p (pocas muestras en Blender, o proxy 720p y hoja de contacto) y pide revisión de encuadre, ritmo, props y legibilidad antes del render completo:

```bash
python3 scripts/mux_and_probe.py proxy-720p raw.mp4 draft_720p.mp4 --json
```

### Paso 3: grabación de terminal (VHS, asciinema o FFmpeg)

- Fija un ancho estable (por ejemplo `COLUMNS=140` y fuente monoespaciada clara) para evitar tablas partidas.
- Limpia emojis si la fuente monoespaciada no los soporta y usa una paleta coherente con el proyecto.
- Versiona el script o `.tape` de generación en el repositorio para poder regenerar la demo tras cambios de UX.
- Si el vídeo irá en un README de GitHub, genera un GIF compacto (< 5 MB, reduciendo fps o paleta si hay grano) y enlaza el MP4 codificado en `libx264` + `yuv420p` + `+faststart`.

### Paso 4: mezcla de audio y verificación con `ffprobe`

Normaliza la locución (`loudnorm`) y aplica ducking al BGM entre `-18` y `-24 dB` bajo la voz. Luego inspecciona el archivo final con `ffprobe` y revisa al menos 2 o 3 fotogramas extraídos:

```bash
python3 scripts/mux_and_probe.py mux final_video.mp4 demo_final.mp4 \
  --voice voiceover.wav --bgm bgm.mp3 --duck-db -20 --json
python3 scripts/mux_and_probe.py probe demo_final.mp4 --json
```

Usa `--dry-run` en cualquier subcomando para inspeccionar el comando exacto de `ffmpeg` antes de ejecutarlo.

## Autocomprobación del script

```bash
python3 scripts/mux_and_probe.py --self-test
```

## Cierre obligatorio

No declares el vídeo listo sin confirmar vía `ffprobe` resolución, fps, duración y pistas de audio, y sin revisar fotogramas clave para descartar texto cortado, columnas desalineadas o solapes.
