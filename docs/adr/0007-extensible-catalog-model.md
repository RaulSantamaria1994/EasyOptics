---
status: accepted
date: 2026-12-03
decision-makers: RaulSantamaria1994
---

# Modelar el catálogo como un núcleo común más atributos por categoría

## Contexto y problema

El catálogo arranca con lentes de contacto y lentes oftálmicas, pero entrarán otras categorías (soluciones de mantenimiento, tratamientos, monturas…), otros fabricantes y otros mercados. Cada categoría tiene atributos propios, como Dk/t, índice o altura mínima de montaje. El artículo XIII de la [constitución](../CONSTITUTION.md) exige que añadir una categoría se haga con datos y esquemas, sin cambios de arquitectura ni del router. Hay que decidir cómo se guardan los atributos propios de cada categoría.

## Factores de decisión

- Añadir una categoría no debe obligar a cambiar el router ni la herramienta de búsqueda ([ADR 0005](0005-sql-catalog-with-tool-calling.md)).
- Los atributos por los que se filtra necesitan tipos, restricciones e índices.
- Cada atributo debe validarse en la ingesta (unidades, rangos y campos obligatorios).
- Las consultas deben poder leerse y mantenerse.

## Opciones consideradas

- A. Tabla núcleo y una tabla de atributos tipada por categoría, unida 1:1 al producto, más una columna JSONB validada para los atributos informativos y un registro de metadatos de atributos.
- B. Tabla núcleo con todos los atributos de categoría en una columna JSONB validada contra un JSON Schema.
- C. Entidad-atributo-valor (EAV).
- D. Una tabla fija e independiente por tipo de producto, sin núcleo común.

## Decisión

Se elige la **opción A**:

- **Núcleo común** (`product`): identificador estable, fabricante, familia, categoría, nombre, mercado, fuente, versión de catálogo, vigencia y estado de revisión ([DATA-MODEL.md](../DATA-MODEL.md)).
- **Tabla tipada por categoría** (por ejemplo, `contact_lens_attributes` o `spectacle_lens_attributes`) con los atributos por los que se filtra, con sus tipos, restricciones e índices.
- **Columna JSONB `extra_attributes`** para los atributos solo informativos. Se valida contra el esquema de la categoría en la ingesta.
- **Registro de atributos** (`category_attribute`): una fila por atributo, con nombre, tipo, unidad, si se puede filtrar y su ubicación (tabla tipada, JSONB o disponibilidad). La herramienta de búsqueda genérica y el importador leen este registro, no código específico de cada categoría.

Añadir una categoría consiste en una migración (su tabla tipada), sus filas del registro de atributos y su esquema de validación.

### Consecuencias

- Bueno: los filtros son SQL tipado e indexable, y la validación es estricta.
- Bueno: la herramienta de búsqueda y el router no cambian al añadir una categoría.
- Malo: cada categoría nueva necesita una migración. Es aceptable, porque el artículo XIII admite «esquemas nuevos».
- Malo: el registro de atributos y la tabla tipada deben coincidir. Se comprueba con un test.

### Confirmación

- Test en F6 que compara el registro de atributos con las columnas reales.
- Test que añade una categoría de prueba sin tocar el router ni la herramienta.

## Pros y contras de las opciones

### A. Tabla tipada por categoría con registro

- Bueno: tipos, restricciones e índices normales.
- Malo: una migración por categoría.

### B. Solo JSONB

- Bueno: añadir una categoría no exige migración.
- Malo: los tipos y restricciones se validan fuera de la base de datos, y los índices se hacen atributo a atributo con expresiones.

### C. EAV

- Bueno: es muy flexible.
- Malo: las consultas son complejas, se pierden los tipos y el rendimiento es pobre con filtros combinados.

### D. Tabla fija por tipo de producto sin núcleo

- Malo: duplica el núcleo y obliga a cambiar la herramienta con cada categoría. No cumple el artículo XIII.
