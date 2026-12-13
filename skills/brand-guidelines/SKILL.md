---
name: brand-guidelines
description: >-
  Flujo ligero de branding bajo demanda para cargar, aplicar y validar identidad visual, tokens y
  tono de voz en UI o copy. Para la marca alpefe / polaper usa AlPeFe/brand como fuente única de
  verdad (BRAND.md, tokens y fuentes locales).
---

# Branding bajo demanda (brand-guidelines)

Esta skill cubre dos casos:
1. **Aplicar la marca `alpefe` / `polaper`** tomando como fuente única de verdad [AlPeFe/brand](https://github.com/AlPeFe/brand).
2. **Crear y validar un perfil de marca propio** (`brand-<nombre>`) para proyectos externos o con identidad separada.

No mezclar reglas de marca en el prompt global ni en `AGENTS.md`: mantenerlas bajo demanda (progressive disclosure).

## 1. Marca `alpefe` / `polaper` (fuente única de verdad)

Toda la definición normativa y los assets compartidos viven en [AlPeFe/brand](https://github.com/AlPeFe/brand):
- Resumen visual: `README.md` (láminas renderizadas en `assets/specimens/`).
- Especificación normativa para IA y líneas de producto (`OPT`, `DEV`, `AGT`, `ARC`): `BRAND.md` (`https://raw.githubusercontent.com/AlPeFe/brand/main/BRAND.md`).
- Tokens oficiales: `tokens/tokens.json` (`https://raw.githubusercontent.com/AlPeFe/brand/main/tokens/tokens.json`) y `tokens/tokens.css` (Putty Stone `#D9DAD3` / Anodized Charcoal `#161715`, foco `#2B7DE9` / `#5AA2FF`, LED `#2AA36B` / `#49D18E` y micro-pills).
- Fuentes 100% locales (SIL OFL 1.1, cero Google Fonts): web `.woff2` en `assets/fonts/` (`ark-pixel-12px-latin.woff2` ~12 KB + 5 estilos de `OpenMono`), instalables `.ttf` en `assets/fonts/desktop/` y licencias en `assets/fonts/licenses/`.

Antes de tocar UI o copy en un producto de `alpefe` / `polaper`, leer `BRAND.md` y `tokens/tokens.json` de `AlPeFe/brand` (o los tokens ya copiados en el repo del producto).

## 2. Crear una skill de marca para otro proyecto

1. Copiar esta carpeta como `skills/brand-<nombre>/` (en este repo) o `.agents/skills/brand-<nombre>/` (en el repo del producto).
2. Editar `SKILL.md` con `name: brand-<nombre>` y una `description` que indique cuándo activarla.
   - Si solo debe cargarse cuando el usuario la pida explícitamente (`/brand-<nombre>`), añadir `disable-model-invocation: true`.
3. Rellenar [references/brand-template.md](references/brand-template.md) y renombrar a `references/brand.md`.
4. Rellenar [references/tokens.template.json](references/tokens.template.json) y renombrar a `references/tokens.json`.

## 3. Aplicar una marca existente

Antes de tocar UI o copy:
1. Leer `tokens.json` y `BRAND.md` (o `references/brand.md`) de la marca activa.
2. Reutilizar variables CSS y tokens ya definidos en el proyecto. No inventar colores hex, fuentes ni radios nuevos.
3. Usar siempre fuentes autoalojadas con `@font-face` y `font-display: swap` (nunca inventar URLs de Google Fonts). Ver snippets en [references/brand-template.md](references/brand-template.md).
4. Si el cambio visual es ambiguo, activar `visual-change-variants` usando exclusivamente los tokens de la marca.
5. Si se redacta texto visible (landings, empty states, emails, docs), aplicar el tono definido en `brand.md` y pasar `unslop`.

## 4. Validación determinista

Tras editar CSS, HTML, JSX/TSX o vistas Razor/Vue/Svelte, ejecutar:

```bash
python3 scripts/check_brand.py --tokens <ruta/a/tokens.json> <archivos-tocados...>
```

El script falla con exit code `1` si detecta colores hex hardcodeados fuera de `tokens.json` y muestra `archivo:línea` para corregirlos antes de dar la tarea por hecha.
