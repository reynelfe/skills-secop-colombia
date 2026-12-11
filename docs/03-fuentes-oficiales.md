# Fuentes oficiales y campos

## Principio

Toda afirmación debe poder rastrearse a una fuente oficial: el **portal SECOP** (documento o actuación) o un **dataset de datos.gov.co** (dato estructurado). La prensa, los blogs y los resúmenes de terceros solo sirven para contexto.

## Datasets SECOP en datos.gov.co

| Dataset | ID | Filas al 2026-12-10 | Última actualización | Uso |
|---|---|---:|---|---|
| SECOP II - Procesos de Contratación | `p6dx-8zbt` | 9.134.207 | 2026-12-09 | Procesos, fases, valores base, adjudicación |
| SECOP II - Contratos Electrónicos | `jbjy-vk9h` | 5.755.554 | 2026-12-10 | Contratos, valores, pagos, ejecución |
| SECOP I - Procesos de Compra Pública (2018–hoy) | `f789-7hwg` | 6.502.354 | 2026-12-09 | Procesos y adjudicaciones SECOP I desde 2018 |
| SECOP I - Procesos de Compra Pública Histórico (hasta 2017) | `qddk-cgux` | 6.122.550 | 2026-12-10 | Procesos y adjudicaciones SECOP I hasta 2017 |
| SECOP Integrado | `rpmr-utcd` | 23.208.827 | 2026-12-10 | Procesos I y II que terminaron en contrato |
| Proponentes por Proceso SECOP II | `hgi6-6wh3` | 2.405.781 | 2026-12-10 | Competencia por proceso |
| SECOP II - Adiciones | `cb9c-h8sn` | 8.662.452 | 2026-12-09 | Eventos de adición; **sin monto ni días estructurados** |
| SECOP II - Modificaciones a contratos | `u8cx-r425` | 8.593.368 | 2026-11-28 | Modificaciones, valor y días reportados |
| SECOP II - Proveedores Registrados | `qmzu-gj57` | — | 2026-12-10 | Proveedor, tamaño, categoría (contiene datos de contacto: minimizar) |

Enlaces:

- <https://www.datos.gov.co/Estad-sticas-Nacionales/SECOP-II-Procesos-de-Contrataci-n/p6dx-8zbt>
- <https://www.datos.gov.co/Estad-sticas-Nacionales/SECOP-II-Contratos-Electr-nicos/jbjy-vk9h>
- <https://www.datos.gov.co/Estad-sticas-Nacionales/SECOP-I-Procesos-de-Compra-P-blica/f789-7hwg>
- <https://www.datos.gov.co/Estad-sticas-Nacionales/SECOP-I-Procesos-de-Compra-P-blica-Historico/qddk-cgux>
- <https://www.datos.gov.co/Estad-sticas-Nacionales/SECOP-Integrado/rpmr-utcd>
- <https://www.datos.gov.co/Estad-sticas-Nacionales/Proponentes-por-Proceso-SECOP-II/hgi6-6wh3>
- <https://www.datos.gov.co/Estad-sticas-Nacionales/SECOP-II-Adiciones/cb9c-h8sn>
- <https://www.datos.gov.co/Estad-sticas-Nacionales/SECOP-II-Modificaciones-a-contratos/u8cx-r425>

Metadatos y esquema: `https://www.datos.gov.co/api/views/<ID>.json`.

`x6v4-i8gf` (“SECOP I”) aparece en el catálogo con `provenance: community`: fue creado por un miembro del público. No lo trates como dataset oficial; usa `f789-7hwg` y `qddk-cgux`, que sí son oficiales (`provenance: official`).

## Portal y guías oficiales

Para el radar de planeación, usa [SECOP II – Plan Anual de Adquisiciones Detalle (`9sue-ezhx`)](https://www.datos.gov.co/d/9sue-ezhx). El [encabezado del PAA (`b6m4-qgqv`)](https://www.datos.gov.co/d/b6m4-qgqv) contiene datos generales del plan, no el listado de compras. El radar consulta los ítems y sus versiones; no infiere que estén abiertos a ofertas. Consulta [la guía del radar e historial](13-radar-e-historial.md).

Fuentes complementarias: [Ejecución (`mfmm-jqmq`)](https://www.datos.gov.co/d/mfmm-jqmq), [Facturas (`ibyt-yi2f`)](https://www.datos.gov.co/d/ibyt-yi2f) e [índice de archivos 2026 (`dmgg-8hin`)](https://www.datos.gov.co/d/dmgg-8hin). El índice de archivos no es un inventario exhaustivo del expediente y no reemplaza la revisión documental.

| Recurso | Enlace |
|---|---|
| SECOP II (qué es y accesos) | <https://www.colombiacompra.gov.co/secop/secop-ii> |
| SECOP I (qué es y accesos) | <https://www.colombiacompra.gov.co/secop/secop-i> |
| Búsqueda pública de procesos | <https://community.secop.gov.co/Public/Tendering/ContractNoticeManagement/Index?currentLanguage=es-CO&Page=login&Country=CO&SkinName=CCE> |
| Base de conocimiento SECOP II | <https://www.colombiacompra.gov.co/base-conocimiento/procesos-de-contratacion-secop-ii> |
| Datos abiertos ANCP-CCE | <https://www.colombiacompra.gov.co/transparencia/datos-abiertos> |
| Glosario RUP | <https://www.colombiacompra.gov.co/archivos/glosario/rup> |
| Consulta RUP | <https://ruppro.colombiacompra.gov.co/> |
| Relatoría y conceptos | <https://relatoria.colombiacompra.gov.co/> |

Nota: el portal `community.secop.gov.co` puede responder **403 (Azure WAF)** a clientes automatizados. Eso no significa que el proceso no exista: requiere navegador humano. Ver `docs/07-fallos-y-limites.md`.

## Campos clave de `p6dx-8zbt` (procesos)

| Campo | Tipo | Lectura correcta |
|---|---|---|
| `id_del_portafolio` | texto | `CO1.BDOS...`; es la identidad de negocio que también usa `jbjy.proceso_de_compra` |
| `id_del_proceso` | texto | `CO1.REQ...`; no confundir con contrato |
| `referencia_del_proceso` | texto | Referencia de la entidad; puede repetirse entre entidades |
| `nombre_del_procedimiento` | texto | Nombre corto; no siempre coincide con el objeto |
| `descripci_n_del_procedimiento` | texto | Descripción; puede estar vacía |
| `entidad`, `nit_entidad` | texto | NIT como texto: conserva ceros y dígito de verificación |
| `fase` | texto | Fase actual; puede estar vacía |
| `estado_del_procedimiento` | texto | Borrador, Publicado, Evaluación, Seleccionado, Cancelado, etc. |
| `estado_resumen` | texto | Resumen del estado; útil para filtrar |
| `modalidad_de_contratacion` | texto | Texto libre con variantes (“Selección Abreviada...” / “Seleccion Abreviada...”) |
| `tipo_de_contrato` | texto | Bienes, servicios, obra, etc. |
| `precio_base` | número | Presupuesto/base proyectado; **no** es el valor adjudicado |
| `duracion`, `unidad_de_duracion` | número/texto | Plazo; valida la unidad |
| `fecha_de_publicacion_del` | fecha | Publicación inicial |
| `fecha_de_ultima_publicaci` | fecha | Última publicación; no es el cierre |
| `fecha_de_recepcion_de` | fecha | Recepción de respuestas, si existe |
| `adjudicado` | texto | `Si` / `No` (sin tilde) |
| `fecha_adjudicacion` | fecha | Fecha reportada; verifica el acto |
| `valor_total_adjudicacion` | número | Puede ser 0 o nulo; no lo trates como precio de mercado |
| `nit_del_proveedor_adjudicado` | texto | Puede ser “No Definido”; no lo publiques si es persona natural |
| `codigo_principal_de_categoria` | texto | UNSPSC con prefijo de versión, p. ej. `V1.72101500`; puede faltar. No filtres `72%` |
| `numero_de_lotes` | número | Lotes; 0/no definido no siempre significa “sin lotes” |
| `proveedores_que_manifestaron` | número | Interesados; no equivale a ofertas |
| `conteo_de_respuestas_a_ofertas` | número | Ofertas reportadas; puede ser 0 aunque haya competencia |
| `urlproceso` | URL | Enlace a la publicación; tipo URL, no filtres con `LIKE` |

## Campos clave de `jbjy-vk9h` (contratos)

| Campo | Tipo | Lectura correcta |
|---|---|---|
| `id_contrato` | texto | `CO1.PCCNTR...` |
| `referencia_del_contrato` | texto | Referencia de la entidad |
| `proceso_de_compra` | texto | `CO1.BDOS...`; es la identidad de negocio, no `CO1.REQ` |
| `nombre_entidad`, `nit_entidad` | texto/número | **Tipo distinto** al de `p6dx`; normaliza |
| `estado_contrato` | texto | En aprobación, En ejecución, Liquidado, etc. |
| `valor_del_contrato` | número | Valor contractual; confirma si incluye adiciones |
| `valor_facturado`, `valor_pagado` | número | Ejecución financiera reportada |
| `dias_adicionados` | número | Días adicionados; no reemplaza el detalle de adiciones |
| `es_pyme` | texto | `Si`/`No` declarativo; no sustituye certificación |
| `proveedor_adjudicado` | texto | Nombre/razón social; no lo incluyas en ejemplos públicos si es persona natural |
| `documento_proveedor` | texto | Documento; puede ser NIT o cédula |
| `codigo_de_categoria_principal` | texto | UNSPSC con prefijo `V1.` (p. ej. `V1.80111600`) |
| `fecha_de_firma`, `fecha_de_inicio_del_contrato`, `fecha_de_fin_del_contrato` | fecha | Fechas contractuales; pueden extenderse |
| `objeto_del_contrato` | texto | Objeto contractual; útil para comparar alcance |
| `urlproceso` | URL | Enlace público |
| `liquidaci_n` | texto | Estado/indicio de liquidación |

## Cómo citar un dato

Formato mínimo:

> ANCP-CCE, *SECOP II - Procesos de Contratación* (`p6dx-8zbt`), fila `CO1.REQ...`, campo `valor_total_adjudicacion`; consultado vía API Socrata el 2026-12-10. Licencia CC BY-SA 4.0.

Si el dato viene del portal, cita la actuación y la fecha de consulta:

> SECOP II, proceso `CO1.REQ...`, “Cronograma” versión publicada el [fecha], consultado el [fecha/hora].

## Advertencia de licencia y datos personales

Los datasets incluyen nombres, documentos, correos y teléfonos. La licencia CC BY-SA 4.0 permite reutilizar, pero la **Ley 1581 de 2012** y el principio de minimización exigen no publicar datos personales innecesarios. Para análisis, usa NIT y razón social; para personas naturales, enmascara el documento y evita contacto.
