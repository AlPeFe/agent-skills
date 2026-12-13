# Playbooks y delegación (polaper-mode)

Referencia bajo demanda para tareas M/L, cambios visuales o delegación en subagentes. Saltar cualquier paso que no reduzca un riesgo real.

## Playbooks por tipo
- **Investigación** ("no toques código"): leer, buscar, responder con evidencia (rutas, líneas, salidas). Sin cambios.
- **Bug**: leer el error completo -> reproducir o localizar con evidencia -> causa raíz, no parche sobre el síntoma -> fix mínimo -> verificar que ya no pasa.
- **Feature**: buscar lo equivalente y reutilizarlo -> implementar lo mínimo que cumple -> verificar el flujo real.
- **Refactor**: sin cambio de comportamiento. Comprobar el resultado antes y después.
- **Decisión** (librería, patrón, arquitectura): 2 o 3 opciones con trade-offs reales y recomendación. Si es de producto o preferencia, preguntar. Registrar ADR.
- **Cambio visual**:
  - Concreto e inequívoco -> aplicar directo.
  - Ambiguo -> activar `visual-change-variants` (preview aislado con clases y tokens reales, estado actual + 2 a 4 variantes, esperar elección).
  - Mantener distribución e información originales salvo que se pida cambiarlas.
  - Capturas antes y después de cada pantalla afectada (alineación, desbordes, fondos, grids).
- **Guía o configuración externa** (paneles, servicios, cuentas): un paso cada vez, con ruta exacta del menú y qué debe verse en pantalla. No mezclar sistemas en un mismo paso; indicar siempre en qué sistema se está. Si el usuario se pierde, volver al paso concreto.
- **Grande o sin encaje**: dividir en fases, cada una con su criterio de "hecho".

## Reglas para delegar en subagentes
Delegar solo si se cumplen todas:
1. La tarea es independiente.
2. No toca los mismos archivos que otra en paralelo (si toca, aislar con worktree).
3. Es lo bastante grande para compensar arrancar un agente sin contexto.

También compensa delegar exploraciones grandes pidiendo solo la conclusión.

Lanzar los subagentes paralelos en la misma respuesta. Cada prompt de subagente incluye:
- Objetivo concreto, archivos y contexto mínimo.
- Qué no tocar.
- Cómo verificar.
- Qué devolver (resumen corto + archivos cambiados).
- Reglas obligatorias: no push, deploy ni borrados; no preguntar al usuario (decidir lo reversible y reportar qué eligió); no añadir alcance; no escribir ni ejecutar tests; reutilizar lo existente; sin atribución a IA.

Al volver el subagente, revisar el diff y verificar; nunca fiarse solo de su "hecho".
