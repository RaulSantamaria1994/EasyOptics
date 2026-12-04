# Política de licencias

Este análisis no constituye asesoramiento jurídico.

Este documento fija la licencia del proyecto y los criterios para aceptar las licencias de las dependencias, los modelos y los datos. El análisis jurídico de las fuentes del corpus y de los catálogos está en [COPYRIGHT.md](COPYRIGHT.md), y su inventario en [DATA-SOURCES.md](DATA-SOURCES.md).

## 1. Licencia del proyecto

- El repositorio se publica con licencia MIT ([LICENSE](../../LICENSE)).
- La licencia MIT cubre el código y la documentación del repositorio. **No cubre** el corpus, los catálogos ni ningún dato de terceros, que no están en el repositorio ([ADR 0011](../adr/0011-data-storage-location.md)) y se rigen por sus propias licencias.
- [NOTICE](../../NOTICE) recoge las atribuciones de terceros.

## 2. Política por tipo de componente

La política la aprobó el humano en la issue #25.

| Decisión | Licencias | Qué se hace |
|---|---|---|
| Se aceptan | Permisivas: MIT, BSD y Apache-2.0 | Se pueden añadir sin más trámite |
| Requieren revisión | Copyleft (GPL, LGPL, AGPL y MPL) y pesos de modelos con restricciones de uso | El humano las revisa en el ADR o en el PR que las introduce, que justifica por qué son compatibles |
| Se rechazan | Cualquier componente sin licencia | No se añade |

Cualquier licencia que no aparezca en la tabla sigue el camino de «Requieren revisión».

### 2.1 Dependencias de código

Se aplica la tabla a cada dependencia directa. La lista de dependencias y sus licencias se obtendrá del SBOM, que es un entregable de F2 ([ROADMAP.md](../../ROADMAP.md)).

### 2.2 Modelos locales: LLM, embeddings y reranker

De momento, los tres modelos se ejecutan en local ([ADR 0006](../adr/0006-llm-provider-abstraction.md), decisión provisional). Los pesos de un modelo pueden tener licencia propia con restricciones de uso, por ejemplo comercial o por número de usuarios. El ADR que elija cada modelo (el de F4 para el LLM, el [ADR 0003](../adr/0003-multilingual-embedding-model.md) y el [ADR 0004](../adr/0004-hybrid-search-with-reranker.md)) registra su licencia y la clasifica con la tabla. El entorno de ejecución local es una dependencia de código y sigue la sección 2.1.

### 2.3 Proveedor de LLM y modelos por API

Esta sección se aplica si se pasa a un proveedor externo. Al elegirlo, su ADR registra:
- sus términos de uso aplicables al uso previsto, incluido el uso profesional;
- quién tiene los derechos sobre las salidas;
- si el proveedor usa las entradas para entrenar sus modelos;
- sus condiciones de protección de datos (CMP-012 y CMP-013 de [DPIA.md](DPIA.md)).

### 2.4 Datos

Las licencias de las fuentes del corpus y de los catálogos no siguen esta tabla, sino el análisis de [COPYRIGHT.md](COPYRIGHT.md) y el procedimiento de [DATA-SOURCES.md](DATA-SOURCES.md).

## 3. Verificación

- **Hasta F2:** revisión humana de cada PR que añada un componente.
- **Desde F2:** la comprobación de licencias se automatiza a partir del SBOM. La herramienta se elige en F2: pip-audit, que está en la lista de checks de F2, busca vulnerabilidades, no licencias.

## 4. Requisitos

- **CMP-023.** Toda dependencia de código y todo modelo se clasifican con la tabla de la sección 2 antes de añadirse. Los que requieren revisión solo entran con la aprobación del humano en su ADR o en su PR, y los que no tienen licencia no entran.

## 5. Documentos relacionados

- [Análisis de derechos de autor y de bases de datos](COPYRIGHT.md).
- [Inventario de fuentes de datos](DATA-SOURCES.md).
- [NOTICE](../../NOTICE).
- [LICENSE](../../LICENSE).
