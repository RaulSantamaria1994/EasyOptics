# EasyOptics

> ⚠️ EasyOptics ofrece información de referencia para ópticos-optometristas, extraída de guías clínicas. Las respuestas las genera un sistema de inteligencia artificial. No diagnostica ni recomienda tratamientos o productos para pacientes concretos, y no sustituye el juicio profesional. No introduzcas datos de pacientes. Comprueba siempre las fuentes citadas.

EasyOptics es un asistente RAG (generación aumentada por recuperación) para ópticos-optometristas, nunca para pacientes. Responde **preguntas sobre guías clínicas** (TFOS DEWS III, IMI y BCLA CLEAR). Cada respuesta cita el documento, la sección y la página.

Funcionalidades futuras, fuera de la finalidad prevista actual ([INTENDED-PURPOSE.md](docs/INTENDED-PURPOSE.md), sección 3.1):

- **Búsqueda paramétrica en catálogos de productos ópticos** almacenados en SQL (F6). El modelo de datos admite categorías, fabricantes, mercados y versiones sin cambios de arquitectura.
- **Un router con tool calling** que dirigirá cada consulta a las guías o a los catálogos (F7).
- **Preguntas sobre fichas técnicas de fabricantes.**

Es un proyecto personal, no comercial, de aprendizaje y portfolio para AI Engineering. Se construye íntegramente con agentes de IA bajo supervisión humana.

## Stack

Python 3.12, uv, FastAPI, PostgreSQL 16 con pgvector, SQLAlchemy 2 con Alembic, Pydantic v2, pytest, Ruff, mypy y Docker Compose. El LLM y los embeddings van detrás de interfaces intercambiables.

## Estado

El proyecto avanza por fases secuenciales, de F0 Documentación a F9 Observabilidad y despliegue. F6 Catálogos y F7 Router son fases futuras, que van después de F9. El estado de cada fase, sus entregables y los riesgos están en [ROADMAP.md](ROADMAP.md).

## Requisitos

- [Python](https://www.python.org/downloads/) 3.12.
- [uv](https://docs.astral.sh/uv/getting-started/installation/) para el entorno y las dependencias fijadas en `uv.lock`.
- [Docker Compose](https://docs.docker.com/compose/install/) para PostgreSQL 16 con pgvector.
- [Ollama](https://ollama.com/) para el modelo de generación y los embeddings en local.

El detalle de cada herramienta está en [docs/COMMANDS.md](docs/COMMANDS.md).

## Arranque

Sigue las secciones Instalación y Arranque de [docs/COMMANDS.md](docs/COMMANDS.md), en ese orden.

1. Instala las dependencias fijadas en `uv.lock` y los hooks de `pre-commit`:

   ```bash
   uv sync --locked
   uv run pre-commit install
   ```

2. Crea tu archivo `.env` a partir de `.env.example` y rellena los valores (nunca lo subas a git):

   - PowerShell:

     ```powershell
     Copy-Item .env.example .env
     ```

   - Bash:

     ```bash
     cp .env.example .env
     ```

3. Configura las exclusiones locales en `.git/info/exclude` según [CONTRIBUTING.md](CONTRIBUTING.md#exclusiones-locales-de-git).

4. Añade a `.env` el token de GitHub del paquete delivery-workflow, en la línea `FORGE_TOKEN`. Los permisos y la comprobación están en [docs/COMMANDS.md](docs/COMMANDS.md).

5. Levanta PostgreSQL y aplica las migraciones (sección [Base de datos](docs/COMMANDS.md#base-de-datos)):

   ```bash
   docker compose up -d --wait
   uv run --env-file .env alembic upgrade head
   ```

6. Arranca la API:

   ```bash
   uv run --env-file .env easyoptics-api
   ```

Por defecto escucha en `127.0.0.1:8000`. El recorrido diario está en [docs/USAGE.md](docs/USAGE.md), incluido el notebook de demostración de la consulta. La base de datos, los modelos locales y el resto de comandos están en [docs/COMMANDS.md](docs/COMMANDS.md).

## Cuando algo falla

Estos casos están escritos en [docs/COMMANDS.md](docs/COMMANDS.md).

| Qué ocurre | Qué hacer |
| --- | --- |
| El puerto `5432` está ocupado (`port is already allocated`) | Fija un puerto libre en `POSTGRES_PORT` dentro de `.env` y usa ese mismo puerto en `DATABASE_URL` y en `EASYOPTICS_TEST_DATABASE_URL`. El detalle está en [Instalación](docs/COMMANDS.md#instalación). |
| La API no arranca | Faltan `EASYOPTICS_EMBEDDING_MODEL` o la contraseña del rol `easyoptics_query`. El detalle está en [Arranque](docs/COMMANDS.md#arranque). |

## Documentación

Cada documento se enlaza cuando se crea. Los que aún no existen se indican con el encargo que los escribe:

- [Hoja de ruta](ROADMAP.md)
- [Finalidad prevista](docs/INTENDED-PURPOSE.md)
- [Constitución del proyecto](docs/CONSTITUTION.md)
- Guía para agentes y para contribuir: [AGENTS.md](AGENTS.md) y [CONTRIBUTING.md](CONTRIBUTING.md)
- Recorrido diario: [docs/USAGE.md](docs/USAGE.md)
- Comandos, estilo y configuración de GitHub: [docs/COMMANDS.md](docs/COMMANDS.md), [docs/STYLE.md](docs/STYLE.md) y [docs/GITHUB-SETTINGS.md](docs/GITHUB-SETTINGS.md)
- [Arquitectura](docs/ARCHITECTURE.md), [decisiones (ADR)](docs/adr/) y [modelo de datos](docs/DATA-MODEL.md)
- [Cumplimiento normativo](docs/compliance/README.md): [AI Act](docs/compliance/AI-ACT.md), [protección de datos](docs/compliance/DPIA.md) [producto sanitario (MDR)](docs/compliance/MDR.md), [derechos de autor](docs/compliance/COPYRIGHT.md), [licencias](docs/compliance/LICENSING.md) y [fuentes de datos](docs/compliance/DATA-SOURCES.md)
- [Índice de requisitos](docs/REQUIREMENTS.md) y [funcionalidades](docs/features/README.md)
- [Ficha del sistema](docs/SYSTEM-CARD.md)
- Seguridad: [modelo de amenazas](docs/security/THREAT-MODEL.md) y [política de seguridad](SECURITY.md)
- [Plan de evaluación](docs/EVALUATION.md)

## Desarrollo con agentes

Las reglas para agentes están en [AGENTS.md](AGENTS.md). El ciclo de entrega lo lleva el paquete `venturars/delivery-workflow` v4.4.0, fijado en [apm.yml](apm.yml). La rama de trabajo es `staging`. Lint, formato y tipado están en [docs/COMMANDS.md](docs/COMMANDS.md#lint-formato-y-tipado).

## Licencia

El código se publica bajo licencia MIT. Consulta [LICENSE](LICENSE). Los documentos de terceros que consulta EasyOptics no se incluyen en el repositorio y tienen sus propias licencias: consulta [NOTICE](NOTICE).
