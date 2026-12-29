# Densidad urbana, variedad y anti-repetición (Tokio 2005 × 3DS)

Objetivo: que un agente pueda generar o modelar **manzanas densas y creíbles** sin repetir
puertas, ventanas ni fachadas, con presupuesto de Nintendo 3DS. Este documento es normativo:
si un edificio no cumple estas reglas, no pasa QA.

---

## 1. Métricas de calle, bloque y edificio

### 1.1 Jerarquía viaria (Tokio, 2005)

| Tipo | Calzada | Acera / banda | Velocidad | Uso |
| :--- | :--- | :--- | :--- | :--- |
| **Arteria principal** (4 carriles o 2+mediana) | 14–18 m | 3,5–4,5 m | 40–50 km/h | Rutas de bus, oficinas, estaciones |
| **Secundaria** (2 carriles) | 7–9 m | 2,5–3,5 m | 30–40 km/h | Comercio de barrio, rutas de bus |
| **Local / roside-tai (路側帯)** | 4,5–5,5 m | banda lateral 0,5–0,75 m (sin acera elevada) | 30 km/h | Residencial, shitamachi |
| **Callejón** | 2,5–4 m | 0 (compartida) | 20–30 km/h | Tráfico vecinal, bicis, peatones |
| **Shotengai peatonal** | 4–7 m | acera única | Peatonal | Comercio, Nakamise, Yanaka Ginza |

- Bordillo: 12–15 cm; pendiente transversal 1,5–2 %; radios de esquina 3–6 m (en avenidas
  hasta 9 m).
- **Bus**: 10,5 × 2,5 × 3,1 m; radio de giro mínimo interior ~8–10 m. Dejar **dársena de
  parada** de 12–15 m × 2,5–3 m y visibilidad de 30–50 m antes de la parada.
- Línea de detención 1–2 m antes del paso de cebra; paso de cebra 4–6 m de ancho; semáforo
  horizontal japonés a 3–4,5 m de altura; poste de parada a 0,6–1 m del bordillo.
- Distancia entre paradas: **200–400 m** en zona urbana densa; 400–600 m en avenida; en el
  mapa comprimido de 3DS usar 150–250 m (8–14 paradas en 600–900 m) para que el ritmo sea
  de juego, no de paseo.

### 1.2 Bloques y parcelas

- Bloque típico Tokio: **40–80 m × 60–120 m**; manzana de shitamachi más pequeña (30–60 m).
- Parcela: frente **6–12 m** (comercio 4–8 m), fondo 12–25 m. Adosado con medianera visible
  en 0,2–1,2 m; retranqueo 0–1,5 m (más en Ginza/oficinas, 2–4 m).
- Alturas por zona: shitamachi 2–4 plantas; residential 3–6; comercial/estación 5–12;
  oficinas 8–20. **Nunca** una fila de edificios con la misma altura: variar ±1–3 plantas
  cada 1–3 parcelas.
- Densidad: máxima en el nudo de estación/parada (portal + rótulos + gente), decrece hacia
  el fondo de manzana (vivienda, patios, AC, tendedero). Dejar **huecos de cielo** (patios,
  parkings, parques pequeños) cada 60–100 m.

### 1.3 Presupuesto 3DS (recordatorio)

| Elemento | Tris | Texturas | Draw calls |
| :--- | :--- | :--- | :--- |
| Edificio de fondo (2–5F) | 300–800 | atlas 512 compartido | 1 |
| Edificio protagonista / comercio | 600–1.400 | 512 + emisivo 256 | 1–2 |
| Hito histórico / landmark | 800–1.800 (máx. 2.500) | 512 | 1–2 |
| Prop de calle (agrupado) | 400–1.000 por grupo | atlas 512 | 1 |
| Vehículo héroe | 800–1.400 | 256/512 | 1–2 |
| Personaje héroe (punto 5) | ~3.000–5.000 | 512–1024 | 1–2 |
| Personaje de multitud / billboard | 50–400 / 2 tris | 128–256 / atlas | compartido |
| Manzana completa | 3.000–8.000 | 2–3 atlas 512 | < 15 |

Texturas **siempre PoT** (128/256/512), `COLOR_0` AO, albedo bien pintado; en 3DS real no
normal/rough 4K. En Godot usar `gl_compatibility`, `DIFFUSE_BURLEY`, `vertex_color_use_as_albedo`.

---

## 2. Gramática de fachada (para que no parezca un clon)

Toda fachada se compone de tres bandas y un ritmo de bay:

```
[CORNISA / AZOTEA]   parapeto, depósito de agua, antena, AC, rótulo de azotea
[SHAFT / PLANTAS]    bay × planta: ventana + material + balcón/AC/tendedero
[BASE / 1ª PLANTA]   zócalo + puerta/escaparate + toldo + rótulo + señalética
```

Parámetros que **deben** variar por edificio (semilla determinista por `building_id`):

| Parámetro | Valores | Regla |
| :--- | :--- | :--- |
| Tipología | 20+ (ver `tokyo-city-districts.md`) | No repetir tipología en parcelas adyacentes |
| Ancho de parcela | 4–30 m | Variar ±30 % respecto a la vecina |
| Plantas | 1–20 | Variar ±1–3 respecto a la vecina |
| Material base | 8+ sets PBR (ALC, ladrillo, azulejo, hormigón, chapa, madera, estuco, cristal) | No repetir material en dos fachadas consecutivas |
| Color | paleta del distrito (3–5 tonos) | Cambiar luminancia/temperatura cada parcela |
| Módulo de ventana | 12+ patrones | Máx. 2 usos por manzana; nunca adyacente |
| Estado de ventana | abierta/cerrada/persiana/cortina/luz | Mezclar; 1 de cada 4 con luz interior |
| Puerta | 10+ tipos | Nunca dos iguales en 15 m |
| Toldo | color, forma, recogido/extendido | 50 % de comercios; no en todos |
| Rótulo | texto, vertical/horizontal, color, luz | 6–10 diseños por zona; prohibido repetir texto en la misma calle |
| Clutter | AC, tubos, cables, macetas, bicis, buzón, cubos | 1–3 piezas por fachada; distinto por semilla |
| Suciedad | amadare, óxido, humedad, graffiti | 1 variante por edificio, no repetir la misma mancha |

### 2.1 Librería de ventanas (mínimo 12 variantes)

1. Corredera aluminio 2 hojas (marco plateado, la más común).
2. Corredera 4 hojas / ventanal de balcón.
3. Ventana fija con travesaño horizontal (estilo oficina).
4. Ventana de guillotina de madera (machiya/kanban).
5. Celosía kōshi de madera (machiya, planta baja).
6. Shoji/washi con marco de madera (templo, ryokan, kissaten).
7. Ventana de acero estilo industrial (almacén/kura).
8. Ventanal moderno con parteluces verticales (muro cortina).
9. Ventana abatible pequeña de cocina/baño (alto, opaca).
10. Ventana de balcón con barandilla de cristal esmerilado.
11. Ventana con shōtter exterior enrollable (cerrado/medio).
12. Ventana con unidad de AC debajo / reja de seguridad / macetas.
13. Escaparate de tienda (fijo, gran formato, con exposición).
14. Ventana de escaparate con cortina/empapelado interior y luz cálida.

> A 400×240 no hace falta modelar cada hoja: **silueta + división + 1 gesto 3D** (jamba
> retranqueada, parteluz, alféizar, toldo). Usar atlas de fachada con 2–4 variantes por planta
> y cambiar el UV/bay para que no se repita el tile.

### 2.2 Librería de puertas / accesos (mínimo 10 variantes)

1. Puerta doble de cristal con marco metálico (lobby de mansión/oficina).
2. Puerta automática corredera de konbini/supermercado.
3. Puerta de cristal simple con tirador vertical (comercio pequeño).
4. Puerta de madera con acristalamiento superior (kissaten).
5. Puerta hikido corredera de madera con kōshi (machiya).
6. Puerta de chapa enrollable (garaje/taller, abierta o cerrada).
7. Puerta metálica de servicio en callejón.
8. Puerta de reja + buzón (apaato/nagaya).
9. Portón cochera (vivienda unifamiliar).
10. Entrada de estación/office con marquesina y escalones.
11. Puerta de templo (madera lacada, doble hoja).
12. Puerta corredera de tapa de registro/trastero (prop auxiliar).

Cada puerta debe llevar **al menos 1** accesorio distinto: felpudo, escalón, rampa,
maceta, buzón, cuadro de luces, timbre, toldo, farolillo, cartel de horario o bicicletero.

### 2.3 Escaparates y planta baja activa

- En avenida comercial o shotengai: **profundidad de escaparate 0,4–1,2 m** (retranqueo real),
  puerta a 0,2–0,4 m del plano de fachada, toldo, rótulo a 2,5–3,2 m y escaparate con
  exposición (productos, carteles, luz cálida).
- No crear un edificio con planta baja ciega en calle comercial. Si la tipología es
  residencial, usar muro bajo + reja + jardín + puerta de coche; si es oficina, lobby de
  cristal + número + buzones.
- En **calles locales**, dejar 0,5–2 m de patio/jardín o muro de bloque con portón, y
  aparcar bicis y macetas.

---

## 3. Anti-repetición: sistema determinista

### 3.1 Regla dura (pass/fail)

1. **Puertas**: ninguna puerta idéntica (geometría + textura + color) dentro de **15 m** de
   línea de visión, ni dos puertas iguales en fachadas adyacentes.
2. **Ventanas**: ningún módulo de ventana idéntico en dos fachadas consecutivas; máximo **2
   usos** del mismo módulo por manzana (se permite repetir un patrón a lo largo de un mismo
   edificio, como un edificio real, pero con distinto estado/luz/UV/AC).
3. **Fachada completa**: dos edificios vecinos no pueden compartir tipología + material +
   color. Como mínimo deben diferir en **2 de los 3**.
4. **Altura**: no más de **2 edificios consecutivos** con la misma altura (±0 m); variar al
   menos ±1 planta cada 2 parcelas.
5. **Rótulos**: no repetir el mismo texto/logo/combinación de color en la misma manzana;
   mínimo 6 textos distintos por cada 100 m de calle comercial.
6. **Interiores**: ninguna fachada puede tener todas las ventanas en el mismo estado (todas
   oscuras o todas con cortina). Mezclar ≥3 estados.
7. **Patrimonio**: cada manzana debe tener **≥1 elemento no repetido** (hito, árbol grande,
   cartel histórico, mobiliario único, toldo especial).

### 3.2 Algoritmo de relleno (pseudo-código)

```python
rng = deterministic_rng(block_id)

# 1. Tipo de distrito -> pesos y paleta
district = block.district
weights = TYPOLOGY_WEIGHTS[district]          # dict tipologia -> peso
palette = DISTRICT_PALETTE[district]          # 3-5 materiales/colores

# 2. Subdividir el frente en parcelas
frontage = block.front_m
parcels = []
while frontage > 4.0:
    w = clamp(rng.choice([5, 6, 7, 8, 10, 12, 15, 20]), 4, frontage)
    if frontage - w < 4.0:
        w = frontage
    parcels.append(parcel(w=w))
    frontage -= w

# 3. Asignar tipologia con restricciones de vecindad
for i, p in enumerate(parcels):
    candidates = filter(
        lambda t: t not in {parcels[i-1].typology, parcels[i-2].typology}
        and t != block.heritage_typology_to_avoid,
        weighted_choices(weights, k=8))
    p.typology = rng.choice(candidates)
    p.height = vary_height(p.typology, neighbours=parcels[max(0,i-2):i])

# 4. Elegir material/color y módulos con presupuesto de unicidad
used_windows = Counter()      # modulo -> usos en manzana
used_doors = []               # puertas usadas con posicion
for p in parcels:
    p.material = rng.choice([m for m in palette if m != last_material])
    p.window = pick_unused(WINDOW_LIBRARY, used_windows, max_uses=2,
                           forbid=neighbour_window)
    p.door = pick_unused(DOOR_LIBRARY, used_doors, min_distance_m=15,
                         forbid=block.recent_doors)
    p.sign = pick_unique(SIGN_TEXTS[district], block.used_signs)
    p.clutter = rng.sample(CLUTTER_LIBRARY, k=rng.randint(1, 3))
    p.weathering = rng.choice(WEATHERING_VARIANTS)
    p.windows_state = mix_states(rng, at_least=3)

# 5. Auditoría automática
assert count(parcels) >= 4
assert unique_ratio([p.window for p in parcels]) >= 0.75
assert unique_ratio([p.door for p in parcels]) >= 0.85
assert len({p.typology for p in parcels}) >= min(4, len(parcels))
assert max_streak_same_height(parcels) <= 2
assert total_unique_signs(block) >= 6
```

### 3.3 Kit de módulos recomendado (para el pipeline Blender)

- **Muros**: `wall_alc`, `wall_brick`, `wall_ceramic_45`, `wall_concrete`, `wall_plaster`,
  `wall_siding`, `wall_wood`, `wall_chapa` (cada uno con 3 estados de desgaste).
- **Bays de ventana**: 12–16 prefabs con: marco, retranqueo 0,16–0,24 m, jamba, dintel,
  alféizar, parteluz, persiana, maceta/AC opcional.
- **Puertas**: 10–12 prefabs con escalón/rampa/felpudo y colisión de entrada.
- **Toldos**: 6 formas × 5 colores, `recogido/extendido`.
- **Rótulos**: 20 textos × 6 colores × vertical/horizontal, atlas emisivo.
- **Azotea**: depósito de agua, antena, equipo AC, barandilla, jaula de escalera.
- **Props de calle**: poste denchū con transformador, farola, semáforo, señal, tótem de
  parada, marquesina, banco, expendedora, buzón, cabina telefónica (2005), bolardos,
  rejilla, alcantarilla, ciclovía, bicicletero, cubos, nobori, A-frame.
- **Vegetación**: zelkova/keysaki (Omotesando), cerezo, pino, arbusto, maceta, hiedra.

---

## 4. Densidad de "vida" (lo que hace que Tokio parezca Tokio)

- **Tráfico**: 8–12 vehículos visibles por cada 100 m de arteria (2 carriles por sentido,
  2–4 coches por carril + taxis + kei + camiones + 1–2 buses). En calles locales, 1–3
  coches aparcados + 1 en movimiento. Respetar carriles y no atravesar aceras.
- **Peatones**: 6–15 por cada 100 m en comercio/estación; 1–3 en callejón residencial.
  Mezclar edades/estilos (ver skill `3d-character`), billboards para fondo si hace falta.
- **Acera**: bicicletas aparcadas en fila (3–8), macetas, A-frame, máquina expendedora,
  buzón, cables, tapa de arqueta, bolsas de basura en día correcto, carteles de evento.
- **Cables**: red aérea `Z = 6,2–7,5 m`, postes cada 25–35 m, transformadores, cruces en
  esquinas; en Ginza/Marunouchi, soterrados (sin postes).
- **Ruido visual**: la densidad 3DS no es más geometría, es **más capas a ras de suelo**
  (zócalo, toldo, cartel, escaparate, escalón, maceta, cable, AC) y menos cubos lisos.
- **Huecos**: aparcamientos puntuales, parques infantiles, templos con árboles, patios con
  tendedero; dan respiración y contraste.

### 4.1 Densidad de mundo vivo (no densidad artificial)

En un videojuego, poblar una calle **no** significa pegar ruido aleatorio ni sobrecargar cajas:
significa construir un **mundo habitable, funcional y legible** donde arquitectura, mobiliario
urbano, comercios, instalaciones técnicas y personas encajan con lógica cotidiana (manteniendo
el **mix sobrio PSX / Dreamcast × 3DS** previo al test Dreamcast puro: texturas envejecidas,
sombras reales y `DIFFUSE_BURLEY`).

Aplicar siempre estas **4 capas integradas**:
1. **Mobiliario urbano con propósito real:** líneas de bolardos en aceras/esquinas, grupos de
   bicicletas aparcadas justo frente a konbinis y tiendas, parejas de expendedoras distintas,
   buzones, rejillas de desagüe, contenedores con cajas/conos y postes *denchū* con placas y
   bandas de aviso.
2. **Micro-escenas vivas en planta baja (cero fachadas muertas):** comercios de esquina con
   mercancía visible (*yaoya* con cajas de cartón/plástico y fruta low-poly, mostradores
   abiertos de comida preparada), accesos de *zakkyo-biru* con escalera partida (subida a 2F y
   bajada a sótano B1 forrada de pequeños rótulos de inquilinos y buzones), y pasos bajo
   viaductos con vigas remachadas y mazos de tuberías vistas.
3. **Infraestructura técnica y cartelería en 3 planos de profundidad:** racimos de unidades A/C
   (*shitsugaiki*) con conductos 3D serpenteando por cornisas, cajas de contadores eléctricos,
   pósters callejeros/electorales en pilares, cajas luminosas cúbicas perpendiculares y
   letreros grandes de azotea en avenidas principales.
4. **Gente y tráfico integrados en el espacio:** ciudadanos que interactúan con ese mobiliario
   (esperando en paradas, paseando junto a tiendas, cruzando pasos) y tráfico variado dando
   pulso continuo al entorno.

---

## 5. Luz, clima y época

- **Día** (10:00–15:00): sol medio/alto, sombras claras, cielo azul con nubes o HDRI nublado;
  el juego de 2005 tenía luz de día algo plana pero con color; nuestro canon es día luminoso
  (ver Dreamcast/Shenmue test) sin pasarse de saturación.
- **Tarde / ocaso**: sol bajo cálido, fachadas oeste naranja, sombras largas; farolas aún
  apagadas o encendiéndose; rótulos encendidos.
- **Noche**: ventanas con 3 estados (oscuras 55 %, cortina 30 %, luz cálida 15 %), escaparates
  de konbini y vending como fuentes de luz, farolas naranja/blanco, semáforos y faros de
  vehículos; nada de "todo iluminado".
- **Niebla**: ligera para ocultar el horizonte a 80–140 m en 3DS; los hitos lejanos
  (Tokyo Tower, Skytree, noria) deben poder recortarse contra el cielo.
- **Época**: 2005. Cabinas telefónicas, buzones rojos clásicos, postes, coches de los 90/2000,
  taxis Crown Comfort, kei cars; sin smartphones ni pantallas modernas.

---

## 6. QA de variedad y densidad (checklist obligatorio)

Tomar 3 capturas antes de dar una manzana por buena: (a) paseo a altura de hombro (Y = 1,66 m,
FOV 34–36°), (b) 3/4 aérea de la manzana, (c) desde la cabina del bus mirando al frente y a
la parada. Revisar:

- [ ] ¿Hay dos puertas iguales visibles en el mismo encuadre? **No**.
- [ ] ¿Se repite la misma ventana en dos fachadas contiguas? **No**; ratio de módulos únicos
      ≥ 75 % por manzana.
- [ ] ¿Dos edificios vecinos comparten tipología/material/color? Deben diferir en ≥ 2.
- [ ] ¿La altura varía cada 1–3 parcelas? Sí; ninguna secuencia de 3 iguales.
- [ ] ¿Hay ≥ 4 tipologías distintas por manzana y ≥ 1 hito patrimonial en shitamachi?
- [ ] ¿La planta baja tiene vida (puertas, escaparates, carteles, actores) sin muro ciego
      > 4 m?
- [ ] ¿Se distinguen 3 estados de ventana/interior?
- [ ] ¿Los rótulos son legibles a 400×240, de época y sin marcas reales?
- [ ] ¿Se cumplen los límites de 300–800 tris por edificio y < 15 draw calls por manzana?
- [ ] ¿Godot headless arranca sin errores ni warnings?
- [ ] ¿La calle se lee como un barrio concreto (Asakusa, Hirai, Harajuku, Ginza…) y no como
      una calle genérica?
- [ ] ¿La circulación y las puertas/paradas son por la izquierda?

> Si algo falla, no lo "arregles" con más color: cambia tipología, módulo, material, altura o
> mobiliario de planta baja, y vuelve a pasar el auditor de variedad.
