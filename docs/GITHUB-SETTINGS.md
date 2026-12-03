# Configuración de GitHub

Este documento recoge la configuración del repositorio [RaulSantamaria1994/EasyOptics](https://github.com/RaulSantamaria1994/EasyOptics) que hace cumplir las reglas del proyecto. Las reglas se aplican con git, GitHub y la CI, no con funciones de un agente concreto (artículo XII de la [constitución](CONSTITUTION.md)).

Cualquier cambio de esta configuración se hace en su propia issue y se refleja aquí.

## Protección de `main`

Estado actual, comprobado el 2026-12-03:

| Ajuste | Valor | Motivo |
|---|---|---|
| PR obligatorio para fusionar | Sí | Toda fusión pasa por revisión (artículos VIII y IX). |
| Aprobaciones mínimas | 0 | El repositorio tiene un único humano y GitHub no permite que el autor apruebe su propio PR. La revisión la hace el humano que fusiona. |
| Aplicar también a administradores | Sí | Nadie, tampoco el propietario, hace push directo a `main`. |
| Force-push | No permitido | Protege el historial. |
| Borrado de la rama | No permitido | Protege `main`. |
| Checks requeridos | Ninguno todavía | Se activan en la Fase 2 (ver abajo). |

## Ramas

- **Borrado automático de las ramas fusionadas:** activado.
- **Convención de nombres:** `<número de issue>-<tipo>-<descripción-corta>` (ver [CONTRIBUTING.md](../CONTRIBUTING.md)).

## Checks requeridos (desde la Fase 2)

En la Fase 2 se marcarán como requeridos en `main` los checks de la CI:

- tests;
- Ruff;
- mypy;
- gitleaks;
- pip-audit;
- Bandit;
- CodeQL.

Desde la Fase 4 se añadirá la evaluación frente a la línea base. Los nombres exactos de los checks se fijan al crear la CI y se anotan aquí.

## Etiquetas de tipo

`feat`, `fix`, `docs`, `refactor`, `test` y `chore`. Cada issue lleva una.

## Plantillas

- **Issues:** formularios de tarea y de bug en `.github/ISSUE_TEMPLATE/`. Las issues en blanco están desactivadas.
- **PR:** `.github/pull_request_template.md`, con el checklist de la constitución.

## Milestones

| Fase | Milestone |
|---|---|
| F0 | [F0 Documentación](https://github.com/RaulSantamaria1994/EasyOptics/milestone/1) |
| F1 | [F1 Desglose](https://github.com/RaulSantamaria1994/EasyOptics/milestone/2) |
| F2 | [F2 Cimientos](https://github.com/RaulSantamaria1994/EasyOptics/milestone/3) |
| F3 | [F3 Ingesta](https://github.com/RaulSantamaria1994/EasyOptics/milestone/4) |
| F4 | [F4 Evaluación](https://github.com/RaulSantamaria1994/EasyOptics/milestone/5) |
| F5 | [F5 RAG de guías](https://github.com/RaulSantamaria1994/EasyOptics/milestone/6) |
| F6 | [F6 Catálogos](https://github.com/RaulSantamaria1994/EasyOptics/milestone/7) |
| F7 | [F7 Router](https://github.com/RaulSantamaria1994/EasyOptics/milestone/8) |
| F8 | [F8 Guardrails](https://github.com/RaulSantamaria1994/EasyOptics/milestone/9) |
| F9 | [F9 Observabilidad](https://github.com/RaulSantamaria1994/EasyOptics/milestone/10) |
