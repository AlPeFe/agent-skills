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
- **Densidad:** compacta / media / amplia.

## Tipografía base: OpenMono
Tipografía estándar para los productos: **OpenMono** ([openmono.com](https://openmono.com/), licencia SIL OFL 1.1, 9 pesos, 5 anchos, archivos estáticos `woff2`).

- **Carga:** autoalojada en `public/fonts/` o `wwwroot/fonts/` como `.woff2` (no inventar enlaces de Google Fonts).
- **Uso:** `font.primary` (`"OpenMono", ui-monospace, monospace`) en encabezados, navegación, etiquetas, métricas, tablas y código. Si una vista tiene bloques largos de lectura continua, usar `font.fallbackBody` solo para el párrafo corrido si mejora la legibilidad.
- **Ligaduras:** desactivar en textos de UI (`font-variant-ligatures: none;`) y mantener activas en bloques de código (`code, pre`).

Snippet `@font-face` base (mapear `font-weight` y `font-stretch` por cada archivo usado):

```css
@font-face {
  font-family: "OpenMono";
  src: url("/fonts/OpenMono-Regular.woff2") format("woff2");
  font-weight: 400;
  font-stretch: 100%;
  font-style: normal;
  font-display: swap;
}

@font-face {
  font-family: "OpenMono";
  src: url("/fonts/OpenMono-Bold.woff2") format("woff2");
  font-weight: 700;
  font-stretch: 100%;
  font-style: normal;
  font-display: swap;
}
```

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
- [ ] Tipografía cargada con `OpenMono` autoalojada (`.woff2`) y `font-display: swap`.
- [ ] Contraste suficiente en texto normal y estados hover/focus/disabled.
- [ ] Revisado con captura antes/después en escritorio y móvil (sin desbordes horizontales).
