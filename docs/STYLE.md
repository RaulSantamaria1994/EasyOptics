# Guía de estilo de EasyOptics

## Código

Estos son los principios del código. Los parámetros de las herramientas los aprobó el humano en la issue #61 y están configurados en `pyproject.toml`.

- **Python 3.12.** `requires-python = ">=3.12,<3.13"` y `.python-version` con `3.12`.
- **Dependencias con uv.** El lockfile `uv.lock` está en git. Las herramientas de desarrollo van en el grupo `dev`. Cada dependencia de ejecución entra con la issue que la usa.
- **PEP 8**, aplicado y formateado con Ruff.
- **Tipado completo**, comprobado con mypy.
- **Arquitectura en capas** según [ARCHITECTURE.md](ARCHITECTURE.md) y el artículo X de la [constitución](CONSTITUTION.md).
- **YAGNI:** no se escribe código que todavía no hace falta.
- **Datos validados con Pydantic v2** en los límites del sistema (API, ingesta, salidas del LLM).
- **SQL solo parametrizado**, nunca construido con cadenas ni generado libremente por el LLM (artículo IV).
- **Los identificadores van en inglés.**
- **Sin secretos en el código:** la configuración se lee del entorno (`.env.example`).
- **Docstrings y comentarios en inglés**, porque forman parte del código.

### Parámetros de las herramientas

| Herramienta | Parámetro | Valor |
|---|---|---|
| Ruff | Longitud de línea | 88, el valor por defecto de Ruff |
| Ruff | Reglas | `E` y `W` (pycodestyle), `F` (Pyflakes), `I` (orden de imports), `B` (flake8-bugbear), `UP` (pyupgrade) y `D` (pydocstyle) |
| Ruff | Convención de docstrings | `google`. En `tests/` no se aplican las reglas `D` |
| Ruff | Seguridad | Sin reglas `S`: Bandit se ejecuta en la CI |
| mypy | Rigor | `strict = true` y `warn_unreachable = true`, sobre `src` y `tests` |
| pytest | Opciones | `testpaths = ["tests"]`, `--strict-markers` y `--strict-config` |

El plugin de Pydantic para mypy se activa con la issue que introduzca Pydantic.

## Documentación

### Idiomas

- **En español:** la prosa.
- **En inglés:** los identificadores, nombres de archivo, ramas, commits y títulos de issue.

### Requisitos

- Cada requisito lleva un ID con prefijo y tres dígitos, único en todo el repositorio:
  - `FR-`: funcional;
  - `NFR-`: no funcional;
  - `SEC-`: seguridad;
  - `CMP-`: cumplimiento normativo.
- Un ID no se reutiliza aunque se elimine su requisito.
- Antes de asignar un ID nuevo, consulta el siguiente ID libre en [REQUIREMENTS.md](REQUIREMENTS.md).
- Cada ID nuevo se añade a [REQUIREMENTS.md](REQUIREMENTS.md) en el mismo PR que lo crea.

### Fuentes y normas

- Nada sin fuente ni confirmación humana (artículo XIV).
- Las normas europeas se citan con su CELEX o ELI y la fecha de consulta de la versión consolidada en EUR-Lex (eur-lex.europa.eu).
- Todo documento legal empieza con «Este análisis no constituye asesoramiento jurídico».
- Una pregunta sin respuesta solo queda como `[PENDIENTE: pregunta]` si el humano lo autoriza expresamente, y entonces se apunta en `ROADMAP.md`.

### Formato

- Markdown con un único `#` por documento.
- Enlaces relativos entre documentos del repositorio. No se enlaza un documento que aún no existe: se nombra con su ruta y el encargo que lo creará, y se enlaza cuando exista.
- Los ADRs van en `docs/adr/`, uno por archivo, en formato MADR.
- Tablas para comparaciones y matrices. Listas para enumeraciones.
