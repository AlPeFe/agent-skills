# Tokyo Bus Annai 2 (東京バス案内2) — referencia maestra para el reboot

Esta es la referencia **north star** del proyecto: el juego objetivo es un reboot espiritual de
*Tokyo Bus Annai* (Tokyo Bus Guide), con el listón puesto en **Tokyo Bus Annai 2** (PS2, 2005).
Cuando una decisión de diseño esté en duda, gana la que acerque más el resultado a la fantasía de
conducir un autobús de la **Toei Bus** por barrios reales de Tokio en 2005: rutas reconocibles,
paradas con nombre, tráfico denso, pasajeros, normas de circulación y una ciudad que se siente
habitada.

> Fuentes trabajadas para este documento: la documentación y el código público de
> [`lhsazevedo/tbg-decomp`](https://github.com/lhsazevedo/tbg-decomp) (decompilación de
> *Tokyo Bus Guide*, Dreamcast 1999, con `docs/gameplay.md`, `src/013ae8_route.c`,
> `src/029acc_scene_objects.c`, `src/02c884_stop.c`, `src/02b464_grading.c`,
> `src/024b4c_bus_camera.c`), fichas de *Tokyo Bus Guide 2* (Giant Bomb, StrategyWiki,
> psxdatacenter, NamuWiki, RetroGameBoards), listados de paradas de 都営バス (NAVITIME / 全国バスマップ /
> 旅のメモ / jorudan), historia oficial de colores de 都営バス (東京都交通局) y la ficha oficial de
> みんくる. Son datos de 2005: **no mezclar con iconografía posterior a 2005** (smartphones,
> QR, Instagram, logos de la era Reiwa).

---

## 1. La saga en una página

| | *Tokyo Bus Guide* (1999) | *Tokyo Bus Annai 2* (2005) |
| :--- | :--- | :--- |
| Plataforma | Dreamcast (luego PS2, 2001) | PlayStation 2 (SuperLite 2000 en 2006) |
| Desarrollo | Forty Five | Success / Voltex |
| Escenario | Tokio: rutas **Shinjuku, Wangan (Odaiba/湾岸), Ome** | Tokio: 3 rutas reales de **Toei Bus** |
| Estructura | 3 rutas × 3 momentos del día = 9 cursos; 24 segmentos por ruta | 3 rutas × ida/vuelta × día/tarde/noche = **18 cursos** |
| Cámara | Cockpit, primera persona, 3ª persona cerca/lejos (4 vistas) | Más vistas y cámara libre para mirar a los lados con el stick derecho |
| Buses | Autobús urbano verde/blanco | **Hino Blue Ribbon** diésel-eléctrico híbrido (A457・U-HT2MLAH/HIMR) y **Blue Ribbon low-floor** (E40X・KC-HU2PMCE) |
| Modos | Story, Free Run, Practice (11 lecciones) | Driver, Free Run, Practice, Challenge (maniobras), **Issho** (2 jugadores) |
| Identidad | Simulador exigente, estilo documental | Más vivo y denso; estética de época con **Minkuru** más presente |

Notas de tono: en *Tokyo Bus Guide 2* la ciudad está **más densa**, hay más tráfico y peatones,
las rutas pueden durar hasta ~45 minutos reales, y el juego castiga menos que el primero pero
sigue exigiendo señalizar, frenar suave, respetar límites y horarios. La banda sonora es de
Motoi Sakuraba; los pasajeros hablan, reaccionan a la conducción y mandan cartas de queja o
agradecimiento. Los andenes de las paradas y los autobuses se modelaron a partir de los reales,
con la colaboración de la **東京都交通局 (Toei)**.

---

## 2. Las tres rutas de Tokyo Bus Annai 2 (y qué enseña cada una)

Las tres rutas no se cruzan entre sí; funcionan como tres "rebanadas" de Tokio con identidad
propia. Para nuestro mapa compacto, usar estas tres zonas como plantilla de distrito.

### 2.1 反96 — 五反田駅 ⇄ 赤羽橋駅前 (sur / oficinas, embajadas y colinas)

Recorrido del juego (2005): **五反田駅 → 東五反田 → 御殿山 → 八ツ山橋 → 品川駅高輪口 →
高輪 → 泉岳寺前 → 魚籃坂下 → 古川橋 → 三ノ橋 → 二ノ橋 → 麻布十番駅前 → 中ノ橋 →
赤羽橋駅前**. (En 2006 se desvió a Roppongi Hills; el juego es de 2005, así que el destino
canónico es 赤羽橋駅前).

- **Carácter:** avenidas anchas, pendientes suaves (御殿山, 魚籃坂), edificios de oficinas y
  embajadas, hoteles, clínicas, colegios privados, Tokyo Tower al fondo, el templo 泉岳寺 y el
  barrio de 麻布十番. Tráfico medio-alto y límites de 40–50 km/h.
- **Piezas únicas:** curva de 魚籃坂, paso elevado de 八ツ山橋, vista de Tokyo Tower, parada de
  泉岳寺/高輪, rotonda de 麻布十番, portal de 赤羽橋.
- **Lección de diseño:** una ruta de "avenida" necesita **hitos lejanos** (torre, colina, puente)
  y fachadas offset respecto a la calzada; no todo pueden ser locales comerciales.

### 2.2 早81 — 早大正門 ⇄ 渋谷駅東口 (oeste / estudiantes, rondas y juventud)

Paradas (sentido 渋谷駅東口 → 早大正門, 22 paradas; la variante circular suma 神南一丁目,
渋谷区役所前, 国立代々木競技場前 y 霞ヶ丘):
**渋谷駅東口 – 宮下公園 – 神宮前六丁目 – 表参道 – 原宿駅前 – 原宿外苑中学校前 –
千駄ヶ谷二丁目 – 明治公園前 – 千駄ヶ谷八幡前 – 千駄ヶ谷駅前 – 四谷第六小学校入口 –
内藤町大京町 – 四谷四丁目 – 四谷三丁目 – 荒木町 – 市谷仲之町交差点 – 東京女子医大前 –
河田町 – 若松町 – 喜久井町 – 馬場下町 – 早大正門**.

- **Carácter:** empieza con una **mini rotonda en Waseda**, callejones residenciales de Bunkyo
  y Shinjuku, 四谷三丁目, el verde de 明治公園/新宿御苑, 千駄ヶ谷, y de golpe el valle de
  **Harajuku / Omotesando / Shibuya**: tiendas jóvenes, zelkovas de Omotesando, el cruce de
  Shibuya, 宮下公園, 渋谷区役所. Es la ruta más "Tokio moderno" y la más icónica del juego.
- **Piezas únicas:** rotonda de Waseda, callejones de 荒木町, 原宿駅 (fachada de madera),
  表参道 con árboles y farolas de diseñador, 宮下公園, cruce de Shibuya.
- **Lección de diseño:** la transición **residencial → comercial → gran estación** es el mejor
  arco visual para una ruta de 10–15 minutos; contraste fuerte de densidad y altura.

### 2.3 上23 — 平井駅前 ⇄ 上野松坂屋前 (este / shitamachi y patrimonio)

Paradas (30):
**上野松坂屋前 – 上野公園山下 – 上野駅前 – 下谷神社前 – 東上野六丁目 – 菊屋橋 –
浅草寿町 – 浅草一丁目 – 浅草雷門 – リバーピア吾妻橋前 – 墨田区役所前 – 本所吾妻橋 –
とうきょうスカイツリー駅入口 – 押上 – 十間橋 – 十間橋通り – 文花三丁目 – 中居堀 –
八広二丁目 – 社会福祉会館前 – 東墨田二丁目 – 東墨田会館前 – 東墨田三丁目 –
東墨田一丁目 – 平井七丁目第三アパート前 – 中平井 – 平井七丁目北公園前 –
平井七丁目 – 平井六丁目 – 平井小学校前 – 平井駅前**.

- **Carácter:** **shitamachi** de verdad: casas de 2–3 plantas, calles estrechas de 30 km/h,
  comercios de barrio, アパート, colegios, parques pequeños, el río Sumida, la zona de
  Oshiage/Skytree, **浅草雷門 / Sensō-ji**, y al final **上野** (Ameyoko, Ueno Park,
  Matsuzaya). Ruta larga y lenta, con un giro a la derecha sin semáforo desde la calle a un
  callejón.
- **Piezas únicas:** Kaminarimon y Nakamise, Sumida river, Skytree al fondo (era 2005:
  todavía en construcción/presente como silueta), callejones de 東墨田, 平井小学校, Ueno
  Matsuzaya y el ferrocarril elevado de Ueno.
- **Lección de diseño:** la densidad no es altura: es **grano fino** (parcelas de 6–10 m,
  puertas cada 3–5 m,Details a ras de suelo, cables, macetas, bicicletas). Aquí viven las
  casas históricas, los sentō con chimenea, las tabernas y los talleres.

---

## 3. Bus hero: Hino Blue Ribbon × librea Toei Bus

El bus del reboot no debe ser el `NS-355` azul de Nagoya (se conserva como base técnica/de
flota), sino un **Hino Blue Ribbon** (urbano, 10,5 m × 2,5 m × ~3,0–3,1 m) con librea **Toei Bus**.

Historia oficial de color de 都営バス (útil para elegir la librea correcta):

| Época | Base | Banda / detalles |
| :--- | :--- | :--- |
| 1951–1959 | azul cascada + gris/verde | líneas naranja y blanca |
| 1959–1968 | crema | granate (estilo 都電) |
| 1968–1980 | marfil/blanco | azul cielo ("美濃部カラー") |
| 1980–1981 | amarillo | granate ("鈴木カラー") |
| **1982–1998** | **crema** | **franja verde en "nudillo" (ナックルライン / knuckle line)** y falda beige/gris |
| 1997–hoy | crema + verde | se añaden **círculos naranja y crema** y línea naranja en la falda para los non-step |

En 2005 conviven las dos últimas: la librea verde **knuckle** es la imagen clásica de Toei y la
más reconocible para el reboot; usar la versión con círculos naranja solo en buses low-floor
modernos o como variedad. Reglas de lectura a 400×240: la banda verde debe verse como una **L
gruesa** en el lateral, el frontal crema con parrilla oscura y marco verde, letrero LED de
destino en la parte superior, espejos retrovisores grandes, **puerta delantera y central en el
lado izquierdo** (Japón conduce por la izquierda), y el logotipo/parada con la tipografía de
línea.

**Minkuru (みんくる)**: mascota oficial de Toei Bus desde 1999, elegida por concurso; es el
frontal del bus deformado en una bola **verde** con la **"T" de Tokio** en la frente, dos
antenas rojas, alas pequeñas en la espalda y pies grandes. En 2005 es omnipresente en
carteles, avisos, folletos y paradas. Se puede incluir como **textura/placa 2D** (no requiere
modelo 3D) en marquesinas, pegatinas del bus y pantallas de menú. No usar el diseño de la era
Smartphone; el de 2005 es el logo simple.

---

## 4. Qué enseña el decomp de *Tokyo Bus Guide* (Dreamcast)

`tbg-decomp` es la decompilación pública del primer juego; no incluye *Tokyo Bus Annai 2*, pero
su código documenta la **estructura de rutas, objetos y reglas** que la secuela hereda y amplía.
Usarlo como fuente de mecánicas y vocabulario de objetos, no como catálogo de assets.

### 4.1 Estructura de ruta y paradas

- Cada ruta se divide en **24 segmentos** (`CourseSegment`); cada segmento tiene:
  `type` (0 normal, 1 cruce/sin parada, **2 parada forzada**, **3 excluida de paradas
  aleatorias**), `stopAreaId` (índice en la tabla `lineBus` de posiciones de parada),
  `stopCandidates`, `tileRegionList`, `sceneObjectTypeIds`, `pedestrianModelList`,
  `sceneObjectList`, `datFilenames` (tile layers `road/machi/uv/shadow`) y `viewParams`
  (fog, far clip).
- Al cargar el curso, `StopSetup` decide qué segmentos tienen parada activa: los `type == 2`
  siempre; los que tienen evento de historia; el resto se rellena aleatoriamente hasta
  `randomStopCountMin..Max`. La parada se anuncia con un **chime** y el icono de HUD parpadea;
  en el mundo aparece un **marcador 3D** (`fuu.njd` + `fuu.pvm`) solo durante la aproximación a
  la parada activa.
- **No todas las paradas requieren parada**: es importante que el jugador distinga una parada
  activa (marcador + HUD + chime) de una que se pasa de largo. En nuestro mundo: la parada
  activa debe ser visible a 30–50 m (baliza, panel iluminado, nombre en el tótem) y el
  marcador debe colocarse en la **zona de detención** (no en el centro del andén).
- **Flechas de ruta** (`yaji.njd`): tres chevrones verdes que se iluminan en secuencia para
  bloquear calles fuera de ruta y reconducir al jugador. Traducción: señalización vial verde
  específica en intersecciones, no carteles flotantes genéricos.
- **Instrucciones de conducción en la ruta**: los flags `markDriveFlags` provienen de la
  rejilla de atributos del mapa (`attrMark`), no de los intermitentes del jugador; el HUD
  reutiliza el mismo slot para metro/instrucción/señal. En el mundo: flechas pintadas en el
  asfalto, carriles y marcas de giro deben leerse desde la cabina.

### 4.2 Objetos de escena y landmarks (nombres reales del juego)

`src/core/013ae8_route.data.inc` y `029acc_scene_objects.c` listan los modelos `.njd` de los
tres cursos; sirven como **checklist de props**:

- **Estructuras**: `od_hodoukyou` / `hodkyo01..04` (paso elevado peatonal), `o_fumi_00` +
  `o_fumi_lamp` (paso a nivel con barreras, luces y tren), `od_okutama` (puente/estructura
  rural), `o_syougai`, `o_syougai2`, `o_syougai3` (obstáculos/obras), `od_dome` /
  `wd_dome_A/B` (Tokyo Dome/Wangan), `wd_kanran` / `wn_kanran` (noria del área de Odaiba),
  `wd_y_trn` / `wn_y_trn` (tren tipo Yurikamome), `dome` (variantes day/evening/night).
- **Rótulos animados**: `ALTA_ANI` (edificio Alta en Shinjuku), `CHINTAI_ANI` (cartel de
  alquiler), `keisityo_ANI` (comisaría), `simeibill_ANI` (valla publicitaria), `tokei_ani`
  (reloj), `toutsushin_ani` (comunicaciones), `jinro_ani` (izakaya), `jumbo_ani`,
  `roppon_ANI` (Roppongi), `sakura_ani`, `oda_ani`, `bicp_ani`, `ydbs_ani` (Yurakucho).
  Lección: los **rótulos cambian por distrito** (no un cartel genérico de "SHOP").
- **Vehículos de tráfico** (con LOD `_l`/`_s` y textura nocturna `_sn`): 2-door, 4WD, sedán
  (3 variantes), taxi, camión, dump truck, wagon, **bus**, patrulla, ambulancia. Nuestro
  fleet de 3 vehículos (`veh_jp_*`) es el mínimo; para densidad de Tokio conviene llegar a
  ~8 tipos reutilizando mallas con texturas/pinturas variantes.
- **Peatones**: en Dreamcast son **billboards** de baja resolución (texturas `MOV`, `FAA`,
  `FAB`, `FAC`), y los pasajeros del bus también. Sirve de permiso: en 3DS podemos usar
  tarjetas billboard para multitud de fondo y reservar las mallas 3D `3d-character` para los
  NPCs de primer plano/parada.
- **Capas de mapa**: `road_x` (calzada), `machi_x` (edificios), `uv_x` (UV/tile atlas),
  `shadow_x` (AO/sombra). En Godot: asfaltos separados (`plain`, `2lane`, `sidelane`) y
  AO vertex color, igual que ya hace el kit actual.

### 4.3 Reglas de juego y su huella en el escenario

Penalizaciones del decomp (señales de tráfico y servicio) que deben tener **soporte visual**:

- **Tráfico**: colisiones con coches/paredes (leve/medio/grave/fatal), casi atropello a
  peatón, no señalizar (salida, giro, cambio de carril), salto de rojo, pasarse la línea de
  detención, exceso de velocidad, aceleración brusca, frenazo, volatón, carril incorrecto,
  invadir el carril contrario, bloquear cruce, salirse de ruta, y en la ruta de Ome:
  **paso a nivel** (`踏切`) con reglas propias (parar antes de la barrera; no detenerse sobre
  las vías).
- **Servicio**: salir con puertas abiertas, no anunciar próxima parada, saltarse una parada,
  parar mal (lejos del bordillo o fuera de la marca), llegar tarde.
- **Cámaras**: cockpit (balanceo suave con el volante), primera persona, 3ª persona cerca (18)
  y lejos (30), espejos con cámara aparte. El escenario debe aguantar **vista desde cabina**
  (volante, salpicadero, pilares A, espejos) y **tercera persona** (silueta del bus desde
  atrás/lado). Los pasos a nivel, las líneas de parada y las paradas deben estar modelados
  para leerse a distancia, no solo de cerca.
- **Iluminación y niebla**: `ViewParams` guarda color de niebla y far clip por curso; hay
  variantes day/evening/night de los modelos de landmark. Mantener 3 presets de luz y
  far/near clip acordes a 3DS (400×240, niebla ligera para ocultar el fin del tileset).

---

## 5. Traducción al proyecto (3DS / Godot 4)

### 5.1 Qué conservar del repo actual

- Pipeline Blender 5.3 → glTF 2.0 → Godot 4 `gl_compatibility`; texturas PBR `512×512`
  horneadas a albedo + normal/rough, `COLOR_0` AO, árboles alpha-cutout, cielos HDRI 2K CC0.
- El kit de arquitectura (`nagoya_arch_kit.py`, `nagoya_authentic_pack.py`,
  `paint_nagoya_weathered_facades.py`) como **base técnica** de muros, huecos y fachadas PBR.
- La flota japonesa (`veh_jp_*`) como tráfico de fondo; el bus `NS-355` puede quedar como
  autobús municipal de otra ciudad o base para reskin.
- Los NPCs del punto 5 (skill `3d-character`) como **único canon de personajes**.
- La manzana Dreamcast/Shenmue (`scene_dreamcast_test`) como prueba de luz diurna brillante;
  no sustituye la dirección Tokio Bus Annai 2, que es urbana, densa y de época.

### 5.2 Qué cambiar para el reboot

- **Hero bus**: Hino Blue Ribbon (techo alto, motor trasero, ventanas grandes, puertas a la
  izquierda) con librea Toei crema/verde knuckle, LED destino (sistema/línea/destino),
  logotipo Toei y pegatina Minkuru. 1.142–1.400 tris, 1–2 draw calls, texturas 512.
- **Flota de tráfico**: añadir variantes de taxi Crown Comfort (ya existe), kei cars,
  camioneta blanca/azul, camión pequeño, reparto, autobús escolar no; **no** coches
  modernos con pantallas. Año 2005.
- **Rótulos**: sustituir el exceso de "izakaya temático" por **rótulos de barrio**:
  `喫茶`, `クリーニング`, `薬局`, `不動産`, `ラーメン`, `寿司`, `居酒屋`, `カラオケ`,
  `パチンコ`, `医院`, `整骨院`, `美容室`, `100円`, `24H`, `駐車場`, `学習塾`, `花屋`,
  `書店`. Un distrito debe tener 6–10 tipos de letrero, con kanji legible a 400×240.
- **Paradas**: tótem Toei Bus (poste + bandera con número de sistema y destino + caja de
  horarios + banco + marquesina cuando aplique) y número de parada; nombres reales o
  verosímiles por zona (ver `tokyo-city-districts.md`). Distinguir parada activa con marcador
  y luz.
- **HUD/UX**: si se implementa, mostrar próxima parada, límite de velocidad, intermitentes,
  puerta, puntuación y reloj en una franja discreta de 400×240; no tapar la carretera.
- **Rutas**: sustituir el bucle de 355 m por una ruta de **~1,2–2,5 km** (o un bucle
  comprimido de 600–900 m) con **8–14 paradas** y 3 zonas de identidad (shitamachi / oeste
  joven / avenida-sur). Si el tiempo aprieta, hacer 3 "slices" jugables de 400–600 m, una
  por ruta, en vez de una ciudad uniforme.

### 5.3 Checklist de aceptación Tokyo Bus Annai 2

- [ ] Existe un bus hero Hino Blue Ribbon con librea Toei (crema + knuckle verde) y puertas a
      la izquierda; se reconoce desde cockpit y 3ª persona.
- [ ] Hay 3 zonas con identidad de ruta: **shitamachi/patrimonio**, **oeste joven/estación**,
      **avenida/oficinas-agua**. No son la misma calle con distinto tinte.
- [ ] Cada zona tiene 2–4 **hitos reconocibles** (torii/Kaminarimon, rotonda, paso elevado,
      torre, noria, puente, estación) visibles desde la ruta.
- [ ] Las paradas tienen tótem/nombre, zona de detención, marca en el suelo y una parada
      activa distinguible; no todas las paradas se paran.
- [ ] Hay **tráfico denso de 2005** (taxis, kei, camiones, buses) y **peatones** en aceras,
      cruces y paradas; billboards de fondo para multitud permitidos.
- [ ] Señalización coherente con **circulación por la izquierda**, límites 30/40/50, pasos
      de cebra, líneas de parada, semáforos horizontales japoneses, chevrones verdes de ruta.
- [ ] Rótulos de época (kanji legible, sin smartphones/QR/Reiwa), Minkuru como detalle 2D.
- [ ] El escenario se lee desde **cockpit** y **tercera persona**, sin pops ni huecos.
- [ ] Presupuesto 3DS respetado (tris, texturas PoT, draw calls, 400×240) y check headless
      de Godot limpio.
