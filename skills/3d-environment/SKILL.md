---
name: 3d-environment
description: Usar cuando se construya o mejore un entorno, calle, barrio o ruta de autobús urbana japonesa 3D con estética PSX / Dreamcast / PS2 × Nintendo 3DS seria y realista-estilizada (Tokyo Bus Annai 2, Shenmue, SMT IV) en Blender 5.3 y Godot 4, con densidad real, variedad anti-repetición, edificios históricos y presupuesto PICA200.
---

# Pipeline de entornos urbanos japoneses (Tokyo Bus Annai 2 × PSX/Dreamcast × Nintendo 3DS)

Flujo reproducible para crear **rutas de autobús y barrios japoneses densos** en Blender 5.3 y
Godot 4, con profundidad arquitectónica real, materiales desgastados, follaje orgánico y
variedad urbana controlada sobre presupuestos low-poly. El objetivo artístico es un **reboot
de Tokyo Bus Annai 2** (PS2, 2005): Tokio de 2005, Toei Bus, barrios reconocibles, tráfico y
vida a pie de calle, sin caer en cajas Lego ni en un Tokio de neón genérico.

> **Skill complementaria obligatoria:** para los personajes humanos usar `3d-character`
> (canon punto 5: rostro esculpido semi-chibi y `DIFFUSE_BURLEY`). **No** usar el antiguo
> estilo Pokémon cel-shading + contorno de tinta; está deprecado y contradice la dirección
> seria del proyecto.

## Referencias obligatorias (leer antes de construir)

1. [tokyo-bus-annai-2.md](references/tokyo-bus-annai-2.md) — **north star**: la saga, las 3
   rutas reales (反96 / 早81 / 上23), Hino Blue Ribbon con librea Toei, Minkuru, reglas de
   juego y objetos/landmarks del decomp de *Tokyo Bus Guide* (`tbg-decomp`).
2. [tokyo-city-districts.md](references/tokyo-city-districts.md) — barrios de Tokio y otras
   grandes ciudades, catálogo de 20+ tipologías, edificios históricos (Edo/Meiji/Taishō/Shōwa)
   y vocabulario de rótulos de 2005.
3. [city-density-and-variety.md](references/city-density-and-variety.md) — métricas de calle,
   gramática de fachada, librerías de ventanas/puertas, algoritmo anti-repetición y QA.
4. [world-art-and-lighting.md](references/world-art-and-lighting.md) — recetas técnicas
   Blender 5.3 → glTF → Godot 4 (Vertex Color AO, alpha-cutout, PBR, cielos HDRI, curvas).

---

## Dirección artística (canon no negociable)

**Sí:**
- Tokio urbano de **2005**, realista-estilizado serio: escala humana real, asfalto limpio,
  cables aéreos, postes `denchū`, bicicletas, expendedoras, rótulos kanji legibles.
- **Circulación por la izquierda**: puertas del bus a la izquierda, paradas y espejos
  coherentes, sentidos y flechas correctos.
- **Variedad anti-repetición**: ninguna puerta/ventana idéntica a menos de 15 m; ninguna
  fachada vecina con la misma tipología+material+color; alturas variables.
- **Densidad a ras de suelo**: zócalos, toldos, escaparates, escalones, macetas, AC, cables,
  carteles; no hace falta más altura, hace falta más capas.
- **Patrimonio**: 15–30 % de fachadas históricas en shitamachi (machiya, kura, kanban-kenchiku,
  sentō, kissaten) y 1 hito por cada 2 manzanas en zonas de prestigio (Tokyo Station, Wako,
  Mitsukoshi, Kaminarimon/Sensō-ji, Kabukiza).
- **Identidad por distrito**: cada zona tiene anchura, altura, material, color y 2–4 hitos
  propios (ver distritos).
- **Iluminación sobria** con AgX, PBR real desgastado, AO horneado y cielos HDRI CC0.
- **Presupuesto 3DS**: 300–800 tris/edificio, 3.000–8.000 por manzana, < 15 draw calls,
  texturas 512 PoT, 400×240.

**No:**
- Sin cel-shading ni contornos de tinta, sin personajes chibi/cartoon, sin paletas pop.
- Sin “Tokio = neón en todas partes”: el neón es Shibuya/Shinjuku; Asakusa/Yanaka es madera,
  papel y faroles.
- Sin calles de 4 carriles en todo el mapa: shitamachi necesita 4–6 m.
- Sin texturas geométricas planas de Pillow ni árboles de esferas.
- Sin modernidad post-2005 (smartphones, QR, pantallas LED gigantes, logos Reiwa).

---

## Pasos

### 0. Escribir el brief de ruta/zona antes de modelar
Antes de tocar Blender, definir en 10 líneas:
- **Zona** y barrios de referencia (2–3) + ruta de TBG2 equivalente (examples: 上23→shitamachi
  Asakusa/Ueno/Hirai; 早81→Waseda/Yotsuya/Harajuku/Shibuya; 反96→Gotanda/Shinagawa/Azabu/Roppongi).
- **Cinta de identidad**: anchura de calle, altura media, material dominante, color de acento.
- **Paradas** (nombre, lado, tipo de parada, 8–14 por ruta), **hitos** (2–4), **tipologías
  permitidas** con pesos y **paleta**.
- **Presupuesto** de tris/draw calls y **era** (2005).

Si no hay brief, usar los tres arcos de `tokyo-bus-annai-2.md` §2 y los distritos de
`tokyo-city-districts.md` §2.

### 1. Validar una manzana piloto antes de expandir
Resolver primero una **manzana piloto** (3–5 edificios de tipologías distintas, parada,
acera/bordillo, calzada, árbol alpha-cutout, 2–3 NPCs `3d-character`) y revisarla desde:
1. **Paseo a altura de hombro** (`Y = 1,66 m`, `FOV 34–36°`): escala humana, puertas,
   escaparates, cables a `6,2–7,5 m`, cielo con nubes.
2. **Vista 3/4 de manzana**: silueta de tejados, retranqueos, variedad de alturas.
3. **Vista desde cabina del bus** y **3ª persona**: lectura de carretera, parada, señal y
   hito lejano; el pillaje de detalle no puede tapar la conducción.
4. **Primer plano de fachada y parada**: ventanas hundidas, cartelería nítida, grano, AO.

### 2. Planificar la ruta y las paradas (estructura de juego)
- Ruta jugable de **600–900 m comprimidos** (o 1,2–2,5 km realistas) con **8–14 paradas**
  cada 150–250 m; si es un bucle, dejar 1 terminal con dársena y 1 parada inversa.
- **No todas las paradas se paran**: la parada activa debe distinguirse (tótem iluminado,
  marcador en la zona de detención, chip/panel) de una de paso.
- Dársena de bus 12–15 m × 2,5–3 m; tótem Toei (poste + bandera con sistema/destino + caja de
  horarios), banco/marquesina, marca en el asfalto, bolardo y paso de cebra cercano.
- Semáforos horizontales japoneses, líneas de detención, límites 30/40/50, chevrones verdes
  de ruta (`yaji` del decomp), pasos a nivel (`fumikiri`) con barreras/luces, pasos elevados
  peatonales (`hodōkyō`), puntos de giro con radio de bus (8–10 m).
- Definir 3 presets de luz: **día 10:00–15:00**, **tarde/ocaso**, **noche** (ver §5).

### 3. Generar la ciudad con variedad controlada (no a mano repetitiva)
Usar `city-density-and-variety.md` §2–§3:
- Subdividir el frente en parcelas de 4–30 m; asignar tipología con pesos por distrito;
  prohibir la misma tipología en parcelas adyacentes; variar altura ±1–3 cada 1–3 parcelas.
- **Ventanas**: librería de ≥12 módulos; máx. 2 usos por manzana; nunca adyacente; ≥3 estados
  (oscura, cortina, luz cálida) por fachada.
- **Puertas**: librería de ≥10; ninguna idéntica a < 15 m; cada una con accesorio (escalón,
  rampa, felpudo, maceta, buzón, toldo, farolillo, A-frame).
- **Fachadas**: ≥8 sets PBR (ALC, terracota, cerámica 45, hormigón, chapa siding, estuco
  Shōwa, madera, muro cortina) con desgaste `amadare`; usar variación de cocción por
  luminancia + temperatura (no ruido RGB independiente).
- **Rótulos**: 6–10 textos distintos por zona y 100 m; kanji legible con fuente CJK Bold;
  colores de época; atlas emisivo para noche.
- **Patrimonio**: incluir 1–3 hitos por distrito del catálogo histórico (machiya, kura,
  kanban-kenchiku, sentō con chimenea, templo/torii, estación de ladrillo, edificio con reloj)
  con silueta reconocible y 800–1.800 tris.
- **Vida**: 8–12 vehículos/100 m en arteria (taxi Crown, kei, sedán, camión, bus), 6–15
  peatones/100 m en comercio (billboards de fondo permitidos), bicicletas, expendedoras,
  buzones, cubos, nobori, macetas, A-frame, AC, tendederos.
- **Auditor automático**: aplicar las reglas duras de `city-density-and-variety.md` §3.1 y
  guardar un mini informe (tipologías, módulos únicos, texts, alturas) junto al bloque.

### 4. Texturas PBR y materiales (nunca rectángulos planos)
- `Pillow` + `numpy` con `python3` del sistema (el Python de Blender no trae Pillow).
- **PBR real**: `512×512` `Diffuse + Normal GL + Roughness` a partir de CC0 (Poly Haven:
  `asphalt_02`, `precast_stone_paving`, `grey_roof_tiles`, `concrete_tile_facade`,
  `grey_plaster_02`, `wood_planks`, `chinese_cedar_bark`, etc.), gradado a tonos Tokio
  sobrios con suciedad de lluvia en base y escorrentías verticales.
- **Fachadas por tipología** (mín. 8 sets): ALC con juntas y agujeros P-con, ladrillo
  terracota, cerámica 45-nichōgake (arena/gris/rosa), aluminio cepillado, pizarra acanalada,
  siding horizontal, estuco Shōwa, madera oscura machiya. Tamaños divisores de 512 para
  repetición sin costuras.
- **Follaje alpha-cutout** `1024×1024` RGBA: ramas japonesas (zelkova/keiaki, cerezo, pino)
  sobre negro puro, alfa por luminancia, `MedianFilter(3)` + 6 pasadas `MaxFilter(5)` para
  dilatar color y evitar halos negros; en Godot `ALPHA_SCISSOR` 0,42 + `CULL_DISABLED`.
- **Cielos HDRI 2K** CC0 (`sunflowers_puresky` día, `kloppenheim_06` ocaso,
  `kloppenheim_07` noche) con `PanoramaSkyMaterial` y bruma; no degradados planos.
- **Atlas de cartelería**: kanji con `NotoSansCJK-Bold.ttc` u otra CJK instalada; nunca
  `ImageFont.load_default()`. Resolver texto a 512 con contraste suficiente para 400×240.

### 5. Modelar relieve y eliminar artefactos (reglas aprendidas del repo)
- **Huecos retranqueados** 16–28 cm: jamba, dintel, alféizar biselado, parteluces 3D, kōshi,
  tobukuro, toldos curvos, noren, barandillas.
- **Tejados japoneses**: aleros `sori`, teja `kawara`, vigas `taruki`, canalón `noki-doi`,
  cumbrera `mune`, onigawara, hastiales enrasados, bajantes `amadōi` con abrazaderas.
- **Calzada**: bombé +3,5 cm, cunetas `mizo` con rejillas, bordillos de granito biselados por
  bloques, asfalto limpio sin grietas repetitivas; separar texturas `plain`, `2lane`,
  `sidelane` (roside-tai) y parkings.
- **Ventanas y puertas sobre volumen sólido (cero oclusión)**: si la cara del edificio está
  en `y_body_front`, **nunca** poner el cristal en `y >= y_body_front`; colocar el panel a
  `y_body_front - 0,04 m` y proyectar jambas/dinteles/marquesinas hacia fuera (`-0,40 m`).
  Verificar a pie de calle con render cercano (los QA `render_qa_doors_*` existentes son el
  estándar).
- **Vertex Color AO (`COLOR_0`)**: `bm.loops.layers.color.get("Col") or new("Col")` (en
  Blender 5.3 `.name` es solo lectura tras `.verify()`), oscurecer bases (`~0,56`) y caras
  inferiores (`0,76`), multiplicar `Diffuse * VertexColor("Col")`; en Godot
  `vertex_color_use_as_albedo = true`.
- **Anclas cotidianas**: cables a `Z = 6,2–7,5 m`, postes `denchū` con transformadores,
  bloques táctiles `tenji` amarillos en esquinas, alcantarillas, bocas de riego, vallas
  bajas, aparcabicis `chūrinjō`, cubos + cajas rojas, cono, nobori, señales japonesas
  (`40`, `駐停車禁止`, `進入禁止`, `↑`, `一方通行`), placas de cruce, espejo convexo
  `kābu mirā`, buzón `〒`, expendedoras, cabina telefónica (2005).
- **Curvas y bulevares**: compartir `road_frame(s)` entre Blender y Godot (`Z_godot = -Y_blender`,
  `rotation.y = theta`); aceras curvas en franjas de 3,5–4,2 m para mantener proporción de
  losas.
- **Vehículos**: ruedas `Wheel_FL/FR/RL/RR` con pivote centrado, tuercas/radios visibles y en
  Godot `EULER_ORDER_YXZ` (`Y` dirección, `Z` giro `ds/R`). Bus hero con puertas a la
  izquierda y librea Toei si es el reboot.
- **Módulos con frente `-Y` local**: `rot_z = +pi/2` mira a `+X` (Este), `-pi/2` a `-X`
  (Oeste); comprobar en render que muros y portones miran a la calzada.
- **Locales a pie de calle con profundidad física 3D (NUNCA pegatinas planas)**:
  - Todo escaparate/comercio de planta baja (Yaoya, barbería, Konbini, soba, farmacia) se modela en
    Blender como un **hueco físico real de 1,6–2,3 m de profundidad** (muro trasero, suelo, techo con
    tubos fluorescentes emisivos y mobiliario 3D interior: estanterías, revistero, mostrador/caja,
    silla+espejo, barra+taburetes, *noren* índigo 3D) cerrado por delante con marcos 3D de aluminio/madera
    y cristal semitransparente (`TK_ShopGlass`, `alpha ≈ 0,26`, `TRANSPARENCY_ALPHA` + `CULL_DISABLED`).
  - Las ventanas superiores usan marcos perimetrales de **4 barras + parteluz** (`add_framed_window`),
    NUNCA un bloque sólido detrás o delante del cristal.
- **Vehículos héroe 3D esculpidos en Blender (NUNCA cubos planos con textura)**:
  - El autobús protagonista (Toei Non-Step / Hino Blue Ribbon II / Isuzu Erga) lleva carrocería biselada
    con techo curvado, cristales tintados reales (`alpha ≈ 0,42`) dejando ver la **cabina 3D interior**
    (salpicadero, volante, máquina de tarifas `運賃箱`, asientos azules y barras naranjas), faros/intermitentes
    3D, escudo Ginkgo plateado 3D, brazos tubulares blancos de retrovisores dobles, A/C aerodinámico,
    pasos de rueda retranqueados con aletines curvos de goma sobre llantas profundas con 8 tuercas y
    librea `1024×1024` **no espejada** (lateral izq/der, frontal y trasera independientes) con suciedad baja.
- **Desgaste urbano y acentos neón (que la ciudad NO parezca recién estrenada)**:
  - Bandas de mugre húmeda/aceite junto a los bordillos (`TK_GutterGrime`) y mancha de aceite en la
    dársena de parada de bus; tapas de alcantarilla de fundición texturizadas a ras de asfalto;
    rótulos verticales/horizontales kanji retroiluminados (`emit 0,5–1,1`) que respiran vida urbana.
- **Fachadas traseras y horizontes**: ventanas retranqueadas también atrás, bloques
  secundarios en los extremos, anillo de skyline; ninguna cámara 3/4 debe ver vacío.

### 6. Integración en Godot 4 (`gl_compatibility`) y QA
1. `vertex_color_use_as_albedo = true` en materiales de entorno (salvo emisivos/transparentes);
   follaje `TRANSPARENCY_ALPHA_SCISSOR` 0,42 + `CULL_DISABLED`; cristales de escaparates y bus
   (`ShopGlass`, `TintedGlass`, `ShelterGlass`) en `TRANSPARENCY_ALPHA` + `CULL_DISABLED`;
   `PanoramaSkyMaterial` + AgX + PSSM 4 cascadas; `DIFFUSE_BURLEY` (y `metallic` en latón) en
   personajes `PSX3DS_*`.
2. Presupuesto: ≤ 15 draw calls/manzana, ≤ 8.000–16.000 tris/manzana hero con interiores 3D, texturas PoT;
   usar LOD/billboard para multitud y edificios de fondo.
3. Validar headless sin errores ni warnings:
   ```bash
   godot --headless --import --path "<raiz_proyecto>"
   godot --headless --quit-after 2 --path "<raiz_proyecto>" res://godot/<escena>.tscn
   ```
4. Revisar 4 ángulos de calle/bloque/cabina + **plano héroe 3/4 del bus**; pasar el **checklist de variedad** de
   `city-density-and-variety.md` §6 y el de `tokyo-bus-annai-2.md` §5.3.
5. Si la escena es nocturna, comprobar 3 estados de ventana y emisivos (rótulos, faros,
   semáforos, vending, farolas) sin saturar.
6. Solo commitear fuentes y `.glb`/`.blend` necesarios: nada de `.import`, `.blend1` ni PNGs
   extraídos de `.glb`.

---

## Errores que ya nos costaron un PR (no repetir)

- Poner el cristal de puertas/escaparates en el plano del muro o taparlo con un marco sólido → oclusión total;
  usar siempre locales retranqueados 3D y marcos perimetrales de 4 barras (`add_framed_window`).
- Texturas planas pegadas en escaparates o buses cúbicos → mata el volumen; modelar interiores 3D reales y
  carrocerías biseladas con cabina visible en Blender.
- UV espejada en frontal/trasera/laterales del bus → verificar orientación por cara (`-X` mira izq=+Y,
  `+X` mira izq=-Y) y revisar siempre un render 3/4 frontal + trasero antes de dar el bus por bueno.
- Cajas de paso de rueda sobresaliendo por fuera de `±HY` → tapaban las llantas; el fondo del paso de rueda
  va retranqueado detrás del neumático con un aletín curvo exterior.
- Asfalto con grietas repetitivas → parecía papel pintado; sustituido por grano mineral y
  desgaste longitudinal 1D (`clean_nagoya_asphalt.py`).
- Fachadas de un solo color o baldosas con ruido RGB → verde/violeta; usar luminancia +
  temperatura correlacionada.
- Rótulos de doble cara con UV invertida → calcular UV desde coordenadas `(y,z)` en cada cara.
- Cables cruzando pasos peatonales → cortar la línea de postes antes de la viga del puente y
  desviarla al callejón.
- Copiar una fachada en serie a lo largo de 100 m → ahora prohibido por el auditor de
  variedad; es la causa principal de que una ciudad parezca de juguete.
- Mezclar personajes cel-shading con entorno serio → retirado; el único canon de personajes
  es `3d-character` (punto 5).
