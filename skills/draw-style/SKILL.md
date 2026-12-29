---
name: draw-style
description: >-
  Usar cuando se pida una web o página con estilo dibujado a mano (draw, sketch, cuaderno,
  garabatos, arty, fanzine) o un "about me" con personalidad. Papel, tinta, un color, trazos SVG
  que tiemblan y algo fijo encima del scroll. No usar para paneles, documentación, UI de producto
  densa ni auditorías anti-slop de interfaces SaaS/producto (usar ui-unslop).
---

# Estilo draw

Una página que parece un cuaderno: letra manuscrita, trazos propios que vibran y uno o dos elementos pegados a la pantalla que tapan parte del contenido a propósito. La referencia es <https://alpefe.me/about/>.

## Antes de empezar

- Si el proyecto ya tiene marca, pregunta si esta página puede salirse de ella. Suele reservarse a una página (about, portfolio, landing personal).
- Si lo que se busca es limpiar o mejorar una UI de producto, panel o landing SaaS convencional, usa `ui-unslop` en lugar de esta skill.
- Reúne el contenido real: frases cortas en primera persona, fotos, proyectos, enlaces. No inventes datos.

## Piezas

| Pieza | Cómo se hace |
| --- | --- |
| Tipografía | [Reenie Beanie](assets/fonts/ReenieBeanie-OFL.txt) en titulares y notas al margen, [Shantell Sans](assets/fonts/ShantellSans-OFL.txt) en el texto. Las dos en `assets/fonts/`, autoalojadas. |
| Color | Papel `#f2eee3`, tinta `#18161b`, un solo rojo `#d8321f`. Grano de papel con `feTurbulence` en un data URI. |
| Trazos | SVG generados con [scripts/sketch.py](scripts/sketch.py): círculos que se pasan de la vuelta, subrayados dobles, flechas, estrellas, marcos. |
| Temblor | Tres dibujos casi iguales del mismo trazo, alternados con `steps(1)` cada 0,6 s. |
| Capa fija | Una palabra enorme manuscrita abajo a la izquierda y un personaje abajo a la derecha. Cambian según la sección. |
| Fotos | Grandes y rectas, con marco dibujado, en una rejilla irregular. Al pulsar se abren en un `<dialog>`. |

## Pasos

1. Copia [assets/draw.css](assets/draw.css), [assets/draw.js](assets/draw.js) y `assets/fonts/` al proyecto. Ajusta las rutas y las variables de color.
2. Genera los trazos. `python3 scripts/sketch.py --demo <carpeta>` crea una página de ejemplo que funciona y sirve de plantilla. Para piezas sueltas: `python3 scripts/sketch.py circle --seed 23`. Para comprobar el generador: `python3 scripts/sketch.py --self-test`.
3. Dibuja un personaje propio para este proyecto con `path()` y `boil()`. Que tenga que ver con la persona (su oficio, sus aparatos) y que los ojos sigan el puntero.
4. Escribe poco. Titulares de dos a seis palabras y párrafos de dos frases. Pasa `unslop` al texto.
5. Comprueba con capturas reales a 1440 px y 390 px: sin scroll horizontal, la palabra fija cambia en cada sección, los botones no parten línea y el final de página se puede leer entero.

## Reglas

- La capa fija lleva `pointer-events: none` y `aria-hidden="true"`. Tapa la vista, nunca los clics.
- Deja aire al final (`min-height: 100svh` en la última sección) para que la capa fija no esconda los enlaces de contacto.
- Con `prefers-reduced-motion` se para el temblor y los ojos.
- Los trazos se generan con semilla fija. Misma semilla, mismo dibujo, diffs limpios.
- Las fotos van rectas. La irregularidad la ponen la rejilla, los márgenes, la cinta adhesiva y las estrellas.
- Reenie Beanie no trae `←`, `→` ni `€`. El navegador usa otra fuente para esos signos.
- Dibuja todo desde cero. Nada de personajes ni ilustraciones de terceros.

## Lo que la estropea

El primer intento de la página de referencia se rechazó por parecer genérico. Evita:

- Una serif itálica "editorial" haciendo de arte.
- Iconos de librería con un filtro de ruido encima.
- Tarjetas, píldoras, sombras, degradados y columnas simétricas.
- Fotos giradas al azar en un montón.
- Menús numerados, bandas de color y líneas separadoras.
- Sonido.
