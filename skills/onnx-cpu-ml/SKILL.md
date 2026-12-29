---
name: onnx-cpu-ml
description: >-
  Selección, poda de vocabulario, cuantización, aislamiento en worker efímero (~0 MB RAM en
  reposo), benchmark de latencia/RSS y publicación de modelos ML pequeños en ONNX para
  inferencia 100% CPU en .NET o Rust. No usar para diseño de herramientas MCP, prompts o
  evaluación de agentes LLM (usar cli-mcp-builder) ni para entrenamiento GPU a gran escala.
---

# ONNX CPU ML

Guía práctica para elegir, reducir, medir y distribuir modelos ONNX pequeños pensados para CPU local sin GPU ni daemons residentes pesados.

## Cuándo usar

- Elegir, podar o cuantizar un modelo ONNX pequeño para clasificación, embeddings, reranking o extracción local en CPU (`.NET` o `Rust`).
- Reducir consumo de disco, latencia y memoria retenida en reposo mediante poda de vocabulario, cuantización INT8/INT4/híbrida o workers efímeros.
- Comparar con datos medidos una variante optimizada frente a su línea base y publicar el artefacto resultante.

## Cuándo NO usar

- Diseño de servidores MCP, contratos de herramientas, capa semántica o evaluación de harnesses LLM: usar `cli-mcp-builder`.
- Entrenamiento o fine-tuning masivo en GPU.

## Principio de comunicación

Antes de proponer técnicas o formatos, explica los compromisos en lenguaje llano (tamaño de descarga, RAM en reposo, velocidad percibida y pérdida aceptable de calidad). Evita bloques densos de jerga ML cuando una decisión se puede resumir en tres cifras claras.

## Flujo en 6 pasos

### Paso 1: arquitectura mínima suficiente

Empieza por el modelo más pequeño que resuelva la tarea: clasificador lineal, encoder compacto o modelo especializado antes de recurrir a un SLM generativo.

### Paso 2: poda de vocabulario por idioma

Si el modelo trae vocabulario multilingüe masivo y solo necesitas 1 o 2 idiomas, recorta la matriz de embeddings y actualiza el `tokenizer.json` manteniendo intactos los tokens especiales y los mapeos de IDs.

### Paso 3: cuantización (INT8, INT4 o híbrida)

Compara FP32 frente a INT8 (dinámica o estática con calibración) e INT4 o esquemas híbridos (pesos pesados en INT4/INT8 y capas sensibles en mayor precisión). Descarta cualquier variante que degrade la métrica objetivo por encima del umbral acordado.

### Paso 4: worker efímero para ~0 MB de RAM en reposo

Los asignadores nativos de ONNX Runtime o glibc suelen retener páginas RSS tras cargar un modelo aunque la inferencia haya terminado. Si el proceso principal debe mantenerse ligero, ejecuta la inferencia en un subproceso worker efímero (por petición o con cierre tras inactividad breve) para devolver la RAM al sistema operativo.

### Paso 5: benchmark obligatorio antes y después

Mide siempre línea base y candidato con [scripts/bench_rss_latency.py](scripts/bench_rss_latency.py):

```bash
python3 scripts/bench_rss_latency.py --runs 10 --save baseline.json -- ./infer --model fp32.onnx
python3 scripts/bench_rss_latency.py --runs 10 --compare baseline.json --json -- ./infer --model int8.onnx
```

Incluye siempre esta tabla comparativa antes de dar la optimización por válida:

| Variante | Calidad / Accuracy | Latencia p50 (ms) | Latencia p95 (ms) | RSS pico (MB) | RSS reposo (MB) |
|---|---:|---:|---:|---:|---:|
| Base (FP32) | 0.94 | 42.1 | 48.7 | 412.0 | 265.0 |
| Podado + INT8 (worker) | 0.93 | 14.8 | 17.2 | 118.4 | 0.0 |

### Paso 6: publicación dual (HuggingFace + espejo GitHub)

Publica el `.onnx` limpio (sin tensores sin usar ni rutas locales), su tokenizer y una model card clara con la tabla de métricas y licencia en HuggingFace. Añade un espejo en GitHub Releases con archivo `SHA256SUMS` como respaldo determinista para instaladores offline o CI.

## Autocomprobación del script

```bash
python3 scripts/bench_rss_latency.py --self-test
```
