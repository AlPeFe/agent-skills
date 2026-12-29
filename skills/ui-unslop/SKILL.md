---
name: ui-unslop
description: >-
  Quitar estética genérica de IA en interfaces (HTML, CSS, JSX, TSX, Razor, Vue, Svelte)
  y auditar previews visuales antes de cerrar. Usar cuando se pida "ui-unslop", "unslop"
  sobre una UI, o al diseñar, corregir o revisar pantallas y componentes. No usar para
  prosa o docs Markdown (usar unslop), variantes visuales ambiguas (usar
  visual-change-variants), definición o contraste de marca (usar brand-guidelines) ni
  páginas editoriales dibujadas a mano tipo cuaderno o fanzine (usar draw-style).
---

# UI unslop

Audita y corrige interfaces para quitar señales genéricas de plantilla IA sin borrar decisiones intencionales del producto.

## Cuándo usar
- Diseñar, auditar o corregir interfaces en HTML, CSS, JSX, TSX, Razor, Vue o Svelte.
- El usuario pide "unslop" o "ui-unslop" sobre una pantalla, landing, panel o componente.
- Revisar previews visuales o código de frontend antes de dar un cambio por terminado.

## Cuándo NO usar
- Prosa, READMEs, ADRs o documentación Markdown: usar `unslop`.
- Peticiones visuales ambiguas donde conviene comparar 2 a 4 direcciones antes de editar código: usar `visual-change-variants` (y aplicar `ui-unslop` a las variantes generadas).
- Definir paleta, tipografía o validar contraste y tokens de identidad: usar `brand-guidelines`.
- Páginas editoriales, "about me" o fanzines dibujados a mano con trazos SVG que tiemblan: usar `draw-style`.

## Prohibiciones directas
Aplicar salvo que el brief o el sistema de diseño del proyecto pidan lo contrario de forma expresa:

- **Sin bordes laterales de acento en cards:** cero `border-left` / `border-l-*` (ni pseudo-elementos o sombras inset laterales) de color en tarjetas o paneles. Usar borde completo sutil, cambio de tono de superficie o icono/etiqueta inicial.
- **Sin menús de navegación numerados:** cero `01`, `02`, `03` en barras de navegación, menús laterales o encabezados decorativos. Numerar solo si el contenido es una secuencia real (pasos o cronología).
- **Sin fotos ni cards inclinadas:** cero `rotate(...)` o clases `rotate-*` / `-rotate-*` decorativas sobre fotografías, avatares o tarjetas.
- **Sin grids SaaS repetitivos ni cabeceras KPI inventadas:** evitar filas simétricas de 3 cards idénticas (icono + título + dos líneas), cards anidadas dentro de cards y bandas de métricas decorativas que roban espacio al área de trabajo. En herramientas y paneles, abrir directo en la tarea.
- **Sin jerga interna ni de infraestructura en UI de usuario:** en chrome de producto o landings públicas, escribir en el lenguaje del usuario final (qué hace), nunca nombres de contenedores, servicios internos, protocolos o stack salvo que el producto sea técnico y lo requiera.
- **Sin logos ni iconos basados en emoji:** usar SVG limpio y semántico o una librería de iconos con trazo consistente.
- **Sin clichés de plantilla IA:** evitar degradados púrpura/índigo/neón genéricos, halos radiales sin desplazamiento, texto con degradado (`bg-clip-text`), `backdrop-blur` decorativo en cada caja y etiquetas eyebrow en mayúsculas sobre cada titular.

## Flujo en dos pasadas
1. **Pasada 1 (Render real y composición):** en CLI o TUI, levantar un preview HTTP local real (por ejemplo `python3 -m http.server <puerto> --bind 127.0.0.1`) y revisarlo en navegador o captura headless. Nunca entregar maquetas solo en `.md`. Verificar punto focal claro, jerarquía por peso y tono (no solo tamaño), densidad acorde al contenido, un solo acento intencional y espacio en lugar de bordes por todas partes.
2. **Pasada 2 (Escaneo de código y QA visual):** ejecutar el validador determinista sobre los archivos modificados y pasar la checklist completa de [references/checklist-y-patrones.md](references/checklist-y-patrones.md):
   - Sin overflow horizontal ni recorte de pills, chips o etiquetas dentro del viewport.
   - Maquetación verificada en escritorio y móvil (targets interactivos accesibles, sin anchos fijos rotos).
   - Contraste WCAG AA comprobado en modo claro y modo oscuro (>= 4.5:1 texto normal, >= 3:1 texto grande).
   - Estados reales (hover, focus visible por teclado, disabled, loading, empty, error) y respeto a `prefers-reduced-motion`.

## Qué NO tocar
No convertir decisiones motivadas en plantillas planas. Si una elección visual fuerte responde al brief, a los tokens del proyecto, a `.interface-design/system.md` (si existe) o a un requisito de dominio, conservarla y centrarse solo en el alcance modificado.

## Comprobación determinista
Ejecutar antes de cerrar cualquier cambio de UI:

```bash
python3 scripts/check_ui_slop.py <ruta-o-archivo>
python3 scripts/check_ui_slop.py --json --forbidden-terms "docker,k8s,postgres,webhook" src/
python3 scripts/check_ui_slop.py --config ui-unslop.json src/
python3 scripts/check_ui_slop.py --self-test
```

Detalles de patrones comunitarios, modos de superficie y checklist completa en [references/checklist-y-patrones.md](references/checklist-y-patrones.md).
