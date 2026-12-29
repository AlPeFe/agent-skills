# Visores web 3D (Three.js / WebGL), estética retro PS1/PS2/Dreamcast y QA visual headless

Referencia para construir, ajustar y validar escenas urbanas japonesas, estaciones, trenes o
autobuses en visores interactivos de Three.js / WebGL (con o sin bundler). Ningún cambio visual
o interactivo se da por cerrado hasta pasar este gate con capturas reales inspeccionadas.

---

## 1. Preparación antes de capturar (evitar falsos positivos)

1. **Verificar que el build servido coincide con `HEAD`**:
   - Comprobar el proceso que escucha en el puerto local y reiniciar el servidor si venía de un
     commit anterior.
   - Si existe build estático (`dist/`), recompilar antes de capturar y confirmar por marcador de
     versión, hash de asset o título que el navegador carga exactamente el `HEAD` actual (con
     caché desactivada en el contexto headless).
2. **Silenciar el audio en ejecuciones headless**:
   - Lanzar Chromium / Playwright con `--mute-audio` (y pasar el parámetro de mute del visor,
     por ejemplo `?mute=1`, si sintetiza Web Audio como VVVF o ambiente de calle).
   - Evitar que un `AudioContext` suspendido lance excepciones no controladas en consola.
3. **Capturar errores de consola y WebGL**:
   - Registrar `console.error`, `pageerror` y fallos de red (`status >= 400`, assets/texturas
     rotos) durante todo el recorrido. Cualquier error bloquea el cierre.

---

## 2. Doctrina visual PS1 / PS2 / Dreamcast (superficie, luz y shaders)

Una escena "con volumen pero sin atmósfera de época" suele venir de haber reducido polígonos sin
trabajar la superficie y la iluminación. El aspecto de 1999-2005 es **realismo fotográfico a
baja resolución sobre geometría sencilla**, no un diorama low-poly de colores planos:

1. **Superficies y filtrado**:
   - Preferir texturas fotográficas/pintadas reales a `128-512 px` agrupadas en atlas sobre
     colores planos o materiales PBR excesivamente brillantes.
   - Para era PS2/Dreamcast usar filtrado bilineal con mipmaps (suave); reservar `nearest` solo
     si se busca explícitamente estética PS1.
   - Evitar copas de árboles en verde plano y tintes duros por cara (delatan al instante aspecto
     de maqueta facetada).
2. **Iluminación de época**:
   - Mantener **luz ambiente relativamente alta**, sol casi cenital y materiales mates (`roughness`
     alta, sin especulares plásticos), apoyando el volumen con AO en vértices y sombras de contacto.
3. **Nada de filtro global agresivo por defecto**:
   - Un pase de scanlines, dithering o desenfoque sobre toda la pantalla ensucia por igual el
     vehículo protagonista, las caras pequeñas (`64-128 px`) y el HUD.
   - Arrancar siempre en modo **limpio** y dejar el postprocesado retro (cuantización, dithering
     Bayer, scanlines suaves, jitter sutil de vértices) como opción conmutable (p. ej. tecla `F2`)
     sin desenfoque pesado (`blur`), manteniendo kanji, displays y señales legibles.
4. **Contrato de rejilla en atlas y pases reversibles**:
   - Si el relieve 3D (alféizares, balcones, toldos, aires) depende de celdas de un atlas UV,
     reproducir la rejilla píxel a píxel al regenerar texturas y verificar en captura que el
     relieve sigue alineado.
   - Al aplicar pases de postproceso sobre texturas, guardar copias por pase (`_originales/`) y
     soportar reversión en lugar de sobrescribir la línea base.

---

## 3. Reglas de modelado y profundidad en Three.js

1. **Cero fallbacks de primitivas cúbicas**:
   - Prohibido sustituir vehículos (trenes, autobuses, taxis, coches), animales, árboles o props
     protagonistas por `BoxGeometry` / `CylinderGeometry` / `CapsuleGeometry` sin esculpir.
   - Todo elemento protagonista debe usar geometría compuesta con silueta real o un `.glb`
     exportado desde Blender con materiales y proporciones verificadas.
2. **Iteración en taller aislado de modelos**:
   - Para vehículos o props críticos, validar primero con una cámara fija dedicada y comparar
     capturas antes/después lado a lado para comprobar cambios reales de silueta y materiales.
3. **Cámara y precisión de profundidad (`z-buffer`)**:
   - Evitar valores extremos de frustum (`near < 0.1` combinado con `far > 2000`) que destruyen
     la precisión del buffer de profundidad en WebGL.
   - Separar físicamente superficies coplanares (marcas viales, señales sobre fachada, puertas
     sobre muro, cristales) al menos `0.01–0.03 m`, o aplicar `polygonOffset` controlado cuando
     sea imprescindible.

---

## 4. Controles, conectividad física y holguras

Probar de forma interactiva (o mediante script Playwright con eventos de teclado reales) antes
de dar el visor por bueno:

- **Movimiento con `WASD` y flechas**:
  - Verificar avance, retroceso, desplazamiento lateral y giro con `W/A/S/D` y teclas de flecha
    (más cámara orbital o primera persona si existen).
  - Confirmar orientación coherente con la cámara, velocidad natural a escala humana y
    colisiones activas (no atravesar muros, andenes, vagones ni caer bajo el suelo).
- **Conectividad de puertas, andenes y calzadas**:
  - Las puertas de comercios, estaciones, vagones y autobuses deben conectar con aceras o
    andenes transitables, sin escalones imposibles, huecos al vacío ni planos flotantes.
  - Los tramos de vía, pasos de cebra, calzadas y aceras deben empalmar sin saltos ni grietas.
- **Holguras reales**:
  - Comprobar gálibo de trenes y autobuses respecto a andenes, catenarias, postes y marquesinas.
  - Verificar altura libre de puertas (`>= 1.85 m`), paso peatonal despejado entre mobiliario y
    contacto limpio de ruedas y calzado sobre el suelo (`Y = 0` o cota de carril).
- **Cero *z-fighting***:
  - Revisar de cerca y en movimiento (desplazando la cámara unos metros) carteles, pasos de
    cebra, ventanas, juntas de andén y capas de suelo para descartar parpadeos.

---

## 5. Batería mínima de capturas headless (inspeccionar todas)

Tomar y revisar al menos estas vistas en `1280×720` (y viewport móvil si el visor es responsive),
comparando lado a lado frente a la versión previa cuando se ajuste estética o iluminación:

1. **Altura de peatón (`Y ≈ 1,66 m`)**: calle o andén mirando a fachada, puerta y vehículos.
2. **Cabina o interior**: legibilidad de instrumentos, ventanas, rótulos y horizonte.
3. **Vista 3/4 de conjunto**: silueta de edificios, vehículos y continuidad de calles/vías.
4. **Primer plano de detalle crítico**: puertas, ruedas, rótulos kanji y zona propensa a
   *z-fighting* o holguras ajustadas.

---

## 6. Checklist de cierre (pass/fail)

- [ ] Build/servidor verificado contra `HEAD` actual (sin caché ni instancia vieja).
- [ ] Audio silenciado en headless; `0` errores en consola, `pageerror` y peticiones de red.
- [ ] Ningún vehículo, animal ni prop protagonista reducido a cajas o cilindros simples.
- [ ] Arranque limpio sin filtro global agresivo; shader PSX/CRT sutil y conmutable, kanji y señales legibles.
- [ ] Controles `WASD` y flechas probados con respuesta y colisiones coherentes.
- [ ] Puertas, andenes, aceras y calzadas conectados sin huecos ni problemas de holgura.
- [ ] Cero *z-fighting* en señales, marcas viales, fachadas e interiores.
- [ ] Capturas de los 4 ángulos clave inspeccionadas tras el último cambio.
