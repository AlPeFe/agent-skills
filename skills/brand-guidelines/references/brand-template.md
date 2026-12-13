# Guía de marca: <NOMBRE>

> Rellenar solo lo que realmente condiciona decisiones de diseño o texto. Borrar las secciones que no apliquen.

## Identidad en una frase
- **Qué es:** `<producto / marca>`
- **Para quién:** `<audiencia concreta>`
- **Sensación buscada:** `<3 adjetivos concretos, ej: sobrio, técnico, rápido>`
- **Evitar siempre:** `<ej: estética corporativa genérica, gradientes neón, copy comercial vacío>`

## Visual y tokens
La fuente de verdad numérica está en `references/tokens.json`.
- **Modo por defecto:** claro / oscuro / ambos.
- **Uso del color acento:** solo en acción primaria, foco y estados activos (máximo 1 botón primario por vista).
- **Tipografía:** encabezados con `font.display`, cuerpo con `font.sans`, datos/código con `font.mono`.
- **Densidad:** compacta / media / amplia.

## Componentes y patrones UI
- **Botones:** jerarquía primaria, secundaria, fantasma y destructiva.
- **Superficies:** fondo base, tarjeta y elevación; bordes en vez de sombras fuertes (o al revés).
- **Estados vacíos y errores:** una línea clara + acción concreta, sin ilustraciones decorativas innecesarias.

## Tono de voz y copy
- **Idioma y trato:** español, tuteo directo (o inglés técnico).
- **Estilo:** frases cortas, verbos concretos, cero relleno de marketing.
- **Glosario obligatorio:**
  - Usar `<término preferido>` en vez de `<término descartado>`.

## Checklist antes de cerrar un cambio visual
- [ ] Todos los colores salen de tokens o variables CSS del proyecto (`check_brand.py` en verde).
- [ ] Contraste suficiente en texto normal y estados hover/focus/disabled.
- [ ] Revisado con captura antes/después en escritorio y móvil (sin desbordes horizontales).
