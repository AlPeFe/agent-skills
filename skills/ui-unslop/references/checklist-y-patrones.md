# Checklist y patrones anti-slop para UI

Guía de consulta para auditar interfaces con `ui-unslop`. Reúne criterios prácticos adaptados de proyectos comunitarios con licencia permisiva (MIT y Apache-2.0) junto con reglas de verificación visual.

## 1. Ajustar el tono al modo de superficie
Elegir el nivel de expresividad según lo que hace la pantalla, no por moda:

| Modo | Superficies típicas | Qué priorizar |
|---|---|---|
| Operar | Apps, paneles, herramientas internas, CRUD | Precisión, sobriedad, entrada directa en la tarea, densidad útil y consistencia de controles. |
| Leer | Documentación, artículos, listas de registro | Ancho de línea de 65 a 75 caracteres, escala tipográfica limpia y separación generosa sobre títulos. |
| Persuadir | Landings, producto público, precios | Propuesta clara en 3 segundos, un único elemento protagonista, evidencia real y lenguaje de usuario final. |
| Mostrar | Portfolios, galerías, visores | El contenido manda y el chrome se retira a un segundo plano. |

## 2. Pasada 1: prueba visual sobre el render
Mirar la pantalla renderizada (nunca evaluar solo leyendo CSS) y comprobar estos cinco puntos:

1. **Punto focal único:** una pieza domina por tamaño, peso, contraste o aislamiento. Si todo grita igual, el ojo no sabe dónde empezar.
2. **Jerarquía por peso y tono:** distinguir primario, secundario y metadatos combinando peso tipográfico y una escala de 3 a 4 tonos de texto, no solo cambiando `font-size`.
3. **Ritmo no monótono:** variar densidad por zona según el contenido real en lugar de trocear todo en cajas iguales.
4. **Color contenido:** un acento intencional (en torno al 10% de la superficie) y neutros estructurales para el resto. En superficies tintadas, teñir el texto secundario desde ese matiz en lugar de usar gris plano.
5. **Espacio en vez de bordes:** usar proximidad y pequeños saltos de luminosidad entre superficies antes de dibujar líneas `1px solid` alrededor de cada bloque.

## 3. Pasada 2: señales de slop en código
Revisar en el diff estas marcas frecuentes de código UI generado sin criterio:

- **Tokens y color:** literales hex sueltos (`#fff`, `border-gray-200`) donde existen tokens semánticos; múltiples acentos compitiendo; degradados o glows decorativos sin función de estado.
- **Tipografía:** misma fuente por defecto sin intención; titulares con una sola palabra en cursiva o color distinto como recurso repetido; etiquetas eyebrow en `ALL-CAPS` encima de cada título; texto monoespaciado usado como disfraz técnico fuera de código, cifras o medidas; números dinámicos sin `font-variant-numeric: tabular-nums`.
- **Superficies y profundidad:** bordes laterales gruesos de color en cards (`border-left` / `border-l-*`); mismo `border-radius` en contenedor padre e hijo (usar radios concéntricos: `outer = inner + padding`); sombras duras o halos de brillo centrados (`0 0 24px`) sin dirección de luz.
- **Controles y accesibilidad:** `<div onClick>` en lugar de `<button>` o `<a>`; desplegables o modales hechos a mano sin foco ni teclado; áreas clicables por debajo de 44x44 px en táctil (mínimo WCAG 2.5.8 de 24x24 px).
- **Movimiento y estados:** `transition: all` en vez de propiedades exactas; animaciones repetidas de entrada (`fade + slide-up`) en cada sección; ausencia de estados hover, focus visible, disabled, loading, empty o error.
- **Copy de interfaz:** botones genéricos ("Enviar") en lugar de acciones concretas ("Guardar cambios"); errores que piden disculpas sin explicar causa ni recuperación; términos de infraestructura o arquitectura expuestos al usuario final.

## 4. Checklist de QA visual antes de cerrar
- **Preview HTTP local en CLI/TUI:** servir la vista en local (`python3 -m http.server <puerto> --bind 127.0.0.1`) o con el dev server del proyecto. No validar diseños con esquemas en `.md`.
- **Overflow y recorte:** comprobar en escritorio y móvil que no aparece scroll horizontal inesperado y que ningún pill, chip, badge o botón queda recortado por el borde del contenedor o del viewport.
- **Desktop y móvil:** probar al menos un ancho de escritorio (1280 a 1440 px) y un ancho móvil (375 a 390 px) con texto real, no con palabras cortas de relleno.
- **Claro y oscuro (WCAG AA):** verificar en ambos temas contraste >= 4.5:1 en texto normal y placeholders, y >= 3:1 en texto grande y controles.
- **Teclado y movimiento reducido:** navegar los controles principales con `Tab` y `Enter`/`Space`, comprobar foco visible y confirmar que `prefers-reduced-motion` conserva el cambio de estado sin animaciones bruscas.

## 5. Qué NO es slop
Quitar lo genérico no significa uniformarlo todo. Dejar intacto:

- Una elección audaz y coherente con el brief (paleta saturada, tipografía marcada o asimetría buscada).
- Reglas ya ratificadas en el sistema de diseño o tokens del proyecto.
- Código antiguo fuera del diff de la tarea actual, salvo que el usuario pida una auditoría completa.

## 6. Memoria de diseño por proyecto (`.interface-design/system.md`, opcional)
En proyectos con varias pantallas o sesiones largas, conviene guardar las decisiones visuales locales ya validadas en `.interface-design/system.md` para no reabrir criterios en cada iteración (patrón adaptado de `Dammyjay93/interface-design`, licencia MIT):

- **Cuándo leerlo:** antes de diseñar o corregir UI, comprobar si existe `.interface-design/system.md` y respetar sus decisiones.
- **Cuándo crearlo:** solo cuando el proyecto tiene varias vistas y el usuario quiere continuidad de diseño entre sesiones; no crearlo de oficio en cambios puntuales.
- **Qué guardar (máximo 1 pantalla):** modo de superficie dominante, estrategia de profundidad (bordes, tono de superficie o sombra), ritmo de espaciado, pares tipográficos y excepciones intencionales que no deben tratarse como slop.
- **Qué no guardar:** secretos, reglas genéricas copiadas o listas exhaustivas de CSS que ya viven en los tokens.

## 7. Referencias comunitarias y licencias
Los criterios de esta skill sintetizan conceptos de cinco proyectos abiertos verificados (redactados de nuevo y combinados con reglas propias):

- [pbakaus/impeccable](https://github.com/pbakaus/impeccable) (Apache-2.0): modos de superficie, `craft-floor` (prohibición de barras laterales en cards, eyebrows, números 01/02, texto con degradado y emojis como iconos) y auditoría técnica.
- [anthropics/skills (`frontend-design`)](https://github.com/anthropics/skills) (Apache-2.0): calibración frente a clones de plantilla IA, contención de énfasis en un punto y copy orientado al usuario final.
- [Dammyjay93/interface-design (`design-deslop`)](https://github.com/Dammyjay93/interface-design) (MIT): método en dos pasadas (render visual + escaneo del diff), criterio explícito de qué no tocar y memoria opcional de diseño por proyecto (`.interface-design/system.md`).
- [Leonxlnx/taste-skill](https://github.com/Leonxlnx/taste-skill) (MIT): apertura clara en 3 segundos, paneles directos a la tarea y comprobación real en navegador local.
- [github/awesome-copilot (`anti-ui-slop`)](https://github.com/github/awesome-copilot) (MIT): partir de componentes y tokens reales del producto y aplicar compuerta de revisión visual antes de entregar.
