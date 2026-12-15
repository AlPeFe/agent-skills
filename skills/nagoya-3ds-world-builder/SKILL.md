---
name: nagoya-3ds-world-builder
description: Usar cuando se construya o mejore un barrio, calle o escena urbana japonesa 3D al estilo serio PSX / Dreamcast (Shenmue, Tokyo Bus Guide, SMT IV) adaptado a Nintendo 3DS en Blender 5.3 y Godot 4 (gl_compatibility), respetando los personajes PSX/3DS existentes.
---

# Constructor de mundos urbanos PSX / 3DS (Blender 5.3 + Godot 4)

Flujo reproducible para diseñar y mejorar calles y barrios japoneses 3D creíbles con presupuesto de hardware real (Nintendo 3DS / PICA200) y dirección artística seria y contenida, evitando el efecto maqueta ferroviaria, las paletas saturadas de dibujos animados y el sombreado toon en personajes realistas.

> **Skill complementaria:** para crear o editar personajes humanos dentro de estas escenas, usar siempre `psx-3ds-human-character` y conservar intactos los materiales `PSX3DS_*` (`DIFFUSE_BURLEY`).

## Referencia técnica
- Reglas de composición, luz neutra, follaje asimétrico, props a escala humana, Godot 4 y playtest en [world-art-and-lighting.md](references/world-art-and-lighting.md).

## Pasos

### 1. Partir de dos planos reales y diagnosticar
Antes de expandir bloques o añadir calles nuevas, inspeccionar la escena actual desde dos cámaras complementarias:
1. **Vista 3/4 elevada de avenida:** lectura global, hitos lejanos, sombras largas y circulación.
2. **Vista de paseo a altura de hombro (`Y = 1,65 m`, `FOV 35-38°`):** escala humana real, altura de bordillo (`0,18 m`), encuadre con alero en primer plano y cables altos sobre el cielo.

Corregir primero el mayor defecto visible:
- **Aspecto de maqueta:** bajar la cámara a altura de hombro y colocar anclas cotidianas a escala humana (bicicletas *mamachari*, postes con bandas de aviso a la cintura, bloques táctiles *tenji*, puertas y bordillos).
- **Calle vacía o artificial:** añadir indicios discretos de una rutina interrumpida (por ejemplo, un paraguas plegado y un paquete de panadería sobre el banco de la parada, o una pizarra de cafetería) antes de añadir más peatones.
- **Personajes o props "pegados":** revisar las sombras de contacto AO bajo pies y ruedas antes de subir contraste o saturación.
- **Tinte amarillento o aspecto neón:** corregir el equilibrio sol/cielo global y desaturar el follaje en lugar de retocar edificios uno a uno.

### 2. Modelar arquitectura modular, follaje asimétrico y props urbanos (Blender 5.3)
1. **Composición en movimiento y líneas de visión:**
   - Enmarcar un borde cercano con un elemento más oscuro (alero de *machiya* o esquina) que dirija la mirada a lo largo de la acera hacia un hito lejano (torre, estación) y un hueco de cielo abierto.
   - Mantener despejada la línea de visión 3/4 hacia la parada y los NPCs principales (evitar postes altos cruzando justo por delante del grupo).
2. **Follaje natural asimétrico (sin esferas clónicas):**
   - Tronco cónico con 2-3 ramas primarias bifurcadas hacia masas distintas.
   - 5-7 grupos de copa aplanados y asimétricos con huecos visibles de cielo y rotación determinista por coordenadas `(x, y)` para que no haya dos árboles idénticos.
   - Separar copas superiores en verde oliva apagado (`M_LEAF_SUN`) y bajos en verde azulado frío (`M_LEAF_SHADE`) usando `Image Texture -> Mix(MULTIPLY) -> Principled BSDF` (exporta nativo a glTF 2.0 sin duplicar texturas).
3. **Props cotidianos japoneses a altura de paseo:**
   - Bicicletas *mamachari* aparcadas con leve inclinación de caballete (`7°`).
   - Postes de hormigón (*denchū*) con banda amarilla/negra a la cintura, aisladores, transformadores y **cables catenarios altos (`Z = 6,4-7,2 m`)** que nunca crucen el rostro de los personajes.
   - Bloques táctiles amarillos (*tenji*) en paradas y pasos de cebra, espejo convexo naranja (*kābu mirā*) en cruces, rejillas metálicas de desagüe (*mizo*), pizarra A-frame de cafetería y unidades exteriores de aire acondicionado (*shitsugaiki*) en callejones laterales.
   - Quads suaves de sombra de contacto AO (`Z + 0,012 m`) bajo cada NPC, banco, bicicleta, poste y vehículo (emparentado al vehículo si se mueve).

### 3. Iluminación neutra, atmósfera y vida desincronizada (Cycles + Godot 4)
1. **Regla del objeto neutro:**
   - En tarde urbana por defecto, usar sol casi blanco-cálido neutro `(1.0, 0.94, 0.86)` para que las fachadas blancas se lean limpias (sin lavado amarillo).
   - Enfriar las sombras con relleno azul cielo `(0.32, 0.46, 0.68)` y concentrar la calidez en madera de cedro, tejas terracota, ventanas *shoji* y farolas de sodio.
   - Tone mapping `AgX`, contraste fílmico moderado (`1.10`) y saturación contenida (`0.84-0.88`).
2. **Movimiento ambiental desincronizado en Godot 4:**
   - Aplicar movimientos sutiles en fases y frecuencias distintas (balanceo suave de cortinas *noren*, circulación y parada del bus con ligera vibración, luces de comercios y faros `SpotLight3D` nocturnos).
3. **Conservar personajes `PSX3DS_*`:**
   - Mantener `DIFFUSE_BURLEY` en materiales `PSX3DS_*` (respetando `metallic` en piezas `Brass`/`Badge`) y no aplicar contornos cartoon ni toon plano sobre ellos.

### 4. Verificación obligatoria en Godot 4 y QA visual
No cerrar ningún cambio de mundo sin ejecutar ambos pasos:
1. Validación headless en Godot 4 (código de salida `0`, cero errores y cero advertencias):
   ```bash
   godot --headless --import --path "<raiz_proyecto>"
   godot --headless --quit-after 2 --path "<raiz_proyecto>"
   ```
2. Capturar e inspeccionar visualmente:
   - Vista 3/4 de avenida (tarde y noche).
   - Vista a altura de hombro (`Y = 1,65 m`) con encuadre de alero, props de escala, NPCs, bus, cables altos e hito lejano.
   - Primer plano de zona interactiva/parada verificando sombras de contacto AO y legibilidad de cartelería.
3. Si falla cualquier punto, describir el fallo observado, cambiar una sola variable, revalidar Godot 4 y volver a capturar el mismo plano.
