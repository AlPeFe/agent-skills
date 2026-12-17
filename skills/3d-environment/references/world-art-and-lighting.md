# Referencia de entornos 3D: relieve arquitectónico, PBR, follaje alpha y Godot 4

> Complemento técnico de [tokyo-bus-annai-2.md](tokyo-bus-annai-2.md),
> [tokyo-city-districts.md](tokyo-city-districts.md) y
> [city-density-and-variety.md](city-density-and-variety.md). Este documento conserva las
> recetas validadas en el repo (piloto Sakae-machi, distrito Nagoya y prototipo Dreamcast);
> la dirección artística y las reglas de variedad viven en las otras referencias.

Parámetros validados en el **piloto de manzana de Sakae-machi** (`scripts/prep_pilot_env_textures.py`, `scripts/build_sakae_pilot_block.py`, `godot/sakae_pilot_block.tscn`) y la **avenida curva x3** (`scripts/street_3x_expansion.py`, `godot/main_street_controller.gd`).

## 1. Estándares contra el aspecto cúbico y plano

| Elemento | Error habitual (evitar) | Acabado low-poly japonés real |
| :--- | :--- | :--- |
| Ventanas y escaparates | Plano pegado a ras de muro | Retranqueo 3D de `16-28 cm`, jambas, dintel, alféizar biselado, parteluces 3D, celosía *kōshi* y cajón *tobukuro* |
| Tejados japoneses | Pirámide lisa (`make_hip_roof`) | Aleros curvos *sori* de teja *kawara*, vigas *taruki* vistas, canalón *noki-doi*, cumbrera *mune*, hastial triangular enrasado y bajantes *amadōi* |
| Calzada y acera | Plano liso y caja con arista viva | Asfalto con bombé (`+3,5 cm`), cunetas *mizo* con rejillas metálicas y bordillos de granito biselados por bloques (`1,6 m`) |
| Árboles y follaje | Icoesferas sólidas | Tronco nudoso con corteza + 4 ramas + ~30 tarjetas arqueadas `ALPHA_SCISSOR` (1 *draw call* por árbol) con dilatación RGB |
| Base y aleros | Brillo uniforme de suelo a techo | Vertex Color AO en `COLOR_0` oscureciendo base (`0.56`) y bajos (`0.76`) + quads suaves de sombra de contacto |
| Cielo y horizonte | Degradado vacío o prismas lisos | Panorama HDRI nublado `2K` + silueta discreta de hito lejano (ej. Torre Sakae) |

## 2. Recetas técnicas Blender 5.3 → glTF 2.0 → Godot 4

### Vertex Color AO (`COLOR_0`)
En Blender 5.3, `BMLayerItem.name` es de solo lectura tras `.verify()`. Crear o recuperar `"Col"` directamente:
```python
col_layer = bm.loops.layers.color.get("Col") or bm.loops.layers.color.new("Col")
```
Multiplicar `Diffuse * VertexColor("Col")` con `ShaderNodeMix` (`RGBA`, `MULTIPLY`, `Factor = 1.0`). En Godot 4 activar `smat.vertex_color_use_as_albedo = true` en materiales de entorno para replicar el desgaste y la oclusión sin coste extra de shader.

### Tarjetas de hojas *alpha-cutout* sin halos negros
1. Generar ramas japonesas aisladas sobre negro puro `#000000`.
2. Extraer alfa por luminancia máxima (`clip((mx - 14) / 26, 0, 1)`), filtrar ruido con `MedianFilter(3)` y ejecutar **6 pasadas de `MaxFilter(5)`** para dilatar el color de la hoja hacia los píxeles transparentes.
3. En Blender: `blend_method = "CLIP"`, `alpha_threshold = 0.42`, doble cara.
4. En Godot 4:
   ```gdscript
   smat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA_SCISSOR
   smat.alpha_scissor_threshold = 0.42
   smat.cull_mode = BaseMaterial3D.CULL_DISABLED
   ```

### Curvas de bulevar y eje paramétrico compartido
Al escalar un tramo piloto a una avenida de varios distritos (`150-180 m`) con curva suave:
- Compartir la misma función `road_frame(s)` (`s <= s0` recto; `s > s0` arco `R = 135 m`, `theta = (s - s0) / R`) entre Blender y Godot 4 (`Z_godot = -Y_blender`, `rotation.y = theta`) para que los vehículos giren suavemente.
- Dividir aceras curvas en franjas laterales de `3,5-4,2 m` para mantener proporción cuadrada de las losas.

### Kit modular de distrito japonés denso y errores sutiles evitados
Al escalar el piloto a un barrio completo (`scripts/nagoya_arch_kit.py`, `scripts/build_nagoya_dense_district.py`, `godot/nagoya_district.tscn`):
- **Asfalto limpio separado del asfalto con marcas viales:** usar `tex_asphalt_plain.png` (sin líneas blancas) para parkings de *konbini*, tableros de pasarelas y base del terreno, reservando `tex_asphalt_2lane.png` para calzadas de 4 carriles y `tex_asphalt_sidelane.png` (*rosokutai* sin acera elevada) para callejones residenciales.
- **UVs calculadas por coordenadas en rótulos de doble cara:** al generar caras opuestas (`+X` y `-X`) con `list(reversed(vs))`, calcular `(u, v)` directamente desde `(lp.vert.co.y, lp.vert.co.z)` para evitar que las señales azules del puente peatonal queden boca abajo en una cara.
- **Convención de rotación en módulos con frente `-Y` local:** rotar `rot_z = +pi/2` orienta la fachada hacia `+X` (Este) y `rot_z = -pi/2` hacia `-X` (Oeste); verificar siempre en el render del callejón que muros *burokku-bei* y portones miran hacia la calzada.
- **Despeje de cables y altura libre en puentes peatonales (*hodōkyō*):** cortar la línea de postes *denchū* antes de la viga del puente (`Z_deck = 5,25 m`, despejando buses de `3,1 m` con >2 m de margen) y desviarla hacia el callejón lateral para evitar colisiones.
- **Ventanas traseras y remate de horizontes:** añadir ventanas retranqueadas en fachadas posteriores y bloques secundarios en los extremos Este/Oeste para que ninguna cámara 3/4 vea huecos vacíos.
- **Cohesión de dirección artística (entorno + vehículo + NPCs estilo *Tokyo Bus Guide*):** pasar los mapas fotogramétricos CC0 por filtrado bilateral preservador de bordes (`scripts/harmonize_nagoya_art_direction.py`), suavizar mapas normales (`0.32-0.58`) y gradar albedos a tonos japoneses limpios para eliminar el contraste sucio frente a vehículos y personajes `512×512`; aplicar además `DIFFUSE_BURLEY` unificado en Godot 4 sobre escenario, autobús y NPCs.
- **3 cielos reales fotografiados CC0 (`2K` HDRI) y horizonte limpio:** sustituir cielos sintéticos/oscuros por panorámicas reales (`sunflowers_puresky` día japonés luminoso, `kloppenheim_06_puresky` ocaso *yūyake*, `kloppenheim_07_puresky` noche urbana) con mezcla de bruma luminosa en el hemisferio inferior (Blender) y `fog_aerial_perspective` + `fog_sky_affect` en Godot 4.
- **Mobiliario vial *Tokyo Bus Guide*:** semáforos horizontales en ménsula (*shingōki*), guardarraíles blancos (*gādo-paipu*), flechas pintadas en un único polígono limpio de 7 vértices (sin cajas superpuestas), dársena de parada, espejo convexo *kābu mirā*, buzón rojo (`〒`) y expendedoras.

## 3. Lista de control QA y limpieza Git
- Ventanas retranqueadas, aleros curvos con vigas y bajantes, bordillos biselados y cero hastiales sobresaliendo.
- Detalles japoneses auténticos (*kōshi*, *shoji*, *noren*, *tenji*, postes *denchū* con cables `Z > 6,2 m`, rótulos legibles y derechos en ambas caras, sin repetir el mismo interior en plantas altas).
- Follaje *alpha-cutout* nítido sin halo negro y con sombra orgánica moteada en la acera.
- Personajes `PSX3DS_*` intactos (`DIFFUSE_BURLEY` + latón metálico) y contacto AO bajo los pies.
- Arranque limpio en Godot 4 (`--import` + `--quit-after 2` con código `0`) y sin versionar `.import`, `.blend1` ni PNGs extraídos de `.glb`.
