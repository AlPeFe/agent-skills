---
name: unslop
description: >-
  Quitar patrones de escritura de IA de cualquier texto en prosa (español o inglés). Usar en docs,
  READMEs, ADRs, posts o mensajes no-código. Triggers: "unslop", "humaniza esto", "que no parezca IA",
  "limpia este texto", "quítale el tono de ChatGPT".
---

# Unslop

Edita el texto para quitar patrones de IA. Revisa las reglas de abajo y reescribe manteniendo el significado y el tono buscado (no aplica a código; sí a prosa, docs, READMEs y comentarios largos).

Los números de regla son IDs estables de la lista de `pstack` (los huecos corresponden a reglas eliminadas).

3. Sin gerundios de cola que no aporten hechos ("..., destacando...", "..., garantizando...", "highlighting...", "ensuring...").
5. Sin atribuciones vagas ("los expertos creen", "experts believe"). Nombra la fuente o bórralo.
7. Sin vocabulario de IA. ES: "cabe destacar", "es fundamental", "crucial", "potenciar", "fomentar", "sinergia", "en el panorama actual", "adentrarse en", "un abanico de", "sin lugar a dudas". EN: additionally, crucial, delve, enhance, foster, landscape, pivotal, showcase, testament, underscore, vibrant.
8. Di "es" o "tiene", no "se erige como", "funciona como", "cuenta con", "presume de" ("serves as", "stands as", "boasts", "features").
9. Sin "no es solo X, sino Y" ("not just X, but Y"). Di el punto directamente.
10. No fuerces ideas en grupos de tres.
11. Un solo nombre por concepto. Repítelo en vez de rotar sinónimos.
12. Sin "desde X hasta Y" ("from X to Y") salvo que X e Y estén en una escala real.
13. Sin rayas largas (`—`), semirrayas (`–`) ni guiones usados como incisos, ni paréntesis en su lugar. Usa punto o coma.
14. Los dos puntos van antes de una lista o un ejemplo, nunca como conector a mitad de frase.
15. No pongas en negrita cada nombre propio o sigla.
16. Sin etiqueta en negrita con dos puntos que repita su propia línea ("**Rendimiento:** el rendimiento mejoró..."). Una entrada en negrita terminada en punto que añade detalle nuevo sí vale.
17. Títulos en minúsculas de frase (solo mayúscula inicial), nunca Title Case.
18. Sin emojis decorativos en títulos ni viñetas.
19. Comillas rectas (`"..."`) en texto técnico.
20. Sin frases de chatbot ("¡Espero que te sirva!", "Si necesitas algo más, dímelo", "I hope this helps!", "Let me know if...").
22. Sin aperturas aduladoras ni de cortesía ("¡Excelente pregunta!", "¡Claro!"). Responde directamente.
23. Corta relleno y calcos: "con el fin de" -> "para", "debido al hecho de que" -> "porque", "in order to" -> "to"; borra "es importante señalar que" / "it is important to note that"; evita "jugar un rol", "hacer sentido", "aplicar para".
24. Como mucho un matiz de duda ("puede" / "may").
25. Sin conclusiones genéricas. Da planes o hechos concretos.
26. Sin sustantivos metáfora abstractos: `substrate`, `wedge`, `vector`, `nexus`, `primitive`, `harness`, `surface`, `scaffolding`, `paradigm`, `ratchet`, `north star`, `flywheel` (ni sus calcos en español). Usa la palabra concreta.
27. Di qué hace, no cómo se siente. Nombra el mecanismo o el número. Borra cualquier frase que pudiera pegarse igual en la doc de otro proyecto.
28. Una idea por frase. Divide cualquier frase que obligue a releer.
29. Voz activa. Nombra al actor salvo que sea irrelevante o desconocido.
30. Corta adverbios o usa un verbo más fuerte. Da la cifra.
31. Usa la palabra simple: "usar" (no "utilizar" ni "aprovechar" como muletilla); en inglés "use" (no "utilize" ni "leverage").
32. Sin metáforas, aforismos, código personificado ni verbos figurados cuando exista una frase literal.
33. Escribe frases completas con sus artículos y verbos. Evita telegráficos con flechas y abreviaturas en prosa continua.

## Comprobación determinista
Para validar archivos Markdown antes de cerrar o commitear:

```bash
python3 scripts/check_slop.py <archivo.md>
```

---
Adaptada a ES/EN de [pstack/skills/unslop](https://github.com/cursor/plugins/blob/main/pstack/skills/unslop/SKILL.md) de Lauren Tan (`poteto`), licencia MIT (ver [LICENSE](LICENSE)). En tareas con `polaper-mode`, el formato de salida lo marca la sección TDAH de `polaper-mode` y esta skill limpia la prosa.
