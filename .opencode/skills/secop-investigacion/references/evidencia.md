# Evidencia y confianza

## Anclajes de identidad

| Objeto | Anclaje |
|---|---|
| Proceso | `id_del_proceso` (`CO1.REQ`) + `urlproceso` (`CO1.NTC`) |
| Contrato | `id_contrato` (`CO1.PCCNTR`) |
| Negocio | `p6dx.id_del_portafolio` ↔ `jbjy.proceso_de_compra` (`CO1.BDOS`) |
| Entidad | NIT + nombre + código de entidad |

Mismo NIT y mismo valor **no** prueban el mismo proceso/contrato. Si los anclajes no coinciden, reporta la discrepancia y no fusiones.

## Niveles

| Nivel | Criterio |
|---|---|
| Verificado | Documento oficial leído y citado; dato contrastado |
| Consistente | Dos fuentes oficiales coinciden; sin documento primario |
| Parcial | Una sola fuente oficial o dato incompleto |
| No verificado | Inferencia, prensa o dato sin fuente |

## Regla de cita

> [Entidad], SECOP II, proceso `CO1.REQ...`, documento “[nombre]”, versión [fecha]. Consultado el [fecha/hora] en [URL]. Dataset de apoyo: `[ID]`, campo `[campo]`, consultado el [fecha]. Confianza: [nivel].

## Registro mínimo

- `evidencia_id`
- `afirmacion`
- `tipo_fuente` (portal/dataset/norma/prensa)
- `url`
- `dataset_id`
- `consulta` (filtro exacto)
- `fecha_consulta` (ISO 8601 con zona)
- `campo`
- `valor`
- `confianza`
- `notas` (discrepancias)

## PII

No publiques cédulas, correos, teléfonos, direcciones ni firmas de personas naturales. Para personas jurídicas usa NIT y razón social. Enmascara documentos si necesitas analizarlos.
