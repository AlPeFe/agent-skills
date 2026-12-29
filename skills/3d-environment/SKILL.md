---
name: 3d-environment
description: >-
  Usar cuando se construya o mejore un entorno, calle, barrio, ruta de autobús urbana japonesa
  3D o visor interactivo Three.js / WebGL con estética PSX / Dreamcast / PS2 × Nintendo 3DS
  seria y realista-estilizada (Tokyo Bus Annai 2, Shenmue, SMT IV) en Blender 5.3, Godot 4 o
  Three.js, con densidad real, variedad anti-repetición, edificios históricos y presupuesto
  PICA200. No usar para crear personajes humanos o NPCs (usar 3d-character) ni para interfaces
  web 2D (usar ui-unslop).
---

# Pipeline de entornos urbanos japoneses (Tokyo Bus Annai 2 × PSX/Dreamcast × Nintendo 3DS)

Flujo reproducible para crear **rutas de autobús y barrios japoneses densos** en Blender 5.3,
Godot 4 y visores Three.js / WebGL, con profundidad arquitectónica real, materiales desgastados,
follaje orgánico y variedad urbana controlada sobre presupuestos low-poly. El objetivo artístico
es un **reboot de Tokyo Bus Annai 2** (PS2, 2005): Tokio de 2005, Toei Bus, barrios
reconocibles, tráfico y vida a pie de calle, sin caer en cajas Lego ni en un Tokio de neón genérico.

> **Cuándo NO usar:** para personajes humanos y NPCs usa `3d-character` (canon punto 5: rostro
> esculpido semi-chibi y `DIFFUSE_BURLEY`, sin cel-shading ni contornos de tinta). Para UI o
> páginas web 2D usa `ui-unslop`.

## Referencias obligatorias (leer antes de construir)

1. [tokyo-bus-annai-2.md](references/tokyo-bus-annai-2.md): saga, 3 rutas reales (反96 / 早81 / 上23),
   Hino Blue Ribbon con librea Toei, Minkuru, reglas de juego y props del decomp de *Tokyo Bus Guide*.
2. [tokyo-city-districts.md](references/tokyo-city-districts.md): distritos de Tokio y otras
   ciudades, catálogo de 20+ tipologías, patrimonio histórico (Edo/Meiji/Taishō/Shōwa) y rótulos 2005.
3. [city-density-and-variety.md](references/city-density-and-variety.md): métricas de calle,
   gramática de fachada, librerías de ventanas/puertas, algoritmo anti-repetición y auditor QA.
4. [world-art-and-lighting.md](references/world-art-and-lighting.md): recetas técnicas completas
   de materiales PBR, follaje alpha-cutout, relieve 3D, locales con profundidad física, autobús
   héroe, desgaste urbano, Vertex Color AO, HDRI y curvas Blender 5.3 → glTF → Godot 4.
5. [threejs-web-viewer.md](references/threejs-web-viewer.md): doctrina visual PS1/PS2/Dreamcast,
   shaders retro conmutables y gate obligatorio de QA visual headless para Three.js / WebGL.

---

## Dirección artística (canon no negociable)

**Sí:**
- Tokio urbano de **2005**, realista-estilizado serio: escala humana real, asfalto limpio,
  cables aéreos, postes `denchū`, bicicletas, expendedoras, rótulos kanji legibles.
- **Circulación por la izquierda:** puertas del bus a la izquierda, paradas, señales y espejos
  coherentes.
- **Variedad anti-repetición:** ninguna puerta/ventana idéntica a menos de 15 m; ninguna fachada
  vecina con igual tipología+material+color; alturas variables.
- **Densidad a ras de suelo:** zócalos, toldos, escaparates con profundidad real, escalones,
  macetas, A/C, cables y carteles.
- **Patrimonio e identidad por distrito:** 15–30 % de fachadas históricas en shitamachi y 1 hito
  cada 2 manzanas en zonas de prestigio; cada distrito conserva anchura, altura, paleta e hitos propios.
- **Iluminación sobria y presupuesto 3DS:** AgX, PBR desgastado, AO horneado, cielos HDRI CC0,
  300–800 tris/edificio, 3.000–8.000 tris/manzana estándar (8.000–16.000 hero con interiores 3D),
  < 15 draw calls y texturas 512 PoT legibles a 400×240.

**No:**
- Sin cel-shading ni contornos de tinta, sin personajes chibi/cartoon ni paletas pop.
- Sin "Tokio = neón en todas partes" ni calles de 4 carriles uniformes en barrios shitamachi (4–6 m).
- Sin texturas geométricas planas de Pillow, árboles de esferas ni modernidad post-2005
  (smartphones, códigos QR, pantallas LED gigantes).

---

## Flujo en 8 pasos

### 0. Brief de ruta o zona
Antes de abrir Blender, define en 10 líneas: zona y barrios de referencia (o arco de TBG2:
上23 / 早81 / 反96), cinta de identidad (anchura, altura media, material y acento), paradas
(8–14), hitos (2–4), tipologías permitidas con pesos, paleta, presupuesto y era (2005).

### 1. Validar una manzana piloto
Resuelve primero una **manzana piloto** (3–5 edificios de tipologías distintas, parada, acera,
calzada, árbol alpha-cutout y 2–3 NPCs `3d-character`) y revísala desde 4 cámaras:
1. Paseo a altura de hombro (`Y = 1,66 m`, `FOV 34–36°`).
2. Vista 3/4 de manzana (silueta de tejados y alturas).
3. Vista desde cabina del bus y 3ª persona (legibilidad de conducción y paradas).
4. Primer plano de fachada y parada (retranqueos, cartelería y AO).

### 2. Planificar ruta y paradas
- Ruta jugable de **600–900 m comprimidos** (o 1,2–2,5 km realistas) con **8–14 paradas** cada
  150–250 m; distinguir visualmente parada activa (tótem iluminado, marcador en zona de detención)
  de parada de paso.
- Dársena de 12–15 m × 2,5–3 m, tótem Toei, banco/marquesina, semáforos horizontales, líneas de
  detención, chevrones verdes de ruta (`yaji`), pasos a nivel (`fumikiri`), pasos elevados
  peatonales (`hodōkyō`) y radios de giro de bus (8–10 m).
- Preparar 3 presets de luz: **día 10:00–15:00**, **ocaso** y **noche**.

### 3. Generar ciudad con variedad controlada
Aplicar `city-density-and-variety.md` §2–§3:
- Parcelas de 4–30 m sin repetir tipología en vecinos; variar altura ±1–3 plantas cada 1–3 parcelas.
- ≥12 módulos de ventana (máx. 2 usos/manzana, ≥3 estados), ≥10 puertas (nunca idénticas a < 15 m,
  con accesorio propio), ≥8 sets PBR con desgaste `amadare`, 6–10 rótulos kanji distintos por 100 m
  y 1–3 hitos históricos por distrito (800–1.800 tris).
- Densidad de vida: 8–12 vehículos/100 m en arteria, 6–15 peatones/100 m en comercio (billboards
  de fondo permitidos), bicicletas, expendedoras, buzones, nobori, macetas y A/C.
- Ejecutar el auditor de reglas duras (`city-density-and-variety.md` §3.1) y guardar el resumen.

### 4. Texturas PBR, follaje y cielos
Usar `python3` del sistema (`Pillow` + `numpy`; el Python de Blender no trae Pillow) siguiendo
las recetas exactas de [references/world-art-and-lighting.md](references/world-art-and-lighting.md) §2:
- Sets PBR `512×512` (`Diffuse + Normal GL + Roughness`) desde CC0 gradados a tonos Tokio con
  suciedad de lluvia y escorrentías, mínimo 8 tipologías de fachada divisores de 512.
- Follaje `1024×1024` RGBA alpha-cutout con `MedianFilter(3)` + 6 pasadas `MaxFilter(5)` para
  eliminar halos negros (`ALPHA_SCISSOR` 0,42 + `CULL_DISABLED`).
- Cielos HDRI `2K` CC0 (`sunflowers_puresky`, `kloppenheim_06`, `kloppenheim_07`) y atlas kanji
  con fuente CJK Bold real (nunca `ImageFont.load_default()`).

### 5. Modelar relieve, locales 3D y autobús héroe
Aplicar todas las recetas constructivas y anti-artefactos de
[references/world-art-and-lighting.md](references/world-art-and-lighting.md) §1 y §3:
- Huecos retranqueados `16–28 cm` (jamba, dintel, alféizar, parteluces, *kōshi*, *tobukuro*,
  marcos perimetrales de 4 barras sin bloques que ocluyan el cristal) y tejados japoneses con
  *sori*, *kawara*, *taruki*, *noki-doi* y bajantes *amadōi*.
- **Locales a pie de calle con profundidad física 3D (`1,6–2,3 m`):** interiores modelados con
  mobiliario, iluminación y cristal semitransparente (`alpha ≈ 0,26`), nunca pegatinas planas.
- **Vehículo héroe esculpido (nunca cajas planas):** carrocería biselada con cabina interior 3D
  visible (`alpha ≈ 0,42`), pasos de rueda retranqueados, ruedas `Wheel_FL/FR/RL/RR` (`EULER_ORDER_YXZ`)
  y librea `1024×1024` no espejada.
- Calzada con bombé `+3,5 cm`, asfaltos separados (`plain`, `2lane`, `sidelane`), mugre en
  bordillos/dársena, Vertex Color AO (`COLOR_0`), anclas cotidianas (cables a `6,2–7,5 m`,
  `denchū`, bloques `tenji`, señales), eje curvo compartido `road_frame(s)` y fachadas traseras
  con skyline cerrado.

### 6. Integración en Godot 4 (`gl_compatibility`) y QA
1. Configurar `vertex_color_use_as_albedo = true` en entorno, `ALPHA_SCISSOR` 0,42 + `CULL_DISABLED`
   en follaje, `TRANSPARENCY_ALPHA` + `CULL_DISABLED` en cristales, `PanoramaSkyMaterial` + AgX +
   PSSM 4 cascadas y `DIFFUSE_BURLEY` en personajes `PSX3DS_*`.
2. Validar headless sin errores ni warnings:
   ```bash
   godot --headless --import --path "<raiz_proyecto>"
   godot --headless --quit-after 2 --path "<raiz_proyecto>" res://godot/<escena>.tscn
   ```
3. Revisar 4 ángulos de calle/cabina + plano héroe 3/4 del bus y pasar los checklists de
   `city-density-and-variety.md` §6 y `tokyo-bus-annai-2.md` §5.3.
4. No versionar `.import`, `.blend1` ni PNGs extraídos de `.glb`.

### 7. Gate obligatorio de QA visual headless (Three.js / WebGL y visores 3D)
Si la escena o vehículo se entrega en un visor web Three.js / WebGL, aplicar completo el protocolo
de [references/threejs-web-viewer.md](references/threejs-web-viewer.md):
- Confirmar que el servidor local sirve el `HEAD` actual (sin caché ni proceso viejo) y silenciar
  el audio en ejecuciones headless (`--mute-audio`).
- Prohibir fallbacks de primitivas cúbicas/cilíndricas para protagonistas; arrancar limpio sin
  filtros globales agresivos (postprocesado retro sutil y conmutable).
- Verificar `WASD` y flechas, conectividad física de puertas/andenes/calzadas, holguras y cero
  *z-fighting* sobre las 4 capturas obligatorias.

---

## Errores frecuentes a evitar (no repetir)

- Colocar cristales en el plano del muro o taparlos con marcos sólidos (oclusión total): usar
  locales retranqueados 3D y marcos perimetrales de 4 barras.
- Pegar texturas planas en escaparates o buses cúbicos; reflejar UVs entre laterales del bus;
  dejar pasos de rueda sobresaliendo por fuera de las llantas.
- Asfalto con grietas repetitivas: usar grano mineral y desgaste longitudinal 1D (pase de
  desgaste de asfalto) y variación de fachada por luminancia + temperatura correlacionada.
- Invertir UVs en rótulos de doble cara, cruzar cables por pasos elevados peatonales, clonar
  fachadas a lo largo de 100 m o mezclar personajes cel-shading con entorno serio.
