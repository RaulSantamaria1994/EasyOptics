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

## Documentación

Cada documento se enlaza cuando se crea. Los que aún no existen se indican con el encargo que los escribe:

- [Hoja de ruta](ROADMAP.md)
- [Finalidad prevista](docs/INTENDED-PURPOSE.md)
- [Constitución del proyecto](docs/CONSTITUTION.md)
- Guía para agentes y para contribuir: [AGENTS.md](AGENTS.md) y [CONTRIBUTING.md](CONTRIBUTING.md)
- Comandos, estilo y configuración de GitHub: [docs/COMMANDS.md](docs/COMMANDS.md), [docs/STYLE.md](docs/STYLE.md) y [docs/GITHUB-SETTINGS.md](docs/GITHUB-SETTINGS.md)
- [Arquitectura](docs/ARCHITECTURE.md), [decisiones (ADR)](docs/adr/) y [modelo de datos](docs/DATA-MODEL.md)
- [Cumplimiento normativo](docs/compliance/README.md): [AI Act](docs/compliance/AI-ACT.md), [protección de datos](docs/compliance/DPIA.md) [producto sanitario (MDR)](docs/compliance/MDR.md), [derechos de autor](docs/compliance/COPYRIGHT.md), [licencias](docs/compliance/LICENSING.md) y [fuentes de datos](docs/compliance/DATA-SOURCES.md)
- [Índice de requisitos](docs/REQUIREMENTS.md) y [funcionalidades](docs/features/README.md)
- [Ficha del sistema](docs/SYSTEM-CARD.md)
- Seguridad: [modelo de amenazas](docs/security/THREAT-MODEL.md) y [política de seguridad](SECURITY.md)
- [Plan de evaluación](docs/EVALUATION.md)

## Licencia

El código se publica bajo licencia MIT. Consulta [LICENSE](LICENSE). Los documentos de terceros que consulta EasyOptics no se incluyen en el repositorio y tienen sus propias licencias: consulta [NOTICE](NOTICE).
