# Plantillas de lanzamiento y checklist de release

Referencia operativa para la skill `product-ship`. Todo texto público debe pasar `check_slop.py` sin hallazgos y no incluir IPs privadas, hostnames internos, rutas locales ni enlaces a repositorios privados.

## 1. Estructura de README.md (inglés directo)

Mantener la lectura por debajo de dos minutos para el caso principal:

```markdown
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/logo-dark.svg">
  <img alt="ToolName" src="assets/logo.svg" width="160">
</picture>

One-line summary of what the tool does and who it is for.

![Main screenshot or benchmark chart](assets/hero.png)

## Install

Show the real installed binary or package manager command (`brew`, `cargo`, `pacman`, `uv tool install`, or GitHub Release archive). Avoid `python3 -m package` as the primary workflow.

## Quick start

```bash
tool-name subcommand --json
```

## Benchmarks

Link a clean PNG chart (`assets/bench.png`) with hardware, dataset, and reproduction command in 3 lines.

## License

MIT (or MIT-NC). See [LICENSE](LICENSE).
```

## 2. Notas de GitHub Release y verificación remota

Estructura recomendada para el cuerpo del release:

```markdown
## Highlights
- Concrete user-visible change with measurable impact.
- Second change with exact scope.

## Fixes
- Specific bug fixed and affected command or platform.

## Checksums
Verify downloads against `SHA256SUMS` before running.
```

Verificación obligatoria antes de anunciar el lanzamiento:

1. Probar el binario instalado desde un directorio externo (`cd /tmp && <tool> --version && <tool> <subcmd> --help`).
2. Confirmar que el release remoto devuelve el tag esperado y contiene todos los artefactos declarados (`Linux`, `Windows`, `APK` si aplica, `SHA256SUMS`).
3. Descargar `SHA256SUMS` desde el release y comprobar que coincide byte a byte con el generado localmente.

## 3. Copy de lanzamiento por canal

### X (estrictamente <= 280 caracteres, URL = 23)

- Una frase de qué problema resuelve.
- Un dato verificable o resultado real (sin exageraciones ni specs de hardware irrelevantes).
- Enlace al repositorio público o release, acompañado de una captura o gráfica limpia.

Plantilla base:

```text
Released <ToolName> v0.4: <what it does in plain words>. <One concrete measured fact>. Native binary for Linux and Windows, zero background daemon. https://github.com/org/repo
```

Validar siempre con:

```bash
python3 scripts/check_release_ready.py . --x-draft "<texto-o-archivo>" --json
```

### LinkedIn (español o inglés, ~800 a 1100 caracteres)

Estructura recomendada:

1. Gancho de una sola línea con el problema real.
2. Qué hace la herramienta en dos líneas.
3. Lista breve del stack separada con `·` (genérica, sin nombres internos de servidores ni túneles).
4. Dos decisiones técnicas numeradas explicando el porqué y el compromiso asumido.
5. Cierre con aprendizaje concreto o pregunta directa.
6. 3 o 4 hashtags en la última línea.

Reglas de higiene para LinkedIn:

- Prohibidas aperturas genéricas ("Estoy emocionado de compartir..."), filas de emojis y muros de agradecimientos.
- Si el repositorio sigue privado, no añadir su URL como CTA; ofrecer explicar detalles en comentarios o abrir el repo antes de publicar.
- Requerir aprobación explícita del usuario antes de publicar en su cuenta.

### Show HN

- **Título:** `Show HN: <Name> - <what it does in 6 to 10 concrete words>`
- **Primer comentario (3 párrafos cortos):**
  1. Problema concreto que motivó construirlo y por qué las alternativas existentes se quedaban cortas.
  2. Decisiones técnicas relevantes (lenguaje, presupuesto de memoria, formato de datos, límites conocidos).
  3. Qué tipo de crítica o caso de prueba te resulta más útil.

## 4. Checklist de endurecimiento de GitHub Actions

Aplicar en todo archivo `.github/workflows/*.yml`:

- **Fijar acciones por SHA completo de 40 caracteres hexadecimales:**
  ```yaml
  - uses: actions/checkout@11bd71901bbe5b1630ceea73d27597364c9af683 # v4.2.2
  ```
  Nunca usar etiquetas mutables (`@v4`, `@main`, `@latest`).
- **Declarar `permissions:` de mínimo privilegio** en la raíz del workflow (por ejemplo `contents: read`) y elevar únicamente en el job de publicación (`contents: write` solo para crear el release).
- **Evitar `pull_request_target`** combinado con checkout del código del PR.
- **Validar el artefacto real en CI:** instalar el binario o paquete empaquetado y ejecutar su smoke test (`--version` y `--help`) en lugar de depender solo de código sin empaquetar.
- **Limpiar superficies fuera de Git:** revisar que los logs de Actions, descripciones de releases y assets subidos no contengan tokens, rutas personales ni volcados de entorno.
