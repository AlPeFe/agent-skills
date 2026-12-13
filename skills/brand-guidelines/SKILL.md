---
name: brand-guidelines
description: >-
  Plantilla y flujo para definir, cargar bajo demanda y validar el branding de un producto o marca
  (colores, tipografía, tokens, tono de voz y reglas UI). Usar al crear una nueva guía de marca,
  al diseñar/editar UI o redactar copy siguiendo una identidad concreta.
---

# Branding bajo demanda (brand-guidelines)

Esta skill sirve para dos cosas:
1. **Crear un perfil de marca** reutilizable para un proyecto o marca personal (`brand-<nombre>`).
2. **Aplicar y validar** una marca existente cuando se diseña UI, se editan estilos o se redacta copy.

No mezclar reglas de marca en el prompt global ni en `AGENTS.md`: mantenerlas en una skill propia para cargarlas solo cuando hagan falta (progressive disclosure).

## 1. Crear una skill de marca nueva
1. Copiar esta carpeta como `skills/brand-<nombre>/` (en este repo) o `.agents/skills/brand-<nombre>/` (en el repo del producto).
2. Editar `SKILL.md` con `name: brand-<nombre>` y una `description` que indique cuándo activarla.
   - Si solo debe cargarse cuando el usuario la pida explícitamente (`/brand-<nombre>`), añadir `disable-model-invocation: true`.
3. Rellenar [references/brand-template.md](references/brand-template.md) con identidad, voz, componentes y reglas de uso (renombrar a `references/brand.md`).
4. Rellenar [references/tokens.template.json](references/tokens.template.json) con la paleta, tipografía, espaciados y radios reales (renombrar a `references/tokens.json`).

## 2. Aplicar una marca existente
Antes de tocar UI o copy:
1. Leer `references/tokens.json` y `references/brand.md` de la marca activa.
2. Reutilizar variables CSS, clases o tokens ya definidos en el proyecto. No inventar colores hex, fuentes ni radios nuevos.
3. **Tipografía por defecto de producto (híbrida, 100% autoalojada):**
   - **Display / UI / navegación / controles:** **Ark Pixel 12px** (`TakWolf/ark-pixel-font`, SIL OFL 1.1), servida usando el subset optimizado de **12 KB** incluido en [assets/fonts/ark-pixel-12px-latin.woff2](assets/fonts/ark-pixel-12px-latin.woff2) (en lugar del `.woff2` completo de ~790 KB).
   - **Cuerpo técnico / metadatos / código / índices:** **OpenMono** (`https://openmono.com/`, SIL OFL 1.1), servida como `.woff2` autoalojada (`Regular`, `Medium`, `Bold`, `CondensedBold`, `ExtraCondensedBold`).
   - Siempre con `@font-face` y `font-display: swap` (nunca inventar URL de Google Fonts). Ver snippets y comando de subsetting en [references/brand-template.md](references/brand-template.md).
4. Si el cambio visual es ambiguo, activar `visual-change-variants` usando exclusivamente los tokens de la marca.
5. Si se redacta texto visible (landings, empty states, emails, docs), aplicar el tono definido en `brand.md` y pasar `unslop`.

## 3. Validación determinista
Tras editar CSS, HTML, JSX/TSX o vistas Razor/Vue/Svelte, ejecutar:

```bash
python3 scripts/check_brand.py --tokens references/tokens.json <archivos-tocados...>
```

El script falla con exit code `1` si detecta colores hex hardcodeados fuera de `tokens.json` y muestra `archivo:línea` para corregirlos antes de dar la tarea por hecha.
