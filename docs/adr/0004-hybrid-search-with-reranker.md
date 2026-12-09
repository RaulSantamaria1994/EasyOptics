---
status: proposed
date: 2026-12-03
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

## Decisión

Se propone la **búsqueda híbrida con reranker**:

1. Búsqueda vectorial y búsqueda léxica, las dos con los mismos filtros de metadatos.
2. Fusión de los dos rankings.
3. Reordenación de los mejores candidatos con un modelo reranker detrás de un puerto propio.

El método de fusión, el número de candidatos y el modelo reranker se eligen en F5 midiendo frente a la línea base. El reranker se elige con los mismos criterios de licencia y ejecución que el [ADR 0003](0003-multilingual-embedding-model.md). Por eso el estado es «Propuesto».

### Consecuencias

- Bueno: combina la cobertura de conceptos y la de términos exactos.
- Malo: más latencia y más componentes. Hay que demostrar con la evaluación que la mejora compensa.

### Confirmación

- Comparación en F5 de solo vectorial, híbrida, e híbrida con reranker: recall@5, exactitud de las citas y latencia p95 ([EVALUATION.md](../EVALUATION.md), secciones 4 y 6; MRR se retiró en #171).
- Pasa a «Aceptado» solo si mejora sin regresión.

## Pros y contras de las opciones

### Híbrida con reranker

- Bueno: es la que más opciones tiene de mejorar la precisión de los primeros resultados.
- Malo: es la más compleja y la más lenta.

### Solo vectorial

- Bueno: es la más sencilla.
- Malo: puede fallar con siglas y términos exactos.

### Híbrida sin reranker

- Bueno: mejora el recall con poco coste.
- Malo: la fusión sola no reordena por relevancia fina.
