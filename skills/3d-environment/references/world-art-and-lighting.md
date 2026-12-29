# Referencia de entornos 3D: relieve arquitectónico, PBR, follaje alpha y Godot 4

> Complemento técnico de [tokyo-bus-annai-2.md](tokyo-bus-annai-2.md),
> [tokyo-city-districts.md](tokyo-city-districts.md) y
> [city-density-and-variety.md](city-density-and-variety.md). Reúne las recetas técnicas de
> materiales, modelado, vehículos héroe, iluminación y exportación Blender 5.3 → glTF → Godot 4.

## 1. Estándares contra el aspecto cúbico y plano

| Elemento | Error habitual (evitar) | Acabado low-poly japonés real |
| :--- | :--- | :--- |
| Ventanas y escaparates | Plano pegado a ras de muro | Retranqueo 3D de `16-28 cm`, jambas, dintel, alféizar biselado, parteluces 3D, celosía *kōshi*, cajón *tobukuro*, toldos curvos, *noren* y barandillas |
| Locales a pie de calle | Pegatina plana en fachada | Hueco físico real de `1,6-2,3 m` con muro trasero, suelo, techo con tubos fluorescentes emisivos, mobiliario 3D y cristal semitransparente (`alpha ≈ 0,26`) |
| Tejados japoneses | Pirámide lisa (`make_hip_roof`) | Aleros curvos *sori* de teja *kawara*, vigas *taruki* vistas, canalón *noki-doi*, cumbrera *mune*, *onigawara*, hastial triangular enrasado y bajantes *amadōi* con abrazaderas |
| Calzada y acera | Plano liso y caja con arista viva | Asfalto con bombé (`+3,5 cm`), cunetas *mizo* con rejillas metálicas, bordillos de granito biselados por bloques (`1,6 m`), mugre en bordillos y mancha de aceite en dársena |
| Árboles y follaje | Icoesferas sólidas o verde plano | Tronco nudoso con corteza + 4 ramas + ~30 tarjetas arqueadas `ALPHA_SCISSOR` (1 *draw call* por árbol) con dilatación RGB |
| Base y aleros | Brillo uniforme de suelo a techo | Vertex Color AO en `COLOR_0` oscureciendo base (`0.56`) y bajos (`0.76`) + quads suaves de sombra de contacto |
| Cielo y horizonte | Degradado vacío o prismas lisos | Panorama HDRI nublado `2K` CC0 + bloques traseros y anillo de skyline sin huecos |

## 2. Texturas PBR, follaje alpha-cutout y cielos HDRI

- **Generación con Python del sistema:** usar `python3` del sistema con `Pillow` + `numpy`
  (el Python embebido de Blender no incluye `Pillow`).
- **PBR real desgastado (`512×512`):** generar `Diffuse + Normal GL + Roughness` a partir de
  fuentes CC0 (por ejemplo Poly Haven: `asphalt_02`, `precast_stone_paving`, `grey_roof_tiles`,
  `concrete_tile_facade`, `grey_plaster_02`, `wood_planks`, `chinese_cedar_bark`), gradadas a
  tonos japoneses sobrios con suciedad de lluvia en la base y escorrentías verticales (*amadare*).
- **Mínimo 8 sets de fachada por tipología:** ALC con juntas y agujeros P-con, ladrillo
  terracota, cerámica 45-nichōgake (arena/gris/rosa), aluminio cepillado, pizarra acanalada,
  siding horizontal, estuco Shōwa y madera oscura *machiya*. Usar medidas divisorias de 512 para
  repetición sin costuras y variar cocción por luminancia + temperatura correlacionada (nunca
  ruido RGB independiente).
- **Cohesión fotogramétrica (entorno + vehículo + NPCs):** pasar los mapas fotogramétricos CC0
  por un pase de filtrado bilateral preservador de bordes, suavizar mapas normales (`0,32-0,58`)
  y gradar albedos a tonos japoneses limpios para evitar contraste sucio frente a vehículos y
  personajes `512×512`; unificar con `DIFFUSE_BURLEY` en Godot 4.
- **Asfaltos separados:** mantener `tex_asphalt_plain.png` (sin líneas blancas) para parkings,
  tableros de pasarelas y base del terreno, `tex_asphalt_2lane.png` para arterias de varios
  carriles y `tex_asphalt_sidelane.png` (*rosokutai* sin acera elevada) para callejones. Eliminar
  grietas repetitivas con grano mineral y desgaste longitudinal 1D.
- **Tarjetas de hojas *alpha-cutout* (`1024×1024` RGBA) sin halos negros:**
  1. Generar ramas japonesas (zelkova/*keyaki*, cerezo, pino) aisladas sobre negro puro `#000000`.
  2. Extraer alfa por luminancia máxima (`clip((mx - 14) / 26, 0, 1)`), filtrar ruido con
     `MedianFilter(3)` y ejecutar **6 pasadas de `MaxFilter(5)`** para dilatar el color de la
     hoja hacia los píxeles transparentes.
  3. En Blender: `blend_method = "CLIP"`, `alpha_threshold = 0.42`, doble cara.
  4. En Godot 4:
     ```gdscript
     smat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA_SCISSOR
     smat.alpha_scissor_threshold = 0.42
     smat.cull_mode = BaseMaterial3D.CULL_DISABLED
     ```
- **Cielos HDRI `2K` CC0 y bruma:** `sunflowers_puresky` (día japonés luminoso),
  `kloppenheim_06_puresky` (ocaso *yūyake*) y `kloppenheim_07_puresky` (noche urbana) con
  `PanoramaSkyMaterial`, mezcla de bruma en hemisferio inferior (Blender) y
  `fog_aerial_perspective` + `fog_sky_affect` en Godot 4.
- **Atlas de cartelería kanji:** renderizar texto a `512` con `NotoSansCJK-Bold.ttc` u otra
  fuente CJK Bold instalada (nunca `ImageFont.load_default()`), con contraste suficiente para
  leerse a `400×240` y versión emisiva nocturna (`emit 0,5-1,1`).

## 3. Recetas constructivas Blender 5.3 → glTF 2.0 → Godot 4

### Ventanas, puertas y locales con profundidad física 3D (cero oclusión)
- **Paneles sobre volumen sólido:** si la cara del edificio está en `y_body_front`, nunca
  colocar el cristal en `y >= y_body_front`; situar el panel en `y_body_front - 0,04 m` y
  proyectar jambas, dinteles y marquesinas hacia fuera (`-0,40 m`).
- **Marcos perimetrales:** en ventanas superiores usar marcos de **4 barras + parteluz**
  (`add_framed_window`), nunca un bloque sólido tapando el cristal.
- **Comercios de planta baja:** modelar cada local (*yaoya*, barbería, *konbini*, *soba*,
  farmacia) como un hueco físico de `1,6-2,3 m` de profundidad con mobiliario 3D interior
  (estanterías, mostrador, sillas, barra/taburetes, *noren* índigo 3D) y cierre frontal con
  marcos de aluminio/madera + cristal semitransparente (`ShopGlass`, `alpha ≈ 0,26`,
  `TRANSPARENCY_ALPHA` + `CULL_DISABLED`).

### Vehículos héroe esculpidos en Blender
- El autobús protagonista (Toei Non-Step / Hino Blue Ribbon II / Isuzu Erga) lleva carrocería
  biselada con techo curvado, cristales tintados reales (`alpha ≈ 0,42`) dejando ver la cabina
  3D interior (salpicadero, volante, máquina de tarifas `運賃箱`, asientos y barras), faros 3D,
  emblemas, brazos tubulares de retrovisores dobles y unidad A/C aerodinámica.
- Pasos de rueda retranqueados detrás del neumático con aletín curvo exterior (nunca cajas
  sobresaliendo por fuera de `±HY`).
- Ruedas `Wheel_FL/FR/RL/RR` con pivote centrado, llantas profundas con 8 tuercas y en Godot
  `EULER_ORDER_YXZ` (`Y` dirección, `Z` giro `ds/R`).
- Librea `1024×1024` **no espejada** (laterales izquierdo/derecho, frontal y trasera
  independientes) con suciedad en bajos; verificar orientación por cara (`-X` mira izq=`+Y`,
  `+X` mira izq=`-Y`) en renders 3/4 frontal y trasero.

### Vertex Color AO (`COLOR_0`)
En Blender 5.3, `BMLayerItem.name` es de solo lectura tras `.verify()`. Crear o recuperar `"Col"` directamente:
```python
col_layer = bm.loops.layers.color.get("Col") or bm.loops.layers.color.new("Col")
```
Oscurecer bases (`~0,56`) y caras inferiores (`0,76`), multiplicar `Diffuse * VertexColor("Col")`
con `ShaderNodeMix` (`RGBA`, `MULTIPLY`, `Factor = 1.0`). En Godot 4 activar
`smat.vertex_color_use_as_albedo = true` en materiales de entorno (salvo emisivos y cristales).

### Curvas de bulevar, rotación de módulos y anclas cotidianas
- **Eje paramétrico compartido:** usar la misma función `road_frame(s)` (`s <= s0` recto;
  `s > s0` arco `R = 135 m`, `theta = (s - s0) / R`) entre Blender y Godot 4
  (`Z_godot = -Y_blender`, `rotation.y = theta`); dividir aceras curvas en franjas de `3,5-4,2 m`.
- **Convención de frente `-Y` local:** `rot_z = +pi/2` orienta la fachada a `+X` (Este) y
  `rot_z = -pi/2` a `-X` (Oeste); validar en render que muros *burokku-bei* y portones miran a la calzada.
- **Rótulos de doble cara:** calcular `(u, v)` directamente desde `(lp.vert.co.y, lp.vert.co.z)`
  en caras opuestas (`+X` y `-X`) para evitar textos invertidos o boca abajo.
- **Despeje de cables y pasos elevados (*hodōkyō*):** tender cables a `Z = 6,2-7,5 m`, cortar la
  línea de postes *denchū* antes de la viga del puente (`Z_deck = 5,25 m`, dejando >2 m libres
  sobre buses de `3,1 m`) y desviarla al callejón lateral.
- **Anclas cotidianas y desgaste urbano:** postes *denchū* con transformadores, bloques táctiles
  *tenji* amarillos en esquinas, tapas de alcantarilla de fundición a ras de asfalto, bandas de
  mugre en bordillos (`GutterGrime`) y mancha de aceite en dársena, semáforos horizontales
  (*shingōki*), guardarraíles blancos (*gādo-paipu*), flechas pintadas en un polígono limpio de
  7 vértices, aparcabicis *chūrinjō*, espejo convexo *kābu mirā*, buzón rojo (`〒`), expendedoras,
  cabina telefónica (2005) y rótulos kanji retroiluminados (`emit 0,5-1,1`).
- **Fachadas traseras y horizontes:** añadir ventanas retranqueadas atrás, bloques secundarios
  en extremos y anillo de skyline para que ninguna cámara 3/4 muestre vacío.

## 4. Lista de control QA y limpieza Git
- Ventanas retranqueadas, locales 3D con interior visible, aleros curvos con vigas y bajantes,
  bordillos biselados y cero hastiales sobresaliendo.
- Detalles japoneses auténticos (*kōshi*, *shoji*, *noren*, *tenji*, postes *denchū* con cables
  `Z > 6,2 m`, rótulos legibles y derechos en ambas caras).
- Follaje *alpha-cutout* nítido sin halo negro y con sombra orgánica moteada en la acera.
- Personajes `PSX3DS_*` intactos (`DIFFUSE_BURLEY` + latón metálico) y contacto AO bajo los pies.
- Arranque limpio en Godot 4 (`--import` + `--quit-after 2` con código `0`) y sin versionar
  `.import`, `.blend1` ni PNGs extraídos de `.glb`.
