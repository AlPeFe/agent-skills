---
name: product-ship
description: >-
  Flujo completo para preparar, empaquetar y lanzar productos o herramientas OSS/CLI/MCP:
  reconocimiento previo, endurecimiento de GitHub Actions, licencia MIT/MIT-NC, activos
  visuales desde build verificada, README en inglés sin slop, GitHub Releases multiplataforma
  y copy de lanzamiento para X, LinkedIn y Show HN. No usar para auditorías de seguridad
  (ejecutar security-audit antes) ni para producir vídeos promocionales (usar demo-video).
---

# Product Ship

Pipeline determinista en 5 etapas para llevar un repositorio o herramienta lista hasta su publicación pública sin activos obsoletos, sin filtraciones de infraestructura y con copy calibrado por canal.

## Cuándo usar

- Preparar una herramienta CLI, servidor MCP, librería o app para su primera publicación o nueva versión en GitHub Releases.
- Revisar `README.md`, licencia, gráficas de benchmark, logo SVG y artefactos descargables antes de abrir un repo al público.
- Redactar borradores de lanzamiento para X, LinkedIn o Show HN a partir de una versión verificada.

## Cuándo NO usar

- **Auditoría AppSec previa, secretos o hardening de código/contenedores:** ejecutar primero `security-audit`.
- **Vídeos promocionales, demos animadas o montaje con Blender/FFmpeg:** usar `demo-video`.
- **Corrección estética de interfaces web o validación de tokens de identidad:** usar `ui-unslop` o `brand-guidelines`.

## Pipeline de lanzamiento en 5 etapas

### Etapa 1: Reconocimiento de solo lectura y bloqueo previo

Antes de crear tags o editar notas de lanzamiento, comprobar el estado del repositorio sin modificarlo:

- Árbol Git limpio y commit `HEAD` verificado (nunca generar capturas ni binarios desde cambios sin confirmar).
- Confirmar que `security-audit` pasó sin hallazgos `Critical` ni `High` abiertos.
- Verificar que todos los workflows de `.github/workflows/*.yml` fijan acciones externas mediante SHA completo de 40 caracteres hexadecimales (no `@v4` ni `@main`) y declaran `permissions:` de mínimo privilegio.
- **Regla de historial limpio:** si alguna vez se subieron secretos reales al historial Git, rotar las credenciales y crear un repositorio nuevo desde una instantánea limpia en lugar de confiar en reescrituras parciales del historial.

### Etapa 2: Licencia y metadatos públicos

- Verificar existencia y tipo SPDX de `LICENSE` (`MIT` o `MIT-NC` según el modelo del proyecto).
- Comprobar que `README.md`, configuraciones y scripts no contienen rutas locales personales, IPs privadas, hostnames internos ni referencias a repositorios privados.

### Etapa 3: Activos visuales desde la build actual

- Capturar todas las pantallas desde `HEAD` recién compilado y verificado.
- Mostrar resultados de rendimiento como gráficas PNG limpias (nunca tablas Markdown gigantes ilegibles).
- Comprobar que el logo SVG es simple, semántico y coherente con los tokens de marca del producto, evitando iconos basados en emojis o marcas personales ajenas al producto.

### Etapa 4: README en inglés y empaquetado multiplataforma

- Redactar un `README.md` conciso en inglés que pase `unslop` (`check_slop.py` con 0 avisos) y enseñe la invocación real del comando instalado (por ejemplo `herramienta subcomando`, nunca `python3 -m` como uso principal).
- Empaquetar artefactos por plataforma en GitHub Releases (Linux/Arch, Windows portable o instalador, APK si aplica) junto con `SHA256SUMS`. Probar el binario instalado fuera del directorio del repo (`/tmp`) y comprobar desde remoto que `releases/latest` expone todos los archivos esperados.
- Si es una herramienta CLI o MCP orientada a agentes, incluir opcionalmente un `SKILL.md` ligero junto al proyecto.

### Etapa 5: Copy de lanzamiento calibrado por canal

Usar las plantillas de [references/launch-templates.md](references/launch-templates.md) y exigir aprobación explícita del usuario antes de publicar:

- **X:** máximo estricto de 280 caracteres (contando cada URL como 23), tono neutral, cero slop y sin presumir de hardware.
- **LinkedIn:** texto concreto en primera persona centrado en decisiones de ingeniería y su porqué, sin exclamaciones corporativas ni muros de emojis.
- **Show HN:** título técnico directo y cuerpo breve con problema, arquitectura y qué feedback buscas.
- Nunca incluir enlaces a repositorios privados como CTA ni exponer topología interna.

## Comprobación determinista

Ejecutar [scripts/check_release_ready.py](scripts/check_release_ready.py) antes de etiquetar o publicar:

```bash
python3 scripts/check_release_ready.py . --json
python3 scripts/check_release_ready.py . --x-draft launch-x.txt --json
python3 scripts/check_release_ready.py --self-test
```
