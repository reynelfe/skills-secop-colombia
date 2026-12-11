# SECOP I vs. SECOP II: qué mirar y qué no

## Respuesta corta

- **SECOP II** es la plataforma transaccional vigente para gestionar procesos en línea: entidad y proveedor interactúan, se publican documentos, observaciones, ofertas, adjudicación y contrato. Úsalo para procesos actuales.
- **SECOP I** es la plataforma histórica de publicación. Para datos oficiales usa `f789-7hwg` (procesos desde 2018) y `qddk-cgux` (histórico hasta 2017). Evita `x6v4-i8gf`: es un conjunto creado por un miembro del público (`provenance: community`), no el catálogo oficial, aunque derive de datos de la ANCP-CCE. Úsalo solo como referencia secundaria.
- **SECOP Integrado** (`rpmr-utcd`) mezcla procesos de SECOP I y II que terminaron en contrato. Sirve para series históricas, no para el estado procesal actual.

## Tabla comparativa

| Criterio | SECOP I | SECOP II |
|---|---|---|
| Naturaleza | Publicación de documentos | Plataforma transaccional |
| Interacción | Limitada; documentos y anexos | Observaciones, mensajes, ofertas, adjudicación y contrato en línea |
| Cobertura del dataset | 6.502.354 filas (2018–hoy) + 6.122.550 históricas (hasta 2017) | 9.134.207 procesos al 2026-12-10 |
| Actualización del dataset | `f789-7hwg`: 2026-12-09; `qddk-cgux`: 2026-12-10 | Diaria o casi diaria; verifica `rowsUpdatedAt` |
| Uso recomendado | Historia, contratos antiguos, series | Procesos vivos, competencia, adjudicaciones, contratos |
| Riesgo principal | Creer que está vigente | Creer que el dataset es tiempo real |

## Qué dataset usar

| Necesitas | Dataset | ID |
|---|---|---|
| Procesos SECOP II (fases, valores base, adjudicación) | SECOP II - Procesos de Contratación | `p6dx-8zbt` |
| Contratos electrónicos SECOP II | SECOP II - Contratos Electrónicos | `jbjy-vk9h` |
| Procesos SECOP I desde 2018 | SECOP I - Procesos de Compra Pública | `f789-7hwg` |
| Procesos SECOP I hasta 2017 | SECOP I - Procesos de Compra Pública Histórico | `qddk-cgux` |
| Procesos I y II que terminaron en contrato | SECOP Integrado | `rpmr-utcd` |
| Quién se presentó a un proceso | Proponentes por Proceso SECOP II | `hgi6-6wh3` |
| Adiciones a contratos | SECOP II - Adiciones | `cb9c-h8sn` |
| Modificaciones a contratos | SECOP II - Modificaciones a contratos | `u8cx-r425` |

Detalle de campos y enlaces: `docs/03-fuentes-oficiales.md`.

## SECOP I: cómo tratarlo sin equivocarse

1. Verifica la fecha de última actualización del dataset. Un dataset congelado no sirve para oportunidades nuevas.
2. Usa `f789-7hwg` para procesos desde 2018, `qddk-cgux` para el histórico hasta 2017 y `rpmr-utcd` para la vista integrada que ya llegó a contrato.
3. Si un proceso aparece solo en SECOP I, trátalo como histórico. Confirma en la entidad o en el portal si hubo migración, prórroga o contrato.
4. No compares valores SECOP I con SECOP II sin revisar definiciones: los campos y la forma de reportar adiciones cambian.
5. No uses `x6v4-i8gf` como fuente oficial: su procedencia es comunitaria. Si lo citas, dilo explícitamente y contrasta con `f789-7hwg`/`qddk-cgux`.

## SECOP II: cómo tratarlo sin equivocarse

1. El dataset incluye filas en estado **Borrador** (41.396 al 2026-12-10). Un borrador no es una convocatoria pública: no lo presentes como oportunidad.
2. Un proceso puede tener **varias filas** (por fase, por lote o por duplicados exactos). Deduplica antes de contar.
3. `fase` puede venir vacía (94.084 filas al 2026-12-10). No interpretes “sin fase” como “sin proceso”.
4. La fecha de publicación no es la fecha de cierre. El cierre está en `fecha_de_recepcion_de` (si existe) y, sobre todo, en el cronograma del portal.
5. El estado `Seleccionado` o `Adjudicado` en el dataset no sustituye el acto administrativo de adjudicación.

## Identificadores que debes distinguir

| Prefijo | Qué es | Dónde aparece |
|---|---|---|
| `CO1.REQ...` | Proceso de contratación | `p6dx-8zbt.id_del_proceso` |
| `CO1.NTC...` | Publicación/fase (notice UID) | URL pública del proceso |
| `CO1.PCCNTR...` | Contrato | `jbjy-vk9h.id_contrato` |
| `CO1.BDOS...` | Negocio/proceso en el módulo contractual | `jbjy-vk9h.proceso_de_compra`, `p6dx-8zbt.id_del_portafolio` |

No son intercambiables. Un `CO1.REQ` no se une mágicamente con un `CO1.PCCNTR`: los datasets no traen una llave foránea estable. Cruza por NIT, referencia, fechas y URL, y verifica en el portal.

## Errores frecuentes

- Buscar licitaciones abiertas en SECOP I.
- Sumar `precio_base` y `valor_total_adjudicacion` como si fueran lo mismo.
- Contar filas como procesos (hay duplicados y varias fases).
- Usar `adjudicado = 'Si'` sin revisar `estado_del_procedimiento` y el acto de adjudicación.
- Citar un dataset sin fecha de consulta.
- Publicar correos, teléfonos o documentos de personas naturales que aparecen en los datos.

## Fuentes

- SECOP II (ANCP-CCE): <https://www.colombiacompra.gov.co/secop/secop-ii>
- SECOP I (ANCP-CCE): <https://www.colombiacompra.gov.co/secop/secop-i>
- Datos abiertos: <https://www.colombiacompra.gov.co/transparencia/datos-abiertos>
- Portal público SECOP II: <https://community.secop.gov.co/Public/Tendering/ContractNoticeManagement/Index?currentLanguage=es-CO&Page=login&Country=CO&SkinName=CCE>
- Dataset SECOP I 2018–hoy: <https://www.datos.gov.co/Estad-sticas-Nacionales/SECOP-I-Procesos-de-Compra-P-blica/f789-7hwg>
- Dataset SECOP I histórico: <https://www.datos.gov.co/Estad-sticas-Nacionales/SECOP-I-Procesos-de-Compra-P-blica-Historico/qddk-cgux>
- Dataset SECOP Integrado: <https://www.datos.gov.co/Estad-sticas-Nacionales/SECOP-Integrado/rpmr-utcd>
