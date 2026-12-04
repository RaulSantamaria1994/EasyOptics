# Guía de estilo de EasyOptics

## Código

Estos son los principios ya fijados. Los parámetros concretos (longitud de línea, conjunto de reglas de Ruff, nivel de rigor de mypy, convención de docstrings) **se fijan en la Fase 2** con la configuración de las herramientas, y este documento se actualiza entonces.

- **Python 3.12.**
- **PEP 8**, aplicado y formateado con Ruff.
- **Tipado completo**, comprobado con mypy.
- **Arquitectura en capas** según [ARCHITECTURE.md](ARCHITECTURE.md) y el artículo X de la [constitución](CONSTITUTION.md).
- **YAGNI:** no se escribe código que todavía no hace falta.
- **Datos validados con Pydantic v2** en los límites del sistema (API, ingesta, salidas del LLM).
- **SQL solo parametrizado**, nunca construido con cadenas ni generado libremente por el LLM (artículo IV).
- **Los identificadores van en inglés.**
- **Sin secretos en el código:** la configuración se lee del entorno (`.env.example`).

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
