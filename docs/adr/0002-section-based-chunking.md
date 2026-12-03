---
status: proposed
date: 2026-12-03
decision-makers: RaulSantamaria1994
---

# Dividir los documentos en fragmentos por secciones

## Contexto y problema

Las respuestas sobre guías clínicas tienen que citar documento, sección y página (artículo II de la [constitución](../CONSTITUTION.md)). Las guías y fichas técnicas tienen estructura de secciones, tablas y, a veces, varias columnas. Hay que decidir cómo dividir cada documento en fragmentos para la recuperación.

## Factores de decisión

- Cada fragmento debe conservar su documento, su sección y sus páginas para poder citarse.
- Los fragmentos deben ser coherentes en significado, sin cortar una recomendación ni una tabla a la mitad.
- La calidad de la extracción de PDF es un riesgo conocido (R7 en [ROADMAP.md](../../ROADMAP.md)).
- La elección debe validarse con la evaluación (artículo III).

## Opciones consideradas

- Chunking por secciones del documento, con subdivisión de las secciones largas.
- Chunking de tamaño fijo con solapamiento.
- Chunking semántico basado en embeddings.

## Decisión

Se propone el **chunking por secciones**. Cada fragmento pertenece a una sola sección y guarda la ruta de encabezados y el rango de páginas. Las secciones que superan un tamaño máximo se subdividen sin salir de la sección.

Quedan pendientes de la evaluación (F4) el tamaño máximo, el solapamiento y el tratamiento de las tablas. Por eso el estado es «Propuesto».

### Consecuencias

- Bueno: las citas de sección y página salen directamente del fragmento.
- Malo: depende de detectar bien los encabezados en cada PDF. Los loaders de F3 tienen que extraer la estructura, no solo el texto.

### Confirmación

- Métricas de recuperación (recall@k y MRR) y exactitud de las citas por fuente en F4 y F5.
- Pasa a «Aceptado» cuando la evaluación fije los parámetros.

## Pros y contras de las opciones

### Por secciones

- Bueno: los fragmentos coinciden con la estructura que cita el profesional.
- Malo: necesita una extracción estructural fiable.

### Tamaño fijo con solapamiento

- Bueno: es sencillo y no depende de la estructura.
- Malo: corta secciones y tablas, y complica la cita de la sección.

### Semántico

- Bueno: los fragmentos son coherentes en significado.
- Malo: añade coste y no garantiza que los límites coincidan con las secciones que se citan.
