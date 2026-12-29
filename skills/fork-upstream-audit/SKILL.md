---
name: fork-upstream-audit
description: >-
  Auditoría estructurada de un fork de Git frente a su repositorio upstream: sincronización de
  referencias, conteo ahead/behind, clasificación de parches propios frente a mejoras del
  upstream, matriz de riesgo de merge/cherry-pick/rebase y comprobación de cambios de licencia.
  No usar para revisión de vulnerabilidades AppSec sobre un diff (usar security-audit).
---

# Fork Upstream Audit

Flujo determinista para evaluar la deriva de un fork respecto a su upstream y decidir si conviene hacer fast-forward, merge, cherry-pick selectivo o mantener parches separados sin romper personalizaciones locales.

## Cuándo usar

- Comparar un fork local o en GitHub contra su repositorio padre para saber qué cambió y cuánto divergió.
- Triar commits del upstream para adoptar correcciones útiles sin pisar funcionalidades propias del fork.
- Detectar archivos en conflicto potencial, cambios en ficheros de build o cambios de licencia antes de integrar.

## Cuándo NO usar

- Auditoría de seguridad AppSec o análisis de vulnerabilidades sobre un diff o pull request: usar `security-audit`.

## Regla de preservación

Nunca rompas ni sobrescribas las implementaciones propias del fork. Si un bloque de commits del upstream no aporta valor real o entra en conflicto con decisiones propias del fork, documenta el motivo y omítelo de forma explícita.

## Flujo en 5 pasos

### Paso 1: refrescar referencias sin tocar el árbol de trabajo

Actualiza las referencias del upstream en modo solo lectura y comprueba la rama principal real del padre (no siempre coincide con `main`, a veces es `dev` o `master`):

```bash
git fetch upstream --prune
```

### Paso 2: análisis determinista de divergencia

Ejecuta [scripts/upstream_diff.py](scripts/upstream_diff.py) sobre el repositorio local para obtener métricas exactas, commits divergidos, hotspots y candidatos a conflicto:

```bash
python3 scripts/upstream_diff.py --base HEAD --upstream upstream/main --json
```

### Paso 3: triaje de commits

Clasifica los cambios detectados en cuatro grupos:
- **Parches propios:** commits `ahead` que definen el valor del fork y deben conservarse intactos.
- **Fixes adoptables:** correcciones de bugs, compatibilidad o seguridad del upstream con impacto claro.
- **Ruido / descartables:** refactors cosméticos o cambios que chocan con la dirección del fork.
- **Deriva estructural:** historial reescrito sin ancestro común o `behind` masivo.

### Paso 4: matriz de decisión de integración

| Señal | Estrategia recomendada | Riesgo |
|---|---|---|
| `behind > 0`, `ahead == 0` | Fast-forward directo de la rama principal | Bajo |
| `ahead` pequeño, `behind` moderado, pocos conflictos | Merge del upstream en rama temporal + build y tests | Medio |
| `ahead` grande o `behind` muy alto | No hacer rebase; cherry-pick por tandas o mantener parches | Alto |
| Sin ancestro común o upstream inactivo (> 1 año) | Solo informe; valorar re-fork manual si hace falta | Alto |

### Paso 5: licencia, build y verificación real

Revisa si el upstream tocó `LICENSE`, `COPYING`, manifiestos de dependencias o workflows de CI. Nunca des una integración por limpia solo por un `exit 0` de Git: ejecuta siempre el build y la suite de pruebas del proyecto para detectar roturas semánticas (imports o APIs renombradas).

## Autocomprobación del script

```bash
python3 scripts/upstream_diff.py --self-test
```
