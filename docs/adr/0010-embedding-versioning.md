---
status: accepted
date: 2026-12-03
decision-makers: RaulSantamaria1994
---

# Versionar los embeddings por modelo para poder reindexar por partes

## Contexto y problema

El modelo de embeddings se elegirá en F4 ([ADR 0003](0003-multilingual-embedding-model.md)) y puede cambiar después. Los vectores de modelos distintos no son comparables y pueden tener dimensiones distintas. Hay que poder cambiar de modelo reindexando por partes, sin parar el servicio.

## Factores de decisión

- Cada fragmento debe saber con qué modelo y versión se generó su vector.
- Durante una migración pueden convivir vectores de dos modelos.
- pgvector solo indexa filas con el mismo número de dimensiones. Para guardar dimensiones distintas en una columna `vector` sin dimensión, hay que crear índices de expresión y parciales por modelo ([README de pgvector](https://github.com/pgvector/pgvector), sección «Can I store vectors with different dimensions in the same column?», consultado el 2026-12-03).

## Opciones consideradas

- A. Tabla `chunk_embedding` separada del fragmento, con clave `(chunk_id, embedding_model_id)` y un índice HNSW parcial por modelo.
- B. Columna de vector dentro de la tabla de fragmentos, que se sobrescribe al cambiar de modelo.

## Decisión

Se elige la **opción A**:

- **Registro de modelos** (`embedding_model`): identificador, proveedor, nombre, versión, dimensión y estado (`active`, `building` o `retired`).
- **Tabla `chunk_embedding`:** `chunk_id`, `embedding_model_id`, el vector, el hash del contenido del fragmento usado y la fecha de generación.
- **Índices:** un índice HNSW por modelo, de expresión y parcial (`WHERE embedding_model_id = …`), como indica la documentación de pgvector.
- **Recuperación:** solo usa el modelo `active`. Un modelo nuevo se rellena en estado `building`, se evalúa y, si no hay regresión (artículo III de la [constitución](../CONSTITUTION.md)), pasa a `active`. Después se retira el anterior.

### Consecuencias

- Bueno: se puede cambiar de modelo sin parar el servicio y midiendo antes.
- Bueno: se sabe exactamente qué vector se generó con qué modelo.
- Malo: durante una migración el almacenamiento se duplica.

### Confirmación

- Test en F3 y F5 que comprueba que la recuperación solo usa vectores del modelo activo.
- La evaluación compara los dos modelos antes de activar el nuevo.

## Pros y contras de las opciones

### A. Tabla separada por modelo

- Bueno: los modelos conviven y se reindexa por partes.
- Malo: un JOIN más en la recuperación.

### B. Columna en el fragmento

- Bueno: es lo más simple.
- Malo: cambiar de modelo obliga a sobrescribir todo de golpe, sin poder comparar ni volver atrás.
