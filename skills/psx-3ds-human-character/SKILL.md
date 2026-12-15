---
name: psx-3ds-human-character
description: Usar cuando se necesite crear un personaje humano 3D low-poly semi-chibi con rostro semipoligonal realista y texturas pintadas al estilo PSX / Dreamcast (Tokyo Bus Guide, Shenmue) adaptado a Nintendo 3DS en Blender y Godot 4.
---

# Personaje humano PSX / Tokyo Bus Guide × Nintendo 3DS

Pipeline reproducible para construir NPCs humanos semi-chibi (4,6 a 4,9 cabezas) con rostro semipoligonal realista y texturas pintadas ortográficas, evitando caras dibujadas con primitivas geométricas, aspecto de muñeco plástico y articulaciones de bola.

## Requisitos
- **Generación de texturas:** subagente `image-generator` para mapas difusos ortográficos planos.
- **Preparación y rejillas UV:** `python3` del sistema con `Pillow` y `numpy` mediante [prep_psx3ds_textures.py](scripts/prep_psx3ds_textures.py) (el Python embebido de Blender no incluye `Pillow`).
- **Modelado, rigging y QA visual:** Blender 5.3+ en modo `--background --python`.
- **Fórmulas y detalles técnicos:** [anatomy-and-uv-calibration.md](references/anatomy-and-uv-calibration.md).

## Pasos

### 1. Generar las 2 texturas ortográficas planas (`image-generator`)
Lanzar en paralelo dos peticiones a `image-generator` con iluminación difusa uniforme (sin sombras direccionales, bordes ni etiquetas):
1. **Mapa facial frontal (`1024×1024`):** vista frontal simétrica centrada en `X = 50%`, expresión neutra calmada, rasgos humanos reales pintados al estilo Dreamcast/PS2/3DS y piel a sangre hasta los 4 bordes. Nacimiento del pelo limitado al 12% superior.
2. **Atlas 2×2 de ropa y pelo (`1024×1024`, sin marcos):**
   - Superior izquierda: frontal plano de la prenda superior (solapas, camisa, corbata o cremallera, botones, bolsillos, pliegues).
   - Superior derecha: espalda plana de la misma prenda (canesú, costura central, abertura).
   - Inferior izquierda: tejido de pantalón o falda con grano vertical y pliegues.
   - Inferior derecha: textura continua de hebras de pelo cepillado.

Revisar ambas imágenes antes de pasar al paso 2.

### 2. Cortar texturas, limpiar sienes y medir rejillas UV
Ejecutar el script con `python3` del sistema:

```bash
python3 skills/psx-3ds-human-character/scripts/prep_psx3ds_textures.py \
  --face "<ruta_cara>" \
  --atlas "<ruta_atlas_2x2>" \
  --out-dir "assets/<carpeta_npc>/textures" \
  --debug-dir "/tmp/<npc>_grids"
```

El script convierte a PNG potencia de dos (`512×512` y `256×256`), limpia los márgenes laterales de la cara para evitar manchas oscuras delante de las orejas, extrae una manga sin costuras desde el panel limpio de la espalda, genera el mapa de piel con sombra suave bajo la barbilla y guarda rejillas verdes al 10%.

Inspeccionar `face_grid.png` y `jacket_grid.png` para anotar las coordenadas exactas (`v = 1.0 - y_pct / 100`) de cejas, pupilas, nariz, labios, barbilla y ancho útil del torso (habitualmente `u` en `[0.13, 0.87]`).

### 3. Modelar cabeza anatómica y cuerpo semi-chibi en Blender
Aplicar las proporciones y fórmulas de [anatomy-and-uv-calibration.md](references/anatomy-and-uv-calibration.md):
1. **Proporción semi-chibi 3DS:** 4,6 a 4,9 cabezas (adulto de `1,68 m`, cabeza `rx=0.112`, `ry=0.128`, `rz=0.146`) para que el rostro sea legible en cámara de juego manteniendo un cuerpo humano creíble.
2. **Cabeza esculpida por hitos UV (nunca una esfera lisa):** esculpir arco supraciliar, cuencas oculares hundidas con leve volumen ocular, puente y aletas nasales en 3D, pómulos, labios, mentón y ángulo mandibular en los `(u, v)` medidos. Usar mezcla UV continua más allá de ±90° hacia la piel lateral para eliminar cualquier costura en la mejilla.
3. **Orejas 3D, sienes y pelo sin costuras:** colocar orejas esculpidas entre ceja y base nasal. Usar `tex.extension = "REPEAT"` en el material del pelo cuando `uv_scale[0] > 1.0` (nunca `EXTEND`, que estira píxeles horizontalmente), mantener holgura lateral `vol_x >= 1.11` sobre el ancho craneal (`1.08`) para cubrir sienes y patillas bajo gorras sin recortes, y hundir ligeramente la raíz de los flequillos dentro del casco (`sc = 1.01 -> 1.08`).
4. **Cuerpo continuo sin bolas de unión:**
   - Añadir ambos materiales (`mat_front` y `mat_back`) a `mesh.materials` antes de asignar `poly.material_index = 1` a las caras traseras.
   - Bajar y meter ligeramente la raíz del hombro para una caída natural sin escalón.
   - Construir brazos con 3 bucles en codo, puños de camisa, manos esculpidas con solape profundo en muñeca, pantalones continuos con 3 bucles en rodilla y calzado plano en `Z = 0.0`.
5. **Rigging y exportación:** asignar `Head`, `Ear_*` y `Hair*` con peso rígido `1.0` al hueso `Head`. Aplicar `ARMATURE_AUTO` al cuerpo y limpiar pesos cruzados usando comprobación exacta de sufijo (`endswith("_L") or "_L_" in name`, nunca `"_L" in name`); nombrar cualquier accesorio de manga con `_Sleeve_` (`*_Sleeve_Armband_L`, `*_Sleeve_CuffJade_R`) para que quede aislado al brazo correcto. Añadir pose contrapposto suave, animación en bucle `Idle_Stand` y exportar `.glb` (`export_yup=True`) y `.blend`.

### 4. QA visual obligatorio en Cycles
Renderizar y revisar visualmente dos hojas en Cycles (`AgX`, luz clave + relleno + contra):
1. **Turnaround completo de 4 vistas:** frente, 3/4, perfil y espalda.
2. **Primer plano facial de 3 ángulos:** frente, 3/4 y perfil.

No pasar a Godot hasta confirmar todos los puntos:
- El rostro parece humano en frente, 3/4 y perfil (ojos en cuencas, nariz 3D, frente proporcionada, transición limpia al cuello).
- Sin líneas de costura UV ni manchas oscuras en la sien delante de las orejas.
- Orejas 3D visibles, hebras de pelo verticales en 360° (sin estiramiento horizontal por `EXTEND`), raíces de flequillo limpias, y sienes/nuca cubiertas suavemente (también bajo gorras).
- La espalda de la prenda muestra la textura trasera real, no el frontal repetido.
- Hombros suaves sin escalones, cero uniones de bola, sin bandas en las mangas y pies apoyados planos en `Z = 0.0`.

### 5. Integración y validación en Godot 4
1. Instanciar el `.glb` en la escena `.tscn`.
2. Mantener sombreado semirrealista (`DIFFUSE_BURLEY`, conservando `metallic` en piezas metálicas como `Brass`/`Badge` y `metallic = 0.0` en tela/piel) en materiales con prefijo `PSX3DS_` para evitar que controladores de escena los sobreescriban con toon plano.
3. Importar recursos nuevos y validar arranque sin errores ni advertencias:
   ```bash
   godot --headless --import --path "<raiz_proyecto>"
   godot --headless --quit-after 2 --path "<raiz_proyecto>"
   ```
