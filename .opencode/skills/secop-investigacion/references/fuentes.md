# Fuentes y trampas

## Datasets oficiales

| Uso | Dataset | ID |
|---|---|---|
| Procesos SECOP II | Procesos de Contratación | `p6dx-8zbt` |
| Contratos SECOP II | Contratos Electrónicos | `jbjy-vk9h` |
| SECOP I 2018–hoy | Procesos de Compra Pública | `f789-7hwg` |
| SECOP I hasta 2017 | Procesos Histórico | `qddk-cgux` |
| Integrado I/II con contrato | SECOP Integrado | `rpmr-utcd` |
| Proponentes por proceso | Proponentes por Proceso | `hgi6-6wh3` |
| Adiciones (eventos) | Adiciones | `cb9c-h8sn` |
| Modificaciones (valores/días) | Modificaciones a contratos | `u8cx-r425` |

`x6v4-i8gf` es `provenance: community`: no lo uses como fuente oficial.

## Campos clave

- `p6dx`: `id_del_proceso`, `id_del_portafolio`, `referencia_del_proceso`, `entidad`, `nit_entidad`, `fase`, `estado_del_procedimiento`, `precio_base`, `fecha_de_recepcion_de`, `adjudicado`, `valor_total_adjudicacion`, `codigo_principal_de_categoria`, `urlproceso`.
- `jbjy`: `id_contrato`, `proceso_de_compra`, `nit_entidad`, `estado_contrato`, `valor_del_contrato`, `fecha_de_firma`, `fecha_de_fin_del_contrato`, `es_pyme`, `codigo_de_categoria_principal`, `urlproceso`.

## Prefijos

- `CO1.REQ...`: proceso.
- `CO1.NTC...`: publicación/fase (notice UID).
- `CO1.PCCNTR...`: contrato.
- `CO1.BDOS...`: negocio (`id_del_portafolio` / `proceso_de_compra`).

## Trampas verificadas

- UNSPSC: `V1.72101500`, no `72101500`. `LIKE '72%'` devuelve 0.
- NIT: texto en `p6dx`, número en `jbjy`; normaliza y conserva ceros.
- Duplicados exactos por `id_del_proceso`; conserva fases y lotes distintos.
- `fase` vacía en miles de filas; no es “sin proceso”.
- “Borrador” no es convocatoria pública.
- `adjudicado` usa `Si`/`No` sin tilde.
- `valor_total_adjudicacion` puede ser 0/nulo.
- Fechas flotantes sin zona horaria; no asumas UTC.
- `urlproceso` es tipo URL; no `LIKE`.
- `cb9c-h8sn` no trae monto/días; usa `u8cx-r425` y documentos.
- No hay llave foránea estable entre procesos y contratos.

## Enlaces

- <https://www.datos.gov.co/Estad-sticas-Nacionales/SECOP-II-Procesos-de-Contrataci-n/p6dx-8zbt>
- <https://www.datos.gov.co/Estad-sticas-Nacionales/SECOP-II-Contratos-Electr-nicos/jbjy-vk9h>
- <https://www.datos.gov.co/Estad-sticas-Nacionales/SECOP-I-Procesos-de-Compra-P-blica/f789-7hwg>
- <https://www.datos.gov.co/Estad-sticas-Nacionales/SECOP-I-Procesos-de-Compra-P-blica-Historico/qddk-cgux>
- <https://www.datos.gov.co/Estad-sticas-Nacionales/SECOP-Integrado/rpmr-utcd>
- <https://dev.socrata.com/docs/queries/>
