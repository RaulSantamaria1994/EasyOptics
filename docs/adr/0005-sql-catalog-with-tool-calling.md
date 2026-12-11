---
status: accepted
date: 2026-12-03
decision-makers: RaulSantamaria1994
---

# Consultar el catálogo con herramientas parametrizadas en lugar de text-to-SQL

## Contexto y problema

Las preguntas paramétricas («¿qué lentes llegan a -9.50 con cilindro -2.25 a 10°?») necesitan resultados exactos sobre el catálogo en SQL. Hay que decidir cómo traduce el LLM la pregunta en una consulta.

## Factores de decisión

- El artículo IV de la [constitución](../CONSTITUTION.md) exige consultas parametrizadas y prohíbe el text-to-SQL libre.
- Seguridad: inyección SQL y abuso de herramientas (OWASP Top 10 for LLM Applications, artículo V).
- Exactitud y reproducibilidad de los resultados.
- Añadir una categoría no debe exigir una herramienta nueva (artículo XIII).

## Opciones consideradas

- Tool calling con una herramienta de búsqueda de esquema tipado, que construye la consulta parametrizada en código.
- Text-to-SQL: el LLM genera la consulta SQL.

## Decisión

Se elige **tool calling con una herramienta de búsqueda genérica**:

- El LLM solo rellena argumentos estructurados: categoría, mercado y filtros por atributo con su valor.
- La aplicación valida esos argumentos con Pydantic contra el registro de atributos de la categoría ([ADR 0007](0007-extensible-catalog-model.md)).
- El repositorio construye la consulta parametrizada con SQLAlchemy.
- Solo se consultan productos publicados y vigentes, salvo que se pida otra versión.

### Consecuencias

- Bueno: el LLM nunca escribe SQL. Un argumento inválido se rechaza antes de llegar a la base de datos.
- Bueno: una categoría nueva solo añade entradas en el registro de atributos, no una herramienta nueva.
- Malo: las preguntas que el esquema no puede expresar no se responden. En ese caso el asistente se abstiene.

### Confirmación

- Tests de la herramienta en F6.
- Desde F2, Bandit detecta SQL construido con cadenas.
- Exactitud de la herramienta de catálogo en la evaluación (F4 y F6).

## Pros y contras de las opciones

### Tool calling con herramienta tipada

- Bueno: es seguro, exacto y validable.
- Malo: solo cubre las consultas que el esquema permite.

### Text-to-SQL

- Bueno: es flexible.
- Malo: lo prohíbe el artículo IV, abre la puerta a la inyección y genera consultas no reproducibles.
