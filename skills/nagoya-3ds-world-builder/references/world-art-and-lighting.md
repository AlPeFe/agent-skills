# Referencia técnica: dirección de arte urbana, luz, props y Godot 4

Parámetros verificados sobre Sakae-machi Main Street en Blender 5.3 y Godot 4 (`gl_compatibility`), adaptando principios de diseño de barrios japoneses a una estética seria **PSX / Dreamcast (*Shenmue / Tokyo Bus Guide / SMT IV*) × Nintendo 3DS**.

## 1. Presupuesto orientado a hardware Nintendo 3DS (PICA200)

| Elemento | Presupuesto objetivo | Notas |
| :--- | :--- | :--- |
| Avenida completa (`60×34 m`) | `12.000-22.000 tris` | Edificios modulares, follaje, props y 1 vehículo principal |
| Vehículo protagonista (bus) | `1.100-1.500 tris`, `1 draw call` | Emparentar el quad de sombra AO al nodo del vehículo |
| Atlas arquitectónicos y tiendas | PNG potencia de dos `512×512` | Máscara emisiva separada para ventanas y rótulos |
| Sombra de contacto AO | PNG alfa radial `128×128` | Quad reutilizable a `Z + 0,012 m` bajo props y NPCs |
| Cables catenarios aéreos | Tubo de 5 lados, 8 segmentos | `r = 0,014 m`, flecha parabólica `0,24-0,36 m` |

## 2. Iluminación neutra y jerarquía de valores

Comprobar siempre una fachada blanca o papel en sol y sombra antes de ajustar materiales individuales:

| Ambiente | Color del sol | Relleno cielo/sombra | Saturación AgX | Focos cálidos locales |
| :--- | :---: | :---: | :---: | :--- |
| Tarde urbana (defecto) | `(1.00, 0.94, 0.86)` | `(0.32, 0.46, 0.68)` | `0.86` | Madera, teja terracota, ventanas *shoji* |
| Nublado Tokio | `(0.86, 0.90, 0.96)` | `(0.48, 0.54, 0.62)` | `0.80` | Escaparates suaves y farolas |
| Ocaso | `(1.00, 0.52, 0.28)` | `(0.30, 0.26, 0.38)` | `0.90` | Farolas de sodio, *chochin*, derrames de tienda |
| Noche urbana | `(0.42, 0.56, 0.86)` (luna) | `(0.10, 0.15, 0.26)` | `0.88` | Farolas (`2.9`), tiendas (`2.1`), faros bus (`5.2`) |

- Usar sombras direccionales PSSM de 4 cascadas (`4096×4096`) combinadas con quads de contacto AO.
- Proteger los materiales `PSX3DS_*` en controladores de Godot 4 para mantener `DIFFUSE_BURLEY` (respetando `metallic` en piezas `Brass`/`Badge`/`Gold`).

## 3. Lista de control contra el "efecto maqueta"

1. **Cámara a altura de hombro (`Y = 1,65 m`, `FOV 35-38°`):** retroceder antes de abrir el ángulo; usar un alero oscuro en primer plano que conduzca hacia un hito lejano.
2. **Anclas de escala cotidiana a pie de calle:**
   - Bordillo de `0,18 m` con rejillas de desagüe (*mizo*) cada `6-7 m`.
   - Bicicletas *mamachari* (`radio de rueda 0,32 m`, inclinación de caballete `7°`, cesta frontal).
   - Postes *denchū* con banda amarilla/negra a `Z = 1,38 m` y cables estrictamente por encima de `Z = 6,2 m`.
   - Bloques táctiles amarillos (*tenji*) en paradas y rampas de paso de cebra.
   - Espejo convexo naranja (*kābu mirā*) en cruces y condensadores de A/C (*shitsugaiki*) en callejones laterales.
3. **Rutina local interrumpida:** colocar 1-2 objetos cotidianos con historia (paraguas plegado y paquete atado con cordel en el banco de la parada, pizarra de menú fuera de la cafetería).

## 4. Follaje low-poly natural de Blender 5.3 a glTF 2.0

- **Tronco bifurcado:** cilindro cónico principal + 3 ramas primarias inclinadas hacia lóbulos separados.
- **Copas asimétricas con huecos de cielo:** 3 masas inferiores sombreadas (`M_LEAF_SHADE`) + 4 masas superiores soleadas (`M_LEAF_SUN`), rotadas de forma determinista según `(x, y)`.
- **Tintado sobre atlas compatible con glTF 2.0:**
  ```python
  mix = nt.nodes.new("ShaderNodeMix")
  mix.data_type = "RGBA"
  mix.blend_type = "MULTIPLY"
  mix.inputs["Factor"].default_value = 1.0
  mix.inputs[7].default_value = (*tint, 1.0)  # Sol: (0.72, 0.78, 0.65), Sombra: (0.40, 0.54, 0.52)
  nt.links.new(tx.outputs["Color"], mix.inputs[6])
  nt.links.new(mix.outputs[2], bsdf.inputs["Base Color"])
  ```
  El exportador glTF 2.0 lo traduce de forma nativa a `baseColorTexture` + `baseColorFactor` sin generar texturas duplicadas.

## 5. Pruebas de verificación y limpieza de repositorio

| Prueba | Qué comprobar | Criterio de paso |
| :--- | :--- | :--- |
| Primer vistazo (3 s) | Vista 3/4 y paseo a altura de hombro | Hito lejano, parada y destino claros; ningún poste tapa a los NPCs en vista 3/4. |
| Luz neutra | Fachadas blancas y techo del bus frente a asfalto en sombra | Blancos neutros al sol; sombras con tono azul cielo frío. |
| Escala y apoyo | Zapatos, ruedas de bici, banco, bordillo y *tenji* | Cero objetos flotantes; contacto AO visible bajo cada NPC y prop. |
| Vida en Godot 4 | `[B]` bus, balanceo *noren*, `[1-4]` luz, `[C]` cámaras, `[R]` `400×240` | Movimiento desincronizado suave; AO del bus sincronizada; cero errores en consola. |
| Higiene Git | `git status` tras `godot --headless --import` | No versionar `.import`, `.blend1` ni PNGs duplicados extraídos de `.glb`. |

## 6. Curvas de bulevar y eje paramétrico compartido (Blender ↔ Godot 4)

Al ampliar una calle a varios distritos (`150-180 m`) con una curva suave:
- **Compartir una única función `road_frame(s)`** entre Blender (`s <= s0` recto, `s > s0` arco circular `R = 120-150 m`, `theta = (s - s0) / R`) y Godot 4 (`Z_godot = -Y_blender`, `rotation.y = theta`) para que el bus y otros vehículos sigan la curva sin desviarse.
- **Dividir las aceras curvas en franjas laterales de `3,5-4,2 m`** para que las losas de pavimento mantengan proporción cuadrada sin estirarse radialmente.
- **Dar identidad propia a cada tramo:** por ejemplo, paso a nivel *fumikiri* (luces rojas alternas `Town_Fumikiri_A/B`) + *kōban* + *torii* en un extremo, núcleo comercial y parada central en medio, y bulevar curvo con camioneta *keitora* y torre al horizonte en el otro extremo.

