---
name: 3d-environment
description: Usar cuando se construya o mejore un entorno, calle o barrio urbano japonés 3D con estética seria PSX / Dreamcast (Shenmue, Tokyo Bus Guide, SMT IV) adaptada a Nintendo 3DS en Blender 5.3 y Godot 4, aplicando texturas PBR CC0, relieve arquitectónico retranqueado, árboles alpha-cutout y Vertex Color AO.
---

# Pipeline de entornos 3D urbanos (PSX / Dreamcast × Nintendo 3DS en Blender 5.3 y Godot 4)

Flujo reproducible para crear calles y barrios japoneses 3D creíbles, con profundidad arquitectónica real, materiales desgastados y follaje orgánico sobre presupuestos low-poly, evitando cajas planas tipo Lego, texturas geométricas dibujadas con Pillow, árboles de esferas sólidas y paletas cartoon.

> **Skill complementaria:** para los personajes humanos dentro de la escena, usar siempre `3d-character` y conservar intactos los materiales `PSX3DS_*` (`DIFFUSE_BURLEY`).

## Referencia técnica
- Estándares de relieve arquitectónico, texturas PBR, Vertex Color AO (`COLOR_0`), follaje *alpha-cutout*, curvas compartidas y Godot 4 en [world-art-and-lighting.md](references/world-art-and-lighting.md).

## Pasos

### 1. Validar primero una manzana piloto antes de expandir
Nunca construir una avenida entera de cajas lisas desde cero. Resolver primero una **manzana piloto** (2-3 edificios japoneses representativos, acera/bordillo, calzada, árboles *alpha-cutout*, cielo y NPCs `3d-character`) y revisarla desde **3 planos**:
1. **Paseo a altura de hombro (`Y = 1,66 m`, `FOV 34-36°`):** escala humana real, cables altos y cielo con nubes.
2. **Vista 3/4 de manzana:** silueta de tejados, variedad de retranqueos, bordillos biselados y transparencia del follaje.
3. **Primer plano de fachada y parada:** ventanas hundidas, cartelería japonesa nítida, grano de material y sombras de contacto AO.

### 2. Preparar texturas reales desgastadas (nunca rectángulos planos de Pillow)
Usar `python3` del sistema (`Pillow` + `numpy`) para producir texturas potencia de dos (`512×512`) con micrograno real:
- **PBR real de arquitectura y suelo (`Diffuse + Normal GL + Roughness`):** partir de texturas fotogramétricas **CC0** (por ejemplo Poly Haven: `asphalt_02`, `precast_stone_paving`, `grey_roof_tiles`, `concrete_tile_facade`, `grey_plaster_02`, `wood_planks`, `chinese_cedar_bark`, `denim_fabric`) gradadas a tonos urbanos japoneses sobrios con suciedad de humedad en base y escorrentías de lluvia, o mapas difusos ortográficos de `image-generator`.
- **Tarjetas de follaje *alpha-cutout* (`1024×1024` RGBA):** generar ramas japonesas aisladas (ej. *Zelkova / Keyaki*) sobre negro puro `#000000`, extraer la máscara alfa y aplicar **6 pasadas de dilatación RGB** para evitar halos oscuros al hacer mipmapping en Godot 4.
- **Cielo panorámico con nubes (`2K HDR`):** usar un cielo parcialmente nublado (`PanoramaSkyMaterial` en Godot 4) en lugar de un degradado plano vacío.
- **Interiores y cartelería diferenciados:** no repetir la misma textura de lámparas en todas las ventanas superiores; separar papel *washi* cálido (*shoji*), interior de *kissaten* en planta baja, cristal con cortina suave en segunda planta y rótulos japoneses reales (`市バス`, cartel de café).

### 3. Modelar relieve arquitectónico 3D real, árboles orgánicos y Vertex Color AO (Blender 5.3)
1. **Huecos retranqueados (`16-28 cm` de profundidad):** ventanas, puertas y escaparates con jamba interior, dintel, alféizar biselado, parteluces 3D, celosías verticales de madera (*kōshi*) proyectando sombra sobre el *shoji*, cajones de contraventana (*tobukuro*) y barandillas metálicas.
2. **Tejados japoneses auténticos y remates:**
   - Aleros curvos cóncavos (*sori*) de teja *kawara* con **vigas vistas (*taruki*)**, canalón (*noki-doi*), cumbrera (*mune*), remates *onigawara*, hastiales triangulares enrasados y **bajantes de lluvia (*amadōi*)** con abrazaderas en las esquinas.
   - Variar retranqueos (`±0,3 m`) y alturas entre edificios, añadir toldos curvos festoneados, cortinas *noren* de tela curvada y carteles perpendiculares en hierro forjado.
3. **Calzada abombada y anclas cotidianas a escala humana:**
   - Asfalto con bombé central (`+3,5 cm`) cayendo a cunetas de hormigón (*mizo*) con rejillas de desagüe y **bordillos de granito biselados en bloques individuales**.
   - Bicicletas *mamachari*, postes *denchū* con banda de aviso a la cintura y cables altos (`Z = 6,5-7,2 m`), bloques táctiles amarillos (*tenji*), unidades A/C (*shitsugaiki*) en callejones, pizarra A-frame e indicios de rutina interrumpida (paquete y paraguas sobre el banco).
4. **Árboles *alpha-cutout* (cero esferas sólidas):**
   - Tronco nudoso con corteza real + 4 ramas bifurcadas + ~30 tarjetas curvadas de hojas en 1 malla por árbol (1 *draw call*) con sombreado más frío en las capas bajas.
5. **Vertex Color AO horneado (`COLOR_0`):**
   - Crear la capa con `bm.loops.layers.color.get("Col") or bm.loops.layers.color.new("Col")` (en Blender 5.3 `.name` es de solo lectura tras `.verify()`), oscurecer bases de muro (`~0.56`) y caras inferiores (`0.76`) y multiplicar `Diffuse * VertexColor("Col")` para exportar `COLOR_0` nativo a glTF 2.0.

### 4. Integración en Godot 4 (`gl_compatibility`), QA visual y escalado
1. Activar `vertex_color_use_as_albedo = true` en materiales de entorno (salvo cristales emisivos, rótulos y AO transparente), configurar follaje con `TRANSPARENCY_ALPHA_SCISSOR` (`0.42`) + `CULL_DISABLED`, usar `PanoramaSkyMaterial` + `AgX` + sombras PSSM de 4 cascadas y mantener `DIFFUSE_BURLEY` (y `metallic` en piezas de latón) en los personajes `PSX3DS_*`.
2. Validar siempre en Godot 4 headless sin errores ni advertencias:
   ```bash
   godot --headless --import --path "<raiz_proyecto>"
   godot --headless --quit-after 2 --path "<raiz_proyecto>" res://godot/<escena>.tscn
   ```
3. Revisar visualmente los 3 ángulos antes de escalar el pipeline a un distrito urbano denso con kit modular (`nagoya_arch_kit.py` + `nagoya_authentic_pack.py`):
   - **Variedad real de edificios con entradas visibles:** combinar oficinas de ladrillo terracota, muro cortina plateado, clínicas *Shōwa* con banda azul y vestíbulo acristalado profundo (`build_visible_entrance`), *mansions* de baldosa rosa y bicolor blanco/pizarra con barandillas de vidrio esmerilado, comercios de esquina con rótulo rojo, casas residenciales modernas *Shōwa* amarillo crema y adosados estrechos de 3 plantas (no solo *machiya* tradicional), **edificios en obras (*kōji-chū*)** con malla blanca *yōjō-shīto*, viseras azules *asagao* a 45°, valla *karikakoi* y grúa naranja, y solares de **Coin Parking 24h** con panel amarillo de tarifas y máquina de pago bajo toldo azul.
   - **Detalle de calle auténtico de rutas reales de bus (Nagoya / Sakae):** paradas municipales con tótem retroiluminado numerado (`1`–`4`) y marquesina ondulada verde envejecida, **bloques táctiles amarillos (*tenji*) en curva de esquina** + alcantarillas circulares de hierro fundido, asfalto limpio sin grietas repetitivas (solo grano mineral y desgaste longitudinal 1D de neumáticos), **líneas divisorias blancas** (sin líneas amarillas continuas en ciudad) con **flechas azules ocasionales de carril bici** en cruces, vallas bajas de separación acera-calzada, aparcabicis (*chūrinjō*), cubos de basura + cajas rojas de cerveza + cono, banderas *nobori*, mangas multibanda amarillo/negro en postes, señales japonesas nítidas (`40`, `駐停車禁止`, `進入禁止`, `↑`, `一方通行`, placas de cruce) y red aérea densa de cables cruzando intersecciones (`Z = 6,7–7,5 m`).
   - **Fachadas PBR arquitectónicas con textura y suciedad real (cero edificios de 1 solo color):** nunca reciclar un estuco plano tintado para todas las clases de edificios; producir mapas PBR `512×512` (`Diffuse + Normal GL + Roughness`) propios por tipología — paneles ALC con juntas y agujeros P-con, ladrillo terracota, cerámica 45-*nichōgake* (arenisca/gris/rosa), muro cortina de aluminio cepillado, pizarra acanalada, *saidingu* horizontal y estuco *Shōwa* — incorporando suciedad vertical de lluvia (*amadare* `雨だれ`). Para variación de cocción en baldosas usar **luminancia + temperatura cálida/fría correlacionada** (nunca ruido RGB independiente que tintaría baldosas de verde o violeta) y tamaños divisores exactos de `512` para repetición 100% sin costuras.
   - **Ruedas giratorias y direccionales en vehículos (`Wheel_FL/FR/RL/RR`):** aislar en Blender los 4 pivotes centrados de rueda en autobuses y coches (añadiendo tuercas/radios visibles) y animar en Godot 4 con `EULER_ORDER_YXZ` (`Y` = dirección en curvas, `Z` = rotación física `ds / R`).
   - **Regla de oro de puertas y escaparates sobre cajas sólidas (cero oclusión):** cuando un edificio usa un volumen sólido (`make_arch_box`) cuya cara frontal está en `y_body_front`, **nunca** colocar el cristal de puertas o escaparates en `y >= y_body_front` (quedaría oculto dentro del muro). Colocar siempre el panel de puerta/escaparate acristalado por delante (`y_body_front - 0,04 m`) y proyectar las jambas, dinteles y marquesinas hacia fuera (`-0,40 m`) para lograr un retranqueo 3D real sin oclusión, verificándolo con planos cercanos a pie de calle.
   - **Regla tipográfica Pillow (Linux):** usar siempre una fuente CJK/Bold instalada (p. ej. `NotoSansCJK-Bold.ttc`) tanto para kanji como para números/latín en cartelería, evitando `ImageFont.load_default()` (mapa de bits diminuto).
