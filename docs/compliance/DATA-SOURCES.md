# Fuentes de datos

Este análisis no constituye asesoramiento jurídico.

> **Nota (#223, 2026-12-11).** La búsqueda en catálogos, el router y las fichas técnicas de fabricantes son ahora funcionalidades futuras, fuera de la finalidad prevista actual ([INTENDED-PURPOSE.md](../INTENDED-PURPOSE.md), sección 3.1). Lo que este análisis dice de ellas se aplicará cuando se incorporen, y la enmienda que las incorpore lo revisará.

Este documento recoge el procedimiento para incorporar una fuente, los campos del manifiesto de fuentes y el inventario inicial con la licencia de cada documento. El análisis jurídico que lo sustenta está en [COPYRIGHT.md](COPYRIGHT.md).

## 1. Procedimiento para incorporar una fuente

1. **Localizar la versión del titular.** Se usa la publicación del editor o del fabricante, no copias de terceros. Si una fuente tiene varias versiones, como el manuscrito del autor y el artículo publicado, se usa el artículo publicado.
2. **Comprobar la licencia** en la página del documento del editor o del fabricante. Si esa página no se puede consultar, se usan los metadatos que el editor registra en Crossref (`https://api.crossref.org/works/<DOI>`), y se indica así.
3. **Comprobar si hay reserva de minería de textos y datos:** términos de uso del sitio, avisos de la página y metadatos legibles por máquina, como la licencia `tdmrep-license` que registra Elsevier en Crossref ([COPYRIGHT.md](COPYRIGHT.md), sección 5).
4. **Decidir con [COPYRIGHT.md](COPYRIGHT.md):** se puede usar, se puede usar con condiciones o no se puede usar.
5. **Registrar la fuente en el manifiesto** con todos sus campos (sección 2) antes de que entre en el corpus (CMP-017 y artículo VII de la [constitución](../CONSTITUTION.md)).

## 2. Campos del manifiesto

El manifiesto `data/sources.manifest.yaml` se crea en F3, con estos campos. Coinciden con la entidad `source` de [DATA-MODEL.md](../DATA-MODEL.md).

| Campo | Contenido | Obligatorio |
|---|---|---|
| `id` | Identificador estable de la fuente | Sí |
| `kind` | `guideline`, `datasheet` o `catalog` | Sí |
| `title` | Título del documento | Sí |
| `holder` | Titular de los derechos o editor | Sí |
| `url` | URL de la que se descarga | Sí |
| `doi` | DOI, si lo tiene | No |
| `license` | Identificador de la licencia, por ejemplo `CC-BY-4.0`, o `none` | Sí |
| `license_url` | URL del texto de la licencia o de las condiciones de uso | Sí |
| `license_checked_at` | Fecha de comprobación de la licencia | Sí |
| `tdm_reservation` | `none`, `reserved` o `unknown` | Sí |
| `tdm_checked_at` | Fecha de comprobación de la reserva de minería de textos | Sí |
| `permission_ref` | Referencia al permiso escrito del titular, si lo hay (CMP-018) | No |
| `non_commercial` | `true` si la licencia restringe el uso comercial (CMP-019) | Sí |
| `language` | Código ISO 639-1 del idioma del documento | Sí |
| `market` | Código ISO 3166-1 alfa-2, para fichas y catálogos | Para `datasheet` y `catalog` |
| `valid_from` | Fecha de vigencia de los datos, para catálogos | Para `catalog` |
| `sha256` | Hash del archivo descargado | Sí |
| `downloaded_at` | Fecha de descarga | Sí |

## 3. Inventario inicial de guías clínicas

Todas las licencias se comprobaron el 2026-12-03. El humano aprobó este inventario en la issue #25.

### 3.1 TFOS DEWS III

- **Titular y publicación:** Tear Film & Ocular Surface Society (TFOS). Suplemento especial de *American Journal of Ophthalmology* (Elsevier), enlazado desde `https://www.tearfilm.org/`.
- **Reserva de minería de textos:** la reserva general de ScienceDirect no se aplica al contenido de acceso abierto, que se rige por su licencia ([COPYRIGHT.md](COPYRIGHT.md), sección 5.5).
- **Nota:** los metadatos también citan CC BY-NC-ND 4.0, pero solo para el autoarchivo del manuscrito del autor, no para el artículo publicado.
- **Conclusión:** se pueden usar.

| # | Documento | Año | DOI | Licencia | Comprobada en |
|---|---|---|---|---|---|
| 1 | TFOS DEWS III Editorial | 2025 | [10.1016/j.ajo.2025.05.038](https://doi.org/10.1016/j.ajo.2025.05.038) | CC BY 4.0 | ScienceDirect |
| 2 | TFOS DEWS III: Diagnostic Methodology | 2025 | [10.1016/j.ajo.2025.05.033](https://doi.org/10.1016/j.ajo.2025.05.033) | CC BY 4.0 | ScienceDirect |
| 3 | TFOS DEWS III: Management and Therapy | 2025 | [10.1016/j.ajo.2025.05.039](https://doi.org/10.1016/j.ajo.2025.05.039) | CC BY 4.0 | ScienceDirect |
| 4 | TFOS DEWS III: Digest | 2025 | [10.1016/j.ajo.2025.05.040](https://doi.org/10.1016/j.ajo.2025.05.040) | CC BY 4.0 | ScienceDirect |
| 5 | TFOS DEWS III: Executive Summary | 2026 | [10.1016/j.ajo.2025.09.035](https://doi.org/10.1016/j.ajo.2025.09.035) | CC BY 4.0 | ScienceDirect |

### 3.2 International Myopia Institute (IMI)

- **Titular y publicación:** International Myopia Institute. *Investigative Ophthalmology & Visual Science* (IOVS, ARVO), enlazado desde `https://myopiainstitute.org/imi-white-papers-clinical-summaries/`.
- **Comprobación:** la web de IOVS no se pudo consultar con navegación automática el 2026-12-03, así que la licencia se tomó de los metadatos que ARVO registra en Crossref. En esos metadatos no consta ninguna reserva de minería de textos. Antes de la descarga (F3) se vuelve a comprobar en la página de cada artículo (CMP-017).
- **Conclusión:** los de CC BY 4.0 se pueden usar. Los de CC BY-NC-ND 4.0 se pueden usar con la condición de CMP-019 antes del uso profesional.

| # | Documento | Año | DOI | Licencia | Comprobada en |
|---|---|---|---|---|---|
| 1 | Myopia – A 21st Century Public Health Issue | 2019 | [10.1167/iovs.18-25983](https://doi.org/10.1167/iovs.18-25983) | CC BY-NC-ND 4.0 | Crossref |
| 2 | IMI – Myopia Control Reports Overview and Introduction | 2019 | [10.1167/iovs.18-25980](https://doi.org/10.1167/iovs.18-25980) | CC BY-NC-ND 4.0 | Crossref |
| 3 | IMI – Defining and Classifying Myopia: A Proposed Set of Standards for Clinical and Epidemiologic Studies | 2019 | [10.1167/iovs.18-25957](https://doi.org/10.1167/iovs.18-25957) | CC BY-NC-ND 4.0 | Crossref |
| 4 | IMI – Report on Experimental Models of Emmetropization and Myopia | 2019 | [10.1167/iovs.18-25967](https://doi.org/10.1167/iovs.18-25967) | CC BY-NC-ND 4.0 | Crossref |
| 5 | IMI – Myopia Genetics Report | 2019 | [10.1167/iovs.18-25965](https://doi.org/10.1167/iovs.18-25965) | CC BY-NC-ND 4.0 | Crossref |
| 6 | IMI – Interventions for Controlling Myopia Onset and Progression Report | 2019 | [10.1167/iovs.18-25958](https://doi.org/10.1167/iovs.18-25958) | CC BY-NC-ND 4.0 | Crossref |
| 7 | IMI – Clinical Myopia Control Trials and Instrumentation Report | 2019 | [10.1167/iovs.18-25955](https://doi.org/10.1167/iovs.18-25955) | CC BY-NC-ND 4.0 | Crossref |
| 8 | IMI – Industry Guidelines and Ethical Considerations for Myopia Control Report | 2019 | [10.1167/iovs.18-25963](https://doi.org/10.1167/iovs.18-25963) | CC BY-NC-ND 4.0 | Crossref |
| 9 | IMI – Clinical Management Guidelines Report | 2019 | [10.1167/iovs.18-25977](https://doi.org/10.1167/iovs.18-25977) | CC BY-NC-ND 4.0 | Crossref |
| 10 | IMI 2021 Reports and Digest – Reflections on the Implications for Clinical Practice | 2021 | [10.1167/iovs.62.5.1](https://doi.org/10.1167/iovs.62.5.1) | CC BY-NC-ND 4.0 | Crossref |
| 11 | IMI Impact of Myopia | 2021 | [10.1167/iovs.62.5.2](https://doi.org/10.1167/iovs.62.5.2) | CC BY-NC-ND 4.0 | Crossref |
| 12 | IMI Risk Factors for Myopia | 2021 | [10.1167/iovs.62.5.3](https://doi.org/10.1167/iovs.62.5.3) | CC BY-NC-ND 4.0 | Crossref |
| 13 | IMI Accommodation and Binocular Vision in Myopia Development and Progression | 2021 | [10.1167/iovs.62.5.4](https://doi.org/10.1167/iovs.62.5.4) | CC BY-NC-ND 4.0 | Crossref |
| 14 | IMI Pathologic Myopia | 2021 | [10.1167/iovs.62.5.5](https://doi.org/10.1167/iovs.62.5.5) | CC BY-NC-ND 4.0 | Crossref |
| 15 | IMI Prevention of Myopia and Its Progression | 2021 | [10.1167/iovs.62.5.6](https://doi.org/10.1167/iovs.62.5.6) | CC BY-NC-ND 4.0 | Crossref |
| 16 | IMI 2021 Yearly Digest | 2021 | [10.1167/iovs.62.5.7](https://doi.org/10.1167/iovs.62.5.7) | CC BY-NC-ND 4.0 | Crossref |
| 17 | Editorial: International Myopia Institute White Paper Series 2023 | 2023 | [10.1167/iovs.64.6.1](https://doi.org/10.1167/iovs.64.6.1) | CC BY 4.0 | Crossref |
| 18 | IMI—Onset and Progression of Myopia in Young Adults | 2023 | [10.1167/iovs.64.6.2](https://doi.org/10.1167/iovs.64.6.2) | CC BY-NC-ND 4.0 | Crossref |
| 19 | IMI—Management and Investigation of High Myopia in Infants and Young Children | 2023 | [10.1167/iovs.64.6.3](https://doi.org/10.1167/iovs.64.6.3) | CC BY-NC-ND 4.0 | Crossref |
| 20 | IMI—The Dynamic Choroid: New Insights, Challenges, and Potential Significance for Human Myopia | 2023 | [10.1167/iovs.64.6.4](https://doi.org/10.1167/iovs.64.6.4) | CC BY-NC-ND 4.0 | Crossref |
| 21 | IMI—Nonpathological Human Ocular Tissue Changes With Axial Myopia | 2023 | [10.1167/iovs.64.6.5](https://doi.org/10.1167/iovs.64.6.5) | CC BY-NC-ND 4.0 | Crossref |
| 22 | IMI—Global Trends in Myopia Management Attitudes and Strategies in Clinical Practice—2022 Update | 2023 | [10.1167/iovs.64.6.6](https://doi.org/10.1167/iovs.64.6.6) | CC BY-NC-ND 4.0 | Crossref |
| 23 | IMI 2023 Digest | 2023 | [10.1167/iovs.64.6.7](https://doi.org/10.1167/iovs.64.6.7) | CC BY 4.0 | Crossref |
| 24 | Myopia Correction, Myopia Control and Myopia Management: Definitions and Recommended Usage | 2025 | [10.1167/iovs.66.6.41](https://doi.org/10.1167/iovs.66.6.41) | CC BY 4.0 | Crossref |
| 25 | IMI—Instrumentation for Myopia Management | 2025 | [10.1167/iovs.66.9.7](https://doi.org/10.1167/iovs.66.9.7) | CC BY-NC-ND 4.0 | Crossref |
| 26 | IMI—2025 Digest | 2025 | [10.1167/iovs.66.12.27](https://doi.org/10.1167/iovs.66.12.27) | CC BY 4.0 | Crossref |
| 27 | IMI—Interventions for Controlling Myopia Onset and Progression 2025 | 2025 | [10.1167/iovs.66.12.39](https://doi.org/10.1167/iovs.66.12.39) | CC BY-NC-ND 4.0 | Crossref |
| 28 | IMI—Myopia Genetics Report | 2025 | [10.1167/iovs.66.13.22](https://doi.org/10.1167/iovs.66.13.22) | CC BY-NC-ND 4.0 | Crossref |
| 29 | IMI: The Role of Light in Refractive Development and Myopia: Evidence from Animal and Human Studies | 2025 | [10.1167/iovs.66.15.5](https://doi.org/10.1167/iovs.66.15.5) | CC BY-NC-ND 4.0 | Crossref |

Hay dos documentos de la web del IMI que no tienen un DOI localizable y quedan fuera del inventario hasta que se localice la versión publicada: «Update and guidance on management of myopia» e «IMI Global Trends in Myopia Management Attitude and Strategies in Clinical Practice – 2025 Update». La web del IMI publica además resúmenes clínicos traducidos, que no forman parte de este inventario.

### 3.3 BCLA CLEAR Presbyopia

- **Titular y publicación:** British Contact Lens Association (BCLA). *Contact Lens and Anterior Eye* (Elsevier).
- **Conclusión:** se pueden usar.

| # | Documento | Año | DOI | Licencia | Comprobada en |
|---|---|---|---|---|---|
| 1 | BCLA CLEAR Presbyopia: Definitions | 2024 | [10.1016/j.clae.2024.102155](https://doi.org/10.1016/j.clae.2024.102155) | CC BY 4.0 | ScienceDirect y Crossref |
| 2 | BCLA CLEAR Presbyopia: Evaluation and diagnosis | 2024 | [10.1016/j.clae.2024.102156](https://doi.org/10.1016/j.clae.2024.102156) | CC BY 4.0 | ScienceDirect y Crossref |
| 3 | BCLA CLEAR Presbyopia: Epidemiology and impact | 2024 | [10.1016/j.clae.2024.102157](https://doi.org/10.1016/j.clae.2024.102157) | CC BY 4.0 | ScienceDirect y Crossref |
| 4 | BCLA CLEAR Presbyopia: Management with contact lenses and spectacles | 2024 | [10.1016/j.clae.2024.102158](https://doi.org/10.1016/j.clae.2024.102158) | CC BY 4.0 | ScienceDirect y Crossref |
| 5 | BCLA CLEAR presbyopia: Mechanism and optics | 2024 | [10.1016/j.clae.2024.102185](https://doi.org/10.1016/j.clae.2024.102185) | CC BY 4.0 | ScienceDirect y Crossref |
| 6 | BCLA CLEAR Presbyopia: Management with corneal techniques | 2024 | [10.1016/j.clae.2024.102190](https://doi.org/10.1016/j.clae.2024.102190) | CC BY 4.0 | ScienceDirect y Crossref |
| 7 | BCLA CLEAR presbyopia: Management with scleral techniques, lens softening, pharmaceutical and nutritional therapies | 2024 | [10.1016/j.clae.2024.102191](https://doi.org/10.1016/j.clae.2024.102191) | CC BY 4.0 | ScienceDirect y Crossref |
| 8 | BCLA CLEAR presbyopia: Management with intraocular lenses | 2024 | [10.1016/j.clae.2024.102253](https://doi.org/10.1016/j.clae.2024.102253) | CC BY 4.0 | ScienceDirect y Crossref |

## 4. Fuentes excluidas

### 4.1 BCLA CLEAR 2021

- **Motivo:** no tienen licencia abierta. ScienceDirect los muestra sin acceso abierto (`openAccess: false`), Crossref solo registra licencias de Elsevier, entre ellas `tdmrep-license`, y ScienceDirect reserva expresamente la minería de textos y datos ([COPYRIGHT.md](COPYRIGHT.md), sección 5.5).
- **Conclusión:** no se pueden usar sin un permiso escrito de Elsevier o de la BCLA (CMP-018). Decisión del humano en la issue #25.

| # | Documento | Año | DOI | Licencia | Comprobada en |
|---|---|---|---|---|---|
| 1 | BCLA CLEAR - Scleral lenses | 2021 | [10.1016/j.clae.2021.02.001](https://doi.org/10.1016/j.clae.2021.02.001) | Sin licencia abierta | ScienceDirect y Crossref |
| 2 | BCLA CLEAR – Medical use of contact lenses | 2021 | [10.1016/j.clae.2021.02.002](https://doi.org/10.1016/j.clae.2021.02.002) | Sin licencia abierta | ScienceDirect y Crossref |
| 3 | BCLA CLEAR - Orthokeratology | 2021 | [10.1016/j.clae.2021.02.003](https://doi.org/10.1016/j.clae.2021.02.003) | Sin licencia abierta | ScienceDirect y Crossref |
| 4 | BCLA CLEAR - Contact lens wettability, cleaning, disinfection and interactions with tears | 2021 | [10.1016/j.clae.2021.02.004](https://doi.org/10.1016/j.clae.2021.02.004) | Sin licencia abierta | ScienceDirect y Crossref |
| 5 | BCLA CLEAR – Contact lens optics | 2021 | [10.1016/j.clae.2021.02.005](https://doi.org/10.1016/j.clae.2021.02.005) | Sin licencia abierta | ScienceDirect y Crossref |
| 6 | BCLA CLEAR - Effect of contact lens materials and designs on the anatomy and physiology of the eye | 2021 | [10.1016/j.clae.2021.02.006](https://doi.org/10.1016/j.clae.2021.02.006) | Sin licencia abierta | ScienceDirect y Crossref |
| 7 | BCLA CLEAR – Contact lens technologies of the future | 2021 | [10.1016/j.clae.2021.02.007](https://doi.org/10.1016/j.clae.2021.02.007) | Sin licencia abierta | ScienceDirect y Crossref |
| 8 | BCLA CLEAR - Evidence-based contact lens practice | 2021 | [10.1016/j.clae.2021.02.008](https://doi.org/10.1016/j.clae.2021.02.008) | Sin licencia abierta | ScienceDirect y Crossref |
| 9 | BCLA CLEAR - Anatomy and physiology of the anterior eye | 2021 | [10.1016/j.clae.2021.02.009](https://doi.org/10.1016/j.clae.2021.02.009) | Sin licencia abierta | ScienceDirect y Crossref |
| 10 | BCLA CLEAR - Contact lens complications | 2021 | [10.1016/j.clae.2021.02.010](https://doi.org/10.1016/j.clae.2021.02.010) | Sin licencia abierta | ScienceDirect y Crossref |

### 4.2 Presentación de BCLA CLEAR Presbyopia

El artículo de presentación de la serie no tiene licencia Creative Commons en Crossref. Se excluye por el mismo motivo.

| # | Documento | Año | DOI | Licencia | Comprobada en |
|---|---|---|---|---|---|
| 1 | BCLA CLEAR Presbyopia – Current learning evidence academic reports | 2024 | [10.1016/j.clae.2024.102254](https://doi.org/10.1016/j.clae.2024.102254) | Sin licencia abierta | Crossref |

## 5. Fichas técnicas de fabricantes

Todavía no hay ninguna en el inventario. Cada ficha entra con el procedimiento de la sección 1, con `kind: datasheet` y su mercado.

## 6. Catálogos

Los catálogos se cargan a partir de hojas Excel propias del autor, que compilan datos publicados por los fabricantes (F6). Las hojas no se suben a git ([ADR 0011](../adr/0011-data-storage-location.md)). Cada fabricante del que se compilan datos es una fuente con `kind: catalog`. Antes de compilarlos se revisan y registran sus condiciones de uso (CMP-021 y [COPYRIGHT.md](COPYRIGHT.md), sección 8).

## 7. Documentos relacionados

- [Análisis de derechos de autor y de bases de datos](COPYRIGHT.md).
- [Política de licencias](LICENSING.md).
- [Modelo de datos](../DATA-MODEL.md).
- [NOTICE](../../NOTICE).
