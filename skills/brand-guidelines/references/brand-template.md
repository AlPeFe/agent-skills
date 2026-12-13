# Guía de marca: <NOMBRE>

> Rellenar solo lo que realmente condiciona decisiones de diseño o texto. Borrar las secciones que no apliquen.

## Identidad en una frase
- **Qué es:** `<producto / marca>`
- **Para quién:** `<audiencia concreta>`
- **Sensación buscada:** `semi-industrial, táctil (NDS/3DS), sobrio`
- **Evitar siempre:** `estética corporativa genérica, gradientes neón, copy comercial vacío`

## Visual y tokens
La fuente de verdad numérica está en `references/tokens.json`.
- **Modo por defecto:** claro piedra mate (`#D9DAD3`) y oscuro carbón anodizado (`#161715`); nunca blanco `#FFF` ni negro `#000` puros como fondo.
- **Estilo de componentes:** controles táctiles inspirados en Nintendo DS / 3DS (borde fino, sombra inferior rígida de `2-3px`, hundimiento de `1px` al pulsar, anillo azul de foco y LED verde de estado) sobre rejilla arquitectónica fina.
- **Uso del color acento:** solo en foco activo, estado y micro-pills de tecnología/dominio (máximo 1 acción primaria por vista).
- **Densidad:** compacta / media.

## Tipografía base: Ark Pixel 12px + OpenMono (100% local)
Sistema híbrido sin Google Fonts ni CDNs externos, servido en `.woff2` desde `assets/fonts/`, `public/fonts/` o `wwwroot/fonts/`:

1. **Display, navegación, títulos de tarjeta y botones (`font.display`):** **Ark Pixel 12px Proportional** ([TakWolf/ark-pixel-font](https://github.com/TakWolf/ark-pixel-font), SIL OFL 1.1).
   - El `.woff2` original pesa ~790 KB por incluir todo CJK. Usar siempre el **subset optimizado de ~12 KB** (Latin, acentos, flechas, símbolos geométricos y Hiragana/Katakana) incluido en este skill:
     - Archivo en el skill: [../assets/fonts/ark-pixel-12px-latin.woff2](../assets/fonts/ark-pixel-12px-latin.woff2)
     - Raw GitHub: `https://raw.githubusercontent.com/AlPeFe/agent-skills/main/skills/brand-guidelines/assets/fonts/ark-pixel-12px-latin.woff2`
     - Mirror web: `https://alpefe.me/assets/fonts/ark-pixel-12px-latin.woff2`
   - Si hace falta regenerar el subset con más rangos Unicode:
     ```bash
     python3 -m fontTools.subset ark-pixel-12px-proportional-latin.ttf.woff2 \
       --unicodes="U+0020-007E,U+00A0-00FF,U+2013-2014,U+2022,U+2190-2199,U+25A0-25FF,U+3000-30FF" \
       --flavor=woff2 \
       --output-file=ark-pixel-12px-latin.woff2
     ```
2. **Cuerpo técnico, descripciones, código, kickers e índices (`font.primary` / `font.mono`):** **OpenMono** ([openmono.com](https://openmono.com/), SIL OFL 1.1, 9 pesos, 5 anchos).
   - `Regular` / `Medium` (`100%`) para lectura técnica, metadatos y código.
   - `CondensedBold` (`75%`) para kickers y micro-pills.
   - `ExtraCondensedBold` (`62.5%`) para numeración (`01-06`), slots y selectores de frame.
   - **Ligaduras:** desactivar en textos de UI (`font-variant-ligatures: none;`) y mantener activas en bloques de código (`code, pre`).

Snippet `@font-face` base:

```css
@font-face {
  font-family: "ArkPixel";
  src: url("/fonts/ark-pixel-12px-latin.woff2") format("woff2");
  font-weight: 400;
  font-style: normal;
  font-display: swap;
}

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
  src: url("/fonts/OpenMono-CondensedBold.woff2") format("woff2");
  font-weight: 700;
  font-stretch: 75%;
  font-style: normal;
  font-display: swap;
}

@font-face {
  font-family: "OpenMono";
  src: url("/fonts/OpenMono-ExtraCondensedBold.woff2") format("woff2");
  font-weight: 700;
  font-stretch: 62.5%;
  font-style: normal;
  font-display: swap;
}
```

## Componentes y patrones UI
- **Botones y cartuchos:** superficie clara/oscura con borde fino y bisel inferior (`border-bottom: 2px` o `3px`), efecto de pulsación `translateY(1px)`.
- **Superficies:** fondo base mate, banda de rejilla fina y módulos empotrados o elevados (`.well` / `.screen-frame`).
- **Estados vacíos y errores:** una línea clara + acción concreta, sin ilustraciones decorativas innecesarias.

## Tono de voz y copy
- **Idioma y trato:** directo, honesto y factual (español o inglés técnico según el proyecto).
- **Estilo:** frases cortas, verbos concretos, cero relleno de marketing.
- **Glosario obligatorio:**
  - Usar `<término preferido>` en vez de `<término descartado>`.

## Checklist antes de cerrar un cambio visual
- [ ] Todos los colores salen de tokens o variables CSS del proyecto (`check_brand.py` en verde).
- [ ] Tipografía cargada con `Ark Pixel 12px` (subset 12 KB) + `OpenMono` autoalojadas (`.woff2`) y `font-display: swap`.
- [ ] Contraste suficiente en texto normal y estados hover/focus/disabled (claro y oscuro).
- [ ] Revisado en escritorio y móvil (sin desbordes horizontales).
