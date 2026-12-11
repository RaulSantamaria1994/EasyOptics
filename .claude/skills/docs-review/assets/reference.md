# Referencia de documentación de raíz

Patrón tomado de [sergiocortessat/job-helper](https://github.com/sergiocortessat/job-helper): README, NOTICE, LICENSE y contribución en `docs/` cuando existe la carpeta.

## README: secciones `##`

| Sección | Uso |
| --- | --- |
| *(párrafo tras el título)* | Qué es el repo, para quién y cómo se ejecuta (una o dos frases). |
| `## Requisitos` | Herramientas, runtime, servicios externos; enlaces a instalación oficial. |
| `## Arranque` | Puesta en marcha en orden; subpasos con `###` (entorno, servicios, `.env`, datos locales, sesiones manuales…). Tras el arranque, enlaza `docs/USAGE.md` y `docs/COMMANDS.md` si existen; no copies el uso diario entero en el README. |
| `## Cuando algo falla` | Tabla breve código → acción, o enlace a la tabla completa en `docs/USAGE.md`. |
| `## Documentación` | Lista de enlaces a `docs/*.md` y `AGENTS.md` con una línea de propósito cada uno. |
| `## Desarrollo con agentes` | `AGENTS.md`, paquete APM en `apm.yml`, rama de integración y enlace a calidad en `docs/COMMANDS.md`. |

## Estilo del README

- Tablas markdown para variables de entorno y códigos de error.
- Bloques `> **Aviso**` para riesgos legales, términos de terceros o datos sensibles cuando aplique.
- Comandos en fences con el gestor real del repo (`uv`, `docker compose`, scripts en `scripts/`).
- La licencia SPDX y el texto completo viven en `LICENSE` y `NOTICE`; el README no necesita sección `## Licencia` salvo que el equipo quiera una línea al pie (fork, autor upstream).

## Otros ficheros de raíz

| Fichero | Uso |
| --- | --- |
| `LICENSE` | Texto completo de la licencia elegida por el equipo (no la deduzcas). |
| `NOTICE` | Tres líneas: nombre del proyecto, copyright con «y los colaboradores de …», URL del repo. |
| `docs/CONTRIBUTING.md` | Contribución completa si existe `docs/`; no suele haber `CONTRIBUTING.md` en raíz. |
| `CHANGELOG.md` / `CHANGES.md` | Opcional salvo que el equipo lo pida. |
| `SECURITY.md`, `CODE_OF_CONDUCT.md` | Opcionales en raíz. |
| `AGENTS.md` | Lo crea `setup-constitution`, no `docs-review`. |

## CONTRIBUTING en `docs/`

Estructura habitual: Contexto → Reglas → Qué cambios se aceptan → Flujo → Comprobaciones → Convenciones de commits → Cómo se escribe el código → Licencia y NOTICE si aplica.