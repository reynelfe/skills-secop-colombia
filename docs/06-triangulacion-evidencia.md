# Triangulación y evidencia

## Regla de oro

Un dato aislado no es un hallazgo. Un hallazgo es un dato **fechado, citado y contrastado** con al menos otra fuente cuando el riesgo es alto.

## Jerarquía de fuentes

| Nivel | Fuente | Uso |
|---|---|---|
| A | Documento oficial del proceso en SECOP II (pliego, adenda, acto, informe, contrato) | Prueba principal |
| B | Dataset oficial de datos.gov.co | Dato estructurado, contexto y series |
| C | Portal de la entidad, PAA, normativa, conceptos | Contexto y verificación |
| D | Prensa, blogs, bases comerciales | Pista; no prueba |

Si A y B contradicen, **manda A** y se reporta la discrepancia. Si no puedes acceder a A, dilo y baja la confianza.

## Niveles de confianza

| Nivel | Significado | Ejemplo |
|---|---|---|
| **Verificado** | Documento oficial leído y citado; dato contrastado | Pliego definitivo con fecha y versión |
| **Consistente** | Dos fuentes oficiales coinciden en anclajes (BDOS/referencia/fechas), sin documento primario leído | `p6dx` y `jbjy` coinciden en `CO1.BDOS` y referencia, pero falta el contrato/documento |
| **Parcial** | Una sola fuente oficial o dato incompleto | Solo `p6dx`, sin portal |
| **No verificado** | Inferencia, prensa o dato sin fuente | “Parece que adjudicaron a X” |

NIT y valor por sí solos **no** elevan la confianza: son compatibles con muchos procesos y contratos.

Nunca presentes una inferencia como hecho. Usa: “el dataset reporta…”, “el portal muestra…”, “no fue posible verificar…”.

## Identidad antes que coincidencia

Mismo NIT y mismo valor **no** prueban que sea el mismo proceso o el mismo contrato. Antes de fusionar o comparar, ancla la identidad a:

- `id_del_proceso` (`CO1.REQ...`) y `urlproceso`/`noticeUID` (`CO1.NTC...`);
- `id_contrato` (`CO1.PCCNTR...`);
- `id_del_portafolio` en `p6dx` y `proceso_de_compra` en `jbjy` (ambos `CO1.BDOS...`);
- referencia de la entidad, entidad/NIT, fechas y documentos oficiales.

Si esos anclajes no coinciden, no fusiones registros: reporta la discrepancia. Un valor igual puede ser coincidencia; un NIT igual puede tener varios contratos.

## Matriz de triangulación

| Afirmación | Fuente 1 | Fuente 2 | Discrepancia | Confianza | Acción |
|---|---|---|---|---|---|
| Es el mismo proceso | `p6dx.id_del_proceso` + `urlproceso` | Portal/expediente | | | |
| El proceso está abierto | `p6dx.estado` | Portal, cronograma | | | |
| El cierre es el [fecha] | `p6dx.fecha_de_recepcion_de` | Portal/adenda | | | |
| Se adjudicó a [X] | `p6dx.adjudicado` | Acto de adjudicación | | | |
| El contrato corresponde al proceso | `p6dx.id_del_portafolio` | `jbjy.proceso_de_compra` + documento | | pendiente de confirmar vínculo | Confirmar `CO1.BDOS` y documento |
| El valor es [Y] | `p6dx.valor_total_adjudicacion` | `jbjy.valor_del_contrato` + modificaciones/documento | | pendiente de confirmar vínculo | Confirmar `CO1.BDOS` y documento antes de sumar/afirmar |
| Hay [N] oferentes | `hgi6` (agregado) | Portal, informe de evaluación | | | |
| Es MiPyme | `jbjy.es_pyme` | RUP/certificado | | | |

## Cómo registrar evidencia

Usa `templates/registro-evidencias.csv`. Campos mínimos:

- `evidencia_id`: identificador único (E-001).
- `afirmacion`: qué se quiere probar.
- `tipo_fuente`: portal, dataset, norma, prensa.
- `url`: enlace exacto.
- `dataset_id`: `p6dx-8zbt`, etc.
- `consulta`: filtro o query usada.
- `fecha_consulta`: ISO 8601 con hora y zona.
- `campo`: campo del dataset o sección del documento.
- `valor`: dato crudo.
- `confianza`: verificado, consistente, parcial, no verificado.
- `notas`: discrepancias, supuestos, pendientes.

Consejos:

1. Guarda una captura o PDF del documento y calcula su hash SHA-256 si vas a publicar el análisis.
2. Registra la **versión** del pliego/adenda, no solo el nombre.
3. Anota la hora de consulta: un proceso puede cambiar el mismo día.
4. Distingue “dato observado” de “dato prescrito”.
5. Si una consulta falla, registra el fallo; no rellenes con supuestos.

## Evidencia mínima por tipo de hallazgo

| Hallazgo | Evidencia mínima |
|---|---|
| Oportunidad abierta | Portal: estado, cronograma, pliego; dataset: `p6dx` |
| Adjudicación | Acto/informe; `p6dx.adjudicado`; contrato en `jbjy` |
| Competencia | `hgi6` + informe de evaluación del portal |
| Precio de referencia | Al menos 3 contratos comparables + documentos de cantidades |
| Riesgo de elegibilidad | Pliego + certificado RUP + cálculo propio |
| Posible irregularidad | Documento concreto + norma + fecha; evitar adjetivos |

## Datos personales y datos privados

- No publiques cédulas, correos, teléfonos, direcciones ni firmas de personas naturales.
- Para personas jurídicas, usa NIT y razón social.
- Si necesitas analizar una persona natural, enmascara el documento (`***123`).
- No incluyas información de Novavida ni de terceros privados en este repositorio público.
- Los datasets ya contienen datos personales: la licencia no autoriza a republicarlos sin minimización.

## Plantilla de cita

> [Entidad], SECOP II, proceso `CO1.REQ...`, documento “[nombre]”, versión publicada el [fecha]. Consultado el [fecha/hora] en [URL]. Dataset de apoyo: `p6dx-8zbt`, campo `[campo]`, consultado el [fecha]. Confianza: [nivel].

## Checklist de calidad

- [ ] Cada afirmación tiene URL o ID de dataset.
- [ ] La fecha de consulta está registrada.
- [ ] Se distingue documento oficial de dataset y de prensa.
- [ ] Las discrepancias se reportan, no se esconden.
- [ ] Los valores tienen moneda y unidad.
- [ ] Los cálculos muestran fórmula y filtros.
- [ ] No hay datos personales innecesarios.
- [ ] Las limitaciones están escritas.
