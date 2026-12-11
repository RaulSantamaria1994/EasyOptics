---
status: accepted
date: 2026-12-08
decision-makers: RaulSantamaria1994
---

# Dividir los documentos en fragmentos por secciones

## Contexto y problema

Las respuestas sobre guías clínicas tienen que citar documento, sección y página (artículo II de la [constitución](../CONSTITUTION.md)). Las guías y fichas técnicas tienen estructura de secciones, tablas y, a veces, varias columnas. Hay que decidir cómo dividir cada documento en fragmentos para la recuperación, así como fijar el tamaño máximo, el solapamiento y el tratamiento de las tablas.

## Factores de decisión

- Cada fragmento debe conservar su documento, su sección y sus páginas para poder citarse.
- Los fragmentos deben ser coherentes en significado, sin cortar una recomendación ni una tabla a la mitad.
- La calidad de la extracción de PDF es un riesgo conocido (R7 en [ROADMAP.md](../../ROADMAP.md)).
- La elección debe validarse con la evaluación sobre el dataset dorado y el corpus real (artículo III, issue #140).

## Opciones consideradas

- Chunking por secciones del documento, con subdivisión de las secciones largas (`SectionChunker`).
- Chunking de tamaño fijo con solapamiento.
- Chunking semántico basado en embeddings.

Para `ChunkingConfig`, se compararon en la issue #140 con el modelo `bge-m3:567m` (`OllamaEmbeddingModel` local, `top_k=5`) sobre los **42 PDFs** del corpus y las **84 preguntas `guides` validadas** (`42 es` + `42 en`):

| `max_chars` | `overlap_chars` | `table_handling` | Fragmentos | Corpus (s) | p95 consulta (ms) | `recall@5` global | `MRR@5` global | `recall@5` ES | `recall@5` EN |
|---|---|---|---|---|---|---|---|---|---|
| 1000 | 150 | `keep_intact` | 7657 | 106.22 | 390.16 | 0.7262 | 0.5373 | 0.6905 | 0.7619 |
| **1500** | **200** | **`keep_intact`** | **5076** | **82.94** | **291.34** | **0.8214** | **0.5788** | **0.8095** | **0.8333** |
| 2000 | 250 | `keep_intact` | 3902 | 74.35 | 245.91 | 0.7500 | 0.5722 | 0.6905 | 0.8095 |
| 1500 | 200 | `separate` | 5076 | 83.14 | 293.12 | 0.8214 | 0.5788 | 0.8095 | 0.8333 |
| 1500 | 200 | `exclude` | 5076 | 83.31 | 289.89 | 0.8214 | 0.5788 | 0.8095 | 0.8333 |

## Decisión

Se confirma el **chunking por secciones** y se fijan los parámetros de `ChunkingConfig` confirmados por el humano en la issue #140:

- **Tamaño máximo (`max_chars`):** `1500` caracteres.
- **Solapamiento (`overlap_chars`):** `200` caracteres entre fragmentos consecutivos de una misma sección larga.
- **Tratamiento de tablas (`table_handling`):** `keep_intact` (`TableHandling.KEEP_INTACT`).

Cada fragmento pertenece a una sola sección y conserva su `section_path` y el rango `page_start`–`page_end` de las páginas en las que está su propio texto, no el de toda la sección (corregido en #204). La extracción es determinista: pdfminer.six 20260107 desempataba por dirección de memoria las cajas de texto equidistantes, y `infrastructure/pdf_layout.py` desempata por orden de creación (#206, pdfminer/pdfminer.six#1308). Las secciones que superan `1500` caracteres se subdividen buscando límites naturales de salto de párrafo u oración con `200` caracteres de solapamiento sin cruzar entre secciones.

En la evaluación sobre los 42 PDFs actuales, `1500 / 200` logra el mejor equilibrio y la mayor recuperación tanto global (`recall@5 = 0.8214`, `MRR@5 = 0.5788`) como en consultas cruzadas en español (`recall@5 = 0.8095`), superando en +9.5 puntos a `1000 / 150` y en +7.1 puntos a `2000 / 250`. Como `PdfMinerLoader` extrae las tablas de estos PDFs integradas en el texto de la sección (`ExtractedSection.tables` vacío), `keep_intact`, `separate` y `exclude` generan exactamente los mismos `5076` fragmentos sobre el corpus actual; se fija `keep_intact` para conservar tablas enteras cuando un loader futuro extraiga tablas estructuradas sin romper su integridad ni descartarlas.

Los parámetros elegidos coinciden con los valores provisionales definidos en [`src/easyoptics/domain/chunking.py`](../../src/easyoptics/domain/chunking.py), por lo que no requieren modificar código ni reingestar por cambio de esquema.

### Consecuencias

- **Bueno:** las citas de sección y página salen directamente de los metadatos del fragmento recuperado; el tamaño de `1500` caracteres entra con holgura dentro de los `8192` tokens de ventana del modelo elegido en el [ADR 0003](0003-multilingual-embedding-model.md) y mantiene latencia de consulta contenida (`p95 = 291.34 ms` en memoria); además no exige cambiar los valores por defecto ya implementados en código.
- **Malo:** depende de la detección de encabezados en cada PDF (riesgo R7, mitigado mapeando los `section_path` reales en el dataset dorado y revisable en F5 si se incorpora un extractor específico de tablas). En #205 la detección pasó a usar el estilo y la disposición de cada línea, no solo el tamaño de letra, y dejó de tomar como encabezados las líneas de autores, revistas y frases sueltas.

### Confirmación

- Validación cuantitativa ejecutada en la issue #140 (`HU-003-07`) con `bge-m3:567m` sobre los 42 PDFs y 84 preguntas `guides` validadas.
- Confirmación en condiciones reales sobre PostgreSQL/pgvector y registro de la primera línea base en la issue #142 (y exactitud de citas y *faithfulness* en F5).

## Pros y contras de las opciones

### Por secciones (`1500 / 200 / keep_intact`, elegida)

- **Bueno:** los fragmentos coinciden con la estructura que cita el profesional; `1500 / 200` maximiza `recall@5` y `MRR@5` sin fragmentar en exceso (`5076` frente a `7657` fragmentos).
- **Malo:** necesita una extracción estructural fiable por loader.

### Tamaño fijo con solapamiento

- **Bueno:** es sencillo y no depende de la estructura.
- **Malo:** corta secciones y tablas, y complica la cita de la sección.

### Semántico

- **Bueno:** los fragmentos son coherentes en significado.
- **Malo:** añade coste de embeddings por oración/límite y no garantiza que los cortes coincidan con las secciones citables.
