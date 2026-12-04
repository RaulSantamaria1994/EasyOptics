---
status: proposed
date: 2026-12-03
decision-makers: RaulSantamaria1994
---

# Usar un modelo de embeddings multilingüe elegido con la evaluación

## Contexto y problema

Los usuarios preguntan en español, pero las fuentes pueden estar en otro idioma, por ejemplo en inglés. El idioma de cada fuente se registra en el manifiesto ([DATA-SOURCES.md](../compliance/DATA-SOURCES.md)). La recuperación tiene que encontrar fragmentos relevantes aunque la pregunta y el documento estén en idiomas distintos. Hay que decidir qué modelo de embeddings usar.

## Factores de decisión

- Recuperación entre idiomas, al menos español e inglés.
- Licencia de los pesos o términos del proveedor compatibles con el proyecto (ver [LICENSING.md](../compliance/LICENSING.md)).
- Ejecución local o por API, según su coste y lo que implique para la protección de datos (ver [DPIA.md](../compliance/DPIA.md)).
- Dimensión del vector compatible con los índices de pgvector.
- Longitud de contexto suficiente para los fragmentos del [ADR 0002](0002-section-based-chunking.md).
- Resultado en la evaluación (artículo III).

## Opciones consideradas

- Un modelo multilingüe, elegido entre candidatos con la evaluación de F4.
- Un modelo solo en inglés, traduciendo las preguntas.
- Un modelo solo en inglés, sin traducción.

## Decisión

Se propone usar un **modelo de embeddings multilingüe** que se accede a través del puerto `EmbeddingModel`. Este ADR no fija un modelo concreto. La lista de candidatos y la elección se hacen en F4, comprobando cada criterio en la ficha oficial del modelo y midiendo con el dataset dorado. Por eso el estado es «Propuesto».

Por decisión del humano (#31), de momento el modelo se ejecuta en local ([ADR 0006](0006-llm-provider-abstraction.md), decisión provisional). Los candidatos deben poder ejecutarse así.

### Consecuencias

- Bueno: el modelo se puede cambiar sin tocar el resto del sistema, gracias al puerto y al versionado de embeddings ([ADR 0010](0010-embedding-versioning.md)).
- Malo: hasta F4 no se conoce la dimensión del vector ni el coste.

### Confirmación

- Métricas de recuperación en F4 sobre preguntas en español contra fuentes en inglés.
- Este ADR se actualiza con el modelo elegido, su licencia y su versión.

## Pros y contras de las opciones

### Multilingüe

- Bueno: recupera entre idiomas sin pasos intermedios.
- Malo: puede rendir menos que un modelo especializado en un solo idioma.

### Solo inglés con traducción de la pregunta

- Bueno: abre la puerta a modelos solo en inglés.
- Malo: añade una llamada, latencia y una fuente de error, la traducción de términos clínicos.

### Solo inglés sin traducción

- Malo: no cumple el requisito de preguntar en español.
