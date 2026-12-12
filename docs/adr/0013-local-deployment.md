---
status: accepted
date: 2026-12-12
decision-makers: RaulSantamaria1994
---

# Desplegar EasyOptics en la máquina del autor, sin exponer la API

## Contexto y problema

F9 termina con el sistema desplegado ([ROADMAP.md](../../ROADMAP.md)). Hasta ahora EasyOptics se usa en local, sin una decisión de despliegue, y tres puntos dependen de ella:

- `SEC-001` impide exponer la API fuera de local sin un control de acceso delante ([modelo de amenazas](../security/THREAT-MODEL.md), sección 10).
- El [ADR 0011](0011-data-storage-location.md) deja para el despliegue decidir si los datos siguen en la carpeta local `data/`.
- [LICENSING.md](../compliance/LICENSING.md) pide cumplir la sección 4 de la LGPL-3.0, por psycopg, si el sistema se distribuye empaquetado, por ejemplo en una imagen de Docker.

Hay que decidir dónde se despliega, en qué forma y si la API se expone.

## Factores de decisión

- **Un único usuario**, el autor ([DPIA.md](../compliance/DPIA.md)), y sin gestión de usuarios (`T-01`).
- **Modelos locales.** El LLM y los embeddings se ejecutan en la máquina del autor ([ADR 0006](0006-llm-provider-abstraction.md)), con Ollama y una GPU `NVIDIA GeForce RTX 4060 Ti` ([ADR 0012](0012-local-model-runtime-and-models.md)). El reranker también es local, pero solo se usa en la evaluación ([ADR 0004](0004-hybrid-search-with-reranker.md)). El servicio de modelos solo acepta conexiones de la propia máquina (`SEC-013`).
- **Secretos solo en el entorno** (`SEC-010`).
- **Poca operación** y nada que no haga falta todavía (YAGNI, artículo X de la [constitución](../CONSTITUTION.md)).

## Opciones consideradas

### Destino y exposición

- **A. Máquina del autor, sin exponer la API.**
- **B. Máquina del autor, con la API expuesta fuera de local.**
- **C. Servidor externo.**

### Forma

- **A. PostgreSQL en Docker Compose, la API con uv y Ollama en el equipo.**
- **B. PostgreSQL y la API en Docker Compose, y Ollama en el equipo.**

## Decisión

Decisiones confirmadas por el humano en la issue #253, el 2026-12-12.

### 1. Destino y exposición: máquina del autor, sin exponer la API

EasyOptics se despliega en la máquina del autor y la API escucha solo en `127.0.0.1`. La dirección es fija en [bootstrap.py](../../src/easyoptics/bootstrap.py); solo se configura el puerto, `8000` por defecto. Como la API no se expone, no hacen falta ni el control de acceso de `SEC-001` ni un límite de frecuencia.

### 2. Forma: PostgreSQL en Docker Compose, la API con uv y Ollama en el equipo

| Pieza | Cómo se ejecuta | Dónde escucha |
|---|---|---|
| PostgreSQL 16 con pgvector | Servicio `db` de [compose.yaml](../../compose.yaml) | `127.0.0.1`, puerto `5432` por defecto |
| API | `uv run --env-file .env easyoptics-api` | `127.0.0.1`, puerto `8000` por defecto |
| Ollama | En el equipo, fuera de Docker ([ADR 0012](0012-local-model-runtime-and-models.md)) | `127.0.0.1:11434` |

La API no se empaqueta en un contenedor. El sistema no se distribuye empaquetado, así que la condición de [LICENSING.md](../compliance/LICENSING.md) sobre la LGPL-3.0 no se activa.

### 3. Datos: se mantiene la carpeta local `data/`

Se mantiene la opción A del [ADR 0011](0011-data-storage-location.md) mientras el sistema siga en la máquina del autor.

### Qué no decide este ADR

- Si la API arranca sola con el equipo. Hoy se arranca a mano. En [compose.yaml](../../compose.yaml), el servicio `db` ya tiene `restart: unless-stopped`.
- Cómo se hacen las copias de seguridad de `data/` y de la base de datos. El [ADR 0011](0011-data-storage-location.md) ya advierte de que los datos hay que respaldarlos aparte.

### Consecuencias

- **Bueno:** el despliegue usa la configuración que ya existe, sin servicios ni código nuevos.
- **Bueno:** las consultas y los fragmentos no salen del equipo.
- **Malo:** EasyOptics solo se puede usar desde la máquina del autor, con PostgreSQL, Ollama y la API en marcha.
- **Malo:** hay tres piezas que arrancar y actualizar por separado.
- **Malo:** los documentos fuente siguen teniendo una copia única, riesgo residual que ya recoge el [modelo de amenazas](../security/THREAT-MODEL.md), sección 12. Se mitiga con las copias a mano de [COMMANDS.md](../COMMANDS.md#copias-de-seguridad).

### Confirmación

- **API:** `test_environment_changes_only_the_port` y `test_api_listens_only_on_localhost`, en [tests/test_api.py](../../tests/test_api.py), comprueban que la API solo escucha en `127.0.0.1`.
- **PostgreSQL:** revisión humana de que [compose.yaml](../../compose.yaml) publica el puerto solo en `127.0.0.1`.
- **Ollama:** comprobación de escucha local de [COMMANDS.md](../COMMANDS.md), «Comprobación de escucha local y descarga del modelo».
- **Despliegue:** los criterios de HU-008-05 en [008](../features/008-observability-deployment.md).

### Cuándo se revisa

Cada uno de estos cambios exige un ADR nuevo antes de hacerse:

- **Exponer la API fuera de local.** El ADR elige el control de acceso (`SEC-001`) y el límite de frecuencia.
- **Sacar el sistema de la máquina del autor.** El ADR decide también si los datos pasan a la opción B o a la C del [ADR 0011](0011-data-storage-location.md), y se escanea la imagen completa de PostgreSQL ([LICENSING.md](../compliance/LICENSING.md)).
- **Pasar a un proveedor externo de modelos**, como ya exige el [ADR 0006](0006-llm-provider-abstraction.md).
- **Empaquetar la API en un contenedor.** Si además se distribuye la imagen, hay que cumplir la sección 4 de la LGPL-3.0 ([LICENSING.md](../compliance/LICENSING.md)).

## Pros y contras de las opciones

### Destino y exposición

- **Máquina del autor, sin exponer (elegida):** cumple `SEC-001` y `SEC-013` tal como está el sistema y cubre el uso de un único usuario. Contras: no se puede usar desde otro dispositivo.
- **Máquina del autor, con la API expuesta:** permite usarla desde otros dispositivos. Contras: exige antes un control de acceso y un límite de frecuencia, porque sin gestión de usuarios cualquiera que alcance la API puede usarla (`T-01`).
- **Servidor externo:** no depende de que el equipo del autor esté en marcha. Contras: para usar la API desde fuera del servidor hace falta un control de acceso (`SEC-001`), y los modelos ([ADR 0006](0006-llm-provider-abstraction.md)) y los datos ([ADR 0011](0011-data-storage-location.md)) dejan de estar en la máquina del autor.

### Forma

- **PostgreSQL en Compose, la API con uv y Ollama en el equipo (elegida):** es la forma documentada en [COMMANDS.md](../COMMANDS.md) y no cambia código. Contras: la API no arranca con Compose.
- **La API también en Compose:** PostgreSQL y la API arrancan con una sola orden. Contras:
  - Hay que crear y mantener una imagen de la API.
  - Hay que cambiar código. La API escucha y busca Ollama en `127.0.0.1`, que dentro de un contenedor es el propio contenedor ([redes en Docker](https://docs.docker.com/engine/network/)). Para llegar a un servicio del equipo, Docker Desktop ofrece el nombre `host.docker.internal` ([redes en Docker Desktop](https://docs.docker.com/desktop/features/networking/networking-how-tos/)). Las dos páginas se consultaron el 2026-12-12.
