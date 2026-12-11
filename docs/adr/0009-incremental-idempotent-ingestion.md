---
status: accepted
date: 2026-12-03
decision-makers: RaulSantamaria1994
---

# Ingerir documentos y catálogos de forma incremental e idempotente, con staging y revisión

## Contexto y problema

El corpus y los catálogos crecerán y cambiarán: documentos nuevos, versiones nuevas de fichas, productos descatalogados. Reprocesarlo todo en cada carga es lento y caro, porque implica generar embeddings otra vez. Además, ningún dato debe publicarse sin validación y sin la revisión del experto. Hay que decidir el proceso de ingesta.

## Factores de decisión

- El artículo XIII de la [constitución](../CONSTITUTION.md) exige una ingesta incremental e idempotente.
- El artículo VII exige que ningún documento entre sin su entrada en el manifiesto.
- Ciclo de vida del dato del plan: fuente → staging → validación automática → revisión del experto → publicación → retirada.
- Coste de los embeddings.

## Opciones consideradas

- Ingesta incremental por hash, con staging, validación, revisión y publicación.
- Recarga completa en cada ejecución.

## Decisión

Se elige la **ingesta incremental por hash con publicación controlada**:

1. **Detección de cambios.** El sha256 de cada fuente se compara con el registrado en el manifiesto y en la base de datos. Si no ha cambiado, no se hace nada. Si ha cambiado, solo se reprocesa esa fuente. Dentro de una fuente, cada fragmento o fila tiene su propio hash de contenido, así que solo se regeneran embeddings de lo que cambió.
2. **Staging.** Los datos nuevos o cambiados entran con estado `staging`, sin ser visibles para el asistente.
3. **Validación automática.** Se aplican las comprobaciones de calidad: rangos coherentes, unidades, campos obligatorios, duplicados y fuente presente. Si fallan, la carga no avanza.
4. **Revisión del experto.** El experto marca cada elemento como revisado. Las hojas de revisión actuales son la primera versión de este paso.
5. **Publicación.** Solo lo publicado y vigente se usa en las respuestas.
6. **Retirada.** Lo descatalogado se marca como retirado con fecha de fin de vigencia. No se borra, para no romper citas, evaluación ni historial.

Volver a ejecutar la misma carga produce el mismo estado (idempotencia).

### Consecuencias

- Bueno: las cargas repetidas son baratas y seguras.
- Bueno: nada llega al asistente sin validación y revisión.
- Malo: el estado de cada elemento añade complejidad al modelo de datos y a las consultas, que filtran por estado publicado.

### Confirmación

- Tests en F3 y F6: una segunda ejecución sin cambios no modifica nada, y un cambio en un fragmento solo reprocesa ese fragmento.
- Una carga que no pasa la validación no publica nada.

## Pros y contras de las opciones

### Incremental con staging

- Bueno: eficiente, trazable y con revisión.
- Malo: más complejo.

### Recarga completa

- Bueno: es simple.
- Malo: es costosa, no es idempotente en coste y no permite una revisión por elemento.
