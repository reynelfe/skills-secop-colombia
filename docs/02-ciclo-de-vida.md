# Ciclo de vida de un proceso y adendas

## Vista general

| Etapa | Qué pasa | Dónde mirar | Campo útil del dataset |
|---|---|---|---|
| Planeación | Estudios previos, análisis del sector, PAA, CDP | Portal de la entidad y SECOP II | `fecha_de_publicacion_del`, `id_del_portafolio` |
| Proyecto de pliego | Se publica borrador para observaciones | Portal, documentos del proceso | `fase`, `fecha_de_publicacion_fase_2` |
| Pliego definitivo | Acto de apertura y pliego definitivo | Portal, cronograma | `fase`, `fecha_de_publicacion_fase_3` |
| Adendas | Cambios al pliego o al cronograma | Portal, “Modificaciones/Adendas” | No hay campo específico de adenda en `p6dx-8zbt` |
| Cierre y evaluación | Recepción de ofertas, informe de evaluación | Portal | `fecha_de_recepcion_de`, `estado_del_procedimiento` |
| Adjudicación | Acto administrativo y contrato | Portal y `jbjy-vk9h` | `adjudicado`, `fecha_adjudicacion`, `valor_total_adjudicacion` |
| Ejecución | Contrato, adiciones, modificaciones, pagos | `jbjy-vk9h`, `cb9c-h8sn`, `u8cx-r425` | `valor_del_contrato`, `dias_adicionados` |
| Liquidación | Cierre contractual | `jbjy-vk9h`, portal | `liquidaci_n`, `fecha_inicio_liquidacion`, `fecha_fin_liquidacion` |

## Proyecto de pliego vs. pliego definitivo

| Pregunta | Proyecto (borrador) | Definitivo |
|---|---|---|
| ¿Para qué sirve? | Recibir observaciones de interesados | Regir la selección y la oferta |
| ¿Se puede modificar sin adenda? | Sí, con la herramienta de modificaciones del borrador | No: se modifica con adenda |
| Plazo de observaciones | 10 días hábiles en licitación pública; 5 en selección abreviada y concurso de méritos | No aplica el mismo plazo; revisa el cronograma |
| ¿Hay adendas? | No se expiden adendas en esta etapa | Sí, con límites temporales |
| Señal en el dataset | `fase` de observaciones/borrador y `fecha_de_publicacion_fase_2` | `fase` de presentación de oferta y `fecha_de_publicacion_fase_3` |

Base: Decreto 1082 de 2015, art. 2.2.1.1.2.1.4; preguntas frecuentes y manuales de ANCP-CCE. Un proceso puede no tener todas las fases ni todas las fechas.

## Adendas: reglas que cambian el cierre

1. **Antes del cierre** se puede modificar el pliego (condiciones técnicas, jurídicas, económicas y cronograma) mediante adenda.
2. **Después del cierre y antes de la adjudicación** solo se puede modificar el **cronograma**, y únicamente plazos de etapas aún no vencidas.
3. **Publicación**: en días hábiles, entre 7:00 a. m. y 7:00 p. m., a más tardar el día hábil anterior al vencimiento del plazo para presentar ofertas, a la hora fijada para tal presentación.
4. **Licitación pública**: no se expiden adendas dentro de los **tres (3) días hábiles anteriores** al cierre (Ley 80 de 1993, art. 30, num. 5, modificado por Ley 1474 de 2011).
5. Toda adenda debe estar justificada y forma parte del pliego. El dataset **no** trae un campo “adenda”: debes leer el portal y los documentos.

Base: Ley 80 de 1993, art. 30; Decreto 1082 de 2015, art. 2.2.1.1.2.2.1; concepto C-104 de 2025 y C-1195 de 2026 de ANCP-CCE (interpretativos, no vinculantes).

## Fechas: prescritas vs. verificadas

- **Prescrita**: la fecha que el cronograma o la adenda fijan para una actuación.
- **Verificada**: la fecha que confirmaste en el portal el día de la consulta, con hora y versión del documento.
- El dataset puede mostrar `fecha_de_publicacion_fase_3` o `fecha_de_recepcion_de`, pero **no garantiza** que el cronograma siga vigente.
- Si hay adenda, la fecha válida es la de la **última versión** del cronograma, no la del pliego inicial.
- No prometas “fecha segura de cierre” a partir del dataset. Di “fecha observada en el dataset al [fecha/hora], sujeta a adenda”.

## Checklist de lectura del proceso

- [ ] Identificador `CO1.REQ` y `noticeUID` de la publicación vigente.
- [ ] Entidad, NIT, dependencia y municipio de ejecución.
- [ ] Modalidad y régimen aplicable (EGCAP, régimen especial, etc.).
- [ ] Objeto, alcance, lotes y códigos UNSPSC.
- [ ] Presupuesto oficial (`precio_base`) y moneda.
- [ ] Plazo y lugar de ejecución.
- [ ] Requisitos habilitantes: RUP, experiencia, capacidad financiera, capacidad organizacional, capacidad residual.
- [ ] Criterios de evaluación y desempate.
- [ ] Garantías y condiciones del contrato.
- [ ] Cronograma vigente y adendas publicadas.
- [ ] Documentos: estudios previos, pliego, anexos, formatos, minuta.
- [ ] Preguntas abiertas y vacíos documentales.

## Señales de alerta en el ciclo de vida

- Adenda publicada el último día hábil antes del cierre.
- Pliego definitivo que cambia requisitos habilitantes sin justificación clara.
- Cronograma con plazos muy cortos para observar o para preparar la oferta.
- Fechas del dataset que no coinciden con el portal.
- Proceso “Borrador” tratado como convocatoria.
- Contrato con valor distinto al adjudicado sin adición o modificación documentada.

## Plantillas relacionadas

- `templates/ficha-proceso.md`
- `templates/checklist-postulacion.md`
- `templates/registro-evidencias.csv`
