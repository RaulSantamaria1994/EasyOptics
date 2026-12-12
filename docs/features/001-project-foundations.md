# 001. Cimientos técnicos

- **Fase:** F2 ([milestone F2 Cimientos](https://github.com/RaulSantamaria1994/EasyOptics/milestone/3)).
- **Estado del documento:** Actualizado al empezar la fase.

## Objetivo

Montar el esqueleto técnico de EasyOptics y las puertas de calidad que bloquean la fusión, antes de escribir ninguna funcionalidad de usuario. Es el objetivo de F2 en [ROADMAP.md](../../ROADMAP.md): al terminar, los checks de la CI son requeridos en `staging` y en `main`, incluido el que restringe los PR a `main`, [COMMANDS.md](../COMMANDS.md) recoge comandos que funcionan y el SBOM se genera.

El alcance lo confirmó el humano en la issue #41:

- F2 incluye una app FastAPI mínima, con solo un endpoint de salud, para poder probar que la API escucha solo en local (T-01 del [modelo de amenazas](../security/THREAT-MODEL.md)).
- De `src/easyoptics/` solo se crean el paquete, un `bootstrap.py` mínimo y el test de dependencias entre capas. Cada carpeta de capa se crea cuando una tarea la necesita (principio YAGNI de [ARCHITECTURE.md](../ARCHITECTURE.md)).
- Los dos usuarios de base de datos de SEC-004 se crean en F2, aunque la consulta y la ingesta lleguen después.

## Requisitos que cubre

| ID | Qué cubre esta funcionalidad |
|---|---|
| SEC-001 | La API escucha solo en local por defecto y un test lo comprueba (T-01). No se expone fuera de local ([ADR 0013](../adr/0013-local-deployment.md)): exponerla exige antes un ADR nuevo que elija el control de acceso |
| SEC-004 | Crea el usuario de base de datos de solo lectura para la consulta y el de escritura para la ingesta. Su uso es de 002 y 005 |
| SEC-009 | Dependencias con versión fijada en el lockfile de uv, pip-audit en la CI y SBOM. Los modelos son de 002, 003 y 004 |
| SEC-010 | La configuración y los secretos se leen solo del entorno (`.env.example`). gitleaks en pre-commit y en la CI (T-14 y D-01) |
| CMP-023 | Comprobación automática de las licencias de las dependencias a partir del SBOM ([LICENSING.md](../compliance/LICENSING.md), sección 3) |

## Historias de usuario

Todas las historias son del rol mantenedor ([README.md](README.md)).

### HU-001-01. Instalar el proyecto

Como mantenedor, quiero instalar el proyecto con uv y versiones fijadas para tener el mismo entorno en local y en la CI.

**Criterios de aceptación:**

- [ ] `pyproject.toml` declara Python 3.12 ([STYLE.md](../STYLE.md)) y las dependencias del proyecto.
- [ ] El lockfile de uv está en git y la CI instala desde él (SEC-009).
- [ ] pytest, Ruff y mypy se ejecutan con su configuración en `pyproject.toml`, y [STYLE.md](../STYLE.md) recoge los parámetros fijados.
- [ ] Cada dependencia directa nueva está clasificada con la política de licencias en su PR (CMP-023).

### HU-001-02. Levantar la base de datos

Como mantenedor, quiero levantar PostgreSQL 16 con pgvector y aplicar las migraciones con un comando para trabajar con la misma base de datos en local y en la CI.

**Criterios de aceptación:**

- [ ] Docker Compose arranca PostgreSQL 16 con pgvector ([ADR 0001](../adr/0001-pgvector-over-dedicated-vector-db.md)).
- [ ] Las credenciales vienen del entorno y no hay ninguna en el repositorio (SEC-010).
- [ ] Alembic aplica una migración inicial que activa la extensión pgvector, y la migración se puede revertir.

### HU-001-03. Separar los permisos de base de datos

Como mantenedor, quiero un usuario de base de datos de solo lectura para la consulta y otro de escritura para la ingesta para que una consulta manipulada no pueda modificar datos (SEC-004, T-05).

**Criterios de aceptación:**

- [ ] Existen los dos usuarios, con sus credenciales en el entorno.
- [ ] Un test comprueba que el usuario de consulta no puede escribir.
- [ ] `.env.example` documenta las variables de los dos usuarios, sin valores.

### HU-001-04. Arrancar la API en local

Como mantenedor, quiero arrancar una API FastAPI mínima que lea su configuración del entorno y escuche solo en local para comprobar el arranque sin exponer nada fuera de la máquina (SEC-001, SEC-010).

**Criterios de aceptación:**

- [ ] La API tiene solo un endpoint de salud.
- [ ] Un test comprueba que, por defecto, la API escucha solo en local (T-01).
- [ ] La configuración se lee del entorno desde `bootstrap.py`, la raíz de composición de [ARCHITECTURE.md](../ARCHITECTURE.md).

### HU-001-05. Hacer cumplir las capas

Como mantenedor, quiero un test automático de la regla de dependencias entre capas para que ninguna capa interna dependa de una externa ([ARCHITECTURE.md](../ARCHITECTURE.md), artículo X de la [constitución](../CONSTITUTION.md)).

**Criterios de aceptación:**

- [ ] El test declara las capas `domain`, `application`, `infrastructure` y `presentation` y las dependencias permitidas de [ARCHITECTURE.md](../ARCHITECTURE.md).
- [ ] El test falla si una capa importa otra que no tiene permitida.
- [ ] El test se ejecuta en la CI.

### HU-001-06. Bloquear errores antes de fusionar

Como mantenedor, quiero que pre-commit y la CI ejecuten los tests, Ruff, mypy y gitleaks para que no se fusione código roto ni secretos.

**Criterios de aceptación:**

- [ ] pre-commit ejecuta Ruff, mypy y gitleaks en local.
- [ ] La CI ejecuta en cada PR los tests, Ruff, mypy y gitleaks, y falla si alguno falla.

### HU-001-07. Bloquear código inseguro y dependencias vulnerables

Como mantenedor, quiero que la CI ejecute pip-audit, Bandit y CodeQL para detectar dependencias vulnerables y código inseguro antes de fusionar (SEC-009, T-05, D-05).

**Criterios de aceptación:**

- [ ] La CI ejecuta pip-audit y Bandit en cada PR y falla si encuentran problemas.
- [ ] CodeQL analiza el código en cada PR.

### HU-001-08. Generar el SBOM y comprobar licencias

Como mantenedor, quiero generar el SBOM y comprobar las licencias de las dependencias contra la política para saber qué contiene el proyecto y no incorporar licencias no aceptadas (SEC-009, CMP-023).

**Criterios de aceptación:**

- [ ] La CI genera el SBOM.
- [ ] La CI comprueba las licencias a partir del SBOM y falla con una licencia rechazada o con una que requiere revisión y no está aprobada ([LICENSING.md](../compliance/LICENSING.md), sección 2).

### HU-001-09. Proteger `main`

Como mantenedor, quiero que falle todo PR a `main` cuya rama de origen no sea `staging` para que `main` solo reciba lo ya integrado (artículo VIII de la constitución, D-02).

**Criterios de aceptación:**

- [ ] Un check de la CI falla en todo PR a `main` cuya rama de origen no sea `staging`.
- [ ] El check pasa en un PR de `staging` a `main`.

### HU-001-10. Documentar comandos y checks reales

Como mantenedor, quiero que la documentación recoja los comandos y los checks reales para trabajar sin adivinar.

**Criterios de aceptación:**

- [ ] [COMMANDS.md](../COMMANDS.md) recoge comandos que funcionan para instalación, base de datos, tests, lint, escaneo de seguridad y arranque.
- [ ] [GITHUB-SETTINGS.md](../GITHUB-SETTINGS.md) recoge los nombres exactos de los checks requeridos en `staging` y en `main`.
- [ ] El humano ha activado esos checks como requeridos. Los agentes no modifican la protección de ramas ([AGENTS.md](../../AGENTS.md)).

## Decisiones que se toman en la fase

- Herramienta del test de dependencias entre capas ([ARCHITECTURE.md](../ARCHITECTURE.md)).
- Parámetros de Ruff y de mypy: longitud de línea, reglas, nivel de rigor y convención de docstrings ([STYLE.md](../STYLE.md)).
- Herramienta y formato del SBOM.
- Herramienta de comprobación de licencias ([LICENSING.md](../compliance/LICENSING.md), sección 3) y cómo se registran las licencias que el humano aprueba para que la comprobación las acepte.
- Cómo se crean los usuarios de base de datos: en una migración o en un script de inicio del contenedor.
- Nombres exactos de los checks requeridos ([GITHUB-SETTINGS.md](../GITHUB-SETTINGS.md)).

## Issues

Se crean en GitHub al empezar F2, en su milestone.

| # | Título (inglés) | Tipo | Alcance | Historias | Depende de |
|---|---|---|---|---|---|
| 1 | Review feature document 001 at the start of F2 | docs | Revisar este documento con lo aprendido en F1 y pasarlo a «Actualizado al empezar la fase» | Todas | — |
| 2 | Set up Python project with uv | chore | `pyproject.toml`, lockfile, paquete `src/easyoptics/` con `bootstrap.py` mínimo, configuración de pytest, Ruff y mypy, y parámetros en STYLE.md | HU-001-01 | 1 |
| 3 | Add pre-commit hooks | chore | Hooks de Ruff, mypy y gitleaks | HU-001-06 | 2 |
| 4 | Add Docker Compose with PostgreSQL and pgvector | chore | Servicio de PostgreSQL 16 con pgvector y variables en `.env.example` | HU-001-02 | 2 |
| 5 | Set up Alembic with the pgvector extension | feat | Configuración de Alembic y migración inicial reversible que activa pgvector | HU-001-02 | 4 |
| 6 | Add read-only and ingestion database roles | feat | Usuarios de consulta y de ingesta, variables en `.env.example` y test de que el de consulta no escribe | HU-001-03 | 5 |
| 7 | Add minimal FastAPI app bound to localhost | feat | Endpoint de salud, configuración desde el entorno y test de que escucha solo en local | HU-001-04 | 2 |
| 8 | Add layer dependency test | test | Test de la regla de dependencias entre capas | HU-001-05 | 2 |
| 9 | Add CI workflow for tests, Ruff and mypy | chore | Workflow que instala desde el lockfile y ejecuta tests, Ruff y mypy | HU-001-06 | 2 |
| 10 | Add gitleaks, pip-audit and Bandit to CI | chore | Escaneo de secretos, dependencias vulnerables y código inseguro | HU-001-06, HU-001-07 | 9 |
| 11 | Add CodeQL analysis | chore | Workflow de CodeQL para Python | HU-001-07 | 9 |
| 12 | Generate SBOM and check licenses in CI | chore | Generación del SBOM y comprobación de licencias contra la política | HU-001-08 | 9 |
| 13 | Add source branch check for PRs to main | chore | Check que falla si un PR a `main` no sale de `staging` | HU-001-09 | 9 |
| 14 | Document real commands and required checks | docs | COMMANDS.md y GITHUB-SETTINGS.md con los comandos y los checks reales. La sección de evaluación de COMMANDS.md pasa a «Disponible desde la Fase 4» | HU-001-10 | 3 a 13 |
| 15 | Close phase F2 in roadmap | docs | Comprobar el criterio de salida de F2 y actualizar ROADMAP.md | Todas | 14 |

## Fuera de alcance

- Rutas reales de la API: las de las guías son de 004 y las de los catálogos, de 005.
- Control de acceso para exponer la API fuera de local: la API no se expone ([ADR 0013](../adr/0013-local-deployment.md)). Exponerla exige antes un ADR nuevo que elija el control de acceso y el límite de frecuencia (SEC-001).
- Tablas del corpus, de los fragmentos y del catálogo: 002 y 005.
- Modelos de LLM, de embeddings y de reranker, y su entorno de ejecución local: 003 y 004 (SEC-009 y SEC-013).
- Evaluación frente a la línea base como check requerido: 003, desde F4.
- Despliegue: 008.
