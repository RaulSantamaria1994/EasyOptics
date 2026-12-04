# Comandos de EasyOptics

Este documento reúne los comandos para trabajar con el proyecto. Los comandos concretos se fijan en la Fase 2, cuando se crean `pyproject.toml`, Docker Compose, pre-commit y la CI. Hasta entonces este documento solo recoge las secciones previstas y no contiene comandos.

## Instalación

**Disponible desde la Fase 2.** Instalación de dependencias con uv y preparación del entorno local, incluido `.env` a partir de `.env.example`.

## Base de datos

**Disponible desde la Fase 2.** Arranque de PostgreSQL 16 con pgvector mediante Docker Compose y aplicación de migraciones con Alembic.

## Tests

**Disponible desde la Fase 2.** Ejecución de la batería de pytest.

## Lint, formato y tipado

**Disponible desde la Fase 2.** Ruff (lint y formato), mypy y los hooks de pre-commit.

## Escaneo de seguridad

**Disponible desde la Fase 2.** gitleaks, pip-audit, Bandit y generación del SBOM.

## Evaluación

**Disponible desde la Fase 2.** El runner de evaluación llega en la Fase 4 (ver el [plan de evaluación](EVALUATION.md)).

## Arranque

**Disponible desde la Fase 2.** Arranque de la API FastAPI en local.
