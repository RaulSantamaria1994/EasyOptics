---
status: rejected
date: 2026-12-09
decision-makers: RaulSantamaria1994
---

# Combinar búsqueda léxica y vectorial con un reranker

## Contexto y problema

Las preguntas de los profesionales mezclan conceptos (síntomas, mecanismos, recomendaciones) con términos exactos (siglas, nombres de pruebas, nombres comerciales, valores). La búsqueda vectorial capta bien los conceptos, pero puede fallar con los términos exactos. La búsqueda léxica hace lo contrario. Hay que decidir la estrategia de recuperación.

## Factores de decisión

- Recall de los fragmentos relevantes, incluidos los que contienen términos exactos.
- Precisión de los primeros resultados, que son los que llegan al LLM y se citan.
- Latencia dentro de NFR-006 ([DATA-MODEL.md](../DATA-MODEL.md)).
- Que todo pueda hacerse dentro de PostgreSQL ([ADR 0001](0001-pgvector-over-dedicated-vector-db.md)).
- Resultado frente a la línea base (artículo III de la [constitución](../CONSTITUTION.md)).

## Opciones consideradas

- Búsqueda híbrida (vectorial con pgvector más léxica con la búsqueda de texto completo de PostgreSQL), fusión de rankings y reranker.
- Solo búsqueda vectorial.
- Búsqueda híbrida sin reranker.
- Búsqueda vectorial con reranker, sin búsqueda léxica. Se añadió al medir en F5 (#177, #178).

## Decisión

Se propuso la **búsqueda híbrida con reranker**. Tras medirla en F5 se **rechaza**, y se mantiene la **búsqueda solo vectorial** con el índice HNSW del modelo activo ([DATA-MODEL.md](../DATA-MODEL.md)). Lo decidió el humano en #178.

- **Ninguna variante híbrida, con o sin reranker, alcanza a la vectorial.** Todas empeoran las preguntas en español, sea cual sea el tratamiento léxico de la pregunta.
- **La única variante que mejora sin regresión** es la vectorial con reranker, 20 candidatos e instrucción del dominio (variante 8 de la tabla). Pero:
  - su p95 es de 972 ms, frente al límite de 1 s de NFR-006, sin margen para la generación;
  - su instrucción y su número de candidatos se eligieron con el mismo dataset con el que se evalúa, después de ver que otras configuraciones no mejoraban, y la ganancia es de 3 preguntas de 84.
- **Lo construido se mantiene como variantes evaluables, desactivadas por defecto**, con `easyoptics-eval run --retrieval lexical|hybrid` y `--rerank` ([COMMANDS.md](../COMMANDS.md)):
  - la búsqueda léxica (#174);
  - la fusión RRF (#176);
  - el reranker local (#177, [ADR 0012](0012-local-model-runtime-and-models.md), anexo).
- **Se vuelve a estudiar** cuando el dataset tenga más preguntas o una parte reservada que no se use para ajustar parámetros.

### Medición (#178)

`easyoptics-eval run --repetitions 5`, *k* = 5, con las 84 preguntas `guides` y el mismo corpus (42 fuentes, 5076 fragmentos). Las 11 variantes son consistentes entre las 5 repeticiones. Todas las latencias se midieron con la conexión a Ollama reutilizada (#192).

- **Componentes:**
  - búsqueda léxica con la configuración de la pregunta indicada (`spanish` por defecto, #174);
  - fusión con Reciprocal Rank Fusion, *k* = 60 y 50 candidatos por búsqueda (#176);
  - reranker `Qwen3-Reranker-0.6B` con N candidatos (#177).
- **Símbolos:** ↓ indica que el idioma baja frente a la línea base; = que la iguala.

| # | Variante | Aciertos | recall@5 | `en` | `es` | p95 |
|---|---|---|---|---|---|---|
| 1 | **Vectorial (línea base, elegida)** | **69** | **0,8214** | **0,8333** | **0,8095** | **23 ms** |
| 2 | Híbrida 1:1, léxica `spanish` | 56 | 0,6667 | 0,6667 | 0,6667 ↓ | 114 ms |
| 3 | Híbrida, peso léxico 0,5 | 60 | 0,7143 | 0,7143 | 0,7143 ↓ | 114 ms |
| 4 | Híbrida 1:1, léxica `english` | 56 | 0,6667 | 0,8333 | 0,5000 ↓ | 115 ms |
| 5 | Híbrida 1:1, léxica `simple` | 51 | 0,6071 | 0,6905 | 0,5238 ↓ | 117 ms |
| 6 | Vectorial + reranker, N = 10, instrucción del dominio | 70 | 0,8333 | 0,8810 | 0,7857 ↓ | 490 ms |
| 7 | Vectorial + reranker, N = 10, instrucción oficial | 69 | 0,8214 | 0,8810 | 0,7619 ↓ | 499 ms |
| 8 | Vectorial + reranker, N = 20, instrucción del dominio | 72 | 0,8571 | 0,9048 | 0,8095 = | 972 ms |
| 9 | Híbrida 1:1 + reranker, N = 10 | 62 | 0,7381 | 0,7619 | 0,7143 ↓ | 571 ms |
| 10 | Híbrida, peso léxico 0,5, + reranker, N = 10 | 63 | 0,7500 | 0,8095 | 0,6905 ↓ | 570 ms |
| 11 | Híbrida 1:1, léxica `english`, + reranker, N = 10 | 67 | 0,7976 | 0,8810 | 0,7143 ↓ | 702 ms |

- **Exactitud de las citas:** todavía no se puede medir, porque necesita respuestas generadas (F5, issues 8 y 9). Se comprueba con su línea base (#184); si contradijera esta decisión, el ADR se revisa.
- **Tratamiento de las preguntas en español en la búsqueda léxica** (#174): las tres configuraciones (`spanish`, `english` y `simple`) quedan por debajo de la vectorial dentro de la híbrida. Como la híbrida no se usa, se mantiene `spanish` por defecto solo para las variantes evaluables.

### Consecuencias

- **Bueno:**
  - la recuperación sigue siendo la más sencilla y la más rápida (p95 de 23 ms);
  - las variantes descartadas siguen disponibles para volver a medirlas.
- **Malo:**
  - no se aprovecha la búsqueda léxica para siglas y términos exactos;
  - no se aprovecha la mejora del reranker en inglés.

### Confirmación

- Comparación de las variantes en #178, con los datos de la tabla.
- Exactitud de las citas en la línea base de respuestas (#184).

## Pros y contras de las opciones

### Híbrida con reranker

- Bueno: era la que más opciones tenía de mejorar la precisión de los primeros resultados.
- Malo: es la más compleja y la más lenta. En este corpus empeora el español en todas las configuraciones medidas.

### Solo vectorial (elegida)

- Bueno: es la más sencilla y la más rápida, y la que mejor resultado da en español.
- Malo: puede fallar con siglas y términos exactos.

### Híbrida sin reranker

- Bueno: poco coste añadido.
- Malo: en este corpus empeora el top 5 frente a la vectorial (entre 0,6071 y 0,7143).

### Vectorial con reranker

- Bueno: con 20 candidatos mejora sin regresión (0,8571).
- Malo: la latencia queda al límite de NFR-006, y la configuración se eligió con el mismo dataset con el que se evalúa.
