# 005. Búsqueda en catálogos

- **Fase:** F6 ([milestone F6 Catálogos](https://github.com/RaulSantamaria1994/EasyOptics/milestone/7)).
- **Estado del documento:** Aprobado.

## Objetivo

Permitir la búsqueda paramétrica en catálogos de productos ópticos guardados en SQL, con un modelo que admita categorías nuevas sin cambiar la arquitectura. Es el objetivo de F6 en [ROADMAP.md](../../ROADMAP.md) y la segunda función de CMP-002 ([INTENDED-PURPOSE.md](../INTENDED-PURPOSE.md)): devolver todos los productos cuyos parámetros publicados incluyen los valores consultados, sin ordenarlos por idoneidad para una persona ni seleccionar uno.

El alcance lo confirmó el humano en la issue #49:

- **Sin router en F6.** Igual que en [004](004-guideline-qa.md), un caso de uso de catálogo deja que el LLM rellene los argumentos de la única herramienta de catálogo, detrás del mismo endpoint y del mismo esquema de respuesta. Así las preguntas `catalog` se miden de extremo a extremo en F6. Mientras no hay router, la petición lleva un campo temporal que elige la función, con guías por defecto, y la evaluación lo rellena con la herramienta esperada de cada pregunta. En F7 el router sustituye ese campo y el campo se retira (006, decisión del humano en #51).
- **Lista de productos.** La lista sale tal cual de la herramienta, de forma estructurada, con la fuente y la versión de catálogo de cada producto. El LLM solo rellena los argumentos: no la reescribe ni la ordena.
- **Revisión.** El estado «Correcto» o «Corregido» de la hoja solo decide qué filas entran. Todas entran en `staging`, pasan la validación y el experto revisa con los comandos de la CLI de [002](002-source-ingestion.md) los rangos ya convertidos antes de publicarlos.
- **Fabricantes y hojas.** El agente prepara las entradas `catalog` de cada fabricante en el manifiesto y el humano confirma sus condiciones de uso. El humano documenta los nombres de las columnas de cada hoja, sin datos, en la issue de revisión de este documento al empezar F6.

## Requisitos que cubre

| ID | Qué cubre esta funcionalidad |
|---|---|
| NFR-001 | Esquema e índices para 10 000 productos publicados ([DATA-MODEL.md](../DATA-MODEL.md)). La medición es de las pruebas de carga de 008 |
| NFR-002 | Esquema e índices para 1 000 000 de filas de disponibilidad. La medición es de 008 |
| NFR-005 | La evaluación mide la latencia p95 de la búsqueda sin LLM frente al objetivo de 200 ms. Con el volumen de NFR-001 y NFR-002 la mide 008 |
| SEC-004 | La búsqueda usa el usuario de base de datos de solo lectura creado en [001](001-project-foundations.md). Solo el importador usa el de escritura |
| CMP-002 | La función de búsqueda paramétrica en catálogos. La de guías es de 004 |
| CMP-021 | Las condiciones de uso de cada fabricante se revisan y se registran antes de compilar sus datos, y cada fila guarda su fuente ([COPYRIGHT.md](../compliance/COPYRIGHT.md), sección 8) |

## Historias de usuario

### HU-005-01. Modelar el catálogo de forma extensible

Como mantenedor, quiero un núcleo común de producto, una tabla tipada por categoría y un registro de atributos para añadir categorías sin cambiar la arquitectura ([ADR 0007](../adr/0007-extensible-catalog-model.md), artículo XIII).

**Criterios de aceptación:**

- [ ] Existen las entidades del catálogo de [DATA-MODEL.md](../DATA-MODEL.md), con los estados de revisión y la vigencia.
- [ ] `extra_attributes` se valida contra el esquema de la categoría en la importación.
- [ ] Un test compara el registro de atributos con las columnas reales de cada tabla tipada.
- [ ] Existen los índices de filtros del catálogo de [DATA-MODEL.md](../DATA-MODEL.md).

### HU-005-02. Guardar la disponibilidad como rangos estructurados

Como mantenedor, quiero guardar la disponibilidad en bloques y filas con `desde`, `hasta` y `paso` en `numeric` para responder si un valor concreto está disponible ([ADR 0008](../adr/0008-structured-power-ranges.md)).

**Criterios de aceptación:**

- [ ] Existen `availability_block` y `availability_range` con su índice B-tree sobre parámetro, `desde` y `hasta`.
- [ ] Un producto cumple si existe un bloque en el que todos los parámetros pedidos caen en su rango y coinciden con el paso.
- [ ] Hay tests con rangos de varios tramos, valores únicos y combinaciones tóricas.

### HU-005-03. Registrar los fabricantes como fuentes

Como mantenedor, quiero registrar cada fabricante del que se compilan datos como fuente `catalog`, con sus condiciones de uso revisadas, para no compilar datos que no se pueden usar (CMP-021).

**Criterios de aceptación:**

- [ ] Cada fabricante tiene su entrada en el manifiesto con `kind: catalog`, su mercado y su fecha de vigencia ([DATA-SOURCES.md](../compliance/DATA-SOURCES.md), sección 2).
- [ ] El humano confirma las condiciones de uso de cada fabricante.
- [ ] Si las condiciones prohíben la extracción y no hay permiso, ese fabricante no se carga.

### HU-005-04. Importar con un importador genérico

Como mantenedor, quiero un importador que valide cada categoría con su esquema y cargue de forma incremental e idempotente para que una categoría nueva no exija un importador nuevo ([ADR 0007](../adr/0007-extensible-catalog-model.md), [ADR 0009](../adr/0009-incremental-idempotent-ingestion.md)).

**Criterios de aceptación:**

- [ ] El importador lee el registro de atributos, no código propio de cada categoría.
- [ ] Aplica las comprobaciones de calidad de [DATA-MODEL.md](../DATA-MODEL.md) y las propias de la categoría. Una carga que no las pasa se queda en `staging`.
- [ ] Solo importa las filas en estado «Correcto» o «Corregido».
- [ ] Cada carga es una versión de catálogo nueva. Una segunda carga sin cambios no modifica nada.
- [ ] Cada producto guarda su fuente.

### HU-005-05. Convertir y revisar los rangos

Como experto revisor, quiero que los rangos de texto se conviertan a filas estructuradas y revisarlos antes de publicarlos para que un rango mal convertido no dé resultados erróneos ([ADR 0008](../adr/0008-structured-power-ranges.md)).

**Criterios de aceptación:**

- [ ] El parser convierte los formatos de texto que se fijen en la fase y rechaza, señalándolos, los que no reconoce.
- [ ] Los rangos convertidos pasan la validación y el experto los revisa y publica con la CLI de [002](002-source-ingestion.md).
- [ ] No se publica nada sin revisar.

### HU-005-06. Cargar los primeros catálogos

Como mantenedor, quiero cargar las hojas «Catálogo de lentes de contacto» y «Catálogo de lentes oftálmicas» para tener las primeras categorías publicadas (entregable de F6).

**Criterios de aceptación:**

- [ ] Las categorías de lentes de contacto y de lentes oftálmicas tienen su esquema de atributos, con la fuente de cada atributo ([DATA-MODEL.md](../DATA-MODEL.md), cómo se añade una categoría nueva).
- [ ] Las cargas están publicadas con sus rangos estructurados (criterio de salida de F6).
- [ ] Las hojas y las cargas completas no están en git ([ADR 0011](../adr/0011-data-storage-location.md)).

### HU-005-07. Buscar con una sola herramienta

Como óptico-optometrista, quiero buscar productos por sus parámetros y recibir todos los que cumplen, con su fuente, para consultar el catálogo sin que el sistema elija por mí (CMP-002, [ADR 0005](../adr/0005-sql-catalog-with-tool-calling.md)).

**Criterios de aceptación:**

- [ ] Una sola herramienta sirve para todas las categorías.
- [ ] El LLM solo rellena los argumentos. Se validan con Pydantic contra el registro de atributos y la consulta se construye parametrizada (artículo IV). Un argumento inválido se rechaza antes de llegar a la base de datos.
- [ ] Hay tests con argumentos maliciosos (T-05).
- [ ] Solo se consultan productos publicados y vigentes, salvo que se pida otra versión, con el usuario de solo lectura (SEC-004).
- [ ] La respuesta lista todos los productos que cumplen tal como los devuelve la herramienta, con su fuente y su versión de catálogo, sin ordenarlos por idoneidad.
- [ ] Si el esquema no puede expresar la pregunta, el sistema se abstiene.
- [ ] La respuesta usa el mismo endpoint y el mismo esquema que [004](004-guideline-qa.md), con el aviso, el tipo y la marca de IA.
- [ ] Un campo temporal de la petición elige entre guías y catálogo, con guías por defecto, hasta que el router lo sustituya en F7.

### HU-005-08. Añadir una categoría sin tocar la herramienta

Como mantenedor, quiero comprobar que una categoría nueva solo necesita datos y esquemas para que el catálogo pueda crecer (criterio de salida de F6).

**Criterios de aceptación:**

- [ ] Un test añade una categoría de prueba y la busca sin modificar la herramienta ni el caso de uso.

### HU-005-09. Medir la búsqueda en catálogos

Como experto revisor, quiero preguntas `catalog` validadas y su métrica en la línea base para medir la exactitud del catálogo ([EVALUATION.md](../EVALUATION.md), [003](003-evaluation.md)).

**Criterios de aceptación:**

- [ ] Cada categoría cargada tiene preguntas `catalog` con los productos esperados y la versión del catálogo, validadas por el experto.
- [ ] La exactitud del catálogo y la latencia de la búsqueda entran en la línea base en un PR que lo dice expresamente (NFR-009).

## Decisiones que se toman en la fase

- Esquema de atributos de lentes de contacto y de lentes oftálmicas, con la fuente de cada atributo.
- Formato de entrada del importador.
- Formatos de texto de rango que reconoce el parser.
- Columna `numrange` generada con índice GiST, si las pruebas lo justifican ([ADR 0008](../adr/0008-structured-power-ranges.md), F6 o F9).
- Índices de las columnas filtrables de cada tabla tipada.
- Esquema de los argumentos de la herramienta y su definición para el LLM.

## Issues

Se crean en GitHub al empezar F6, en su milestone.

| # | Título (inglés) | Tipo | Alcance | Historias | Depende de |
|---|---|---|---|---|---|
| 1 | Review feature document 005 at the start of F6 | docs | Revisar este documento con lo aprendido en F5 y pasarlo a «Actualizado al empezar la fase». El humano documenta los nombres de las columnas de cada hoja | Todas | — |
| 2 | Add catalog core tables and attribute registry | feat | Migración de fabricante, familia, categoría, registro de atributos, mercado, versión de catálogo y producto, con índices y test del registro | HU-005-01 | 1 |
| 3 | Add availability blocks and ranges | feat | Migración de la disponibilidad, consulta por valor y paso, y tests de tramos y combinaciones tóricas | HU-005-02 | 2 |
| 4 | Register manufacturer sources in the manifest | chore | Entradas `catalog` preparadas por el agente y condiciones de uso confirmadas por el humano | HU-005-03 | 1 |
| 5 | Add contact lens category schema | feat | Esquema, tabla tipada y registro de atributos de lentes de contacto | HU-005-06 | 2 |
| 6 | Add spectacle lens category schema | feat | Esquema, tabla tipada y registro de atributos de lentes oftálmicas | HU-005-06 | 2 |
| 7 | Add range text parser | feat | Conversión de los formatos de texto a bloques y filas, con rechazo señalado de los no reconocidos | HU-005-05 | 3 |
| 8 | Add generic catalog importer | feat | Importador guiado por el registro, filtro de filas por estado, validación e idempotencia | HU-005-04 | 3, 7 |
| 9 | Extend review commands to catalog data | feat | Comandos de la CLI de 002 para revisar y publicar productos y rangos | HU-005-05 | 8 |
| 10 | Load the contact lens catalog | chore | Primera carga, validación y revisión del experto | HU-005-06 | 4, 5, 9 |
| 11 | Load the spectacle lens catalog | chore | Ídem para lentes oftálmicas | HU-005-06 | 4, 6, 9 |
| 12 | Add catalog search tool | feat | Herramienta única con argumentos validados, consulta parametrizada, usuario de solo lectura y tests maliciosos | HU-005-07 | 3, 5, 6 |
| 13 | Add catalog search use case to the endpoint | feat | Tool calling con la herramienta de catálogo, lista estructurada y abstención, en el endpoint de 004, y campo temporal de la petición que elige la función | HU-005-07 | 12 |
| 14 | Add test category extensibility test | test | Test que añade una categoría de prueba sin tocar la herramienta | HU-005-08 | 12 |
| 15 | Add catalog questions and baseline | test | Preguntas `catalog` validadas y métricas de catálogo en la línea base | HU-005-09 | 10, 11, 13 |
| 16 | Document catalog commands | docs | Importación y revisión del catálogo en [COMMANDS.md](../COMMANDS.md) | HU-005-04, HU-005-05 | 9 |
| 17 | Close phase F6 in roadmap | docs | Comprobar el criterio de salida de F6 y actualizar ROADMAP.md | Todas | 14, 15, 16 |

## Fuera de alcance

- Router que elige entre guías y catálogos: 006, en F7.
- Ordenar o recomendar productos para una persona: cambiaría la finalidad (CMP-007 b).
- Categorías distintas de lentes de contacto y lentes oftálmicas, salvo la de prueba.
- Pruebas de carga con el volumen de NFR-001 y NFR-002: 008, en F9.
- Fichas técnicas de fabricantes como documentos del corpus: siguen la ingesta de [002](002-source-ingestion.md).
