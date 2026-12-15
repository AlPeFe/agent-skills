# Referencia técnica: anatomía, calibración UV y errores conocidos

Parámetros base extraídos del pipeline de personajes PSX / Dreamcast (*Tokyo Bus Guide / Shenmue*) adaptado a Nintendo 3DS en Blender 5.3 y Godot 4.

## 1. Proporciones semi-chibi 3DS

| Arquetipo | Altura total | Proporción | Cabeza `(rx, ry, rz)` | Ancho hombros | Notas |
| :--- | :---: | :---: | :---: | :---: | :--- |
| Adulto masculino | `1.68 m` | 4,8 cabezas | `(0.112, 0.128, 0.146)` | `0.388 m` | Mandíbula marcada, frente equilibrada |
| Adulto femenino | `1.60 m` | 4,7 cabezas | `(0.106, 0.120, 0.140)` | `0.340 m` | Ángulo mandibular más suave, cintura estrecha |
| Estudiante / joven | `1.54 m` | 4,5 cabezas | `(0.108, 0.120, 0.138)` | `0.335 m` | Cabeza ligeramente mayor respecto a hombros |
| Niño | `1.28 m` | 4,1 cabezas | `(0.102, 0.112, 0.126)` | `0.285 m` | Mejillas más llenas, puente nasal suave |
| Anciano | `1.62 m` | 4,7 cabezas | `(0.110, 0.126, 0.144)` | `0.365 m` | Ligera inclinación frontal de columna y cuello |

## 2. Proyección UV continua y relieve facial

Con un mapa facial ortográfico simétrico `512×512` (`u = x_pct / 100`, `v = 1.0 - y_pct / 100`):

```python
v_tex = 0.550 + z_n * 0.420
xn_clamped = max(-1.0, min(1.0, x / (head_rx * 0.98)))
u_front = 0.5 + xn_clamped * 0.305
v_front = max(0.04, min(0.96, 0.550 + ((z - center_z) / head_rz) * 0.420))

if cos_t >= 0.0:
    u_t, v_t = u_front, v_front
else:
    back_blend = _smoothstep(0.0, -0.45, cos_t)
    u_side = 0.86 if sin_t >= 0 else 0.14
    v_side = min(v_front, 0.45)
    u_t = u_front * (1.0 - back_blend) + u_side * back_blend
    v_t = v_front * (1.0 - back_blend) + v_side * back_blend
```

Relieve 3D sobre el hemisferio frontal (`cos_t > 0.15`), ajustando `v` a las coordenadas medidas en la rejilla:
- **Arco supraciliar (`v = 0.685`, `du = 0.135`):** `+0.052 * head_ry` hacia delante.
- **Cuencas oculares (`v = 0.595`, `du = 0.140`):** hundimiento `-0.072 * head_ry` con leve volumen ocular `+0.026 * head_ry`.
- **Pómulos (`v = 0.495`, `du = 0.215`):** `+0.048 * head_ry`; ligera concavidad en mejilla baja (`v = 0.355`) de `-0.024 * head_ry`.
- **Nariz 3D (`v = 0.60` hasta punta `v = 0.44`):** proyección progresiva hasta `+0.175 * head_ry` en la punta, caída limpia al surco nasolabial en `v = 0.39..0.44` y aletas nasales `+0.056 * head_ry` en `du = 0.050`, `v = 0.428`.
- **Boca y mentón:** proyección maxilar `+0.042`, labio superior (`v = 0.335`) `+0.036`, línea labial (`v = 0.315`) `-0.022`, labio inferior (`v = 0.290`) `+0.038`, hendidura mentolabial (`v = 0.238`) `-0.028` y mentón (`v = 0.185`) `+0.062`.

## 3. Recorte de pelo sobre orejas, sienes y repetición UV

Evita enterrar las orejas, dejar sienes descubiertas bajo gorras o estirar hebras horizontalmente:

```python
temple_sb  = _gauss(abs_a, 1.08, 0.24)          # patillas limpias delante de la oreja
ear_cutout = _gauss(abs_a, 1.50, 0.17)          # arco estrecho sobre la oreja
behind_ear = _smoothstep(1.65, 2.05, abs_a)     # caída completa hacia la nuca
z_bot = (
    0.60 * (fw ** 1.35)
    - 0.22 * temple_sb
    + 0.16 * ear_cutout * (1.0 - behind_ear)
    - 0.70 * behind_ear
)
# CRÍTICO: el cráneo alcanza rx_m ~= 1.08 en las sienes; usar vol_x >= 1.11 en el pelo
# (y banda de gorra >= 1.13) para que la piel lateral nunca atraviese las patillas.
```

- **Activar siempre `tex.extension = "REPEAT"` en materiales de pelo** cuando se use `loft_rings` con `uv_scale=(2.0, 0.94)` (manteniendo `v` en `[0.02, 0.96]`). Dejar `EXTEND` recorta `u > 1.0` a la última columna de píxeles y genera franjas horizontales alrededor de melenas bob y nucas.
- **Raíces hundidas en flequillos (`root_tuck`):** iniciar la escala del mechón dentro del casco en `u = 0` (`sc = 1.01 + 0.07 * _smoothstep(0.0, 0.30, u)`) para evitar picos visibles sobre la coronilla.

## 4. Errores conocidos en Blender 5.3 y Godot 4

1. **Torso con doble material (frontal + espalda):** añadir `mat_front` y `mat_back` a `mesh.materials` antes de fijar `poly.material_index = 1` en las caras traseras. Si se asigna `material_index` en `bmesh` antes de tener el segundo slot en la malla, Blender lo recorta a `0`.
2. **Caída limpia de hombros:** desplazar el origen del brazo hacia dentro y abajo (`shoulder_x - 0.008 * h`, `z_shoulder - 0.036 * h`), inclinar los brazos ~60° en pose A y estrechar el bucle raíz embebido (`0.58 * r_sh` en `t = -0.12`).
3. **Filtrado de grupos de vértices y accesorios de manga:** comprobar siempre `o.name.endswith("_L") or "_L_" in o.name`. No usar `"_L" in o.name`, porque nombres como `*_LegSkin_R` coinciden por error y pierden todo el skinning de la pierna derecha. Además, incluir `_Sleeve_` (con guion bajo final) en brazaletes o galones de puño (`*_Sleeve_Armband_L`, `*_Sleeve_CuffJade_R`) para que el filtro de brazo aísle sus pesos limpiamente.
4. **Recorte UV del cuello interior en prendas:** si la textura frontal de un uniforme o chaqueta dibuja un cuello interior redondeado en el borde superior (`v > 0.90`), escalar y acotar `v` en el torso (`loop.uv.y = min(0.89, loop.uv.y * 0.93)`) para que la abertura en V encaje a ras del cuello 3D.
5. **Paridad de color sRGB vs lineal:** los PNG se cargan en sRGB mientras que los colores planos en `Principled BSDF` son lineales. Convertir cualquier color plano mediante transferencia sRGB a lineal.
6. **Compositor en Blender 5.3:** `Scene.node_tree` ya no existe en Blender 5.3. Cualquier ajuste posterior de color o saturación se realiza con `python3` del sistema y `Pillow`.
7. **Importación y sombreado en Godot 4:** ejecutar `godot --headless --import` tras añadir cualquier `.glb` nuevo y mantener `DIFFUSE_BURLEY` en materiales `PSX3DS_` (`metallic = 0.0` en tela/piel, preservando `metallic` en piezas `Brass`/`Badge`/`Gold`) para conservar el aspecto PSX/Dreamcast sin contorno cartoon.
