---
status: accepted
date: 2026-12-03
decision-makers: RaulSantamaria1994
---

# Usar pgvector en PostgreSQL en lugar de una base de datos vectorial dedicada

## Contexto y problema

EasyOptics necesita búsqueda por similitud vectorial sobre los fragmentos del corpus y consultas relacionales exactas sobre los catálogos. Además, la búsqueda vectorial debe filtrarse por metadatos como fuente, mercado, vigencia y estado de revisión (artículo XIII de la [constitución](../CONSTITUTION.md)). Hay que decidir dónde guardar los vectores.

## Factores de decisión

- El stack del proyecto ya fija PostgreSQL 16 con pgvector.
- Los filtros de metadatos se deben aplicar antes o durante la búsqueda vectorial, no después.
- Conviene tener una sola base de datos que operar, respaldar y migrar con Alembic.
- Es un proyecto personal, así que importa que cueste poco operarlo.

## Opciones consideradas

- pgvector en la misma instancia de PostgreSQL.
- Una base de datos vectorial dedicada, junto a PostgreSQL para el catálogo.

## Decisión

Se elige **pgvector en PostgreSQL**.

### Consecuencias

- Bueno: catálogo, corpus, metadatos y vectores viven en una base de datos con transacciones y migraciones comunes.
- Bueno: los filtros de metadatos son SQL normal en la misma consulta que la búsqueda vectorial. pgvector, desde la versión 0.8.0, ofrece escaneos iterativos del índice para que una consulta filtrada no devuelva menos resultados de los pedidos ([README de pgvector](https://github.com/pgvector/pgvector), sección «Iterative Index Scans», consultado el 2026-12-03).
- Malo: el rendimiento a gran escala depende de afinar los índices HNSW y PostgreSQL. Se comprueba con las pruebas de carga de F9 contra los NFR de [DATA-MODEL.md](../DATA-MODEL.md).

### Confirmación

- Pruebas de carga de F9 contra NFR-004 y NFR-006.
- Revisión humana de las migraciones.

## Pros y contras de las opciones

### pgvector

- Bueno: ya está en el stack y no añade otro servicio.
- Bueno: se puede combinar con la búsqueda de texto completo de PostgreSQL para la búsqueda híbrida ([ADR 0004](0004-hybrid-search-with-reranker.md)).
- Malo: su rendimiento a gran escala no está comprobado para este proyecto.

### Base de datos vectorial dedicada

- Bueno: está especializada en búsqueda vectorial.
- Malo: hay dos sistemas que sincronizar, con riesgo de que metadatos y vectores no coincidan.
- Malo: añade operación y coste sin una necesidad demostrada (YAGNI).
