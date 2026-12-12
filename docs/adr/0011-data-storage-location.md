---
status: accepted
date: 2026-12-03
decision-makers: RaulSantamaria1994
---

# Guardar en git solo esquemas, semillas y el manifiesto, y los datos en una carpeta local verificada por hash

## Contexto y problema

El artículo VII de la [constitución](../CONSTITUTION.md) prohíbe subir el corpus a git, y las licencias de las fuentes pueden prohibir redistribuirlo ([COPYRIGHT.md](../compliance/COPYRIGHT.md)). Aun así, hay que reproducir la ingesta y saber qué versión de cada fuente se usó. Hay que decidir qué va al repositorio y dónde viven los datos completos.

## Factores de decisión

- No redistribuir el corpus ni los catálogos de terceros.
- Trazabilidad: cada fuente identificada con su versión y su hash.
- Proyecto personal: poca operación y poco coste.
- Poder evolucionar cuando haya despliegue (F9).

## Opciones consideradas

- A. Carpeta local `data/` fuera de git, con integridad por sha256 registrada en el manifiesto.
- B. DVC con un remoto (local, un disco o un bucket).
- C. Un bucket de objetos con versionado.

## Decisión

Se elige la **opción A** para las fases actuales:

- **En el repositorio:** esquemas y migraciones, semillas pequeñas de datos propios o con licencia que permita incluirlas, y `data/sources.manifest.yaml`.
- **Fuera del repositorio:** los documentos fuente y las cargas completas de catálogo, en la carpeta local `data/`. Está excluida de git por las exclusiones locales descritas en [CONTRIBUTING.md](../../CONTRIBUTING.md).
- **Versiones:** cada entrada del manifiesto registra la fecha de descarga y el sha256. La base de datos registra la versión de catálogo de cada carga. Una versión nueva de una fuente es una entrada nueva, no una sobrescritura.
- **Evolución:** cuando haya despliegue (F9), se decidirá en un ADR nuevo si se pasa a la opción B o a la C. El [ADR 0013](0013-local-deployment.md) mantiene la opción A mientras el sistema siga en la máquina del autor.

### Consecuencias

- Bueno: no hay infraestructura nueva y la trazabilidad queda en el manifiesto.
- Malo: los datos solo están en la máquina local y hay que respaldarlos aparte. Otra persona no puede reproducir la ingesta sin obtener las fuentes por su cuenta, lo que es coherente con no redistribuirlas.

### Confirmación

- La ingesta (F3) verifica el sha256 de cada fuente contra el manifiesto y rechaza las que no coinciden.
- Revisión humana de la lista de archivos de cada PR.

## Pros y contras de las opciones

### A. Carpeta local con hash en el manifiesto

- Bueno: es simple y no tiene coste.
- Malo: no tiene copia remota ni historial de versiones de los archivos.

### B. DVC

- Bueno: versiona los datos junto al código.
- Malo: añade una herramienta y un remoto antes de necesitarlos.

### C. Bucket con versionado

- Bueno: es remoto, versionado y preparado para el despliegue.
- Malo: tiene coste y gestión de credenciales antes de necesitarlo.
