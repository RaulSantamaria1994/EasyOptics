---
status: accepted
date: 2026-12-03
decision-makers: RaulSantamaria1994
---

# Abstraer el proveedor de LLM detrás de un puerto

## Contexto y problema

El stack exige que el LLM y los embeddings vayan detrás de interfaces intercambiables. El proveedor todavía no está elegido, y puede cambiar por coste, por calidad, por sus términos de uso o por las transferencias internacionales de datos ([DPIA.md](../compliance/DPIA.md), sección 6). Hay que decidir cómo se integra el LLM.

## Factores de decisión

- Poder cambiar de proveedor o de modelo sin tocar `application` ni `domain`.
- Poder probar con un LLM falso y determinista en los tests.
- Tool calling, límites de tokens y de coste por petición (F8) y trazas (F9), con independencia del proveedor.

## Opciones consideradas

- Un puerto propio `LLMClient` en `domain`, con un adaptador por proveedor en `infrastructure`.
- Usar directamente el SDK de un proveedor en los casos de uso.
- Una librería de terceros que abstrae varios proveedores, usada directamente en los casos de uso.

## Decisión

Se elige un **puerto propio `LLMClient`** con un contrato mínimo: generación con mensajes, definición de herramientas, llamadas a herramientas, límites de tokens y uso devuelto (tokens y coste). Hay un adaptador por proveedor en `infrastructure`. `bootstrap.py` lo elige según la configuración. Un adaptador puede apoyarse internamente en una librería de terceros sin que eso salga de la capa de infraestructura.

La elección del proveedor y su modelo queda fuera de este ADR. Se decide con la evaluación y con el análisis de compliance ([DPIA.md](../compliance/DPIA.md) y [LICENSING.md](../compliance/LICENSING.md)).

### Decisión provisional sobre dónde se ejecuta el modelo

Por decisión del humano (#29 y #31), de momento el LLM, el modelo de embeddings y el reranker se ejecutan **en local**, en la máquina del autor, detrás de sus puertos. El LLM local genera las respuestas y hace de juez en la evaluación ([EVALUATION.md](../EVALUATION.md)).

- El entorno de ejecución y los modelos concretos se eligen en F4, con su ADR.
- La decisión no tiene fecha de fin. Pasar a un proveedor externo exige un ADR propio y revisar [DPIA.md](../compliance/DPIA.md), [AI-ACT.md](../compliance/AI-ACT.md), [COPYRIGHT.md](../compliance/COPYRIGHT.md), [LICENSING.md](../compliance/LICENSING.md) (sección 2.3) y el [modelo de amenazas](../security/THREAT-MODEL.md).

### Consecuencias

- Bueno: cambiar de proveedor es escribir un adaptador.
- Bueno: los tests usan un adaptador falso.
- Malo: las funciones exclusivas de un proveedor solo se usan si caben en el contrato del puerto.

### Confirmación

- Desde F2, el test de dependencias entre capas: `application` no importa ningún SDK de proveedor.
- Tests con un adaptador falso.

## Pros y contras de las opciones

### Puerto propio

- Bueno: aísla el proveedor y el contrato es nuestro.
- Malo: hay que mantener el contrato.

### SDK directo

- Bueno: es lo más rápido al empezar.
- Malo: acopla el sistema a un proveedor y no cumple el stack.

### Librería multiproveedor en los casos de uso

- Bueno: cubre muchos proveedores.
- Malo: acopla la aplicación a una dependencia externa y a su contrato.
